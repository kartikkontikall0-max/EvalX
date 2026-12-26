"""Universal, subject-agnostic document layout analyzer and table detector.

Identifies on any PDF page or image (zero hardcoded subjects or question names):
  - question_heading, subquestion
  - paragraph, list_item
  - table (structured row/column grid via PyMuPDF native tables or OpenCV line grids)
  - equation (math symbols, equality, complexity notation)
  - diagram, caption
  - header_footer, page_number, decoration

Preserves page coordinates, reading order, page number, confidence, and source metadata.
"""

import re
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import pymupdf

from ocr.parser import _match_explicit_q, _PLAIN_NUM_RE, _SUBQ_RE, _PARENT_SUBQ_RE


class LayoutBlockType(str, Enum):
    QUESTION_HEADING = "question_heading"
    SUBQUESTION = "subquestion"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE = "table"
    EQUATION = "equation"
    DIAGRAM = "diagram"
    CAPTION = "caption"
    HEADER_FOOTER = "header_footer"
    PAGE_NUMBER = "page_number"
    DECORATION = "decoration"


@dataclass
class LayoutBlock:
    block_type: LayoutBlockType
    page_number: int
    bbox: List[int]  # [x1, y1, x2, y2] in page image pixels
    text: str
    confidence: float
    reading_order: int
    source: str = "ocr"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["block_type"] = self.block_type.value
        return d


@dataclass
class DetectedTable:
    page_number: int
    bbox: List[int]  # [x1, y1, x2, y2] in pixel coordinates
    rows: List[List[str]]
    confidence: float
    source: str = "pymupdf_table"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


_CAPTION_RE = re.compile(
    r"(?i)^\s*(?:fig(?:ure)?\.?|diagram|chart|graph|table|scheme|plate)\s*(?:\d+[a-z]?|[ivx]+)?\s*[:\-–—\.]\s*\S+"
)
_PAGE_NUM_RE = re.compile(r"^\s*(?:page\s*)?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?\s*$", re.I)
_BULLET_RE = re.compile(r"^\s*(?:[•\-\*▪◦►]|\d+[\.\)])\s+\S+")
_EQUATION_RE = re.compile(
    r"(?:[A-Za-z0-9\)]\s*=\s*[A-Za-z0-9\(\-\+\*/\^])|\bO\s*\([^)]+\)|\b[a-z]\^[\d\{]|∑|∫|√|≤|≥|≠|≈|±|→"
)


