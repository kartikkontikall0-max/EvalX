import os
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

import cv2
import numpy as np


@dataclass
class DetectedDiagram:
    page_number: int
    bbox: List[int]  # [x1, y1, x2, y2]
    image_path: str
    confidence: float
    diagram_type: str
    labels: List[str] = field(default_factory=list)
    structural_features: Dict[str, Any] = field(default_factory=dict)
    question_number: Optional[int] = None
    caption: str = ""
    association_status: str = "unlinked"
    association_confidence: float = 0.0
    association_reason: str = ""
    is_ambiguous: bool = False


def _suppress_page_rules_and_borders(binary_inv: np.ndarray) -> np.ndarray:
    """Remove full-page notebook horizontal lines, vertical margin rules, and outer scan borders."""
    h, w = binary_inv.shape
    cleaned = binary_inv.copy()

    # Remove full-width horizontal ruling lines (>40% page width)
    horiz_k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, int(w * 0.40)), 1))
    horiz_lines = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, horiz_k, iterations=1)
    cleaned = cv2.bitwise_and(cleaned, cv2.bitwise_not(horiz_lines))

    # Remove tall vertical notebook margin rules (>55% page height) so ruled prose sheets
    # aren't enclosed into a giant fake "diagram" frame (fixes sheet 24 false positive!)
    vert_k = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(60, int(h * 0.55))))
    vert_rules = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, vert_k, iterations=1)
    cleaned = cv2.bitwise_and(cleaned, cv2.bitwise_not(vert_rules))

    # Zero out outer 2% border frame noise
    bx = max(6, int(w * 0.02))
    by = max(6, int(h * 0.02))
    cleaned[:by, :] = 0
    cleaned[-by:, :] = 0
    cleaned[:, :bx] = 0
    cleaned[:, -bx:] = 0
    return cleaned


def _merge_boxes(boxes: List[List[int]], pad: int = 32) -> List[List[int]]:
    """Iteratively merge nearby/overlapping candidate boxes belonging to the same diagram."""
    if not boxes:
        return []
    merged = [list(b) for b in boxes]
    changed = True
    while changed:
        changed = False
        next_boxes = []
        used = [False] * len(merged)
        for i in range(len(merged)):
            if used[i]:
                continue
            bx1, by1, bx2, by2 = merged[i]
            used[i] = True
            for j in range(i + 1, len(merged)):
                if used[j]:
                    continue
                ax1, ay1, ax2, ay2 = merged[j]
                if not (ax2 + pad < bx1 or ax1 - pad > bx2 or ay2 + pad < by1 or ay1 - pad > by2):
                    bx1 = min(bx1, ax1)
                    by1 = min(by1, ay1)
                    bx2 = max(bx2, ax2)
                    by2 = max(by2, ay2)
                    used[j] = True
                    changed = True
            next_boxes.append([bx1, by1, bx2, by2])
        merged = next_boxes
    return merged


