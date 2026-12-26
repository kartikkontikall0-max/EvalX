import re
from typing import List, Dict, Any, Tuple, Optional, Set

_SECTION_RE = re.compile(r"(?im)^\s*(?:SECTION|PART)\s+([A-Z]|[IVX]{1,4})\s*(?:[-–—:].*)?$")

# Explicit top-level question headers (e.g. Q10., Q.10, Question 10:, Ans 10), Q2(a)., > Q3])
_EXPLICIT_Q_RE = re.compile(
    r"(?im)^\s*[>\u2192]?\s*(?:Question|Ques|Q|Ans(?:wer)?)\s*\.?\s*(\d{1,3})\s*(?:\(([a-z]|[ivx]{1,4})\)|([a-z]))?\s*[\.\):\]\-]?\s*"
)
# Ensure at least one delimiter OR subquestion label follows Q-number (avoid matching "Q2026")
_EXPLICIT_Q_STRICT_RE = re.compile(
    r"(?im)^\s*[>\u2192]?\s*(?:Question|Ques|Q|Ans(?:wer)?)\s*(?:\.\s*(\d{1,3})\s*(?:\(([a-z]|[ivx]{1,4})\)\s*[\.\):\]\-]?|([a-z])\s*[\.\):\]\-]|[\.\):\]\-]?)?|\s*(\d{1,3})\s*(?:\(([a-z]|[ivx]{1,4})\)\s*[\.\):\]\-]?|([a-z])\s*[\.\):\]\-]|[\.\):\]\-]))\s*"
)


def _match_explicit_q(line: str) -> Optional[Tuple[int, Optional[str], int]]:
    """Return (question_number, subq_label_or_None, match_end) for strict explicit Q headers."""
    m = _EXPLICIT_Q_STRICT_RE.match(line or "")
    if not m:
        return None
    if m.group(1) is not None:
        return int(m.group(1)), (m.group(2) or m.group(3)), m.end()
    return int(m.group(4)), (m.group(5) or m.group(6)), m.end()

# Standalone subquestion line inside an open question: "(a)", "a)", "(i)", "ii)"
_SUBQ_RE = re.compile(
    r"(?i)^\s*(?:\(([a-h]|[ivx]{1,4})\)|([a-h]|[ivx]{1,4})[\)\.])\s+"
)

# Combined parent + subquestion line: "2(a) ...", "2(b): ...", "2a) ..."
_PARENT_SUBQ_RE = re.compile(
    r"(?i)^\s*(\d{1,3})\s*(?:\(([a-h]|[ivx]{1,4})\)|([a-h])\s*[\)\.])\s*[\.\):\-]?\s*"
)

# Plain numbered items at line start (e.g. "1. Definition", "2) Anatomy")
_PLAIN_NUM_RE = re.compile(r"(?im)^\s*(\d{1,3})\s*[\.\):\-]\s*")

# Standalone page number line (e.g. "1", "2", "10") — NOT a question header
_STANDALONE_PAGE_NUM_RE = re.compile(r"^\s*\d{1,3}\s*$")

# Trailing appendix / revision sections that should not be swallowed into the last answer
_APPENDIX_HEADING_RE = re.compile(
    r"(?im)^\s*(?:quick\s+revision(?:\s*:.*)?|exam\s+tips?(?:\s*:.*)?|revision\s+notes?(?:\s*:.*)?|summary\s+table(?:\s*:.*)?)\s*$"
)

# Context headers that indicate sub-lists inside an answer rather than new questions
_SUBLIST_CONTEXT_RE = re.compile(
    r"(?i)(?:key\s+characteristics|characteristics|features|advantages|disadvantages|"
    r"benefits|types|steps|phases|applications|examples|components|principles|"
    r"limitations|uses|functions|properties|methods|suggested\s+marking\s+scheme|"
    r"marking\s+scheme|application\s+workflow|workflow|procedure|algorithm|"
    r"answer\s*:|sol(?:ution)?\s*:)\s*$"
)

_STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "into", "onto", "upon", "about", "such",
    "explain", "describe", "define", "write", "short", "note", "neat", "diagram",
    "working", "what", "how", "why", "its", "their", "your", "each", "both",
    "all", "any", "one", "two", "three", "four", "five", "marks", "mark", "question",
    "answer", "key", "operation", "operations", "suitable", "example", "examples",
    "detail", "briefly", "using", "used", "can", "will", "may", "also", "then",
    "only", "more", "most", "very", "when", "where", "which", "who", "over",
}


