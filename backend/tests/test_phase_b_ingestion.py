import os
import sys
import tempfile
import cv2
import numpy as np
import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ingestion import PageType, classify_image_page, classify_pdf_page, inspect_document_pages
from ocr import extract_document
from ocr import engine as ocr_engine


def test_classify_blank_printed_and_handwritten_images():
    # Blank page
    blank = np.full((600, 450, 3), 255, dtype=np.uint8)
    res_b = classify_image_page(blank, page_number=1)
    assert res_b.page_type == PageType.BLANK
    assert res_b.recommended_strategy == "skip"

    # Scanned printed (dark grayscale text on white unruled background)
    printed = np.full((600, 800, 3), 255, dtype=np.uint8)
    for i in range(6):
        cv2.putText(printed, f"Printed line number {i + 1} with uniform spacing.",
                    (40, 80 + i * 50), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 20, 20), 2)
    res_p = classify_image_page(printed, page_number=1)
    assert res_p.page_type == PageType.SCANNED_PRINTED

    # Handwritten (blue ink on ruled notebook lines)
    hw = np.full((700, 800, 3), 250, dtype=np.uint8)
    for y in range(60, 660, 60):
        cv2.line(hw, (20, y), (780, y), (205, 220, 240), 2)
    for i in range(6):
        cv2.putText(hw, f"Handwritten note line {i + 1}",
                    (45, 95 + i * 60), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 0.85, (150, 45, 20), 2)
    res_h = classify_image_page(hw, page_number=1)
    assert res_h.page_type == PageType.HANDWRITTEN


def test_native_pdf_never_triggers_ocr(monkeypatch):
    calls = []

    def _fail_if_ocr_called(*args, **kwargs):
        calls.append(1)
        raise AssertionError("OCR MUST NOT be invoked on a native selectable-text PDF page!")

    monkeypatch.setattr(ocr_engine, "ocr_image_array", _fail_if_ocr_called)

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "native_only.pdf")
        styles = getSampleStyleSheet()
        SimpleDocTemplate(pdf_path, pagesize=A4).build([
            Paragraph("Q1. Explain conservation of energy with two examples. (5 Marks)", styles["Normal"]),
            Paragraph("Energy can neither be created nor destroyed; it transforms between forms.", styles["Normal"]),
        ])

        cls_list = inspect_document_pages(pdf_path)
        assert len(cls_list) == 1
        assert cls_list[0].page_type == PageType.NATIVE_TEXT

        doc = extract_document(pdf_path)
        assert doc["methods"] == ["pdf_embedded"]
        assert doc["pages"][0].page_type == PageType.NATIVE_TEXT
        assert len(calls) == 0


def test_mixed_and_blank_pdf_classification():
    with tempfile.TemporaryDirectory() as tmpdir:
        img_path = os.path.join(tmpdir, "big_img.png")
        big_img = np.full((600, 600, 3), 240, dtype=np.uint8)
        cv2.rectangle(big_img, (50, 50), (550, 550), (10, 10, 180), 4)
        cv2.imwrite(img_path, big_img)

        pdf_path = os.path.join(tmpdir, "mixed_and_blank.pdf")
        d = pymupdf.open()
        # Page 1: native text + large embedded raster image -> MIXED
        p1 = d.new_page(width=600, height=800)
        p1.insert_text((40, 40), "Q1. Observe the diagram below and explain the components clearly. (5 Marks)")
        p1.insert_image(pymupdf.Rect(40, 80, 560, 720), filename=img_path)
        # Page 2: completely blank -> BLANK
        d.new_page(width=600, height=800)
        d.save(pdf_path)
        d.close()

        cls_list = inspect_document_pages(pdf_path)
        assert cls_list[0].page_type == PageType.MIXED
        assert cls_list[1].page_type == PageType.BLANK

        extracted = extract_document(pdf_path)
        assert extracted["pages"][0].page_type == PageType.MIXED
        assert extracted["pages"][0].method == "pdf_embedded"
        assert extracted["pages"][1].page_type == PageType.BLANK
        assert extracted["pages"][1].method == "blank_skip"


def test_active_offline_en_ppocrv5_model_loaded():
    label = ocr_engine.get_active_rec_label()
    assert label == "en_ppocrv5", f"Expected en_ppocrv5 active, got {label}"
