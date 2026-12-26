"""Universal multi-signal diagram-to-question linker.

Associates every detected diagram on every page with its enclosing/corresponding
question using spatial coordinates, reading order, cross-page continuation,
captions, labels, and question topic overlap — with zero hardcoded subjects.

Every diagram receives an explicit association_status:
  - 'linked'    : clear, reliable association to a single question
  - 'ambiguous' : competing candidate questions or unclear boundary (teacher review)
  - 'unlinked'  : no reliable question context found (preserved, never guessed)
"""

import re
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from ocr.parser import _match_explicit_q, _content_tokens


class AssociationStatus(str, Enum):
    LINKED = "linked"
    AMBIGUOUS = "ambiguous"
    UNLINKED = "unlinked"


_CAPTION_RE = re.compile(
    r"(?i)^\s*(?:fig(?:ure)?\.?|diagram|chart|graph|scheme|plate)\s*(?:\d+[a-z]?|[ivx]+)?\s*[:\-–—\.]\s*\S+"
)


def _extract_question_markers(ocr_lines: List[Any], valid_qnums: Optional[set] = None) -> List[Tuple[int, int, str]]:
    """Return sorted list of (y_top, question_number, line_text) markers on a page."""
    markers: List[Tuple[int, int, str]] = []
    for ln in ocr_lines or ():
        txt = (getattr(ln, "text", None) if not isinstance(ln, dict) else ln.get("text")) or ""
        bbox = getattr(ln, "bbox", None) if not isinstance(ln, dict) else ln.get("bbox")
        if not txt or not bbox:
            continue
        parsed = _match_explicit_q(txt.strip())
        if parsed:
            qnum = int(parsed[0])
            if valid_qnums is None or qnum in valid_qnums:
                markers.append((int(bbox[1]), qnum, txt.strip()))
    markers.sort(key=lambda m: m[0])
    return markers


def _find_nearby_caption(box: List[int], ocr_lines: List[Any], page_h: int) -> str:
    """Locate a caption line immediately below or above a diagram box."""
    x1, y1, x2, y2 = box
    max_gap = max(70, int(page_h * 0.09)) if page_h > 0 else 90
    best_dist = max_gap + 1
    best_cap = ""

    for ln in ocr_lines or ():
        txt = ((getattr(ln, "text", None) if not isinstance(ln, dict) else ln.get("text")) or "").strip()
        bbox = getattr(ln, "bbox", None) if not isinstance(ln, dict) else ln.get("bbox")
        if not txt or not bbox or not _CAPTION_RE.match(txt):
            continue
        lx1, ly1, lx2, ly2 = bbox
        # Horizontal overlap check (avoid grabbing unrelated column caption)
        if lx2 < x1 - 80 or lx1 > x2 + 80:
            continue
        if ly1 >= y2 - 12 and (ly1 - y2) <= max_gap:
            dist = abs(ly1 - y2)
        elif ly2 <= y1 + 12 and (y1 - ly2) <= max_gap:
            dist = abs(y1 - ly2)
        else:
            continue
        if dist < best_dist:
            best_dist = dist
            best_cap = txt
    return best_cap


def _topic_overlap_score(diag_text: str, q_text: str, ma_text: str = "") -> float:
    dtoks = _content_tokens(diag_text)
    if not dtoks:
        return 0.0
    qtoks = _content_tokens(f"{q_text or ''} {(ma_text or '')[:350]}")
    if not qtoks:
        return 0.0
    hits = len(dtoks & qtoks)
    return min(1.0, hits / max(min(len(dtoks), 5), 1))