def _strip_standalone_page_numbers(text: str) -> str:
    """Remove lone numeric page-footer/header lines without altering inline numbered text."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").splitlines()
    out = [ln for ln in lines if not _STANDALONE_PAGE_NUM_RE.match(ln)]
    return "\n".join(out)


def _strip_trailing_appendix(text: str) -> str:
    """Trim trailing non-answer revision/exam-tip appendix blocks from the end of a model answer."""
    m = _APPENDIX_HEADING_RE.search(text or "")
    if m and m.start() >= 120:
        return text[: m.start()].strip()
    return (text or "").strip()


def _content_tokens(text: str) -> Set[str]:
    toks = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9/\-]{1,}", (text or "").lower())
    out = set()
    for t in toks:
        if t in _STOPWORDS or len(t) <= 2:
            continue
        # Basic plural normalization for matching (operations -> operation, nodes -> node)
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            out.add(t[:-1])
        out.add(t)
    return out


def _topic_similarity(q_text: str, a_text: str) -> Tuple[float, float, float]:
    """
    Return (combined_score, lexical_recall, semantic_sim) in [0, 1].
    Compares the question text primarily against the answer's opening heading/definition
    plus full-text keyword recall so long body sections don't drown the topic signal.
    """
    q_toks = _content_tokens(q_text)
    # Focus heavily on the answer heading & first ~400 chars, plus full-text recall
    a_head = "\n".join((a_text or "").splitlines()[:5])
    a_head_toks = _content_tokens(a_head)
    a_full_toks = _content_tokens(a_text)

    if q_toks:
        head_recall = len(q_toks & a_head_toks) / len(q_toks)
        full_recall = len(q_toks & a_full_toks) / len(q_toks)
        lexical = 0.65 * head_recall + 0.35 * full_recall
    else:
        lexical = 0.0

    # Extra precision check: Jaccard overlap on question vs answer heading
    if q_toks and a_head_toks:
        head_jaccard = len(q_toks & a_head_toks) / max(len(q_toks | a_head_toks), 1)
    else:
        head_jaccard = 0.0

    lexical_score = min(1.0, 0.75 * lexical + 0.25 * head_jaccard)

    # Optional semantic cosine similarity via local cached ONNX MiniLM embedder
    semantic_sim = lexical_score
    try:
        from ai_engine import encode_text
        import numpy as np

        qv = np.asarray(encode_text(q_text), dtype=np.float32)
        # Compare against the answer's heading + lead sentence for sharp topic separation
        lead_text = " ".join((a_text or "").splitlines()[:8])[:500]
        av = np.asarray(encode_text(lead_text or a_text[:500]), dtype=np.float32)
        denom = float(np.linalg.norm(qv) * np.linalg.norm(av))
        if denom > 1e-8:
            semantic_sim = max(0.0, min(1.0, float(np.dot(qv, av) / denom)))
    except Exception:
        # Lightweight test fallback when ONNX model isn't imported
        semantic_sim = lexical_score

    combined = 0.50 * semantic_sim + 0.50 * lexical_score
    return combined, lexical_score, semantic_sim


def extract_max_marks_and_criteria(question_text: str, section: str = "A") -> Tuple[float, Dict[str, Any]]:
    """
    Universal maximum-marks and marking-criteria extractor across wrapped multi-line
    questions, varied formats, and subquestion mark allocations.

    Handles:
      - Headers anywhere in text: 'Maximum Marks: 10', 'Max. Marks = 8', 'Total Marks: 15',
        'Suggested marks: 10', 'Marks: 5', 'Weightage: 6 marks'
      - Tagged inline marks on ANY line (not just line 1): '(5 Marks)', '[2.5 marks]',
        '(10M)', '[8 mark]', '(2+3=5 marks)'
      - Bare trailing bracket marks on a question line: '(10)', '[5]' (ignoring years/IPs)
      - Subquestion mark summation: '2(a) ... (3 marks)' + '2(b) ... (2 marks)' -> 5.0
      - Rubric breakdown bullets ('• Definition – 2 marks') & diagram marks
    """
    text = (question_text or "").replace("\r\n", "\n").replace("\r", "\n")
    criteria: Dict[str, Any] = {
        "rubric_points": [],
        "diagram_expected": False,
        "diagram_marks": 0.0,
        "subquestion_marks": {},
        "marks_source": "default",
    }

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # Identify rubric bullet lines first so their individual sub-marks aren't mistaken
    # for the question's total maximum marks
    rubric_line_idxs: Set[int] = set()
    in_scheme_section = False
    for idx, ln in enumerate(lines):
        if re.match(r"(?i)^(?:suggested\s+)?marking\s+scheme\s*:?", ln):
            in_scheme_section = True
            rubric_line_idxs.add(idx)
            continue
        m_rub = re.search(
            r"^\s*[•\-\*]\s*(.+?)\s*[–—\-:]\s*(\d+(?:\.\d+)?)\s*(?:marks?|mark|m)\b",
            ln,
            re.IGNORECASE,
        )
        m_scheme_line = (
            re.search(r"^\s*(.+?)\s*[–—\-:]\s*(\d+(?:\.\d+)?)\s*(?:marks?|mark|m)\b", ln, re.IGNORECASE)
            if in_scheme_section
            else None
        )
        m = m_rub or m_scheme_line
        if m and not re.match(r"(?i)^(?:maximum|max\.?|total|suggested|marks?)\b", m.group(1).strip()):
            criteria["rubric_points"].append(
                {"criterion": m.group(1).strip(), "marks": float(m.group(2))}
            )
            rubric_line_idxs.add(idx)

    # Non-rubric text used for total marks detection
    non_rubric_lines = [ln for idx, ln in enumerate(lines) if idx not in rubric_line_idxs]
    non_rubric_text = "\n".join(non_rubric_lines)

    max_marks: Optional[float] = None

    # 1. Explicit header label anywhere in the question text
    header_match = re.search(
        r"(?im)\b(?:maximum|max\.?|total|suggested|full)\s*marks?\s*[:\-=]\s*(\d+(?:\.\d+)?)\b"
        r"|\b(?:maximum|max\.?|total)\s*marks?\s+(\d+(?:\.\d+)?)\b"
        r"|\bmarks?\s*[:\-=]\s*(\d+(?:\.\d+)?)\b"
        r"|\bweightage\s*[:\-=]?\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)?\b",
        non_rubric_text,
    )
    if header_match:
        val_str = next(g for g in header_match.groups() if g is not None)
        max_marks = float(val_str)
        criteria["marks_source"] = "explicit_header"

    # 2. Summed expression like "(2+3=5 marks)" or "[2 + 3 = 5]"
    if max_marks is None:
        sum_eq_match = re.search(
            r"(?i)[\(\[]\s*\d+(?:\.\d+)?(?:\s*\+\s*\d+(?:\.\d+)?){1,}\s*=\s*(\d+(?:\.\d+)?)\s*(?:marks?|mark|m)?\s*[\)\]]",
            non_rubric_text,
        )
        if sum_eq_match:
            max_marks = float(sum_eq_match.group(1))
            criteria["marks_source"] = "sum_expression"

    # 3. Tagged inline marks anywhere in non-rubric text (handles wrapped multi-line questions!)
    if max_marks is None:
        tagged_matches = list(
            re.finditer(
                r"(?i)[\(\[]\s*(\d+(?:\.\d+)?)\s*(?:marks?|mark|m)\s*[\)\]]"
                r"|(?<!\w)(\d+(?:\.\d+)?)\s*(?:marks?|mark)\b",
                non_rubric_text,
            )
        )
        # Filter out clearly non-total mentions like "any 2 marks" only if multiple exist;
        # otherwise check if they belong to subquestions
        subq_marks: Dict[str, float] = {}
        for ln in non_rubric_lines:
            parsed_q = _match_explicit_q(ln)
            m_sub = _SUBQ_RE.match(ln) if not parsed_q else None
            m_ps = _PARENT_SUBQ_RE.match(ln) if (not parsed_q and not m_sub) else None
            label = ""
            if parsed_q and parsed_q[1]:
                label = parsed_q[1]
            elif m_sub:
                label = m_sub.group(1) or m_sub.group(2)
            elif m_ps:
                label = m_ps.group(2) or m_ps.group(3)
            if label:
                mm = re.search(r"(?i)[\(\[]\s*(\d+(?:\.\d+)?)\s*(?:marks?|mark|m)?\s*[\)\]]\s*$", ln)
                if mm:
                    subq_marks[label.lower()] = float(mm.group(1))
        if subq_marks:
            criteria["subquestion_marks"] = subq_marks
            max_marks = round(sum(subq_marks.values()), 2)
            criteria["marks_source"] = "subquestion_sum"
        elif tagged_matches:
            # Prefer a parenthesized/bracketed total like (5 Marks) or [8M] over prose mentions
            bracketed = [
                float(m.group(1))
                for m in tagged_matches
                if m.group(1) is not None and 0.5 <= float(m.group(1)) <= 100.0
            ]
            if bracketed:
                max_marks = bracketed[-1]
                criteria["marks_source"] = "inline_bracket_marks"
            else:
                plain_vals = [
                    float(m.group(2))
                    for m in tagged_matches
                    if m.group(2) is not None and 0.5 <= float(m.group(2)) <= 100.0
                ]
                if plain_vals:
                    max_marks = plain_vals[0]
                    criteria["marks_source"] = "inline_text_marks"

    # 4. Bare trailing "(10)" or "[5]" at end of a question line (avoid years/IPs)
    if max_marks is None:
        for ln in non_rubric_lines:
            bare = re.search(r"[\(\[]\s*(\d{1,2}(?:\.\d+)?)\s*[\)\]]\s*\.?\s*$", ln)
            if bare:
                cand = float(bare.group(1))
                if 0.5 <= cand <= 50.0:
                    max_marks = cand
                    criteria["marks_source"] = "trailing_bracket"
                    break

    # 5. Rubric sum fallback if rubric bullets exist with no explicit question total
    if max_marks is None and criteria["rubric_points"]:
        rsum = round(sum(p["marks"] for p in criteria["rubric_points"]), 2)
        if 0.5 <= rsum <= 100.0:
            max_marks = rsum
            criteria["marks_source"] = "rubric_sum"

    # 6. Last-resort section default
    if max_marks is None:
        sec = str(section or "A").strip().upper()
        max_marks = {"A": 2.0, "B": 8.0, "C": 10.0}.get(sec, 5.0)
        criteria["marks_source"] = "section_default"

    if re.search(
        r"(?i)\b(?:draw|diagram|flowchart|architecture\s+diagram|circuit|sketch|"
        r"label(?:led)?\s+(?:diagram|illustration)|block\s+diagram|ray\s+diagram|"
        r"free[\-\s]body\s+diagram|plot\s+a\s+graph|graph\s+of)\b",
        text,
    ):
        criteria["diagram_expected"] = True
        diag_m = re.search(
            r"(?i)(?:diagram|figure|sketch|flowchart|circuit|graph)[^.\n]{0,40}?(\d+(?:\.\d+)?)\s*(?:marks?|mark|m)\b",
            text,
        )
        if diag_m:
            criteria["diagram_marks"] = float(diag_m.group(1))
        elif max_marks >= 5:
            criteria["diagram_marks"] = round(max_marks * 0.3, 2)

    return max_marks, criteria


def _split_section_items(section_text: str, section: str) -> List[Dict[str, Any]]:
    """Split a section into top-level numbered items without shredding nested answer sub-lists."""
    # Split on ALL explicit Q/Question/Ans headers (including combined parent+subq like "Q2(a)."
    # or standalone "2(a)" when it introduces a new parent question number).
    lines = _strip_standalone_page_numbers(section_text).splitlines()
    explicit_matches = list(_EXPLICIT_Q_STRICT_RE.finditer(section_text))
    use_explicit_only = len(explicit_matches) >= 1

    items: List[Dict[str, Any]] = []
    cur_num = None
    cur_lines: List[str] = []
    in_sublist_context = False

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if cur_num is not None:
                cur_lines.append("")
            continue

        parsed_exp = _match_explicit_q(line)
        m_ps = _PARENT_SUBQ_RE.match(line) if not parsed_exp else None
        m_plain = _PLAIN_NUM_RE.match(line) if (not parsed_exp and not m_ps) else None

        is_new_item = False
        q_num = None
        remainder = line

        if parsed_exp:
            cand_q, sub_lbl, end_pos = parsed_exp
            if sub_lbl and cur_num == cand_q:
                # Keep subquestion belonging to the same parent question (e.g. Q2(b) under Q2)
                cur_lines.append(line)
                continue
            is_new_item = True
            q_num = cand_q
            remainder = (f"({sub_lbl}) " if sub_lbl else "") + line[end_pos:].strip()
            in_sublist_context = False
        elif m_ps and not in_sublist_context:
            cand_q = int(m_ps.group(1))
            sub_lbl = m_ps.group(2) or m_ps.group(3)
            if cur_num == cand_q:
                # Keep "2(b)" inside open question 2
                cur_lines.append(f"({sub_lbl}) " + line[m_ps.end() :].strip())
                continue
            if cur_num is None or (cand_q > cur_num and cand_q <= 50):
                is_new_item = True
                q_num = cand_q
                remainder = f"({sub_lbl}) " + line[m_ps.end() :].strip()
                in_sublist_context = False
        elif m_plain and not in_sublist_context:
            candidate_num = int(m_plain.group(1))
            if not use_explicit_only:
                if cur_num is None or (candidate_num == cur_num + 1) or (candidate_num > cur_num and candidate_num <= 50):
                    is_new_item = True
                    q_num = candidate_num
                    remainder = line[m_plain.end() :].strip()
            elif cur_num is not None and candidate_num == cur_num + 1:
                # Allow mixed-style papers like Q1., Q.2, Question 3:, 4), 5.
                # while keeping nested sub-lists (1., 2.) inside the open question!
                # Guard: only split on bare number when the open question looks complete
                # (short question line OR ends with marks/punctuation, not a multi-step answer body)
                if len(cur_lines) <= 2:
                    is_new_item = True
                    q_num = candidate_num
                    remainder = line[m_plain.end() :].strip()

        if is_new_item and q_num is not None:
            if cur_num is not None:
                content = _strip_trailing_appendix("\n".join(cur_lines).strip())
                if content:
                    items.append({"section": section, "question_number": cur_num, "text": content})
            cur_num = q_num
            cur_lines = [remainder.strip()] if remainder.strip() else []
        else:
            if _SUBLIST_CONTEXT_RE.search(line):
                in_sublist_context = True
            if cur_num is not None:
                cur_lines.append(line)

    if cur_num is not None:
        content = _strip_trailing_appendix("\n".join(cur_lines).strip())
        if content:
            items.append({"section": section, "question_number": cur_num, "text": content})

    return items


def extract_numbered_items(text: str) -> List[Dict[str, Any]]:
    """
    Hierarchy-aware section & numbered question/model-answer extractor.
    Preserves multi-paragraph answers, nested sub-lists (1..6), diagrams/captions,
    and page continuations, while stripping standalone page numbers and trailing
    revision/exam-tip appendices.
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n[ \t]*\n+", "\n", text)

    section_matches = list(_SECTION_RE.finditer(text))
    if section_matches:
        items = []
        for idx, sm in enumerate(section_matches):
            sec = sm.group(1).upper()
            start = sm.end()
            end = section_matches[idx + 1].start() if idx + 1 < len(section_matches) else len(text)
            items.extend(_split_section_items(text[start:end], sec))
        return items

    return _split_section_items(text, "A")


