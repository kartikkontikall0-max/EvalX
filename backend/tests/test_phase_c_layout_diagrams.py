import os
import sys
import tempfile
from dataclasses import dataclass, field
from typing import List

import cv2
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from diagrams import detect_and_extract_diagrams
from layout import (
    LayoutBlockType,
    analyze_page_layout,
    detect_image_tables,
    link_diagrams_to_questions,
)
from ocr import extract_document


@dataclass
class _Line:
    text: str
    bbox: List[int]
    confidence: float = 95.0
    source: str = "ocr"


@dataclass
class _Diag:
    page_number: int
    bbox: List[int]
    labels: List[str] = field(default_factory=list)
    caption: str = ""
    question_number: int = None
    association_status: str = "unlinked"
    association_confidence: float = 0.0
    association_reason: str = ""


def test_layout_analyzer_classifies_all_universal_block_types():
    lines = [
        _Line("1", [540, 20, 560, 40]),
        _Line("Q1. Explain thermodynamics laws.", [40, 100, 450, 130]),
        _Line("Q1(a). Define entropy.", [50, 150, 320, 178]),
        _Line("• Heat flows spontaneously from hot to cold.", [60, 200, 520, 228]),
        _Line("dS = dQ / T", [60, 250, 260, 280]),
        _Line("Figure 1: Carnot heat engine cycle.", [60, 520, 420, 545]),
        _Line("Entropy measures thermal disorder in isolated systems.", [60, 570, 560, 598]),
    ]
    blocks = analyze_page_layout(1, 1000, 1400, lines)
    types = [b.block_type for b in blocks]
    assert LayoutBlockType.PAGE_NUMBER in types
    assert LayoutBlockType.QUESTION_HEADING in types
    assert LayoutBlockType.SUBQUESTION in types
    assert LayoutBlockType.LIST_ITEM in types
    assert LayoutBlockType.EQUATION in types
    assert LayoutBlockType.CAPTION in types
    assert LayoutBlockType.PARAGRAPH in types
    assert [b.reading_order for b in blocks] == list(range(1, len(blocks) + 1))


def test_ruled_table_not_classified_as_diagram():
    # Draw a crisp 4x3 ruled table (Economics GDP table)
    canvas = np.full((700, 900, 3), 255, dtype=np.uint8)
    xs = [80, 320, 560, 800]
    ys = [120, 200, 280, 360, 440]
    for y in ys:
        cv2.line(canvas, (xs[0], y), (xs[-1], y), (0, 0, 0), 2)
    for x in xs:
        cv2.line(canvas, (x, ys[0]), (x, ys[-1]), (0, 0, 0), 2)
    rows = [
        ["Year", "GDP", "CPI"],
        ["2022", "6.8%", "5.4%"],
        ["2023", "7.1%", "4.8%"],
        ["2024", "6.9%", "4.2%"],
    ]
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cv2.putText(canvas, val, (xs[ci] + 20, ys[ri] + 50), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 0), 2)

    tables = detect_image_tables(canvas, page_number=1)
    assert len(tables) >= 1

    with tempfile.TemporaryDirectory() as tmp:
        diags = detect_and_extract_diagrams(canvas, 1, [], tmp, sheet_id=1, known_tables=tables)
        assert len(diags) == 0, f"Ruled table must NOT be classified as a diagram! Got: {diags}"


def test_pdf_native_table_extracted_and_excluded_from_diagrams():
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "econ_table.pdf")
        styles = getSampleStyleSheet()
        tbl = Table([
            ["Metric", "2022", "2023", "2024"],
            ["GDP Growth", "6.8%", "7.1%", "6.9%"],
            ["Inflation", "5.4%", "4.8%", "4.2%"],
            ["Exports", "12.1%", "11.4%", "13.0%"],
        ])
        tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ]))
        SimpleDocTemplate(pdf_path, pagesize=A4).build([
            Paragraph("Q1. Compare macroeconomic trends shown in the table below. (5 Marks)", styles["Normal"]),
            tbl,
        ])
        doc = extract_document(pdf_path)
        pg = doc["pages"][0]
        # Native line-level boxes extracted (NOT a single [0,0,w,h] box!)
        assert len(pg.lines) >= 2
        assert len(pg.tables) >= 1
        diags = detect_and_extract_diagrams(pg.preprocessed_image, 1, pg.lines, tmp, sheet_id=2, known_tables=pg.tables)
        assert len(diags) == 0


