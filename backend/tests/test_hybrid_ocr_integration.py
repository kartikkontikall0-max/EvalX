import io
import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from config import Config
from ocr import extract_document, hybrid_assets_available, segment_student_answers
from ocr.engine import OCRLine, OCRPageResult, ocr_image_hybrid_regions
from ocr.qwen_client import detect_repetition_loop
from ocr.reconciler import (
    build_fast_printed_record,
    build_loop_fallback_record,
    reconcile_handwriting_page,
    select_v6_line_indices_for_v5,
)
from ocr.verifier import recheck_page_flags_with_exam_terms
from pipeline import evaluate_single_answer_record


BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
SANDBOX_PAGES = os.path.join(PROJECT_ROOT, "ocr_research_sandbox", "blind_validation", "pages")


def test_loop_detector_catches_real_loops_without_false_positive():
    assert detect_repetition_loop("Hello\n[UNCLEAR]\n[UNCLEAR]\n[UNCLEAR]")[0]
    assert detect_repetition_loop("HDFS\n" + "\n".join(["Datanode"] * 5))[0]
    assert detect_repetition_loop("Line 1\nDataNode DataNode DataNode DataNode DataNode")[0]
    assert detect_repetition_loop("Start " + ("uses virtualization layer today " * 4))[0]
    ok_repeat = (
        "YARN stands for Yet Another Resource Negotiator\n"
        "It manages cluster resources cleanly.\n"
        "Client submits jobs.\n"
        "YARN stands for Yet Another Resource Negotiator\n"
        "It manages cluster resources cleanly."
    )
    assert not detect_repetition_loop(ok_repeat)[0]


def test_selective_v5_and_fast_printed_skip_qwen():
    v6_lines = [
        {"text": "The quick brown fox jumps cleanly.", "confidence": 0.99, "bbox": [10, 10, 400, 40]},
        {"text": "Subnet 192.168.1.0/24 uses TCP/IP.", "confidence": 0.98, "bbox": [10, 60, 400, 90]},
        {"text": "Another crisp normal prose sentence.", "confidence": 0.99, "bbox": [10, 110, 400, 140]},
    ]
    flagged_idx, reasons = select_v6_line_indices_for_v5(None, v6_lines)
    assert flagged_idx == [1]
    assert "numeric_or_ip" in reasons[1] and "tech_token" in reasons[1]

    rec = build_fast_printed_record("printed_p1", v6_lines, {1: "Subnet 192.168.1.0/24 uses TCP/IP."})
    assert rec["summary"]["verified_ratio"] == 1.0
    assert rec["summary"]["v5_triggered_lines"] == 1

    # On crisp printed PNG, fast-first path should avoid invoking Qwen completely
    printed = np.full((900, 1100, 3), 255, dtype=np.uint8)
    for i in range(6):
        cv2.putText(
            printed,
            f"{i+1}. Distributed file system stores blocks safely.",
            (40, 100 + i * 110),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (15, 15, 15),
            2,
        )
    with tempfile.TemporaryDirectory() as tmpdir:
        img_p = os.path.join(tmpdir, "printed.png")
        cv2.imwrite(img_p, printed)
        with patch("ocr.engine._create_qwen_client") as mock_q:
            res = extract_document(img_p, enable_hybrid_handwriting=True)
            mock_q.assert_not_called()
        assert res["metrics"]["qwen_avoided_count"] == 1
        assert "distributed" in res["full_text"].lower()


def test_loop_fallback_record_marks_all_uncertain_and_preserves_readers():
    v6 = [{"text": "HDFS stores files", "bbox": [10, 10, 120, 40]}]
    rec = build_loop_fallback_record("p1", "HDFS\nDatanode\nDatanode", "consecutive_identical_line", v6, "HDFS v5")
    assert rec["fallback_used"] is True
    assert rec["summary"]["verified_ratio"] == 0.0
    assert rec["summary"]["verified_tokens"] == 0
    assert rec["summary"]["uncertain_tokens"] == 3
    assert rec["raw_readers"]["qwen3_vl_2b_aborted"] == "HDFS\nDatanode\nDatanode"
    assert rec["raw_readers"]["ppocr_v6_medium"] == "HDFS stores files"
    assert rec["raw_readers"]["ppocr_v5_en"] == "HDFS v5"


