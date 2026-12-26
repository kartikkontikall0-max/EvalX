import os
import re
import cv2
import numpy as np
import pytest

from ocr import (
    extract_document,
    extract_numbered_items,
    extract_max_marks_and_criteria,
    segment_student_answers,
    preprocess_page_image,
)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _levenshtein(a, b):
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
        prev = curr
    return prev[-1]


def _cer_wer(ref: str, hyp: str):
    rn = re.sub(r"\s+", " ", ref.strip())
    hn = re.sub(r"\s+", " ", hyp.strip())
    cer = _levenshtein(rn, hn) / max(len(rn), 1)
    wer = _levenshtein(rn.split(), hn.split()) / max(len(rn.split()), 1)
    return cer, wer


def test_handwriting_test_image_ocr_quality():
    gt = (
        "One Page Handwriting Handwriting is a very important skill in a student's life. "
        "It reflects our personality and makes our work look neat and beautiful. "
        "Good Handwriting helps teachers, parents, and friends to understand our thoughts clearly. "
        "Writing one full page daily in a neat and clean manner is a very good habit. "
        "It improves our writing speed and also develops confidence in us. "
        "One page handwriting practice helps us to reduce spelling mistakes and improve grammar. "
        "When we write a page every day, our concentration and memory power also increase. "
        "It is a simple but very effective way to learn discipline and patience. "
        "Students who write with neat handwriting always create a good impression in exams and competitions."
    )
    res = extract_document(os.path.join(BACKEND_DIR, "handwriting_test.png"))
    cer, wer = _cer_wer(gt, res["full_text"])
    print(f"\n[OCR handwriting_test.png] conf={res['average_confidence']} CER={cer*100:.1f}% WER={wer*100:.1f}%")
    assert res["average_confidence"] >= 80.0
    assert cer <= 0.12
    assert wer <= 0.35


