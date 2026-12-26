"""Universal, subject-agnostic OCR verification layer.

Derives technical terminology dynamically from each examination's own question
paper and model answers (zero hardcoded subject/CS glossaries). Flags low OCR
confidence, non-Latin/CJK glyph artifacts, possible truncations, and close
misreads strictly as advisory review hints — NEVER silently rewriting student text.
"""

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Set

try:
    from rapidfuzz import fuzz, process as rf_process
except Exception:  # pragma: no cover - optional fallback
    fuzz = None
    rf_process = None


# Tiny subject-neutral set of frequently right-clipped English words
_GENERAL_TRUNCATION_HINTS: Dict[str, str] = {
    "afte": "after",
    "befor": "before",
    "betwee": "between",
    "becaus": "because",
    "thro": "through",
    "withou": "without",
    "whic": "which",
    "thei": "their",
}

_COMMON_STOPWORDS: Set[str] = {
    "about", "above", "across", "after", "again", "against", "along", "also",
    "always", "among", "another", "answer", "answers", "around", "because",
    "before", "being", "below", "between", "both", "could", "describe", "detail",
    "during", "each", "either", "every", "example", "examples", "explain",
    "first", "following", "found", "from", "given", "great", "have", "having",
    "hence", "here", "however", "into", "itself", "known", "large", "later",
    "least", "less", "like", "made", "make", "makes", "many", "mark", "marks",
    "maximum", "more", "most", "much", "must", "near", "need", "never", "next",
    "none", "note", "notes", "number", "only", "other", "others", "over", "page",
    "part", "parts", "point", "points", "question", "questions", "rather", "same",
    "second", "section", "should", "shown", "shows", "since", "small", "some",
    "such", "suitable", "than", "that", "their", "them", "then", "there",
    "these", "they", "thing", "things", "this", "those", "though", "three",
    "through", "thus", "time", "times", "total", "under", "until", "upon",
    "used", "using", "very", "want", "well", "were", "what", "when", "where",
    "whether", "which", "while", "whose", "will", "with", "within", "without",
    "word", "words", "work", "works", "would", "write", "written", "your",
}

_CJK_RE = re.compile(r"[\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff]")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9/+\-]{2,}")
_CAMEL_OR_ACRONYM_RE = re.compile(
    r"\b(?:[A-Z]{2,8}(?:\d+)?|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)\b"
)
_CAP_TERM_RE = re.compile(r"\b[A-Z][a-z]{3,}\b")


def has_cjk_artifact(text: str) -> bool:
    """Return True if a line contains unexpected CJK/Hangul characters."""
    return bool(text and _CJK_RE.search(text))


def count_cjk_chars(text: str) -> int:
    return len(_CJK_RE.findall(text or ""))


def count_ascii_alnum(text: str) -> int:
    return sum(1 for ch in (text or "") if ch.isascii() and ch.isalnum())


def extract_domain_terms_from_texts(
    texts: Iterable[str],
    max_terms: int = 120,
) -> List[str]:
    """
    Dynamically extract examination-specific terminology from ANY subject's
    question paper and model answers (zero hardcoded subject word lists).

    Prioritizes:
    1. Acronyms & CamelCase identifiers (e.g. DNA, ATP, GDP, EMF, HTTP, MapReduce)
    2. Capitalized domain terms inside body text
    3. Substantive repeated or long terms (>= 6 chars) excluding common English stopwords
    """
    priority: List[str] = []
    seen_low: Set[str] = set()
    freq: Counter = Counter()
    original_case: Dict[str, str] = {}

    for raw in texts or ():
        txt = raw or ""
        for tok in _CAMEL_OR_ACRONYM_RE.findall(txt):
            low = tok.lower()
            if len(tok) >= 2 and low not in _COMMON_STOPWORDS and low not in seen_low:
                seen_low.add(low)
                priority.append(tok)

        for tok in _CAP_TERM_RE.findall(txt):
            low = tok.lower()
            if low not in _COMMON_STOPWORDS:
                freq[low] += 1
                original_case.setdefault(low, tok)

        for tok in re.findall(r"\b[a-zA-Z]{6,}\b", txt):
            low = tok.lower()
            if low not in _COMMON_STOPWORDS:
                freq[low] += 1
                original_case.setdefault(low, tok)

    # Sort remaining substantive words by frequency then length
    ranked = sorted(
        (low for low in freq if low not in seen_low),
        key=lambda low: (-freq[low], -len(low), low),
    )
    out = list(priority)
    for low in ranked:
        if len(out) >= max_terms:
            break
        out.append(original_case[low])
    return out[:max_terms]