def extract_hierarchical_items(text: str) -> List[Dict[str, Any]]:
    """
    Universal hierarchical parser returning sections, parent questions, and nested
    subquestions (e.g. 2(a), 2(b), (a), (b), (i), (ii)) along with extracted marks.

    Each returned item has:
      section, question_number, text, max_marks, marking_criteria, subquestions
    """
    top_items = extract_numbered_items(text)
    hierarchical: List[Dict[str, Any]] = []

    for item in top_items:
        sec = str(item.get("section") or "A").upper()
        qnum = int(item["question_number"])
        body = item.get("text") or ""

        subqs: List[Dict[str, Any]] = []
        cur_label: Optional[str] = None
        cur_buf: List[str] = []

        for raw_ln in body.splitlines():
            ln = raw_ln.strip()
            if not ln:
                if cur_label is not None:
                    cur_buf.append("")
                continue
            parsed_qps = _match_explicit_q(ln)
            m_ps = _PARENT_SUBQ_RE.match(ln) if not parsed_qps else None
            m_sub = _SUBQ_RE.match(ln) if (not parsed_qps and not m_ps) else None
            if parsed_qps and parsed_qps[0] == qnum and parsed_qps[1]:
                if cur_label is not None:
                    stxt = "\n".join(cur_buf).strip()
                    smarks, scrit = extract_max_marks_and_criteria(stxt, sec)
                    subqs.append({"label": cur_label, "text": stxt, "max_marks": smarks, "criteria": scrit})
                cur_label = parsed_qps[1].lower()
                rem = ln[parsed_qps[2] :].strip()
                cur_buf = [rem] if rem else []
            elif m_ps and int(m_ps.group(1)) == qnum:
                if cur_label is not None:
                    stxt = "\n".join(cur_buf).strip()
                    smarks, scrit = extract_max_marks_and_criteria(stxt, sec)
                    subqs.append({"label": cur_label, "text": stxt, "max_marks": smarks, "criteria": scrit})
                cur_label = (m_ps.group(2) or m_ps.group(3)).lower()
                rem = ln[m_ps.end() :].strip()
                cur_buf = [rem] if rem else []
            elif m_sub:
                if cur_label is not None:
                    stxt = "\n".join(cur_buf).strip()
                    smarks, scrit = extract_max_marks_and_criteria(stxt, sec)
                    subqs.append({"label": cur_label, "text": stxt, "max_marks": smarks, "criteria": scrit})
                cur_label = (m_sub.group(1) or m_sub.group(2)).lower()
                rem = ln[m_sub.end() :].strip()
                cur_buf = [rem] if rem else []
            elif cur_label is not None:
                cur_buf.append(ln)

        if cur_label is not None:
            stxt = "\n".join(cur_buf).strip()
            smarks, scrit = extract_max_marks_and_criteria(stxt, sec)
            subqs.append({"label": cur_label, "text": stxt, "max_marks": smarks, "criteria": scrit})

        max_marks, criteria = extract_max_marks_and_criteria(body, sec)
        # If subquestions all carry explicit marks and parent fell back to default, sum them!
        if subqs and criteria.get("marks_source") == "section_default":
            if all(sq["criteria"].get("marks_source") != "section_default" for sq in subqs):
                max_marks = round(sum(sq["max_marks"] for sq in subqs), 2)
                criteria["marks_source"] = "subquestion_sum"
                criteria["subquestion_marks"] = {sq["label"]: sq["max_marks"] for sq in subqs}

        hierarchical.append(
            {
                "section": sec,
                "question_number": qnum,
                "text": body,
                "max_marks": max_marks,
                "marking_criteria": criteria,
                "subquestions": subqs,
            }
        )

    return hierarchical


