"""Universal per-page document ingestion classifier.

Classifies every uploaded PDF or image page into one of:
  - native_text      : digital PDF page with clean selectable text and no dominant scan
  - scanned_printed  : raster page / image with uniform high-contrast printed typography
  - handwritten      : raster page / image with cursive/variable ink stroke characteristics
  - mixed            : page combining selectable text AND significant embedded raster/scan content
  - blank            : empty or near-blank page (minimal foreground ink/text)

Pure OpenCV + PyMuPDF heuristics (fast <15 ms/page, zero cloud APIs, zero DB writes).
"""

import os
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
import pymupdf


class PageType(str, Enum):
    NATIVE_TEXT = "native_text"
    SCANNED_PRINTED = "scanned_printed"
    HANDWRITTEN = "handwritten"
    MIXED = "mixed"
    BLANK = "blank"


@dataclass
class PageClassification:
    page_number: int
    page_type: PageType
    confidence: float
    recommended_strategy: str
    width: int
    height: int
    embedded_char_count: int = 0
    embedded_image_coverage: float = 0.0
    foreground_density: float = 0.0
    stroke_color_ratio: float = 0.0
    baseline_variance: float = 0.0
    line_height_cv: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["page_type"] = self.page_type.value
        return d


def _measure_visual_signals(image_bgr: np.ndarray) -> Dict[str, float]:
    """Compute fast, subject-agnostic ink/layout signals distinguishing blank, printed, and handwritten."""
    if image_bgr is None or image_bgr.size == 0:
        return {
            "fg_density": 0.0,
            "blue_ink_ratio": 0.0,
            "line_height_cv": 0.0,
            "baseline_var": 0.0,
            "ruling_line_ratio": 0.0,
        }

    h, w = image_bgr.shape[:2]
    # Downscale for consistent <10 ms speed across resolutions
    max_dim = 900
    scale = min(1.0, max_dim / float(max(h, w)))
    small = cv2.resize(image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1.0 else image_bgr
    sh, sw = small.shape[:2]
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    # Foreground density via adaptive threshold (handles shadows/low-light photos)
    bin_inv = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12)
    fg_density = float(np.count_nonzero(bin_inv)) / max(float(sh * sw), 1.0)

    # Colored pen ink ratio (blue/purple/red/green ballpoint or gel pen vs neutral grayscale print)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    ink_pixels = (bin_inv > 0)
    total_ink = int(np.count_nonzero(ink_pixels))
    if total_ink > 0:
        sat_on_ink = hsv[:, :, 1][ink_pixels]
        val_on_ink = hsv[:, :, 2][ink_pixels]
        blue_ink_ratio = float(np.count_nonzero((sat_on_ink > 35) & (val_on_ink < 210))) / total_ink
    else:
        blue_ink_ratio = 0.0

    # Long horizontal notebook ruling-line detection
    horiz_k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, int(sw * 0.35)), 1))
    hlines = cv2.morphologyEx(bin_inv, cv2.MORPH_OPEN, horiz_k, iterations=1)
    ruling_line_ratio = float(np.count_nonzero(hlines)) / max(float(sw), 1.0)

    # Remove ruling lines before measuring text component regularity
    no_rules = cv2.bitwise_and(bin_inv, cv2.bitwise_not(cv2.dilate(hlines, np.ones((3, 3), np.uint8))))
    # Connect characters horizontally into rough line blobs
    k_word = cv2.getStructuringElement(cv2.MORPH_RECT, (max(10, int(sw * 0.02)), 3))
    merged = cv2.dilate(no_rules, k_word, iterations=1)
    cnts, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    heights = []
    centers_y = []
    for c in cnts:
        x, y, cw, ch = cv2.boundingRect(c)
        if ch < 5 or ch > sh * 0.20 or cw < 12:
            continue
        heights.append(float(ch))
        centers_y.append(float(y) + ch * 0.5)

    if len(heights) >= 4:
        med_h = float(np.median(heights))
        line_height_cv = float(np.std(heights) / max(med_h, 1e-6))
    else:
        line_height_cv = 0.0

    if len(centers_y) >= 4:
        # Rough variation in intra-line vertical alignment (normalized)
        cy_s = np.sort(np.asarray(centers_y))
        diffs = np.diff(cy_s)
        small_diffs = diffs[(diffs > 0.5) & (diffs < 18.0)]
        baseline_var = float(np.mean(small_diffs)) if small_diffs.size > 0 else 0.0
    else:
        baseline_var = 0.0

    return {
        "fg_density": round(fg_density, 5),
        "blue_ink_ratio": round(blue_ink_ratio, 4),
        "line_height_cv": round(line_height_cv, 4),
        "baseline_var": round(baseline_var, 4),
        "ruling_line_ratio": round(ruling_line_ratio, 3),
    }


