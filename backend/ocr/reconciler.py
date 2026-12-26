"""Multi-reader Handwritten OCR Reconciler (Qwen3-VL-2B + PP-OCRv6 Medium + selective PP-OCRv5).

Integrity rules:
  - Subject-agnostic (zero hardcoded topics/questions/answers).
  - Zero majority voting (2-of-3 agreement is never treated as proof of truth).
  - Zero silent autocorrection, word completion, or rewriting.
  - Preserves ALL raw reader outputs + bounding boxes verbatim.
  - Explicitly distinguishes verified spans from uncertain spans & loop fallbacks.
"""

from difflib import SequenceMatcher
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

_TOKEN_RE = re.compile(r"\S+")
_IPV4_CIDR_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){2,3}(?:/\d{1,2})?\b")
_DIGIT_RE = re.compile(r"\d")
_CODE_RE = re.compile(r"[A-Za-z_]\w*\(\)|[=+\-*/^<>]")
_NON_LATIN_RE = re.compile(
    r"[^\x00-\x7f\u00b0\u00d7\u00f7\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026\u2190-\u2193\u2264\u2265]"
)


def _norm_word(t: str) -> str:
    return re.sub(r"^[,;:.!?\"'\-*•()]+|[,;:.!?\"'\-*•()]+$", "", (t or "").strip()).lower()


def _strict_key(t: str) -> str:
    s = (t or "").strip().strip(",;:!?\"'")
    if _DIGIT_RE.search(s) or "()" in s or "/" in s or _NON_LATIN_RE.search(s):
        return s.lower()
    return _norm_word(s)


def _is_numeric_or_ip(t: str) -> bool:
    return bool(_IPV4_CIDR_RE.search(t or "") or _DIGIT_RE.search(t or ""))


def _is_code_expr(t: str) -> bool:
    clean = re.sub(r"^[,;:.!?\"'\-*•()]+|[,;:.!?\"'\-*•()]+$", "", t or "")
    if re.match(r"^[A-Z0-9]{1,8}(?:/[A-Z0-9]{1,8})+$", clean):
        return False
    return bool(_CODE_RE.search(t or "") and not _IPV4_CIDR_RE.search(t or ""))


def _is_generic_tech_token(t: str) -> bool:
    clean = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", t or "")
    return bool(re.match(r"^(?:[A-Z]{2,}(?:[/\-][A-Z0-9]+)*\d*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)$", clean))


def _is_possible_clipped(a: str, b: str) -> bool:
    na, nb = _norm_word(a), _norm_word(b)
    if not na or not nb or " " in na or " " in nb:
        return False
    short, long_ = (na, nb) if len(na) <= len(nb) else (nb, na)
    return len(short) >= 4 and 1 <= (len(long_) - len(short)) <= 4 and long_.startswith(short)