def build_glossary(extra_terms: Optional[Iterable[str]] = None) -> List[str]:
    """Return a deduplicated dynamic glossary derived exclusively from caller-supplied exam terms."""
    seen: Set[str] = set()
    terms: List[str] = []
    for raw in extra_terms or ():
        tok = (raw or "").strip()
        if len(tok) >= 3 and tok.lower() not in seen:
            seen.add(tok.lower())
            terms.append(tok)
    return terms


def _find_dynamic_truncation(word: str, terms_lower_map: Dict[str, str]) -> Optional[str]:
    """Detect prefix-truncated word (missing 1-3 trailing characters) against exam vocabulary."""
    wl = word.lower()
    if wl in _GENERAL_TRUNCATION_HINTS:
        return _GENERAL_TRUNCATION_HINTS[wl]
    if len(wl) < 5:
        return None
    for t_low, t_orig in terms_lower_map.items():
        if t_low.startswith(wl) and 1 <= (len(t_low) - len(wl)) <= 3:
            return t_orig
    return None


def inspect_line_for_flags(
    text: str,
    confidence: float,
    page_number: int,
    bbox: List[int],
    glossary: Optional[List[str]] = None,
    alternate_reading: Optional[str] = None,
    alternate_source: Optional[str] = None,
    low_conf_threshold: float = 65.0,
) -> List[Dict[str, Any]]:
    """
    Inspect a single recognized OCR line and return structured review flags.
    Never modifies the student's text; flags are strictly advisory for teachers.
    """
    flags: List[Dict[str, Any]] = []
    line_text = (text or "").strip()
    if not line_text:
        return flags

    # 1. Low OCR confidence
    if confidence < low_conf_threshold:
        entry: Dict[str, Any] = {
            "page": page_number,
            "text": line_text,
            "confidence": round(float(confidence), 2),
            "bbox": bbox,
            "reason": f"Low OCR confidence (<{int(low_conf_threshold)}%)",
            "kind": "low_confidence",
        }
        if alternate_reading and alternate_reading.strip() != line_text:
            entry["alternate_reading"] = alternate_reading.strip()
            entry["alternate_source"] = alternate_source or "secondary_ocr"
        flags.append(entry)

    # 2. Unexpected CJK/garbled glyph hallucination from multilingual model
    if has_cjk_artifact(line_text):
        entry = {
            "page": page_number,
            "text": line_text,
            "confidence": round(float(confidence), 2),
            "bbox": bbox,
            "reason": "Non-Latin/CJK glyph artifact detected in Latin/English text",
            "kind": "non_latin_artifact",
        }
        if alternate_reading and not has_cjk_artifact(alternate_reading):
            entry["alternate_reading"] = alternate_reading.strip()
            entry["alternate_source"] = alternate_source or "secondary_ocr"
        flags.append(entry)

    # 3. Universal truncation + dynamic exam-derived terminology checks (advisory only!)
    terms = glossary if glossary is not None else []
    terms_lower_map = {t.lower(): t for t in terms}
    words = _WORD_RE.findall(line_text)
    suspicious_hints: List[Dict[str, Any]] = []
    seen_words: Set[str] = set()

    for w in words:
        wl = w.lower()
        if wl in seen_words or wl in terms_lower_map:
            continue
        seen_words.add(wl)

        trunc_cand = _find_dynamic_truncation(w, terms_lower_map)
        if trunc_cand:
            suspicious_hints.append(
                {
                    "word": w,
                    "possible_term": trunc_cand,
                    "similarity": round((len(wl) / max(len(trunc_cand), 1)) * 100.0, 1),
                    "kind": "possible_truncation",
                }
            )
            continue

        # Fuzzy match against the exam's own derived vocabulary
        if rf_process is not None and terms_lower_map and len(wl) >= 5 and confidence < 88.0:
            match = rf_process.extractOne(wl, list(terms_lower_map.keys()), scorer=fuzz.ratio)
            if match:
                best_key, score, _ = match
                if 74.0 <= score < 99.9 and abs(len(wl) - len(best_key)) <= 3:
                    suspicious_hints.append(
                        {
                            "word": w,
                            "possible_term": terms_lower_map[best_key],
                            "similarity": round(float(score), 1),
                            "kind": "exam_term_check",
                        }
                    )

    if suspicious_hints:
        top_hint = suspicious_hints[0]
        entry = {
            "page": page_number,
            "text": line_text,
            "confidence": round(float(confidence), 2),
            "bbox": bbox,
            "reason": (
                f"Verify possible truncation/term '{top_hint['word']}' "
                f"(similar to '{top_hint['possible_term']}')"
            ),
            "kind": top_hint["kind"],
            "term_hints": suspicious_hints[:4],
        }
        if alternate_reading and alternate_reading.strip() != line_text:
            entry["alternate_reading"] = alternate_reading.strip()
            entry["alternate_source"] = alternate_source or "secondary_ocr"
        flags.append(entry)

    return flags