def test_synthetic_handwritten_answer_sheet_ocr():
    """Verify OCR & segmentation on a synthetic multi-line student answer sheet image."""
    import tempfile
    lines = [
        "10) Write a short note on Distributed system.",
        "Sol: Distributed systems are computing architectures where multiple",
        "independent nodes work together over a network.",
        "It improves performance, reliability, scalability & resource sharing.",
        "Key Characteristics:",
        "1. Geographical Distribution: Nodes are spread across physical locations.",
        "2. Resource Sharing: Nodes share CPU, storage and data.",
        "3. Concurrency: Multiple nodes perform tasks simultaneously.",
        "4. Scalability: Easy to add more nodes to the system.",
        "5. Fault Tolerance: Replication handles node failure gracefully.",
        "6. Transparency: Complexity is hidden from end users.",
    ]
    canvas = np.full((1280, 1100, 3), 250, dtype=np.uint8)
    for y in range(80, 1200, 75):
        cv2.line(canvas, (30, y), (1070, y), (205, 220, 240), 2)
    y_pos = 120
    for ln in lines:
        cv2.putText(canvas, ln, (50, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.78, (25, 45, 130), 2)
        y_pos += 85

    with tempfile.TemporaryDirectory() as tmpdir:
        img_path = os.path.join(tmpdir, "synthetic_student_sheet.jpg")
        cv2.imwrite(img_path, canvas)
        res = extract_document(img_path)

    gt = " ".join(lines)
    cer, wer = _cer_wer(gt, res["full_text"])
    print(f"\n[OCR synthetic sheet] conf={res['average_confidence']} CER={cer*100:.1f}% WER={wer*100:.1f}% flags={len(res['flagged_regions'])}")
    assert "distributed" in res["full_text"].lower() or "system" in res["full_text"].lower()
    assert cer <= 0.35

    mapped = segment_student_answers(
        res["pages"],
        [{"id": 100, "section": "A", "question_number": 10, "question_text": "Write a short note on Distributed Systems"}],
    )
    assert len(mapped) == 1
    assert mapped[0]["question"]["id"] == 100
    ans_lower = mapped[0]["answer_text"].lower()
    assert any(tok in ans_lower for tok in ("resource", "geograph", "concurrency", "fault", "hidden", "nodes"))


def test_rotated_and_ruled_synthetic_ocr():
    # Create synthetic printed/math text on ruled lines rotated 90 degrees
    canvas = np.full((900, 1200, 3), 248, dtype=np.uint8)
    for y in range(100, 820, 60):
        cv2.line(canvas, (40, y), (1160, y), (195, 205, 225), 2)
    cv2.putText(canvas, "Q1. Binary search has complexity O(log n).", (60, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (25, 25, 45), 2)
    cv2.putText(canvas, "Answer: E = m * c^2 and 2x + 3 = 11.", (60, 270), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (25, 25, 45), 2)

    rotated = cv2.rotate(canvas, cv2.ROTATE_90_COUNTERCLOCKWISE)
    pre, meta = preprocess_page_image(rotated, remove_ruling_lines=True)
    # After preprocessing, aspect should return near landscape or upright
    from ocr.engine import ocr_image_array

    res = ocr_image_array(rotated, page_number=1)
    txt = res.text.lower()
    print(f"\n[OCR rotated+ruled] rot={res.rotation_applied} text={res.text!r}")
    assert "binary" in txt or "search" in txt
    assert "o(log" in txt or "complexity" in txt


def _write_synthetic_pdf(path: str, lines_list):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph
    from reportlab.lib.styles import getSampleStyleSheet
    styles = getSampleStyleSheet()
    story = [Paragraph(ln, styles["Normal"]) for ln in lines_list]
    SimpleDocTemplate(path, pagesize=A4).build(story)


def test_question_paper_and_model_answer_parsing():
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        ds_qp_path = os.path.join(tmpdir, "ds_qp.pdf")
        ds_ma_path = os.path.join(tmpdir, "ds_ma.pdf")
        _write_synthetic_pdf(ds_qp_path, [
            "QUESTION PAPER - Distributed Systems",
            "Q10. Write a short note on Distributed Systems. Explain its key characteristics.",
            "Maximum Marks: 10",
            "Suggested marking scheme:",
            "• Definition and introduction - 2 marks",
            "• Key characteristics (any four to six) - 6 marks",
            "• Clarity and relevant conclusion - 2 marks",
        ])
        _write_synthetic_pdf(ds_ma_path, [
            "MODEL ANSWER PAPER - Distributed Systems",
            "Q10. Write a short note on Distributed Systems. Explain its key characteristics.",
            "Maximum Marks: 10",
            "1. Geographical Distribution: nodes communicate via LAN/internet.",
            "2. Resource Sharing: nodes share CPU, storage, and data.",
            "3. Concurrency: parallel task execution.",
            "4. Scalability: expand by adding nodes.",
            "5. Fault Tolerance: continue operating on node failures.",
            "6. Transparency: hide internal complexity from users.",
        ])

        ds_qp = extract_document(ds_qp_path)
        ds_ma = extract_document(ds_ma_path)

        qi = extract_numbered_items(ds_qp["full_text"])
        mi = extract_numbered_items(ds_ma["full_text"])
        assert len(qi) == 1 and qi[0]["question_number"] == 10
        assert len(mi) == 1 and mi[0]["question_number"] == 10
        assert "transparency" in mi[0]["text"].lower()
        assert "fault tolerance" in mi[0]["text"].lower()

        max_marks, criteria = extract_max_marks_and_criteria(qi[0]["text"], qi[0]["section"])
        assert max_marks == 10.0
        assert len(criteria["rubric_points"]) >= 3

        # Multi-question 19-item synthetic paper
        q19_path = os.path.join(tmpdir, "multi_qp.pdf")
        a19_path = os.path.join(tmpdir, "multi_ma.pdf")
        _write_synthetic_pdf(q19_path, [f"Q{i}. Explain topic {i} in detail. (5 Marks)" for i in range(1, 20)])
        _write_synthetic_pdf(a19_path, [f"Q{i}. Model answer covering core concepts for topic {i}." for i in range(1, 20)])
        bqi = extract_numbered_items(extract_document(q19_path)["full_text"])
        bmi = extract_numbered_items(extract_document(a19_path)["full_text"])
        assert len(bqi) == 19
        assert len(bmi) == 19


def test_handwriting_no_cls_crop_flip_and_edge_clipping():
    """Guard against crop-level 180-deg flips (use_cls=True) and right-edge clipping."""
    from ocr.engine import _get_rapid_ocr

    eng = _get_rapid_ocr()
    assert eng.use_cls is False, "Crop-level 180-deg classifier flips handwritten words upside-down!"

    # Clipping-prone words & math expressions on ruled paper
    canvas = np.full((520, 900, 3), 252, dtype=np.uint8)
    for y in range(70, 480, 70):
        cv2.line(canvas, (20, y), (880, y), (200, 215, 235), 2)
    lines = [
        "Q1. AFTER processing, BEFORE storing:",
        "Data flows BETWEEN nodes THROUGH HDFS",
        "WITHOUT losing checkpoint metadata.",
        "E = mc^2, subnet 192.168.1.0/24",
    ]
    for i, s in enumerate(lines):
        cv2.putText(canvas, s, (40, 120 + i * 70), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (25, 40, 120), 2)

    from ocr.engine import ocr_image_array

    res = ocr_image_array(canvas, page_number=1)
    low = res.text.lower()
    for word in ("after", "before", "between", "through", "without", "checkpoint", "192.168.1.0/24"):
        assert word in low, f"Missing/clipped '{word}' in OCR text: {res.text!r}"

    # Real smartphone handwritten photo regression check (if present locally)
    real_photo = os.path.join(
        BACKEND_DIR, "uploads", "answer_sheets", "9_21_7_WhatsApp_Image_2026-10-08_at_20.42.36.jpeg"
    )
    if os.path.exists(real_photo):
        r = extract_document(real_photo)
        rt = r["full_text"].lower()
        assert "srnoedw" not in rt and "h003" not in rt, f"180-deg crop flip regressed: {r['full_text']!r}"
        assert "it improves" in rt and "easy to scale" in rt