def _analyze_region_structure(
    crop_bgr: np.ndarray,
    crop_bin: np.ndarray,
    box: List[int],
    ocr_lines: List[Any],
) -> Dict[str, Any]:
    """Compute geometric primitives & prose-overlap metrics to separate diagrams from prose."""
    x1, y1, x2, y2 = box
    bw, bh = max(1, x2 - x1), max(1, y2 - y1)
    box_area = float(bw * bh)

    # Count prose lines (4+ words, wide horizontal aspect) inside box
    prose_lines = 0
    prose_area = 0.0
    labels = []
    for ln in ocr_lines:
        lx1, ly1, lx2, ly2 = ln.bbox
        # Check center inside diagram box
        cx, cy = (lx1 + lx2) / 2.0, (ly1 + ly2) / 2.0
        if x1 - 10 <= cx <= x2 + 10 and y1 - 10 <= cy <= y2 + 10:
            txt = (ln.text or "").strip()
            if txt:
                labels.append(txt)
            words = txt.split()
            lw, lh = max(1, lx2 - lx1), max(1, ly2 - ly1)
            if len(words) >= 5 and lw > lh * 3.5:
                prose_lines += 1
                prose_area += lw * lh

    # Geometric shapes inside crop
    contours, _ = cv2.findContours(crop_bin, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    rect_count = 0
    poly_count = 0
    circle_count = 0
    large_shapes = 0

    for c in contours:
        area = cv2.contourArea(c)
        if area < 180:
            continue
        peri = cv2.arcLength(c, True)
        if peri <= 0:
            continue
        approx = cv2.approxPolyDP(c, 0.03 * peri, True)
        cx, cy, cw, ch = cv2.boundingRect(c)
        if cw > 28 and ch > 22:
            large_shapes += 1
        circularity = 4.0 * np.pi * area / (peri * peri)
        if len(approx) == 4 and cw > 24 and ch > 18:
            rect_count += 1
        elif circularity > 0.68 and cw > 20 and ch > 20:
            circle_count += 1
        elif 3 <= len(approx) <= 8 and cw > 22 and ch > 18:
            poly_count += 1

    # Structural lines (arrows, axes, connectors) via HoughLinesP
    edges = cv2.Canny(cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY), 50, 150)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180.0, threshold=35, minLineLength=max(24, int(min(bw, bh) * 0.14)), maxLineGap=10
    )
    horiz_cnt = 0
    vert_cnt = 0
    diag_cnt = 0
    if lines is not None:
        for ln in lines.reshape(-1, 4):
            dx = abs(int(ln[2]) - int(ln[0]))
            dy = abs(int(ln[3]) - int(ln[1]))
            ang = np.degrees(np.arctan2(dy, max(dx, 1)))
            if ang < 15:
                horiz_cnt += 1
            elif ang > 75:
                vert_cnt += 1
            else:
                diag_cnt += 1

    # Color richness (helps detect colored diagrams/illustrations vs monochrome ink)
    hsv = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2HSV)
    colorful_ratio = float(np.mean((hsv[:, :, 1] > 45) & (hsv[:, :, 2] > 40)))

    return {
        "prose_lines": prose_lines,
        "prose_coverage": round(prose_area / box_area, 3),
        "rect_count": rect_count,
        "circle_count": circle_count,
        "poly_count": poly_count,
        "large_shapes": large_shapes,
        "horiz_lines": horiz_cnt,
        "vert_lines": vert_cnt,
        "diag_lines": diag_cnt,
        "colorful_ratio": round(colorful_ratio, 3),
        "labels": labels,
    }


def _classify_diagram(feats: Dict[str, Any]) -> str:
    if feats["rect_count"] >= 2 and (feats["vert_lines"] >= 1 or feats["horiz_lines"] >= 2):
        return "flowchart_or_block_diagram"
    if feats["horiz_lines"] >= 1 and feats["vert_lines"] >= 1 and feats["diag_lines"] >= 1 and feats["rect_count"] == 0:
        return "graph_or_plot"
    if feats["horiz_lines"] >= 3 and feats["vert_lines"] >= 2:
        return "circuit_or_schematic"
    return "labelled_illustration"


def _associate_question_number(box: List[int], ocr_lines: List[Any], fallback_qnum: Optional[int] = None) -> Optional[int]:
    """Find the closest preceding question header above this diagram on the page."""
    q_re = re.compile(r"(?i)^\s*(?:Question|Ques|Q|Ans(?:wer)?)?\s*\.?\s*(\d{1,3})\s*[\.\):\-]")
    diagram_top = box[1]
    best_y = -1
    best_q = None
    for ln in ocr_lines:
        if ln.bbox[1] <= diagram_top + 25:
            m = q_re.match((ln.text or "").strip())
            if m and ln.bbox[1] > best_y:
                best_y = ln.bbox[1]
                best_q = int(m.group(1))
    return best_q if best_q is not None else fallback_qnum