def align_model_answers_to_questions(
    questions: List[Dict[str, Any]],
    answers: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Map extracted model-answer blocks to extracted question-paper items reliably.

    - Uses exact (section, question_number) mapping when counts match AND topics agree.
    - When answer count differs from question count (e.g., 3 questions vs 4 model-answer
      sections where Q2 'read and write' is split across MA Q2 + MA Q3 and YARN is MA Q4)
      OR when an exact-number match looks severely swapped, aligns semantically with
      composite 1-to-many merging and ZERO duplicate answer assignment.
    - Never silently drops or duplicates an answer across questions; returns clear warnings
      and per-question confidence + source_answer_keys.
    """
    warnings: List[str] = []
    if not questions or not answers:
        return {"mappings": {}, "details": [], "warnings": ["Missing questions or model answers."]}

    n_q = len(questions)
    n_a = len(answers)

    # Build relevance score matrix [q_idx][a_idx]
    scores: List[List[Tuple[float, float, float]]] = []
    for q in questions:
        row = [_topic_similarity(q["text"], a["text"]) for a in answers]
        scores.append(row)

    # Check whether strict (section, question_number) exact mapping is valid & unswapped
    ans_by_key = {(str(a["section"] or "A").upper(), int(a["question_number"])): idx for idx, a in enumerate(answers)}
    exact_possible = all(
        (str(q["section"] or "A").upper(), int(q["question_number"])) in ans_by_key for q in questions
    )
    exact_looks_swapped = False
    if exact_possible and n_q == n_a:
        for qi, q in enumerate(questions):
            exact_ai = ans_by_key[(str(q["section"] or "A").upper(), int(q["question_number"]))]
            exact_sc = scores[qi][exact_ai][0]
            best_sc = max(scores[qi][ai][0] for ai in range(n_a))
            if best_sc - exact_sc >= 0.18 and best_sc >= 0.40:
                exact_looks_swapped = True
                break

    assigned_indices: Dict[int, List[int]] = {qi: [] for qi in range(n_q)}
    strategy = "exact_number"

    if exact_possible and n_q == n_a and not exact_looks_swapped:
        for qi, q in enumerate(questions):
            exact_ai = ans_by_key[(str(q["section"] or "A").upper(), int(q["question_number"]))]
            assigned_indices[qi].append(exact_ai)
    else:
        strategy = "semantic_alignment"
        if n_a != n_q:
            warnings.append(
                f"Model answer count ({n_a}) differs from question count ({n_q}); "
                "using semantic alignment to prevent shifted/misaligned answers."
            )
        elif exact_looks_swapped:
            warnings.append(
                "Numbered model answers appear misaligned with question topics; "
                "using semantic alignment instead of blind numbering."
            )

        # Assign each answer block to its BEST-matching question (ensures NO duplicate reuse!)
        # Give a small tie-breaker bonus (+0.06) if section & question_number match.
        used_a: Set[int] = set()
        # Pass 1: Guarantee each question gets its strongest unclaimed match first
        pairs = []
        for qi, q in enumerate(questions):
            qk = (str(q["section"] or "A").upper(), int(q["question_number"]))
            for ai, a in enumerate(answers):
                ak = (str(a["section"] or "A").upper(), int(a["question_number"]))
                comb = scores[qi][ai][0] + (0.06 if qk == ak else 0.0)
                pairs.append((comb, qi, ai))
        pairs.sort(reverse=True)

        q_has_primary: Set[int] = set()
        for comb, qi, ai in pairs:
            if qi in q_has_primary or ai in used_a:
                continue
            assigned_indices[qi].append(ai)
            q_has_primary.add(qi)
            used_a.add(ai)

        # Pass 2: Attach remaining unclaimed answer blocks ONLY when clearly part of a
        # multi-part/composite question (e.g. "read and write" matching separate write + read blocks).
        # Use inverse document frequency over questions so generic words appearing on one question
        # don't drown distinctive title words like "read", "write", or "yarn".
        for ai, a in enumerate(answers):
            if ai in used_a:
                continue
            a_title = (a["text"] or "").splitlines()[0] if (a["text"] or "").splitlines() else ""
            a_title_toks = _content_tokens(a_title)

            def _merge_score(qi: int) -> Tuple[float, float, float]:
                q_toks = _content_tokens(questions[qi]["text"])
                title_hits = len(q_toks & a_title_toks)
                q_low = questions[qi]["text"].lower()
                is_comp = bool(re.search(r"\b(?:and|&|vs\.?|versus|both|compare|difference|types\s+of)\b", q_low))
                # Strongly favor questions that share distinctive title tokens (e.g. "read"/"write")
                # and are composite multi-part questions
                part_bonus = (0.28 * title_hits) + (0.12 if (is_comp and title_hits >= 1) else 0.0)
                # Penalize stuffing an extra block into a question that already holds a title-matching block
                base_comb, base_lex, base_sem = scores[qi][ai]
                return base_comb + part_bonus, base_comb, base_lex

            scored_q = [(_merge_score(qi), qi) for qi in range(n_q)]
            scored_q.sort(key=lambda x: x[0][0], reverse=True)
            (best_ms, best_comb, best_lex), best_qi = scored_q[0]
            second_ms = scored_q[1][0][0] if len(scored_q) > 1 else 0.0
            q_lower = questions[best_qi]["text"].lower()
            is_composite_q = bool(re.search(r"\b(?:and|&|vs\.?|versus|both|compare|difference|types\s+of)\b", q_lower))
            if (best_ms >= 0.40 and best_ms - second_ms >= 0.06) or (is_composite_q and best_lex >= 0.25):
                assigned_indices[best_qi].append(ai)
                used_a.add(ai)
                warnings.append(
                    f"Merged additional model-answer block {a['section']}:Q{a['question_number']} "
                    f"into question {questions[best_qi]['section']}:Q{questions[best_qi]['question_number']} "
                    f"(topic match {best_comb*100:.0f}%)."
                )
            else:
                warnings.append(
                    f"Unmatched model-answer block {a['section']}:Q{a['question_number']} "
                    f"was not assigned (best match {questions[best_qi]['section']}:Q{questions[best_qi]['question_number']} at {best_comb*100:.0f}%)."
                )

    mappings: Dict[Tuple[str, int], str] = {}
    details: List[Dict[str, Any]] = []
    for qi, q in enumerate(questions):
        sec = str(q["section"] or "A").upper()
        qnum = int(q["question_number"])
        idxs = sorted(assigned_indices[qi])  # Preserve original document order!
        merged_text = "\n\n".join(answers[ai]["text"].strip() for ai in idxs if answers[ai]["text"].strip())
        src_keys = [f"{str(answers[ai]['section'] or 'A').upper()}:Q{answers[ai]['question_number']}" for ai in idxs]
        if idxs:
            conf = round(max(scores[qi][ai][0] for ai in idxs) * 100.0, 1)
        else:
            conf = 0.0
            warnings.append(f"Question {sec}:Q{qnum} has no matched model answer.")
        mappings[(sec, qnum)] = merged_text
        details.append(
            {
                "section": sec,
                "question_number": qnum,
                "source_answer_keys": src_keys,
                "mapping_confidence": conf,
                "strategy": strategy,
                "answer_length": len(merged_text),
            }
        )

    return {"mappings": mappings, "details": details, "warnings": warnings, "strategy": strategy}


def segment_student_answers(
    ocr_pages: List[Any],
    questions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Segment multi-page student OCR text into question-aligned answer blocks.

    Fixes:
    - Discards pre-Q1 page headers (e.g. 'Subject: Computer Networks', 'Big Data Analytics: Key Answers')
      instead of assigning them to Q1 and shifting every subsequent answer by +1.
    - When explicit Q/Question/Ans headers exist, ignores bare numbered steps (e.g. '1.', '3. packets')
      so multi-step answers stay intact.
    - Tracks all pages spanned by each multi-page answer.
    - Records explicit mapping_confidence and mapping_warning metadata without duplicating answers.
    """
    if not questions:
        return []

    page_texts = [
        (getattr(p, "page_number", idx + 1), _strip_standalone_page_numbers(getattr(p, "text", "")))
        for idx, p in enumerate(ocr_pages)
    ]
    full_text = "\n\n".join(t for _, t in page_texts if t.strip())
    if not full_text.strip():
        return []

    # Build lookup by question_number
    by_qnum: Dict[int, List[Dict[str, Any]]] = {}
    for q in questions:
        by_qnum.setdefault(int(q["question_number"]), []).append(q)
    valid_qnums = set(by_qnum.keys())

    # Detect whether the student sheet uses explicit Q/Question/Ans markers
    # (IMPORTANT: include ALL explicit Q numbers like Q4, NOT just valid_qnums={1,2,3},
    # otherwise Q4. YARN gets swallowed into Q3. HDFS read!)
    lines = full_text.splitlines()
    explicit_q_lines = [
        int(m.group(1))
        for ln in lines
        for m in [_EXPLICIT_Q_RE.match(ln.strip())]
        if m
    ]
    use_explicit_only = len(explicit_q_lines) >= 1

    blocks: List[Dict[str, Any]] = []
    preamble_lines: List[str] = []
    cur_qnum: Optional[int] = None
    cur_lines: List[str] = []
    in_sublist = False

    for raw in lines:
        line = raw.strip()
        if not line:
            if cur_qnum is not None and cur_lines:
                cur_lines.append("")
            elif cur_qnum is None and preamble_lines:
                preamble_lines.append("")
            continue

        m_exp = _EXPLICIT_Q_RE.match(line)
        m_plain = _PLAIN_NUM_RE.match(line) if not m_exp else None
        matched_new = False
        cand: Optional[int] = None
        rem = line

        if m_exp:
            cand = int(m_exp.group(1))
            rem = line[m_exp.end() :].strip()
            matched_new = True
        elif m_plain and not use_explicit_only and not in_sublist:
            c = int(m_plain.group(1))
            if c in valid_qnums and c != cur_qnum:
                # Require increasing order once a question number is already open
                # so nested "1. ...", "2. ..." inside Q10 never split the answer.
                if cur_qnum is None or c > cur_qnum:
                    cand = c
                    rem = line[m_plain.end() :].strip()
                    matched_new = True

        if matched_new and cand is not None:
            if cur_qnum is not None:
                txt = _strip_trailing_appendix("\n".join(cur_lines).strip())
                if txt:
                    blocks.append({"section": "A", "question_number": cur_qnum, "text": txt, "answer_text": txt, "explicit": True})
            # IMPORTANT: Discard preamble_lines collected BEFORE the first real question header!
            cur_qnum = cand
            cur_lines = [rem] if rem else []
            in_sublist = False
        else:
            if cur_qnum is not None:
                if _SUBLIST_CONTEXT_RE.search(line):
                    in_sublist = True
                cur_lines.append(line)
            else:
                preamble_lines.append(line)

    if cur_qnum is not None:
        txt = _strip_trailing_appendix("\n".join(cur_lines).strip())
        if txt:
            blocks.append({"section": "A", "question_number": cur_qnum, "text": txt, "answer_text": txt, "explicit": True})
    elif preamble_lines:
        # No explicit question header recognized anywhere in the document!
        txt = _strip_trailing_appendix("\n".join(preamble_lines).strip())
        if txt:
            blocks.append({"section": "A", "question_number": None, "text": txt, "answer_text": txt, "explicit": False})

    if not blocks:
        return []

    # Single-question sheet safety: merge everything into that question
    if len(questions) == 1 and len(blocks) > 1:
        merged_txt = "\n\n".join(b["answer_text"] for b in blocks if b["answer_text"])
        blocks = [{
            "section": "A",
            "question_number": int(questions[0]["question_number"]),
            "text": merged_txt,
            "answer_text": merged_txt,
            "explicit": False,
        }]

    avg_conf = round(
        sum(float(getattr(p, "confidence", 0.0)) for p in ocr_pages) / max(len(ocr_pages), 1), 2
    )
    all_flags = [f for p in ocr_pages for f in getattr(p, "flagged_regions", [])]
    page_incomplete_info = {
        getattr(p, "page_number", idx + 1): (
            bool(getattr(p, "incomplete_ocr", False) or getattr(p, "fallback_used", False)),
            getattr(p, "abort_reason", None),
        )
        for idx, p in enumerate(ocr_pages)
    }

    def _build_entry(q_obj: Dict[str, Any], ans_txt: str, map_conf: float, map_warn: Optional[str]) -> Dict[str, Any]:
        ans_txt = ans_txt.strip()
        # Strip echoed question prompt if student copied it verbatim
        qt = (q_obj.get("question_text") or "").strip()
        if qt:
            first_qt_line = qt.splitlines()[0].strip().lower()
            if len(first_qt_line) > 12 and ans_txt.lower().startswith(first_qt_line):
                ans_txt = ans_txt[len(first_qt_line) :].strip(" .:-)\n")

        # Locate ALL pages spanned by this answer (supports multi-page continuation!)
        matched_pages: List[int] = []
        ans_lines_sample = [ln.strip().lower() for ln in ans_txt.splitlines() if len(ln.strip()) >= 14]
        probe_lines = ans_lines_sample[:2] + ans_lines_sample[-2:] if len(ans_lines_sample) > 2 else ans_lines_sample
        for pnum, ptxt in page_texts:
            pt_low = ptxt.lower()
            if any(pr[:24] in pt_low for pr in probe_lines):
                matched_pages.append(pnum)
        page_num = matched_pages[0] if matched_pages else 1
        page_set = set(matched_pages) if matched_pages else {page_num}

        flags = [f for f in all_flags if f.get("page") in page_set]
        incomplete_reasons: List[str] = []
        for p_id in sorted(page_set):
            is_inc, inc_reason = page_incomplete_info.get(p_id, (False, None))
            if is_inc:
                incomplete_reasons.append(inc_reason or f"page_{p_id}_incomplete_ocr")
        has_inc_flag = any(
            f.get("kind") in ("ocr_loop_fallback", "ocr_incomplete_or_looped") for f in flags
        )
        ocr_incomplete = bool(incomplete_reasons or has_inc_flag)

        if map_warn:
            flags.append(
                {
                    "page": page_num,
                    "text": ans_txt[:120],
                    "confidence": map_conf,
                    "reason": map_warn,
                    "kind": "mapping_warning",
                }
            )

        return {
            "question": q_obj,
            "answer_text": ans_txt,
            "page_number": page_num,
            "page_numbers": matched_pages or [page_num],
            "ocr_confidence": avg_conf,
            "mapping_confidence": map_conf,
            "mapping_warning": map_warn,
            "flagged_regions": flags,
            "ocr_incomplete": ocr_incomplete,
            "incomplete_reasons": incomplete_reasons,
        }

    # If ALL extracted blocks are explicitly numbered AND count differs from questions
    # (e.g. 4-section student sheet Q1..Q4 against a 3-question paper Q1..Q3),
    # reuse align_model_answers_to_questions() so Q2 merges write+read and Q3 gets YARN!
    if len(questions) > 1 and all(b.get("explicit") for b in blocks) and len(blocks) != len(questions):
        q_items = [
            {
                "section": str(q.get("section") or "A").upper(),
                "question_number": int(q["question_number"]),
                "text": q.get("question_text") or "",
            }
            for q in questions
        ]
        # Only align blocks whose count <= or > len(questions); guard against assigning weak noise
        align = align_model_answers_to_questions(q_items, blocks)
        mapped: List[Dict[str, Any]] = []
        for qi, q_obj in enumerate(questions):
            detail = align["details"][qi]
            key = (detail["section"], detail["question_number"])
            ans_txt = align["mappings"].get(key, "").strip()
            if not ans_txt:
                continue  # Leave genuinely unanswered questions empty — never fabricate!
            warn = None
            if len(detail["source_answer_keys"]) > 1:
                warn = (
                    f"Merged student sections {', '.join(detail['source_answer_keys'])} "
                    f"into Q{q_obj['question_number']} ({detail['mapping_confidence']}% topic match)."
                )
            elif detail["source_answer_keys"] != [f"{detail['section']}:Q{detail['question_number']}"]:
                warn = (
                    f"Aligned student section {', '.join(detail['source_answer_keys'])} "
                    f"to Q{q_obj['question_number']} ({detail['mapping_confidence']}% topic match)."
                )
            mapped.append(_build_entry(q_obj, ans_txt, detail["mapping_confidence"], warn))
        return mapped

    # Standard case (exact match / unnumbered OCR fallback): map with ZERO duplicate assignment
    used_q_ids: Set[int] = set()
    block_to_q: Dict[int, Tuple[Dict[str, Any], float, Optional[str]]] = {}

    # Pass 1: Direct explicit question_number match
    for idx, blk in enumerate(blocks):
        qn = blk.get("question_number")
        if qn is None or qn not in by_qnum:
            continue
        for cand_q in by_qnum[qn]:
            if cand_q["id"] not in used_q_ids:
                sim, _, _ = _topic_similarity(cand_q.get("question_text") or "", blk["answer_text"])
                block_to_q[idx] = (cand_q, round(max(sim, 0.50 if blk.get("explicit") else 0.35) * 100.0, 1), None)
                used_q_ids.add(cand_q["id"])
                break

    # Pass 2: Handle any unnumbered block (e.g. OCR missed Q-headers) semantically first,
    # falling back to positional order ONLY as last resort with an explicit warning flag!
    for idx, blk in enumerate(blocks):
        if idx in block_to_q:
            continue
        remaining_qs = [q for q in questions if q["id"] not in used_q_ids]
        if not remaining_qs:
            continue
        scored = [(_topic_similarity(q.get("question_text") or "", blk["answer_text"])[0], q) for q in remaining_qs]
        scored.sort(key=lambda x: x[0], reverse=True)
        best_sim, best_q = scored[0]
        if best_sim >= 0.25:
            warn = f"Question header not cleanly detected; matched to Q{best_q['question_number']} semantically ({best_sim*100:.0f}%). Please verify."
            block_to_q[idx] = (best_q, round(best_sim * 100.0, 1), warn)
        else:
            fallback_q = remaining_qs[0]
            warn = f"Low question-mapping confidence ({best_sim*100:.0f}%); assigned positionally to Q{fallback_q['question_number']}. Manual check required."
            block_to_q[idx] = (fallback_q, round(best_sim * 100.0, 1), warn)
        used_q_ids.add(block_to_q[idx][0]["id"])

    return [
        _build_entry(block_to_q[idx][0], blk["answer_text"], block_to_q[idx][1], block_to_q[idx][2])
        for idx, blk in enumerate(blocks)
        if idx in block_to_q
    ]