def test_hybrid_ocr_loop_fallback_propagates_and_blocks_semantic_grading():
    img = cv2.imread(os.path.join(BACKEND_DIR, "handwriting_test.png"))
    assert img is not None

    fake_qwen = MagicMock()
    fake_qwen.rss_mb.return_value = 2600.0
    fake_qwen.restarts = 0
    fake_qwen.slot_erases = 1
    fake_qwen.transcribe_region.return_value = {
        "text": "Writing one full page\n[UNCLEAR]\n[UNCLEAR]\n[UNCLEAR]",
        "elapsed_s": 1.2,
        "approx_stream_chunks": 20,
        "loop_detected": True,
        "timed_out": False,
        "abort_reason": "repeated_unclear_sequence(x3)",
        "slot_erased": True,
        "rss_after_mb": 2600.0,
        "image_meta": {},
    }

    pages = ocr_image_hybrid_regions(
        img,
        source_page_number=1,
        start_page_number=1,
        page_type="handwritten",
        qwen_client=fake_qwen,
    )
    assert len(pages) == 1
    pg = pages[0]
    assert pg.fallback_used is True
    assert pg.incomplete_ocr is True
    assert pg.method == "hybrid_loop_fallback_v6"
    assert any(f.get("kind") == "ocr_loop_fallback" for f in pg.flagged_regions)

    all_flags = recheck_page_flags_with_exam_terms(pages, ["Handwriting skill personality"])
    assert any(f.get("kind") == "ocr_loop_fallback" for f in all_flags)

    mapped = segment_student_answers(
        pages,
        [{"id": 1, "section": "A", "question_number": 1, "question_text": "Write a note on handwriting"}],
    )
    assert len(mapped) == 1
    assert mapped[0]["ocr_incomplete"] is True

    fake_cur = MagicMock()
    ans_row = {
        "id": 999999,
        "answer_text": mapped[0]["answer_text"],
        "ocr_corrected_text": None,
        "ocr_flagged_regions_json": json.dumps(mapped[0]["flagged_regions"]),
        "ocr_confidence": mapped[0]["ocr_confidence"],
        "status": "OCR Review Required",
        "question_text": "Write a note on handwriting",
        "model_answer": "Good handwriting improves clarity and confidence.",
        "max_marks": 5.0,
        "question_number": 1,
    }
    with patch("pipeline.evaluate_answer_semantically") as mock_eval:
        res = evaluate_single_answer_record(fake_cur, ans_row, force=False)
        assert res["skipped"] is True
        assert res["ocr_review_required"] is True
        mock_eval.assert_not_called()

    ans_row_corrected = dict(ans_row)
    ans_row_corrected["ocr_corrected_text"] = "Good handwriting improves clarity, speed and confidence."
    fake_cur_2 = MagicMock()
    fake_cur_2.fetchall.return_value = []
    with patch("pipeline.log_mark_audit"):
        res2 = evaluate_single_answer_record(fake_cur_2, ans_row_corrected, force=False)
    assert res2["skipped"] is False
    assert res2["ai_marks"] is not None