def test_diagram_free_ruled_handwritten_sheet_zero_false_positives():
    p = os.path.join(BACKEND_DIR, "uploads", "answer_sheets", "1_17_5_cce21284c2e4_OCR_Test_Handwritten_Answer_Sheet.png")
    if not os.path.exists(p):
        return
    doc = extract_document(p)
    pg = doc["pages"][0]
    with tempfile.TemporaryDirectory() as tmp:
        diags = detect_and_extract_diagrams(pg.preprocessed_image, 1, pg.lines, tmp, sheet_id=24)
        assert len(diags) == 0, f"Expected 0 false-positive diagrams on diagram-free sheet, got {len(diags)}"


def test_multi_diagram_cross_page_caption_and_ambiguous_linking():
    questions = [
        {"question_number": 1, "question_text": "Explain photosynthesis in plants", "model_answer": "Chlorophyll light reaction in chloroplast"},
        {"question_number": 2, "question_text": "Explain electric circuit Ohm law", "model_answer": "Resistor battery voltage current loop"},
    ]
    lines_by_page = {
        1: [
            _Line("Q1. Explain photosynthesis in plants.", [40, 80, 500, 110]),
            _Line("Figure 1: Chloroplast light absorption.", [80, 460, 460, 485]),
        ],
        2: [
            _Line("Figure 2: Leaf chloroplast diagram continued.", [80, 380, 500, 405]),
            _Line("Q2. Explain electric circuit Ohm law.", [40, 620, 520, 650]),
            _Line("Figure 3: Series resistor circuit.", [80, 960, 460, 985]),
        ],
    }
    diagrams_by_page = {
        1: [
            _Diag(1, [80, 180, 420, 440], labels=["Chlorophyll", "Sun"]),
            _Diag(1, [500, 180, 820, 440], labels=["Thylakoid"]),
        ],
        2: [
            # At top of page 2 BEFORE Q2 heading -> inherits Q1 via cross-page continuation!
            _Diag(2, [80, 110, 440, 360], labels=["Chloroplast"]),
            _Diag(2, [80, 700, 450, 940], labels=["Resistor", "Battery"]),
        ],
    }
    summary = link_diagrams_to_questions(diagrams_by_page, lines_by_page, questions, {1: 1200, 2: 1200})
    assert summary["linked"] == 4
    assert summary["ambiguous"] == 0
    assert summary["unlinked"] == 0
    assert diagrams_by_page[1][0].question_number == 1
    assert diagrams_by_page[1][1].question_number == 1  # Multiple diagrams in Q1!
    assert diagrams_by_page[1][0].caption == "Figure 1: Chloroplast light absorption."
    assert diagrams_by_page[2][0].question_number == 1  # Cross-page continuation!
    assert diagrams_by_page[2][1].question_number == 2

    # Ambiguous case: diagram appears BEFORE heading with no preceding question or clear caption match
    amb_diag = _Diag(1, [80, 80, 400, 300], labels=[])
    amb_sum = link_diagrams_to_questions(
        {1: [amb_diag]},
        {1: [_Line("Q1. Explain cell division.", [40, 360, 420, 390])]},
        questions,
        {1: 1200},
    )
    assert amb_sum["ambiguous"] == 1
    assert amb_diag.association_status == "ambiguous"
    assert amb_diag.question_number is None


def test_conflicting_caption_flagged_ambiguous():
    questions = [
        {"question_number": 1, "question_text": "Explain photosynthesis in plants", "model_answer": "Chlorophyll chloroplast"},
        {"question_number": 2, "question_text": "Explain electric circuit Ohm law", "model_answer": "Resistor battery voltage current"},
    ]
    d = _Diag(1, [80, 180, 450, 420], labels=["Resistor", "Battery", "Voltage", "Current"])
    summary = link_diagrams_to_questions(
        {1: [d]},
        {1: [_Line("Q1. Explain photosynthesis in plants.", [40, 80, 500, 110])]},
        questions,
        {1: 1200},
    )
    assert summary["ambiguous"] == 1
    assert d.association_status == "ambiguous"