def detect_and_extract_diagrams(
    page_image: np.ndarray,
    page_number: int,
    ocr_lines: List[Any],
    output_dir: str,
    sheet_id: int = 0,
    default_question_number: Optional[int] = None,
    known_tables: Optional[List[Any]] = None,
) -> List[DetectedDiagram]:
    """
    Detect non-prose academic diagrams/charts/flowcharts/circuits on a page image,
    rejecting ruled tables, notebook margin borders, and pure prose blocks.
    Preserves cropped original appearance and attaches structural metadata.
    """
    if page_image is None or page_image.size == 0:
        return []

    from layout.analyzer import is_region_a_table

    h, w = page_image.shape[:2]
    page_area = float(h * w)
    gray = cv2.cvtColor(page_image, cv2.COLOR_BGR2GRAY)

    # Edge + adaptive binary map
    bin_inv = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 10
    )
    cleaned = _suppress_page_rules_and_borders(bin_inv)

    # Mask out clear handwritten/printed prose lines (2+ words, horizontal aspect)
    prose_mask = np.zeros((h, w), dtype=np.uint8)
    for ln in ocr_lines:
        words = (getattr(ln, "text", "") if not isinstance(ln, dict) else ln.get("text", "")).strip().split()
        bbox = getattr(ln, "bbox", None) if not isinstance(ln, dict) else ln.get("bbox")
        conf = float(getattr(ln, "confidence", 0) if not isinstance(ln, dict) else ln.get("confidence", 0))
        if not bbox:
            continue
        lx1, ly1, lx2, ly2 = bbox
        lw, lh = lx2 - lx1, ly2 - ly1
        if len(words) >= 2 and lw > lh * 2.5 and conf >= 58.0:
            prose_mask[max(0, ly1) : min(h, ly2), max(0, lx1) : min(w, lx2)] = 255

    non_prose = cv2.bitwise_and(cleaned, cv2.bitwise_not(prose_mask))

    # Connect nearby structural diagram edges
    close_k = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11))
    connected = cv2.morphologyEx(non_prose, cv2.MORPH_CLOSE, close_k, iterations=1)
    contours, _ = cv2.findContours(connected, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    candidates = []
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        # Skip tiny marks/specks and full-page frames (>78% page area)
        if cw < max(55, int(w * 0.06)) or ch < max(45, int(h * 0.045)):
            continue
        if cw * ch > page_area * 0.78:
            continue
        candidates.append([x, y, x + cw, y + ch])

    merged_boxes = _merge_boxes(candidates, pad=28)

    os.makedirs(output_dir, exist_ok=True)
    detected: List[DetectedDiagram] = []

    for box in merged_boxes:
        x1, y1, x2, y2 = box
        bw, bh = x2 - x1, y2 - y1
        if bw < w * 0.11 or bh < h * 0.075 or (bw * bh) < page_area * 0.015:
            continue
        # Reject merged boxes that swallow almost the entire page (notebook border/prose)
        if (bw * bh) > page_area * 0.76:
            continue

        pad = 14
        cx1, cy1 = max(0, x1 - pad), max(0, y1 - pad)
        cx2, cy2 = min(w, x2 + pad), min(h, y2 + pad)

        crop_bgr = page_image[cy1:cy2, cx1:cx2]
        crop_bin = cleaned[cy1:cy2, cx1:cx2]
        raw_crop_bin = bin_inv[cy1:cy2, cx1:cx2]
        feats = _analyze_region_structure(crop_bgr, crop_bin, [cx1, cy1, cx2, cy2], ocr_lines)

        # Reject ruled tables (fixes table -> circuit_or_schematic misclassifications!)
        if is_region_a_table([cx1, cy1, cx2, cy2], crop_bgr, raw_crop_bin, feats, known_tables=known_tables):
            continue

        # Reject mostly prose handwriting blocks with negligible closed geometry
        is_prose_block = (
            feats["prose_lines"] >= 2
            and feats["prose_coverage"] > 0.35
            and feats["rect_count"] == 0
            and feats["circle_count"] == 0
        )
        # Require meaningful geometric diagram signal (eliminates stray text clusters)
        has_diagram_signal = (
            feats["rect_count"] >= 2
            or (feats["rect_count"] >= 1 and (feats["horiz_lines"] + feats["vert_lines"] + feats["diag_lines"]) >= 2)
            or feats["circle_count"] >= 1
            or (feats["poly_count"] >= 3 and feats["large_shapes"] >= 2)
            or (feats["vert_lines"] >= 2 and feats["horiz_lines"] >= 2 and feats["diag_lines"] >= 1)
        )

        if is_prose_block or not has_diagram_signal:
            continue

        # Score detection confidence (0.45..0.98)
        sig_score = (
            min(0.35, feats["rect_count"] * 0.12 + feats["circle_count"] * 0.12 + feats["poly_count"] * 0.08)
            + min(0.30, (feats["vert_lines"] + feats["diag_lines"]) * 0.05)
            + min(0.20, feats["colorful_ratio"] * 1.5)
            + 0.25
        )
        conf = round(min(0.98, max(0.45, sig_score)), 3)
        is_amb = conf < 0.60

        fname = f"sheet_{sheet_id}_p{page_number}_d{len(detected) + 1}.png"
        out_path = os.path.join(output_dir, fname)
        cv2.imwrite(out_path, crop_bgr)

        qnum = _associate_question_number([cx1, cy1, cx2, cy2], ocr_lines, default_question_number)
        detected.append(
            DetectedDiagram(
                page_number=page_number,
                bbox=[cx1, cy1, cx2, cy2],
                image_path=out_path,
                confidence=conf,
                diagram_type=_classify_diagram(feats),
                labels=feats["labels"],
                structural_features=feats,
                question_number=qnum,
                is_ambiguous=is_amb,
            )
        )

    return detected