def _align_to_anchor(
    anchor_toks: List[str],
    other_toks: List[str],
) -> Tuple[Dict[int, List[str]], List[Tuple[int, str]]]:
    a_norm = [_norm_word(t) for t in anchor_toks]
    o_norm = [_norm_word(t) for t in other_toks]
    sm = SequenceMatcher(None, a_norm, o_norm, autojunk=False)
    mapped: Dict[int, List[str]] = {i: [] for i in range(len(anchor_toks))}
    extras: List[Tuple[int, str]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for ai, oi in zip(range(i1, i2), range(j1, j2)):
                mapped[ai].append(other_toks[oi])
        elif tag == "replace":
            if (i2 - i1) == (j2 - j1):
                for ai, oi in zip(range(i1, i2), range(j1, j2)):
                    mapped[ai].append(other_toks[oi])
            else:
                mapped[i1].append(" ".join(other_toks[j1:j2]))
                for ai in range(i1 + 1, i2):
                    mapped[ai].append("")
        elif tag == "delete":
            for ai in range(i1, i2):
                mapped[ai].append("")
        elif tag == "insert":
            idx = i1 if i1 < len(anchor_toks) else max(0, len(anchor_toks) - 1)
            extras.append((idx, " ".join(other_toks[j1:j2])))
    return mapped, extras


def _line_needs_selective_v5(
    q_line: str,
    v6_tokens_for_line: List[str],
    has_disagreement: bool,
) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    toks = _TOKEN_RE.findall(q_line or "") + v6_tokens_for_line
    if any(_is_numeric_or_ip(t) for t in toks):
        reasons.append("numeric_or_ip")
    if any(_is_code_expr(t) for t in toks):
        reasons.append("code_expr")
    if any(_is_generic_tech_token(t) for t in toks):
        reasons.append("tech_token")
    if has_disagreement:
        reasons.append("qwen_v6_disagreement")
    if "[unclear]" in (q_line or "").lower():
        reasons.append("unclear_marker")
    return bool(reasons), reasons


def reconcile_handwriting_page(
    sample_name: str,
    qwen_raw_text: str,
    v6_lines: List[Dict[str, Any]],
    v5_raw_text: str,
) -> Dict[str, Any]:
    """
    Reconcile one handwritten page using:
      - Qwen3-VL-2B as the complete readable paragraph/line anchor
      - PP-OCRv6 Medium as independent pixel reader supplying exact [x1,y1,x2,y2] bboxes
      - PP-OCRv5 English selectively on lines flagged for numbers/IPs/code/tech/disagreements
    """
    t0 = time.perf_counter()

    q_raw_lines = [ln.rstrip() for ln in (qwen_raw_text or "").splitlines()]
    anchor_toks: List[str] = []
    anchor_line_idx: List[int] = []
    for li, ln in enumerate(q_raw_lines):
        for tok in _TOKEN_RE.findall(ln):
            anchor_toks.append(tok)
            anchor_line_idx.append(li)

    v6_toks: List[str] = []
    v6_bboxes: List[Optional[List[int]]] = []
    for vl in v6_lines:
        bb = vl.get("bbox")
        for tok in _TOKEN_RE.findall(vl.get("text") or ""):
            v6_toks.append(tok)
            v6_bboxes.append(bb)

    v6_map, v6_extras = _align_to_anchor(anchor_toks, v6_toks)
    q_norm = [_norm_word(t) for t in anchor_toks]
    v6_norm = [_norm_word(t) for t in v6_toks]
    sm_bb = SequenceMatcher(None, q_norm, v6_norm, autojunk=False)
    anchor_bbox: Dict[int, Optional[List[int]]] = {}
    for tag, i1, i2, j1, j2 in sm_bb.get_opcodes():
        if tag in ("equal", "replace") and j1 < len(v6_bboxes):
            for ai in range(i1, i2):
                off = min(ai - i1, (j2 - j1) - 1)
                anchor_bbox[ai] = v6_bboxes[j1 + max(0, off)]

    line_token_indices: Dict[int, List[int]] = {i: [] for i in range(len(q_raw_lines))}
    for ai, li in enumerate(anchor_line_idx):
        line_token_indices[li].append(ai)

    line_v5_triggered: Dict[int, bool] = {}
    line_v5_reasons: Dict[int, List[str]] = {}
    for li, ln in enumerate(q_raw_lines):
        if not ln.strip():
            line_v5_triggered[li] = False
            line_v5_reasons[li] = []
            continue
        idxs = line_token_indices[li]
        v6_line_toks = [" ".join(x for x in v6_map[ai] if x).strip() for ai in idxs]
        has_disagree = any(
            _strict_key(anchor_toks[ai]) != _strict_key(v6_t)
            for ai, v6_t in zip(idxs, v6_line_toks)
        )
        trig, rlist = _line_needs_selective_v5(ln, v6_line_toks, has_disagree)
        line_v5_triggered[li] = trig
        line_v5_reasons[li] = rlist

    v5_toks = _TOKEN_RE.findall(v5_raw_text or "")
    v5_map, _ = _align_to_anchor(anchor_toks, v5_toks)

    verified_tok_count = 0
    uncertain_tok_count = 0
    numeric_ip_flags = 0
    tech_flags = 0
    code_flags = 0
    clipped_flags = 0
    lines_out: List[Dict[str, Any]] = []
    review_markdown_lines: List[str] = []
    clean_lines: List[str] = []

    for li, raw_ln in enumerate(q_raw_lines):
        if not raw_ln.strip():
            review_markdown_lines.append("")
            clean_lines.append("")
            continue

        idxs = line_token_indices[li]
        v5_active = line_v5_triggered[li]
        line_toks_out: List[Dict[str, Any]] = []
        line_review_parts: List[str] = []
        line_clean_parts: List[str] = []
        line_bboxes = [anchor_bbox[ai] for ai in idxs if anchor_bbox.get(ai)]
        union_bbox = None
        if line_bboxes:
            union_bbox = [
                min(b[0] for b in line_bboxes),
                min(b[1] for b in line_bboxes),
                max(b[2] for b in line_bboxes),
                max(b[3] for b in line_bboxes),
            ]

        line_uncertain = False
        for ai in idxs:
            qt = anchor_toks[ai]
            v6t = " ".join(x for x in v6_map[ai] if x).strip()
            v5t = (" ".join(x for x in v5_map[ai] if x).strip()) if v5_active else None

            kq = _strict_key(qt)
            k6 = _strict_key(v6t)
            k5 = _strict_key(v5t) if v5t is not None else ""

            reasons: List[str] = []
            is_num = _is_numeric_or_ip(qt) or _is_numeric_or_ip(v6t) or (v5t is not None and _is_numeric_or_ip(v5t))
            is_code = _is_code_expr(qt) or _is_code_expr(v6t) or (v5t is not None and _is_code_expr(v5t))
            is_tech = _is_generic_tech_token(qt) or _is_generic_tech_token(v6t)
            is_clip = _is_possible_clipped(qt, v6t) or (v5t is not None and _is_possible_clipped(qt, v5t))

            if "[unclear]" in qt.lower():
                status = "uncertain"
                reasons.append("unclear_marker")
            elif kq and kq == k6 and not _NON_LATIN_RE.search(v6t):
                if (is_num or is_code) and v5_active and k5 != kq:
                    status = "uncertain"
                    reasons.append("numeric_or_code_mismatch")
                else:
                    status = "verified"
            else:
                status = "uncertain"
                if is_num:
                    reasons.append("numeric_or_ip_mismatch")
                if is_code:
                    reasons.append("code_expr_mismatch")
                if is_tech:
                    reasons.append("tech_term_mismatch")
                if is_clip:
                    reasons.append("possible_clipped_word")
                if not v6t:
                    reasons.append("missing_in_ppocrv6")
                if _NON_LATIN_RE.search(v6t or ""):
                    reasons.append("stray_non_latin")
                if not reasons:
                    reasons.append("word_disagreement")

            if status == "verified":
                verified_tok_count += 1
                line_review_parts.append(qt)
                line_clean_parts.append(qt)
            else:
                uncertain_tok_count += 1
                line_uncertain = True
                if any("numeric" in r for r in reasons):
                    numeric_ip_flags += 1
                if any("tech" in r for r in reasons):
                    tech_flags += 1
                if any("code" in r for r in reasons):
                    code_flags += 1
                if any("clipped" in r for r in reasons):
                    clipped_flags += 1

                alts = [f"qwen={qt}"]
                if v6t:
                    alts.append(f"v6={v6t}")
                if v5_active and v5t:
                    alts.append(f"v5={v5t}")
                line_review_parts.append(f"{qt}«{'|'.join(alts)}»")
                line_clean_parts.append(qt)

            line_toks_out.append({
                "text": qt,
                "status": status,
                "reasons": reasons,
                "bbox": anchor_bbox.get(ai),
                "readers": {
                    "qwen3_vl_2b": qt,
                    "ppocr_v6_medium": v6t,
                    "ppocr_v5_en": v5t,
                },
            })

        review_markdown_lines.append(" ".join(line_review_parts))
        clean_lines.append(" ".join(line_clean_parts))
        lines_out.append({
            "line_index": len(lines_out) + 1,
            "bbox": union_bbox,
            "status": "uncertain" if line_uncertain else "verified",
            "v5_triggered": v5_active,
            "v5_trigger_reasons": line_v5_reasons[li],
            "text": " ".join(line_clean_parts),
            "review_annotated_text": " ".join(line_review_parts),
            "tokens": line_toks_out,
        })

    substantive_v6_extras = [
        {"anchor_line": anchor_line_idx[i] + 1 if anchor_line_idx else 1, "text": t}
        for i, t in v6_extras
        if re.search(r"[A-Za-z0-9]", t)
    ]

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    total_toks = verified_tok_count + uncertain_tok_count
    v5_trig_lines = sum(1 for l in lines_out if l["v5_triggered"])

    return {
        "sample": sample_name,
        "readable_text": "\n".join(clean_lines).strip(),
        "review_annotated_text": "\n".join(review_markdown_lines).strip(),
        "fallback_used": False,
        "fallback_reason": None,
        "lines": lines_out,
        "ppocrv6_extra_unmapped": substantive_v6_extras,
        "raw_readers": {
            "qwen3_vl_2b": qwen_raw_text,
            "ppocr_v6_medium": "\n".join(vl.get("text") or "" for vl in v6_lines),
            "ppocr_v5_en": v5_raw_text,
        },
        "summary": {
            "total_tokens": total_toks,
            "verified_tokens": verified_tok_count,
            "uncertain_tokens": uncertain_tok_count,
            "verified_ratio": round(verified_tok_count / max(total_toks, 1), 3),
            "total_lines": len(lines_out),
            "verified_lines": sum(1 for l in lines_out if l["status"] == "verified"),
            "uncertain_lines": sum(1 for l in lines_out if l["status"] == "uncertain"),
            "v5_triggered_lines": v5_trig_lines,
            "v5_trigger_rate_pct": round(v5_trig_lines / max(len(lines_out), 1) * 100.0, 1),
            "numeric_ip_flags": numeric_ip_flags,
            "tech_term_flags": tech_flags,
            "code_expr_flags": code_flags,
            "clipped_flags": clipped_flags,
            "ppocrv6_extra_count": len(substantive_v6_extras),
            "reconcile_ms": round(elapsed_ms, 2),
        },
    }


def build_loop_fallback_record(
    sample_name: str,
    qwen_raw_aborted: str,
    abort_reason: str,
    v6_lines: List[Dict[str, Any]],
    v5_raw_text: str,
) -> Dict[str, Any]:
    """
    When Qwen hits a repetition loop, timeout, or empty output, fall back to
    PaddleOCR v6 Medium (+ preserve all reader evidence) while marking EVERY token
    and line `uncertain` (`verified_ratio=0.0`) so unverified fallback output is
    NEVER treated as complete or reliable truth for blind grading.
    """
    lines_out: List[Dict[str, Any]] = []
    tok_count = 0
    for idx, ln in enumerate(v6_lines, start=1):
        txt = (ln.get("text") or "").strip()
        if not txt:
            continue
        toks = txt.split()
        tok_count += len(toks)
        lines_out.append({
            "line_index": idx,
            "bbox": ln.get("bbox"),
            "status": "uncertain",
            "v5_triggered": bool(v5_raw_text),
            "v5_trigger_reasons": [f"qwen_fallback:{abort_reason}"],
            "text": txt,
            "review_annotated_text": f"[QWEN_FALLBACK->V6] {txt}",
            "tokens": [
                {
                    "text": t,
                    "status": "uncertain",
                    "reasons": [f"qwen_fallback:{abort_reason}"],
                    "bbox": ln.get("bbox"),
                    "readers": {"qwen3_vl_2b": None, "ppocr_v6_medium": t, "ppocr_v5_en": None},
                }
                for t in toks
            ],
        })
    v6_full = "\n".join(l["text"] for l in lines_out)
    return {
        "sample": sample_name,
        "readable_text": v6_full,
        "review_annotated_text": "\n".join(l["review_annotated_text"] for l in lines_out),
        "fallback_used": True,
        "fallback_reason": abort_reason,
        "lines": lines_out,
        "ppocrv6_extra_unmapped": [],
        "raw_readers": {
            "qwen3_vl_2b_aborted": qwen_raw_aborted,
            "ppocr_v6_medium": v6_full,
            "ppocr_v5_en": v5_raw_text,
        },
        "summary": {
            "total_tokens": tok_count,
            "verified_tokens": 0,
            "uncertain_tokens": tok_count,
            "verified_ratio": 0.0,
            "total_lines": len(lines_out),
            "verified_lines": 0,
            "uncertain_lines": len(lines_out),
            "v5_triggered_lines": len(lines_out) if v5_raw_text else 0,
            "v5_trigger_rate_pct": 100.0 if (v5_raw_text and lines_out) else 0.0,
            "numeric_ip_flags": 0,
            "tech_term_flags": 0,
            "code_expr_flags": 0,
            "clipped_flags": 0,
            "ppocrv6_extra_count": 0,
            "reconcile_ms": 0.0,
        },
    }


def select_v6_line_indices_for_v5(
    qwen_raw_text: Optional[str],
    v6_lines: List[Dict[str, Any]],
) -> Tuple[List[int], Dict[int, List[str]]]:
    """
    Identify ONLY the PP-OCRv6 bounding-box line indices that need selective PP-OCRv5
    verification (`numeric_or_ip`, `code_expr`, `tech_token`, `disagreement`, `unclear`).
    Avoids running full-page PP-OCRv5 detection/recognition on clean prose lines!
    """
    if not v6_lines:
        return [], {}

    reasons_by_v6_idx: Dict[int, List[str]] = {}
    if not qwen_raw_text:
        for vi, vl in enumerate(v6_lines):
            txt = (vl.get("text") or "").strip()
            conf = float(vl.get("confidence", 1.0))
            toks = _TOKEN_RE.findall(txt)
            rlist: List[str] = []
            if any(_is_numeric_or_ip(t) for t in toks):
                rlist.append("numeric_or_ip")
            if any(_is_code_expr(t) for t in toks):
                rlist.append("code_expr")
            if any(_is_generic_tech_token(t) for t in toks):
                rlist.append("tech_token")
            if conf < 0.88:
                rlist.append("low_v6_conf")
            if rlist:
                reasons_by_v6_idx[vi] = rlist
        return sorted(reasons_by_v6_idx.keys()), reasons_by_v6_idx

    # Align v6 tokens back onto Qwen lines so we only crop v6 boxes whose aligned
    # content contains numbers/code/tech/disagreement/unclear!
    q_lines = [ln.strip() for ln in qwen_raw_text.splitlines() if ln.strip()]
    v6_toks: List[str] = []
    v6_tok_line_idx: List[int] = []
    for vi, vl in enumerate(v6_lines):
        for tok in _TOKEN_RE.findall(vl.get("text") or ""):
            v6_toks.append(tok)
            v6_tok_line_idx.append(vi)

    q_toks: List[str] = []
    q_tok_line_idx: List[int] = []
    for qi, ql in enumerate(q_lines):
        for tok in _TOKEN_RE.findall(ql):
            q_toks.append(tok)
            q_tok_line_idx.append(qi)

    if not v6_toks or not q_toks:
        return list(range(len(v6_lines))), {i: ["full_fallback"] for i in range(len(v6_lines))}

    q_map, _ = _align_to_anchor(v6_toks, q_toks)
    for ti, v6_tok in enumerate(v6_toks):
        vi = v6_tok_line_idx[ti]
        qt = " ".join(x for x in q_map.get(ti, []) if x).strip()
        rlist = reasons_by_v6_idx.setdefault(vi, [])
        if _is_numeric_or_ip(v6_tok) or _is_numeric_or_ip(qt):
            if "numeric_or_ip" not in rlist:
                rlist.append("numeric_or_ip")
        if _is_code_expr(v6_tok) or _is_code_expr(qt):
            if "code_expr" not in rlist:
                rlist.append("code_expr")
        if _is_generic_tech_token(v6_tok) or _is_generic_tech_token(qt):
            if "tech_token" not in rlist:
                rlist.append("tech_token")
        if _strict_key(v6_tok) != _strict_key(qt):
            if "qwen_v6_disagreement" not in rlist:
                rlist.append("qwen_v6_disagreement")
        if "[unclear]" in qt.lower():
            if "unclear_marker" not in rlist:
                rlist.append("unclear_marker")

    flagged = [vi for vi, rs in reasons_by_v6_idx.items() if rs]
    return sorted(flagged), {vi: reasons_by_v6_idx[vi] for vi in flagged}


def build_fast_printed_record(
    sample_name: str,
    v6_lines: List[Dict[str, Any]],
    v5_by_v6_idx: Optional[Dict[int, str]] = None,
) -> Dict[str, Any]:
    """Build reconciliation record directly from high-confidence printed PP-OCRv6 + selective v5."""
    t0 = time.perf_counter()
    v5_by_v6_idx = v5_by_v6_idx or {}
    lines_out: List[Dict[str, Any]] = []
    clean_lines: List[str] = []
    review_lines: List[str] = []
    ver_toks = 0
    unc_toks = 0
    num_flags = 0
    tech_flags = 0
    code_flags = 0

    for vi, vl in enumerate(v6_lines):
        txt = (vl.get("text") or "").strip()
        if not txt:
            continue
        bb = vl.get("bbox")
        conf = float(vl.get("confidence", 0.95))
        v5_txt = (v5_by_v6_idx.get(vi) or "").strip()
        v5_toks = v5_txt.split() if v5_txt else []
        toks = txt.split()
        toks_out: List[Dict[str, Any]] = []
        line_unc = False
        rev_parts: List[str] = []

        for idx_t, t in enumerate(toks):
            v5_cand = v5_toks[idx_t] if idx_t < len(v5_toks) else (v5_txt if len(toks) == 1 else "")
            is_num = _is_numeric_or_ip(t)
            is_code = _is_code_expr(t)
            is_tech = _is_generic_tech_token(t)
            reasons: List[str] = []
            if conf < 0.85:
                reasons.append("low_v6_conf")
            if (is_num or is_code) and v5_txt and _strict_key(t) != _strict_key(v5_cand):
                reasons.append("numeric_or_code_mismatch")
            elif v5_txt and len(toks) == len(v5_toks) and _strict_key(t) != _strict_key(v5_cand):
                reasons.append("v6_v5_disagreement")

            status = "uncertain" if reasons else "verified"
            if status == "verified":
                ver_toks += 1
                rev_parts.append(t)
            else:
                unc_toks += 1
                line_unc = True
                if is_num:
                    num_flags += 1
                if is_tech:
                    tech_flags += 1
                if is_code:
                    code_flags += 1
                rev_parts.append(f"{t}«v6={t}" + (f"|v5={v5_cand}" if v5_cand else "") + "»")

            toks_out.append({
                "text": t,
                "status": status,
                "reasons": reasons,
                "bbox": bb,
                "readers": {"qwen3_vl_2b": None, "ppocr_v6_medium": t, "ppocr_v5_en": v5_cand or None},
            })

        clean_lines.append(txt)
        review_lines.append(" ".join(rev_parts))
        lines_out.append({
            "line_index": len(lines_out) + 1,
            "bbox": bb,
            "status": "uncertain" if line_unc else "verified",
            "v5_triggered": bool(v5_txt),
            "v5_trigger_reasons": ["selective_printed_check"] if v5_txt else [],
            "text": txt,
            "review_annotated_text": " ".join(rev_parts),
            "tokens": toks_out,
        })

    tot = ver_toks + unc_toks
    v5_trig = sum(1 for l in lines_out if l["v5_triggered"])
    return {
        "sample": sample_name,
        "readable_text": "\n".join(clean_lines).strip(),
        "review_annotated_text": "\n".join(review_lines).strip(),
        "fallback_used": False,
        "fallback_reason": None,
        "lines": lines_out,
        "ppocrv6_extra_unmapped": [],
        "raw_readers": {
            "qwen3_vl_2b": "",
            "ppocr_v6_medium": "\n".join(clean_lines),
            "ppocr_v5_en": "\n".join(v5_by_v6_idx[i] for i in sorted(v5_by_v6_idx) if v5_by_v6_idx[i]),
        },
        "summary": {
            "total_tokens": tot,
            "verified_tokens": ver_toks,
            "uncertain_tokens": unc_toks,
            "verified_ratio": round(ver_toks / max(tot, 1), 3),
            "total_lines": len(lines_out),
            "verified_lines": sum(1 for l in lines_out if l["status"] == "verified"),
            "uncertain_lines": sum(1 for l in lines_out if l["status"] == "uncertain"),
            "v5_triggered_lines": v5_trig,
            "v5_trigger_rate_pct": round(v5_trig / max(len(lines_out), 1) * 100.0, 1),
            "numeric_ip_flags": num_flags,
            "tech_term_flags": tech_flags,
            "code_expr_flags": code_flags,
            "clipped_flags": 0,
            "ppocrv6_extra_count": 0,
            "reconcile_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        },
    }
