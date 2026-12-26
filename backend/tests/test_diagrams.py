import os
import tempfile
import cv2
import numpy as np

from ocr.engine import OCRLine
from diagrams import detect_and_extract_diagrams, evaluate_diagram

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _draw_flowchart_image():
    """Create a realistic synthetic answer sheet page containing prose + labelled flowchart."""
    img = np.full((1200, 900, 3), 252, dtype=np.uint8)
    # Top prose for Q1
    cv2.putText(img, "Q1. Draw and explain CPU architecture.", (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (20, 20, 20), 2)
    cv2.putText(img, "The CPU processes instructions using ALU and Control Unit.", (40, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 30, 30), 2)

    # Diagram: 3 connected boxes (Input -> CPU/ALU -> Output)
    cv2.rectangle(img, (80, 260), (260, 380), (15, 15, 15), 3)
    cv2.putText(img, "INPUT", (125, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (15, 15, 15), 2)

    cv2.arrowedLine(img, (260, 320), (350, 320), (15, 15, 15), 3, tipLength=0.25)

    cv2.rectangle(img, (350, 230), (580, 410), (15, 15, 15), 3)
    cv2.putText(img, "CPU", (435, 290), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (15, 15, 15), 2)
    cv2.putText(img, "ALU", (435, 360), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (15, 15, 15), 2)

    cv2.arrowedLine(img, (580, 320), (670, 320), (15, 15, 15), 3, tipLength=0.25)

    cv2.rectangle(img, (670, 260), (840, 380), (15, 15, 15), 3)
    cv2.putText(img, "OUTPUT", (695, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (15, 15, 15), 2)

    # Memory box below CPU
    cv2.arrowedLine(img, (465, 410), (465, 500), (15, 15, 15), 3, tipLength=0.25)
    cv2.rectangle(img, (370, 500), (560, 610), (15, 15, 15), 3)
    cv2.putText(img, "MEMORY", (405, 565), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (15, 15, 15), 2)

    ocr_lines = [
        OCRLine(text="Q1. Draw and explain CPU architecture.", confidence=95.0, bbox=[40, 35, 620, 75]),
        OCRLine(text="The CPU processes instructions using ALU and Control Unit.", confidence=92.0, bbox=[40, 88, 760, 125]),
        OCRLine(text="INPUT", confidence=90.0, bbox=[120, 300, 220, 340]),
        OCRLine(text="CPU", confidence=91.0, bbox=[430, 265, 500, 300]),
        OCRLine(text="ALU", confidence=90.0, bbox=[430, 335, 500, 370]),
        OCRLine(text="OUTPUT", confidence=89.0, bbox=[690, 300, 815, 340]),
        OCRLine(text="MEMORY", confidence=90.0, bbox=[400, 535, 530, 575]),
    ]
    return img, ocr_lines


def test_diagram_detection_and_evaluation_on_flowchart():
    img, ocr_lines = _draw_flowchart_image()
    with tempfile.TemporaryDirectory() as tmpdir:
        diags = detect_and_extract_diagrams(img, page_number=1, ocr_lines=ocr_lines, output_dir=tmpdir, sheet_id=99)
        assert len(diags) >= 1
        d = diags[0]
        assert os.path.isfile(d.image_path)
        assert d.question_number == 1
        assert d.confidence >= 0.55
        assert any("CPU" in lb or "ALU" in lb or "MEMORY" in lb for lb in d.labels)

        ev = evaluate_diagram(
            {"image_path": d.image_path, "labels": d.labels, "diagram_type": d.diagram_type, "structural_features": d.structural_features},
            question_text="Draw and explain the architecture of a computer (CPU, ALU, Memory, Input, Output).",
            model_answer="CPU contains ALU and Control Unit connected to Memory, Input, and Output.",
            max_diagram_marks=5.0,
        )
        print(f"\n[Diagram eval] type={ev['diagram_type']} relevant={ev['is_relevant']} marks={ev['suggested_marks']}/5.0 correct={ev['correct_elements']}")
        assert ev["is_relevant"] is True
        assert ev["suggested_marks"] >= 2.5


def test_diagram_detector_rejects_pure_handwritten_prose():
    img = cv2.imread(os.path.join(BACKEND_DIR, "handwriting_test.png"))
    from ocr.engine import ocr_image_array

    ocr_res = ocr_image_array(img, page_number=1)
    with tempfile.TemporaryDirectory() as tmpdir:
        diags = detect_and_extract_diagrams(ocr_res.preprocessed_image, 1, ocr_res.lines, tmpdir, sheet_id=1)
        print(f"\n[Prose-only handwriting_test.png] false-positive diagrams={len(diags)}")
        assert len(diags) == 0


def test_diagram_detector_extracts_synthetic_drawing():
    """Verify diagram extraction detects labeled geometric block drawings cleanly."""
    img = np.full((900, 1200, 3), 252, dtype=np.uint8)
    cv2.rectangle(img, (120, 220), (380, 400), (15, 15, 15), 4)
    cv2.putText(img, "Encoder", (175, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (15, 15, 15), 2)
    cv2.arrowedLine(img, (380, 310), (540, 310), (15, 15, 15), 4, tipLength=0.25)
    cv2.circle(img, (650, 310), 105, (15, 15, 15), 4)
    cv2.putText(img, "Latent", (590, 320), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (15, 15, 15), 2)
    cv2.arrowedLine(img, (755, 310), (880, 310), (15, 15, 15), 4, tipLength=0.25)
    cv2.rectangle(img, (880, 220), (1120, 400), (15, 15, 15), 4)
    cv2.putText(img, "Decoder", (930, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (15, 15, 15), 2)
    with tempfile.TemporaryDirectory() as tmpdir:
        diags = detect_and_extract_diagrams(img, 1, [], tmpdir, sheet_id=2)
        print(f"\n[Synthetic block drawing] detected={len(diags)}")
        assert len(diags) >= 1


def test_multiple_diagrams_single_answer():
    img = np.full((1200, 900, 3), 252, dtype=np.uint8)
    cv2.putText(img, "Q2. Draw two logic gates.", (40, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    # Diagram 1 top
    cv2.rectangle(img, (80, 140), (300, 340), (10, 10, 10), 3)
    cv2.circle(img, (190, 240), 50, (10, 10, 10), 3)
    # Diagram 2 bottom (well separated > 200px)
    cv2.rectangle(img, (80, 620), (320, 840), (10, 10, 10), 3)
    cv2.line(img, (80, 730), (320, 730), (10, 10, 10), 3)
    cv2.line(img, (200, 620), (200, 840), (10, 10, 10), 3)

    ocr_lines = [OCRLine(text="Q2. Draw two logic gates.", confidence=95.0, bbox=[40, 25, 420, 60])]
    with tempfile.TemporaryDirectory() as tmpdir:
        diags = detect_and_extract_diagrams(img, 1, ocr_lines, tmpdir, sheet_id=3)
        print(f"\n[Multi-diagram] count={len(diags)} qnums={[d.question_number for d in diags]}")
        assert len(diags) == 2
        assert all(d.question_number == 2 for d in diags)