def recheck_page_flags_with_exam_terms(
    pages: Iterable[Any],
    exam_texts: Iterable[str],
    low_conf_threshold: float = 65.0,
) -> List[Dict[str, Any]]:
    """
    Re-evaluate OCR page flags dynamically against an exam's own question paper
    and model-answer vocabulary without re-running OCR.
    """
    glossary = build_glossary(extract_domain_terms_from_texts(exam_texts))
    all_flags: List[Dict[str, Any]] = []
    for page_obj in pages or ():
        if getattr(page_obj, "method", "") in ("pdf_embedded", "docx_xml"):
            continue
        p_num = int(getattr(page_obj, "page_number", 1))
        existing_flags = list(getattr(page_obj, "flagged_regions", None) or [])
        preserved_hybrid = [
            f for f in existing_flags
            if f.get("kind") in ("ocr_loop_fallback", "ocr_incomplete_or_looped", "hybrid_uncertain_token")
        ]
        page_flags: List[Dict[str, Any]] = list(preserved_hybrid)
        # Preserve any existing alternate_reading hints captured during OCR
        alt_by_bbox = {
            tuple(f.get("bbox") or ()): (f.get("alternate_reading"), f.get("alternate_source"))
            for f in existing_flags
            if f.get("alternate_reading") and f.get("kind") not in ("hybrid_uncertain_token",)
        }
        seen_line_keys = {
            (f.get("kind"), f.get("text"), tuple(f.get("bbox") or ()))
            for f in page_flags
        }
        for ln in getattr(page_obj, "lines", None) or ():
            alt_txt, alt_src = alt_by_bbox.get(tuple(ln.bbox or ()), (None, None))
            ln_flags = inspect_line_for_flags(
                text=ln.text,
                confidence=ln.confidence,
                page_number=p_num,
                bbox=ln.bbox,
                glossary=glossary,
                alternate_reading=alt_txt,
                alternate_source=alt_src,
                low_conf_threshold=low_conf_threshold,
            )
            if ln_flags:
                # Avoid spamming redundant line-level low_confidence if hybrid already emitted token flags
                for lf in ln_flags:
                    if preserved_hybrid and lf.get("kind") == "low_confidence":
                        continue
                    k = (lf.get("kind"), lf.get("text"), tuple(lf.get("bbox") or ()))
                    if k not in seen_line_keys:
                        seen_line_keys.add(k)
                        ln.uncertain = True
                        page_flags.append(lf)
        page_obj.flagged_regions = page_flags
        all_flags.extend(page_flags)
    return all_flags


def is_line_suspect(text: str, confidence: float, glossary: Optional[List[str]] = None) -> bool:
    """Quick predicate deciding whether a line merits secondary crop re-recognition."""
    if not text or not text.strip():
        return False
    if confidence < 78.0:
        return True
    if has_cjk_artifact(text):
        return True
    terms_lower_map = {t.lower(): t for t in (glossary or [])}
    for w in _WORD_RE.findall(text):
        if _find_dynamic_truncation(w, terms_lower_map):
            return True
    return False