def test_progressive_pdf_cache_reuse_and_page_error_isolation():
    """Verify 2-page PDF isolates failure on page 1 while still saving page 2 cleanly, AND duplicate pages hit cache."""
    import pymupdf

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_p = os.path.join(tmpdir, "two_scan.pdf")
        doc = pymupdf.open()
        for qtxt in ("Q1. Explain HDFS architecture cleanly.", "Q2. Explain YARN resource manager."):
            pg = doc.new_page(width=600, height=800)
            canvas = np.full((800, 600, 3), 255, dtype=np.uint8)
            cv2.putText(canvas, qtxt, (30, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
            ok, buf = cv2.imencode(".png", canvas)
            assert ok
            pg.insert_image(pg.rect, stream=buf.tobytes())
        doc.save(pdf_p)
        doc.close()

        emitted = []

        def _fail_first_only(img_bgr, **kwargs):
            sp = kwargs.get("source_page_number", 1)
            if sp == 1:
                raise RuntimeError("simulated_page1_failure")
            return [
                OCRPageResult(
                    page_number=kwargs.get("start_page_number", 2),
                    source_page_number=2,
                    text="Q2. YARN resource manager works.",
                    confidence=92.0,
                    method="hybrid_qwen_ppocrv6",
                    width=600,
                    height=800,
                    preprocessed_image=img_bgr,
                    original_image=img_bgr,
                )
            ]

        with patch("ocr.engine.ocr_image_hybrid_regions", side_effect=_fail_first_only):
            res = extract_document(
                pdf_p,
                page_output_dir=os.path.join(tmpdir, "pages"),
                enable_hybrid_handwriting=True,
                on_page_completed=lambda pg_obj, i, tot: emitted.append(pg_obj.page_number),
            )
        assert emitted == [1, 2]
        assert res["page_count"] == 2
        assert res["pages"][0].incomplete_ocr is True
        assert res["pages"][1].incomplete_ocr is False
        assert "YARN resource manager" in res["pages"][1].text

        # Duplicate-page intra-job cache reuse test
        shared_cache = {}
        fake_qwen = MagicMock()
        fake_qwen.transcribe_region.return_value = {
            "text": "Q1. Cached handwritten text.",
            "elapsed_s": 0.5,
            "loop_detected": False,
            "timed_out": False,
            "abort_reason": None,
            "slot_erased": True,
            "rss_after_mb": 2600.0,
            "image_meta": {},
        }
        dup_img = np.full((800, 600, 3), 255, dtype=np.uint8)
        cv2.putText(dup_img, "Q1. Cached handwritten text.", (30, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
        with patch("ocr.engine._should_skip_qwen", return_value=False):
            p1 = ocr_image_hybrid_regions(dup_img, source_page_number=1, qwen_client=fake_qwen, region_cache=shared_cache)
            p2 = ocr_image_hybrid_regions(dup_img, source_page_number=2, qwen_client=fake_qwen, region_cache=shared_cache)
        assert fake_qwen.transcribe_region.call_count == 1
        assert p1[0].text == p2[0].text
        assert p2[0].reader_evidence.get("cache_hit") is True


def test_orientation_and_spread_with_mock_qwen():
    cc_p04 = os.path.join(SANDBOX_PAGES, "cc_p04.png")
    if not os.path.isfile(cc_p04):
        return
    img = cv2.imread(cc_p04)
    fake_qwen = MagicMock()
    fake_qwen.transcribe_region.side_effect = [
        {
            "text": "1. Traditional Physical Machine Architecture\nHardware -> OS -> Applications",
            "elapsed_s": 1.0,
            "loop_detected": False,
            "timed_out": False,
            "abort_reason": None,
            "slot_erased": True,
            "rss_after_mb": 2650.0,
            "image_meta": {},
        },
        {
            "text": "Q3] Describe VM Primitive operation.\nVM primitive operations manage virtual machines.",
            "elapsed_s": 1.0,
            "loop_detected": False,
            "timed_out": False,
            "abort_reason": None,
            "slot_erased": True,
            "rss_after_mb": 2655.0,
            "image_meta": {},
        },
    ]
    pages = ocr_image_hybrid_regions(img, source_page_number=1, qwen_client=fake_qwen)
    assert len(pages) == 2
    assert pages[0].was_split is True and pages[0].region_label == "left_page"
    assert pages[1].was_split is True and pages[1].region_label == "right_page"
    assert "Traditional Physical Machine" in pages[0].text
    assert "Describe VM Primitive operation" in pages[1].text


def test_live_end_to_end_hybrid_ocr_on_rotated_page():
    """Live integration proof using local llama-server + Qwen3-VL-2B + PP-OCRv6 + selective PP-OCRv5 on 90°-rotated sheet."""
    cc_p01 = os.path.join(SANDBOX_PAGES, "cc_p01.png")
    if not (hybrid_assets_available() and os.path.isfile(cc_p01)):
        return

    with tempfile.TemporaryDirectory() as tmpdir:
        res = extract_document(
            cc_p01,
            page_output_dir=tmpdir,
            enable_hybrid_handwriting=True,
        )
        assert res["page_count"] == 1
        pg = res["pages"][0]
        assert int(pg.rotation_applied) == 90
        assert pg.method == "hybrid_qwen_ppocrv6"
        assert pg.fallback_used is False
        assert os.path.isfile(os.path.join(tmpdir, "page_1_original.png"))
        assert os.path.isfile(os.path.join(tmpdir, "page_1.png"))
        txt_low = res["full_text"].lower()
        assert "computer utilities" in txt_low
        assert "high performance computing" in txt_low or "hpc" in txt_low
        assert "high throughput computing" in txt_low or "htc" in txt_low
        assert pg.reader_evidence.get("qwen_meta", {}).get("slot_erased") is True