def link_diagrams_to_questions(
    diagrams_by_page: Dict[int, List[Any]],
    lines_by_page: Dict[int, List[Any]],
    questions: List[Dict[str, Any]],
    page_heights: Optional[Dict[int, int]] = None,
    section_to_question_map: Optional[Dict[int, int]] = None,
) -> Dict[str, Any]:
    """
    Link every diagram across a multi-page document to its corresponding question.

    Mutates each diagram object in place with:
      - question_number
      - association_status ('linked' | 'ambiguous' | 'unlinked')
      - association_confidence (0..1)
      - association_reason
      - caption
    And returns a summary dict with linked/ambiguous/unlinked counts.
    """
    page_heights = page_heights or {}
    questions = questions or []
    q_by_num = {int(q["question_number"]): q for q in questions}
    valid_qnums = set(q_by_num.keys()) if q_by_num else None

    # Allow semantic remapping when a sheet/key has different section numbering (e.g. 4 sections -> 3 Qs)
    section_to_question_map = section_to_question_map or {}

    all_pages = sorted(set(list(diagrams_by_page.keys()) + list(lines_by_page.keys())))
    open_qnum: Optional[int] = None  # Cross-page continuation state!

    counts = {"linked": 0, "ambiguous": 0, "unlinked": 0}
    results = []

    for pnum in all_pages:
        p_lines = lines_by_page.get(pnum, [])
        p_diags = sorted(diagrams_by_page.get(pnum, []), key=lambda d: d.bbox[1])
        p_h = int(page_heights.get(pnum, 1600))

        # Include ALL explicit question markers (even section 4 if remappable)
        markers_all = _extract_question_markers(p_lines, valid_qnums=None)

        for d in p_diags:
            d_top = d.bbox[1]
            d_bot = d.bbox[3]
            cap = _find_nearby_caption(d.bbox, p_lines, p_h)
            if cap:
                d.caption = cap

            # 1. Closest preceding question marker on this page (or carried from previous page!)
            preceding_q = None
            for my, mq, _ in markers_all:
                if my <= d_top + 45:
                    preceding_q = mq
            if preceding_q is not None and preceding_q in section_to_question_map:
                preceding_q = section_to_question_map[preceding_q]

            spatial_q = preceding_q if (preceding_q is not None and (valid_qnums is None or preceding_q in valid_qnums)) else open_qnum
            spatial_from_prev_page = preceding_q is None and open_qnum is not None

            # 2. Check if a question marker appears shortly BELOW (diagram-before-question/heading case)
            following_q = None
            for my, mq, _ in markers_all:
                if my > d_top + 45 and my <= d_bot + max(120, int(p_h * 0.12)):
                    following_q = mq
                    break
            if following_q is not None and following_q in section_to_question_map:
                following_q = section_to_question_map[following_q]

            # 3. Single-question exam fast path
            if len(questions) == 1:
                only_qn = int(questions[0]["question_number"])
                d.question_number = only_qn
                d.association_status = AssociationStatus.LINKED.value
                d.association_confidence = 0.95
                d.association_reason = f"Single-question paper; linked directly to Q{only_qn}."
                counts["linked"] += 1
                results.append(d)
                continue

            # 4. Semantic label/caption scoring across all questions
            diag_text = " ".join([cap] + [str(lb) for lb in (getattr(d, "labels", None) or [])]).strip()
            sem_scores: List[Tuple[float, int]] = []
            for q in questions:
                qn = int(q["question_number"])
                sc = _topic_overlap_score(diag_text, q.get("question_text") or "", q.get("model_answer") or "")
                sem_scores.append((sc, qn))
            sem_scores.sort(reverse=True)
            best_sem_sc, best_sem_q = sem_scores[0] if sem_scores else (0.0, None)
            second_sem_sc = sem_scores[1][0] if len(sem_scores) > 1 else 0.0

            # 5. Decision matrix (explicit linked / ambiguous / unlinked — NEVER silent guess!)
            if spatial_q is not None and (valid_qnums is None or spatial_q in valid_qnums):
                # If caption/labels strongly contradict the preceding spatial question, flag ambiguous!
                if best_sem_q is not None and best_sem_q != spatial_q and best_sem_sc >= 0.45 and (best_sem_sc - dict((qn, sc) for sc, qn in sem_scores).get(spatial_q, 0.0)) >= 0.30:
                    d.question_number = None
                    d.association_status = AssociationStatus.AMBIGUOUS.value
                    d.association_confidence = round(best_sem_sc, 3)
                    d.association_reason = (
                        f"Spatial position follows Q{spatial_q}, but caption/labels strongly match "
                        f"Q{best_sem_q} ({best_sem_sc*100:.0f}%); flagged for teacher review."
                    )
                    counts["ambiguous"] += 1
                else:
                    d.question_number = spatial_q
                    d.association_status = AssociationStatus.LINKED.value
                    conf = 0.78 if spatial_from_prev_page else 0.88
                    if best_sem_q == spatial_q and best_sem_sc >= 0.25:
                        conf = min(0.96, conf + 0.08)
                    d.association_confidence = round(conf, 3)
                    d.association_reason = (
                        f"Linked to Q{spatial_q} via {'cross-page continuation' if spatial_from_prev_page else 'preceding question boundary'}"
                        + (f" + caption/label match ({best_sem_sc*100:.0f}%)." if best_sem_q == spatial_q and best_sem_sc >= 0.25 else ".")
                    )
                    counts["linked"] += 1
            elif best_sem_sc >= 0.40 and (best_sem_sc - second_sem_sc) >= 0.15:
                d.question_number = best_sem_q
                d.association_status = AssociationStatus.LINKED.value
                d.association_confidence = round(min(0.85, 0.45 + best_sem_sc * 0.45), 3)
                d.association_reason = f"Linked to Q{best_sem_q} via caption/label topic match ({best_sem_sc*100:.0f}%)."
                counts["linked"] += 1
            elif following_q is not None and (valid_qnums is None or following_q in valid_qnums):
                # Diagram appeared before heading with no strong semantic proof -> ambiguous
                d.question_number = None
                d.association_status = AssociationStatus.AMBIGUOUS.value
                d.association_confidence = 0.45
                d.association_reason = f"Diagram appears before Q{following_q} heading without a preceding question; teacher review required."
                counts["ambiguous"] += 1
            else:
                d.question_number = None
                d.association_status = AssociationStatus.UNLINKED.value
                d.association_confidence = 0.0
                d.association_reason = "No reliable question heading, continuation context, or caption match found."
                counts["unlinked"] += 1
            results.append(d)

        # Update open_qnum with the last explicit marker seen on this page for page N+1 continuation
        if markers_all:
            last_m = markers_all[-1][1]
            if last_m in section_to_question_map:
                open_qnum = section_to_question_map[last_m]
            elif valid_qnums is None or last_m in valid_qnums:
                open_qnum = last_m

    return {
        "total": len(results),
        "linked": counts["linked"],
        "ambiguous": counts["ambiguous"],
        "unlinked": counts["unlinked"],
        "diagrams": results,
    }