def classify_image_page(image_bgr: np.ndarray, page_number: int = 1) -> PageClassification:
    """Classify a standalone BGR image (JPG/PNG/rendered scanned page)."""
    h, w = image_bgr.shape[:2] if image_bgr is not None and image_bgr.size else (0, 0)
    sig = _measure_visual_signals(image_bgr)

    # Blank page check
    if sig["fg_density"] < 0.004:
        return PageClassification(
            page_number=page_number,
            page_type=PageType.BLANK,
            confidence=0.95,
            recommended_strategy="skip",
            width=w,
            height=h,
            foreground_density=sig["fg_density"],
            stroke_color_ratio=sig["blue_ink_ratio"],
            baseline_variance=sig["baseline_var"],
            line_height_cv=sig["line_height_cv"],
        )

    # Handwriting score combines colored pen ink, ruling lines, height irregularity, and baseline wobble
    hw_score = 0.0
    if sig["blue_ink_ratio"] >= 0.14:
        hw_score += 0.42
    elif sig["blue_ink_ratio"] >= 0.06:
        hw_score += 0.22

    if sig["ruling_line_ratio"] >= 2.0:
        hw_score += 0.30
    elif sig["ruling_line_ratio"] >= 0.8:
        hw_score += 0.12

    if sig["line_height_cv"] >= 0.42:
        hw_score += 0.25
    elif sig["line_height_cv"] >= 0.28:
        hw_score += 0.12

    if sig["baseline_var"] >= 4.5:
        hw_score += 0.15

    if hw_score >= 0.42:
        return PageClassification(
            page_number=page_number,
            page_type=PageType.HANDWRITTEN,
            confidence=round(min(0.95, 0.55 + hw_score * 0.4), 3),
            recommended_strategy="ocr_handwritten",
            width=w,
            height=h,
            foreground_density=sig["fg_density"],
            stroke_color_ratio=sig["blue_ink_ratio"],
            baseline_variance=sig["baseline_var"],
            line_height_cv=sig["line_height_cv"],
        )

    return PageClassification(
        page_number=page_number,
        page_type=PageType.SCANNED_PRINTED,
        confidence=round(min(0.95, 0.60 + (1.0 - hw_score) * 0.35), 3),
        recommended_strategy="ocr_printed",
        width=w,
        height=h,
        foreground_density=sig["fg_density"],
        stroke_color_ratio=sig["blue_ink_ratio"],
        baseline_variance=sig["baseline_var"],
        line_height_cv=sig["line_height_cv"],
    )


def classify_pdf_page(
    page: pymupdf.Page,
    page_number: int = 1,
    rendered_bgr: Optional[np.ndarray] = None,
) -> PageClassification:
    """
    Classify a PyMuPDF page BEFORE running expensive OCR:
      - Embedded selectable text (>= 25 non-space chars) with minimal raster image -> native_text
      - Embedded selectable text AND substantial embedded raster image(s) -> mixed
      - Little/no embedded text -> inspect rendered raster as blank / handwritten / scanned_printed
    """
    embedded = (page.get_text("text") or "").strip()
    embedded_len = len(embedded)
    rect = page.rect
    page_area = max(float(rect.width * rect.height), 1.0)

    # Calculate coverage of embedded raster images on this PDF page
    img_area = 0.0
    try:
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            for r in page.get_image_rects(xref):
                img_area += max(0.0, float(r.width * r.height))
    except Exception:
        img_area = 0.0
    img_coverage = min(1.0, img_area / page_area)

    w = int(rendered_bgr.shape[1]) if rendered_bgr is not None else int(rect.width)
    h = int(rendered_bgr.shape[0]) if rendered_bgr is not None else int(rect.height)

    if embedded_len >= 25:
        if img_coverage >= 0.30:
            return PageClassification(
                page_number=page_number,
                page_type=PageType.MIXED,
                confidence=0.90,
                recommended_strategy="native_plus_visual",
                width=w,
                height=h,
                embedded_char_count=embedded_len,
                embedded_image_coverage=round(img_coverage, 3),
            )
        return PageClassification(
            page_number=page_number,
            page_type=PageType.NATIVE_TEXT,
            confidence=0.98,
            recommended_strategy="pdf_embedded",
            width=w,
            height=h,
            embedded_char_count=embedded_len,
            embedded_image_coverage=round(img_coverage, 3),
        )

    # No meaningful selectable text: fall back to visual classification
    if rendered_bgr is None:
        pix = page.get_pixmap(matrix=pymupdf.Matrix(1.0, 1.0), alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        rendered_bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR)

    cls_res = classify_image_page(rendered_bgr, page_number=page_number)
    cls_res.embedded_char_count = embedded_len
    cls_res.embedded_image_coverage = round(img_coverage, 3)
    return cls_res


def inspect_document_pages(file_path: str) -> List[PageClassification]:
    """Classify every page of a PDF or image file without running OCR."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in (".jpg", ".jpeg", ".png"):
        img = cv2.imread(file_path)
        if img is None:
            raise ValueError(f"Unable to read image file: {file_path}")
        return [classify_image_page(img, page_number=1)]

    if ext == ".pdf":
        doc = pymupdf.open(file_path)
        try:
            return [classify_pdf_page(pg, page_number=i) for i, pg in enumerate(doc, start=1)]
        finally:
            doc.close()

    if ext == ".docx":
        return [
            PageClassification(
                page_number=1,
                page_type=PageType.NATIVE_TEXT,
                confidence=1.0,
                recommended_strategy="docx_xml",
                width=0,
                height=0,
            )
        ]

    raise ValueError(f"Unsupported document format: {ext}")