def _box_iou_or_cover(box_a: List[int], box_b: List[int]) -> float:
    """Return fraction of box_a covered by box_b (useful for checking diagram-inside-table)."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    return float(inter) / float(area_a)


def extract_pdf_line_boxes(page: pymupdf.Page, scale_x: float, scale_y: float) -> List[Dict[str, Any]]:
    """
    Extract real line-level text + pixel bounding boxes from a native/mixed PDF page.
    Fixes the single giant [0, 0, w, h] OCRLine problem that left digital PDF diagrams unlinked!
    """
    out: List[Dict[str, Any]] = []
    try:
        raw = page.get_text("dict")
    except Exception:
        return out

    for block in raw.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for ln in block.get("lines", []):
            spans = ln.get("spans", [])
            txt = "".join(sp.get("text", "") for sp in spans).strip()
            if not txt:
                continue
            bx0, by0, bx1, by1 = ln.get("bbox", (0, 0, 0, 0))
            out.append(
                {
                    "text": txt,
                    "confidence": 100.0,
                    "bbox": [
                        int(round(bx0 * scale_x)),
                        int(round(by0 * scale_y)),
                        int(round(bx1 * scale_x)),
                        int(round(by1 * scale_y)),
                    ],
                    "uncertain": False,
                    "source": "pdf_embedded",
                }
            )
    out.sort(key=lambda it: (it["bbox"][1], it["bbox"][0]))
    return out


def detect_pdf_tables(page: pymupdf.Page, page_number: int, scale_x: float, scale_y: float) -> List[DetectedTable]:
    """Detect structured tables directly from a native PDF page using PyMuPDF find_tables()."""
    tables: List[DetectedTable] = []
    if not hasattr(page, "find_tables"):
        return tables
    try:
        finder = page.find_tables()
        for tbl in getattr(finder, "tables", []) or []:
            rows_raw = tbl.extract() or []
            if len(rows_raw) < 2:
                continue
            cols = max((len(r) for r in rows_raw), default=0)
            if cols < 2:
                continue
            bx0, by0, bx1, by1 = tbl.bbox
            clean_rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in rows_raw]
            tables.append(
                DetectedTable(
                    page_number=page_number,
                    bbox=[
                        int(round(bx0 * scale_x)),
                        int(round(by0 * scale_y)),
                        int(round(bx1 * scale_x)),
                        int(round(by1 * scale_y)),
                    ],
                    rows=clean_rows,
                    confidence=0.95,
                    source="pymupdf_table",
                )
            )
    except Exception:
        return tables
    return tables


def detect_image_tables(image_bgr: np.ndarray, page_number: int = 1) -> List[DetectedTable]:
    """
    Detect ruled rectangular tables on raster/scanned pages via intersecting horizontal
    and vertical grid lines (separating real tables from flowcharts/circuits/margins).
    """
    if image_bgr is None or image_bgr.size == 0:
        return []
    h, w = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    bin_inv = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 19, 10)

    # Extract long horizontal and vertical grid lines
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, int(w * 0.14)), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(32, int(h * 0.06))))
    hlines = cv2.morphologyEx(bin_inv, cv2.MORPH_OPEN, hk, iterations=1)
    vlines = cv2.morphologyEx(bin_inv, cv2.MORPH_OPEN, vk, iterations=1)

    # Intersections prove a genuine grid rather than isolated underline or notebook margin
    intersections = cv2.bitwise_and(
        cv2.dilate(hlines, np.ones((3, 3), np.uint8)),
        cv2.dilate(vlines, np.ones((3, 3), np.uint8)),
    )
    grid = cv2.bitwise_or(hlines, vlines)
    grid = cv2.dilate(grid, np.ones((5, 5), np.uint8), iterations=1)
    cnts, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    tables: List[DetectedTable] = []
    for c in cnts:
        x, y, cw, ch = cv2.boundingRect(c)
        if cw < w * 0.22 or ch < h * 0.06 or (cw * ch) > h * w * 0.85:
            continue
        # Must have a real grid of intersections (>= 6 corner intersections for >= 2x2 table)
        inter_crop = intersections[y : y + ch, x : x + cw]
        icnts, _ = cv2.findContours(inter_crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if len(icnts) < 6:
            continue

        # Count distinct horizontal rows and vertical column lines inside crop
        h_proj = np.count_nonzero(hlines[y : y + ch, x : x + cw], axis=1)
        v_proj = np.count_nonzero(vlines[y : y + ch, x : x + cw], axis=0)
        h_peaks = int(np.count_nonzero((h_proj[:-1] < cw * 0.45) & (h_proj[1:] >= cw * 0.45)))
        v_peaks = int(np.count_nonzero((v_proj[:-1] < ch * 0.45) & (v_proj[1:] >= ch * 0.45)))
        if h_peaks >= 3 and v_peaks >= 2:
            # Verify it is not a single ruled margin box spanning full page height
            if ch > h * 0.80 and v_peaks <= 2:
                continue
            tables.append(
                DetectedTable(
                    page_number=page_number,
                    bbox=[int(x), int(y), int(x + cw), int(y + ch)],
                    rows=[],  # Cell OCR populated separately if needed
                    confidence=round(min(0.92, 0.55 + 0.05 * min(len(icnts), 8)), 3),
                    source="cv_ruled_grid",
                )
            )
    return tables


def is_region_a_table(
    box: List[int],
    crop_bgr: np.ndarray,
    crop_bin: np.ndarray,
    feats: Dict[str, Any],
    known_tables: Optional[List[DetectedTable]] = None,
) -> bool:
    """
    Determine whether a visual candidate box is actually a ruled table rather than a
    diagram, flowchart, graph, or circuit schematic.
    """
    # 1. Overlap with an explicitly detected native/OpenCV table grid
    for tbl in known_tables or ():
        if _box_iou_or_cover(box, tbl.bbox) >= 0.45 or _box_iou_or_cover(tbl.bbox, box) >= 0.55:
            return True

    # 2. Geometric table test: strongly rectangular row/column text grid with
    #    minimal circles, minimal diagonal/arrow connectors, and regular spacing
    if crop_bgr is None or crop_bgr.size == 0 or crop_bin is None:
        return False
    ch, cw = crop_bin.shape[:2]
    if cw < 60 or ch < 40:
        return False

    circles = int(feats.get("circle_count", 0))
    diags = int(feats.get("diag_lines", 0))
    if circles >= 1 or diags >= 2:
        return False

    # Check horizontal row dividers + vertical dividers inside crop
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, int(cw * 0.55)), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(24, int(ch * 0.40))))
    hl = cv2.morphologyEx(crop_bin, cv2.MORPH_OPEN, hk, iterations=1)
    vl = cv2.morphologyEx(crop_bin, cv2.MORPH_OPEN, vk, iterations=1)

    h_proj = np.count_nonzero(hl, axis=1)
    v_proj = np.count_nonzero(vl, axis=0)
    h_bars = int(np.count_nonzero((h_proj[:-1] < cw * 0.50) & (h_proj[1:] >= cw * 0.50)))
    v_bars = int(np.count_nonzero((v_proj[:-1] < ch * 0.35) & (v_proj[1:] >= ch * 0.35)))

    # A ruled table has >= 3 full-width horizontal lines and either multiple rows/cols
    # (h_bars >= 4 or v_bars >= 4) OR text labels inside cells (avoiding rejecting pure
    # geometric 2x2 quadrant/gate diagrams with zero cell text).
    label_count = len(feats.get("labels") or [])
    if h_bars >= 3 and v_bars >= 2 and (h_bars >= 4 or v_bars >= 4 or label_count >= 2):
        return True
    if h_bars >= 3 and feats.get("rect_count", 0) == 0 and diags == 0 and circles == 0:
        return True
    return False


def classify_text_line_type(text: str, bbox: List[int], page_h: int) -> LayoutBlockType:
    """Classify a single reading-order line into its universal structural role."""
    s = (text or "").strip()
    if not s:
        return LayoutBlockType.DECORATION

    y1, y2 = bbox[1], bbox[3]
    if page_h > 0 and (y2 <= page_h * 0.065 or y1 >= page_h * 0.935) and _PAGE_NUM_RE.match(s):
        return LayoutBlockType.PAGE_NUMBER
    if _PAGE_NUM_RE.match(s) and len(s) <= 4:
        return LayoutBlockType.PAGE_NUMBER

    parsed_q = _match_explicit_q(s)
    if parsed_q:
        return LayoutBlockType.SUBQUESTION if parsed_q[1] else LayoutBlockType.QUESTION_HEADING

    if _PARENT_SUBQ_RE.match(s) or _SUBQ_RE.match(s):
        return LayoutBlockType.SUBQUESTION

    if _CAPTION_RE.match(s):
        return LayoutBlockType.CAPTION

    if _BULLET_RE.match(s):
        return LayoutBlockType.LIST_ITEM

    if _EQUATION_RE.search(s) and len(s.split()) <= 16:
        return LayoutBlockType.EQUATION

    if page_h > 0 and (y2 <= page_h * 0.05 or y1 >= page_h * 0.95) and len(s) <= 80:
        return LayoutBlockType.HEADER_FOOTER

    return LayoutBlockType.PARAGRAPH


def analyze_page_layout(
    page_number: int,
    page_width: int,
    page_height: int,
    lines: List[Any],
    tables: Optional[List[DetectedTable]] = None,
    diagrams: Optional[List[Any]] = None,
) -> List[LayoutBlock]:
    """Build an ordered list of universal LayoutBlock objects for a single page."""
    blocks: List[LayoutBlock] = []
    tables = tables or []
    diagrams = diagrams or []

    # 1. Text-derived layout blocks (skip lines lying completely inside a detected table)
    for ln in lines or ():
        txt = getattr(ln, "text", None) if not isinstance(ln, dict) else ln.get("text")
        bbox = getattr(ln, "bbox", None) if not isinstance(ln, dict) else ln.get("bbox")
        conf = getattr(ln, "confidence", 0.0) if not isinstance(ln, dict) else ln.get("confidence", 0.0)
        src = getattr(ln, "source", "ocr") if not isinstance(ln, dict) else ln.get("source", "ocr")
        if not txt or not bbox:
            continue
        if any(_box_iou_or_cover(bbox, t.bbox) >= 0.70 for t in tables):
            continue
        btype = classify_text_line_type(txt, bbox, page_height)
        blocks.append(
            LayoutBlock(
                block_type=btype,
                page_number=page_number,
                bbox=list(bbox),
                text=txt.strip(),
                confidence=round(float(conf) / 100.0 if float(conf) > 1.0 else float(conf), 3),
                reading_order=0,
                source=src,
            )
        )

    # 2. Table blocks
    for tbl in tables:
        flat = "\n".join(" | ".join(r) for r in tbl.rows) if tbl.rows else ""
        blocks.append(
            LayoutBlock(
                block_type=LayoutBlockType.TABLE,
                page_number=page_number,
                bbox=list(tbl.bbox),
                text=flat,
                confidence=tbl.confidence,
                reading_order=0,
                source=tbl.source,
                metadata={"row_count": len(tbl.rows), "rows": tbl.rows},
            )
        )

    # 3. Diagram blocks
    for diag in diagrams:
        d_bbox = list(getattr(diag, "bbox", [0, 0, 0, 0]))
        d_labels = getattr(diag, "labels", []) or []
        d_caption = getattr(diag, "caption", "") or ""
        blocks.append(
            LayoutBlock(
                block_type=LayoutBlockType.DIAGRAM,
                page_number=page_number,
                bbox=d_bbox,
                text=(d_caption or " ".join(str(x) for x in d_labels)).strip(),
                confidence=float(getattr(diag, "confidence", 0.0)),
                reading_order=0,
                source="diagram_detector",
                metadata={
                    "diagram_type": getattr(diag, "diagram_type", "labelled_illustration"),
                    "caption": d_caption,
                    "association_status": getattr(diag, "association_status", "unlinked"),
                    "question_number": getattr(diag, "question_number", None),
                },
            )
        )

    # Sort into reading order (top-to-bottom, left-to-right) and assign indices
    blocks.sort(key=lambda b: (b.bbox[1], b.bbox[0]))
    for idx, b in enumerate(blocks, start=1):
        b.reading_order = idx
    return blocks
