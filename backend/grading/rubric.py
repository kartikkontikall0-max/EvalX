import re
from typing import List, Dict, Any

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "to", "of",
    "in", "on", "for", "with", "by", "as", "at", "from", "or", "and", "that", "this",
    "these", "those", "it", "its", "can", "may", "will", "which", "who", "whom", "into",
    "also", "such", "more", "most", "very", "used", "using", "use", "their", "they",
}


def _extract_keywords(text: str) -> List[str]:
    tokens = re.findall(r"[A-Za-z0-9_/\-\^\+\(\)]+", text or "")
    out = []
    seen = set()
    for tok in tokens:
        low = tok.lower().strip(".,:;!?()[]{}")
        if len(low) >= 3 and low not in _STOPWORDS and low not in seen:
            seen.add(low)
            out.append(low)
    return out[:12]


def extract_rubric_concepts(
    question_text: str,
    model_answer: str,
    max_marks: float,
    marking_criteria: Dict[str, Any] = None,
) -> List[Dict[str, Any]]:
    """
    Decompose a model answer (and optional marking scheme) into weighted conceptual units
    for transparent partial marking.
    """
    text = (model_answer or "").replace("\r\n", "\n").strip()
    if not text:
        return []

    # Strip header/footer boilerplate like "MODEL ANSWER PAPER / Subject: ... / Suggested marking scheme"
    cleaned_lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        if re.match(r"(?i)^(?:suggested\s+marking\s+scheme|marking\s+scheme|mark\s+allocation\s+is\s+suggested)\b", s):
            break
        if re.match(r"(?i)^(?:model\s+answer\s+paper|subject\s*:|maximum\s+marks\s*:|answer\s*:)\s*", s):
            rem = re.sub(r"(?i)^(?:answer\s*:)\s*", "", s).strip()
            if rem and not re.match(r"(?i)^(?:model\s+answer|subject|maximum\s+marks)", rem):
                cleaned_lines.append(rem)
            continue
        if re.match(r"(?i)^Q\d+[\.\):]", s):
            continue
        cleaned_lines.append(s)

    cleaned_text = "\n".join(cleaned_lines).strip() or text

    # Detect numbered sub-points (e.g. "1. Geographical Distribution\nNodes...")
    subpoint_re = re.compile(r"(?m)^\s*(?:[•\-\*]|\d+[\.\)])\s+(.+)$")
    lines = cleaned_text.splitlines()
    units: List[str] = []
    cur_buf: List[str] = []

    for ln in lines:
        if subpoint_re.match(ln) or re.match(r"(?i)^conclusion\s*:", ln):
            if cur_buf:
                units.append(" ".join(cur_buf).strip())
                cur_buf = []
            cur_buf.append(subpoint_re.sub(r"\1", ln).strip())
        else:
            cur_buf.append(ln.strip())
    if cur_buf:
        units.append(" ".join(cur_buf).strip())

    # If still one big block, split into sentences
    if len(units) <= 1:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned_text) if len(s.strip()) > 10]
        if sents:
            units = sents

    # Filter out pure section labels like "Key Characteristics"
    units = [u for u in units if len(u.split()) >= 3]
    if not units:
        units = [cleaned_text]

    # Allocate weights across concepts summing to max_marks (or written marks share)
    n = len(units)
    weight = round(float(max_marks) / n, 4) if n > 0 else float(max_marks)
    concepts = []
    for idx, u in enumerate(units, start=1):
        # Short human-readable concept label (first 10 words)
        words = u.split()
        label = " ".join(words[:10]) + ("..." if len(words) > 10 else "")
        concepts.append(
            {
                "id": idx,
                "label": label,
                "text": u,
                "keywords": _extract_keywords(u),
                "weight": weight,
            }
        )
    return concepts
