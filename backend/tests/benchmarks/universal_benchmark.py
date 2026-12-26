"""Isolated 16-scenario universal benchmark harness for EvalX.

Uses exclusively synthetic, multi-subject fixtures (Economics, History, Physics,
Biology, Chemistry, Mathematics, OS, Computer Networks) stored in temporary
directories so ai_evaluator_new and real student records are never touched.

Measures honestly:
  - CER / WER (where ground-truth text exists)
  - max_marks extraction accuracy
  - Question & subquestion segmentation accuracy
  - Answer alignment accuracy & duplicate count
  - Diagram detection count (baseline visibility for Phase C)
  - Processing time (ms) & peak Python memory (tracemalloc MB)
"""

import json
import os
import re
import sys
import tempfile
import time
import tracemalloc
from dataclasses import dataclass
from typing import Any, Dict, List

import cv2
import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from reportlab.lib import colors

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ocr import (
    extract_document,
    extract_hierarchical_items,
    extract_max_marks_and_criteria,
    extract_numbered_items,
    align_model_answers_to_questions,
    segment_student_answers,
    extract_domain_terms_from_texts,
)
from ocr.verifier import inspect_line_for_flags
from diagrams import detect_and_extract_diagrams


@dataclass
class _Page:
    page_number: int
    text: str
    confidence: float = 95.0
    flagged_regions: List = None

    def __post_init__(self):
        if self.flagged_regions is None:
            self.flagged_regions = []


def _lev(a, b):
    if len(a) < len(b):
        return _lev(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
        prev = curr
    return prev[-1]


def cer_wer(ref: str, hyp: str):
    rn = re.sub(r"\s+", " ", (ref or "").strip())
    hn = re.sub(r"\s+", " ", (hyp or "").strip())
    return (
        round(_lev(rn, hn) / max(len(rn), 1), 4),
        round(_lev(rn.split(), hn.split()) / max(len(rn.split()), 1), 4),
    )


def _write_pdf(path: str, lines: List[str], add_table: bool = False):
    styles = getSampleStyleSheet()
    story = [Paragraph(ln, styles["Normal"]) for ln in lines]
    if add_table:
        tbl = Table([
            ["Year", "GDP Growth", "Inflation"],
            ["2022", "6.8%", "5.4%"],
            ["2023", "7.1%", "4.8%"],
            ["2024", "6.9%", "4.2%"],
        ])
        tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ]))
        story.append(tbl)
    SimpleDocTemplate(path, pagesize=A4).build(story)


def _render_text_image(lines: List[str], font=cv2.FONT_HERSHEY_SIMPLEX, scale=0.82, thickness=2,
                       bg=250, ink=(20, 35, 120), ruled=True, noise=0, strikethrough_idx=None) -> np.ndarray:
    canvas = np.full((120 + len(lines) * 76, 1250, 3), bg, dtype=np.uint8)
    if ruled:
        for y in range(70, canvas.shape[0] - 40, 76):
            cv2.line(canvas, (30, y), (1220, y), (205, 220, 238), 2)
    y = 105
    for idx, ln in enumerate(lines):
        cv2.putText(canvas, ln, (55, y), font, scale, ink, thickness, cv2.LINE_AA)
        if strikethrough_idx is not None and idx == strikethrough_idx:
            cv2.line(canvas, (50, y - 10), (950, y - 8), (30, 30, 30), 3)
        y += 76
    if noise > 0:
        rng = np.random.default_rng(42)
        n = rng.normal(0, noise, canvas.shape).astype(np.int16)
        canvas = np.clip(canvas.astype(np.int16) + n, 0, 255).astype(np.uint8)
    return canvas


def _render_diagram_image() -> np.ndarray:
    canvas = np.full((800, 1100, 3), 255, dtype=np.uint8)
    cv2.putText(canvas, "Q1. Draw a simple block diagram of a feedback controller.", (40, 60),
                cv2.FONT_HERSHEY_SIMPLEX, 0.85, (15, 15, 15), 2)
    cv2.rectangle(canvas, (100, 260), (310, 380), (0, 0, 0), 3)
    cv2.putText(canvas, "Sensor", (145, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 0), 2)
    cv2.rectangle(canvas, (430, 260), (680, 380), (0, 0, 0), 3)
    cv2.putText(canvas, "Controller", (475, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 0), 2)
    cv2.rectangle(canvas, (800, 260), (1010, 380), (0, 0, 0), 3)
    cv2.putText(canvas, "Actuator", (840, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 0), 2)
    cv2.arrowedLine(canvas, (310, 320), (430, 320), (0, 0, 0), 3)
    cv2.arrowedLine(canvas, (680, 320), (800, 320), (0, 0, 0), 3)
    cv2.line(canvas, (905, 380), (905, 520), (0, 0, 0), 3)
    cv2.line(canvas, (905, 520), (205, 520), (0, 0, 0), 3)
    cv2.arrowedLine(canvas, (205, 520), (205, 380), (0, 0, 0), 3)
    return canvas


def run_all_16_scenarios(include_ocr_images: bool = True) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    tracemalloc.start()
    t_suite = time.perf_counter()

    with tempfile.TemporaryDirectory() as tmpdir:
        def _record(sid: int, name: str, subject: str, metrics: Dict[str, Any], passed: bool, note: str = ""):
            results.append({
                "id": sid,
                "scenario": name,
                "subject": subject,
                "passed": bool(passed),
                "metrics": metrics,
                "note": note,
            })

        # 1. Printed native PDF (Economics)
        t0 = time.perf_counter()
        p1 = os.path.join(tmpdir, "s01_econ_native.pdf")
        lines1 = [
            "Q1. Explain the law of demand and elasticity. (5 Marks)",
            "Law of demand states that price and quantity demanded move inversely.",
            "Q2. Define Gross Domestic Product (GDP). [8M]",
            "GDP measures total market value of final goods and services in a year.",
        ]
        _write_pdf(p1, lines1)
        doc1 = extract_document(p1)
        h1 = extract_hierarchical_items(doc1["full_text"])
        marks_ok1 = len(h1) == 2 and h1[0]["max_marks"] == 5.0 and h1[1]["max_marks"] == 8.0
        _record(1, "Printed native PDF", "Economics", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "conf": doc1["average_confidence"],
            "items": len(h1),
            "marks": [x["max_marks"] for x in h1],
        }, marks_ok1)

        # 2. Scanned printed PDF (History)
        if include_ocr_images:
            t0 = time.perf_counter()
            hist_lines = [
                "Q1. Explain the causes of the Industrial Revolution.",
                "Mechanization, steam power, and coal availability transformed",
                "manufacturing across Europe during the eighteenth century.",
            ]
            img2 = _render_text_image(hist_lines, ruled=False)
            img2_path = os.path.join(tmpdir, "s02_hist.png")
            cv2.imwrite(img2_path, img2)
            import pymupdf
            p2 = os.path.join(tmpdir, "s02_hist_scanned.pdf")
            d2 = pymupdf.open()
            pg = d2.new_page(width=img2.shape[1], height=img2.shape[0])
            pg.insert_image(pg.rect, filename=img2_path)
            d2.save(p2)
            d2.close()
            doc2 = extract_document(p2)
            c2, w2 = cer_wer(" ".join(hist_lines), doc2["full_text"])
            _record(2, "Scanned printed PDF", "History", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "conf": doc2["average_confidence"],
                "cer": c2, "wer": w2,
                "method": doc2["methods"],
            }, c2 <= 0.15)

            # 3. Clear ruled image (Computer Networks)
            t0 = time.perf_counter()
            cn_lines = [
                "Q1. Define packet switching in networks.",
                "Packet switching divides data into small packets routed",
                "independently across shared network links.",
            ]
            p3 = os.path.join(tmpdir, "s03_cn_clear.png")
            cv2.imwrite(p3, _render_text_image(cn_lines, ruled=True))
            doc3 = extract_document(p3)
            c3, w3 = cer_wer(" ".join(cn_lines), doc3["full_text"])
            _record(3, "Clear ruled handwritten-style image", "Computer Networks", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "conf": doc3["average_confidence"],
                "cer": c3, "wer": w3,
            }, c3 <= 0.20)

            # 4. Poor-quality noisy/low-contrast scan (Biology)
            t0 = time.perf_counter()
            bio_lines = [
                "Q1. Explain photosynthesis in green plants.",
                "Chlorophyll absorbs sunlight to convert carbon dioxide",
                "and water into glucose and oxygen gas.",
            ]
            p4 = os.path.join(tmpdir, "s04_bio_noisy.png")
            cv2.imwrite(p4, _render_text_image(bio_lines, bg=205, ink=(85, 95, 115), noise=14))
            doc4 = extract_document(p4)
            c4, w4 = cer_wer(" ".join(bio_lines), doc4["full_text"])
            _record(4, "Poor-quality noisy scan", "Biology", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "conf": doc4["average_confidence"],
                "cer": c4, "wer": w4,
            }, c4 <= 0.35, "Synthetic low-contrast Gaussian noise scan")

            # 5. Varying font/script style (Chemistry)
            t0 = time.perf_counter()
            chem_lines = [
                "Q1. State Boyle's law for ideal gases.",
                "At constant temperature, pressure varies inversely with volume.",
            ]
            p5 = os.path.join(tmpdir, "s05_chem_style.png")
            cv2.imwrite(p5, _render_text_image(chem_lines, font=cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, scale=0.95, ink=(35, 35, 95)))
            doc5 = extract_document(p5)
            c5, w5 = cer_wer(" ".join(chem_lines), doc5["full_text"])
            _record(5, "Varying script/handwriting style", "Chemistry", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "conf": doc5["average_confidence"],
                "cer": c5, "wer": w5,
            }, c5 <= 0.45, "Synthetic cursive font stress test")

        # 6. Multi-page answer continuation (Operating Systems)
        t0 = time.perf_counter()
        pages6 = [
            _Page(1, "Q1. Explain virtual memory paging.\nVirtual memory divides memory into fixed-size pages."),
            _Page(2, "Page tables map virtual addresses to physical frames.\nQ2. Define deadlock.\nProcesses wait cyclically."),
        ]
        qs6 = [
            {"id": 1, "section": "A", "question_number": 1, "question_text": "Explain virtual memory paging"},
            {"id": 2, "section": "A", "question_number": 2, "question_text": "Define deadlock"},
        ]
        m6 = segment_student_answers(pages6, qs6)
        ok6 = len(m6) == 2 and m6[0]["page_numbers"] == [1, 2] and "page tables" in m6[0]["answer_text"].lower()
        _record(6, "Multi-page answer continuation", "Operating Systems", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "q1_pages": m6[0]["page_numbers"] if m6 else [],
        }, ok6)

        # 7. Question numbering variations (General Science)
        t0 = time.perf_counter()
        txt7 = (
            "Q1. Define inertia. (2 Marks)\n"
            "Q.2 State Ohm's law. [3 marks]\n"
            "Question 3: Explain evaporation. Marks: 5\n"
            "4) Define osmosis. Suggested marks: 4\n"
            "5. State Archimedes principle.\nWeightage: 6 marks\n"
        )
        h7 = extract_hierarchical_items(txt7)
        marks7 = [x["max_marks"] for x in h7]
        _record(7, "Numbering & marks format variations", "General Science", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "count": len(h7),
            "marks": marks7,
        }, marks7 == [2.0, 3.0, 5.0, 4.0, 6.0])

        # 8. Subquestions 2(a), 2(b), (i), (ii) (Physics)
        t0 = time.perf_counter()
        txt8 = (
            "PART B\n"
            "Q1. Define entropy and enthalpy. (2+3=5 marks)\n"
            "Q2(a). Derive kinetic energy equation. (3 Marks)\n"
            "Q2(b). Calculate momentum of a 2kg mass at 5 m/s. (4 Marks)\n"
            "Q3. Explain wave motion:\n"
            "(i) Define wavelength. (2 marks)\n"
            "(ii) Define frequency. (2 marks)\n"
        )
        h8 = extract_hierarchical_items(txt8)
        ok8 = (
            len(h8) == 3
            and h8[0]["max_marks"] == 5.0
            and len(h8[1]["subquestions"]) == 2
            and h8[1]["max_marks"] == 7.0
            and len(h8[2]["subquestions"]) == 2
            and h8[2]["max_marks"] == 4.0
        )
        _record(8, "Subquestions & composite marks", "Physics", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "marks": [x["max_marks"] for x in h8],
            "subq_counts": [len(x["subquestions"]) for x in h8],
        }, ok8)

        # 9. Missing answers (Biology)
        t0 = time.perf_counter()
        pages9 = [_Page(1, "Q1. Mitosis produces two identical daughter cells.")]
        qs9 = [
            {"id": 1, "section": "A", "question_number": 1, "question_text": "Explain mitosis"},
            {"id": 2, "section": "A", "question_number": 2, "question_text": "Explain meiosis"},
        ]
        m9 = segment_student_answers(pages9, qs9)
        _record(9, "Missing answer safety", "Biology", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "mapped_qnums": [x["question"]["question_number"] for x in m9],
        }, len(m9) == 1 and m9[0]["question"]["question_number"] == 1)

        # 10. Crossed-out answers (baseline measurement for Phase D)
        if include_ocr_images:
            t0 = time.perf_counter()
            x_lines = [
                "Q1. State Newton's second law.",
                "Wrong crossed out sentence here.",
                "Force equals mass times acceleration.",
            ]
            p10 = os.path.join(tmpdir, "s10_crossed.png")
            cv2.imwrite(p10, _render_text_image(x_lines, strikethrough_idx=1))
            doc10 = extract_document(p10)
            _record(10, "Crossed-out answer (baseline)", "Physics", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "has_correct_line": "force" in doc10["full_text"].lower(),
                "strikethrough_filter_ready": False,
            }, "force" in doc10["full_text"].lower(), "Phase D will add strike-line suppression")

            # 11. Diagram detection (Physics)
            t0 = time.perf_counter()
            d_img = _render_diagram_image()
            d_path = os.path.join(tmpdir, "s11_diag.png")
            cv2.imwrite(d_path, d_img)
            d_doc = extract_document(d_path)
            diags = detect_and_extract_diagrams(
                d_img, 1, d_doc["pages"][0].lines, os.path.join(tmpdir, "d_out"), sheet_id=999
            )
            _record(11, "Diagram & label detection", "Physics", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "diagrams_detected": len(diags),
                "types": [d.diagram_type for d in diags],
            }, len(diags) >= 1, "Phase C will link all detected diagrams reliably")

        # 12. Tables (Economics — baseline measurement for Phase C)
        t0 = time.perf_counter()
        p12 = os.path.join(tmpdir, "s12_table.pdf")
        _write_pdf(p12, ["Q1. Summarize GDP growth and inflation from the table below. (5 Marks)"], add_table=True)
        doc12 = extract_document(p12)
        _record(12, "Table content PDF (baseline)", "Economics", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "contains_table_values": "6.8%" in doc12["full_text"] and "7.1%" in doc12["full_text"],
            "structured_table_parser_ready": False,
        }, "6.8%" in doc12["full_text"], "Phase C will add cell-grid table extraction")

        # 13. Mathematical expressions (Mathematics)
        if include_ocr_images:
            t0 = time.perf_counter()
            math_lines = [
                "Q1. Solve the equation 2x + 3 = 11.",
                "Answer: 2x = 8 therefore x = 4.",
                "Complexity: Binary search is O(log n).",
            ]
            p13 = os.path.join(tmpdir, "s13_math.png")
            cv2.imwrite(p13, _render_text_image(math_lines, ruled=False))
            doc13 = extract_document(p13)
            c13, w13 = cer_wer(" ".join(math_lines), doc13["full_text"])
            _record(13, "Mathematical expressions", "Mathematics", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "cer": c13, "wer": w13,
                "has_eq": "2x" in doc13["full_text"].lower() or "x = 4" in doc13["full_text"].lower(),
            }, c13 <= 0.25)

        # 14. Mixed native + scanned PDF (Physics)
        if include_ocr_images:
            t0 = time.perf_counter()
            import pymupdf
            p14_native = os.path.join(tmpdir, "s14_nat.pdf")
            _write_pdf(p14_native, ["Q1. Define kinetic energy with formula and SI units. (5 Marks)"])
            p14_img = os.path.join(tmpdir, "s14_scan.png")
            cv2.imwrite(p14_img, _render_text_image(["Q2. State conservation of linear momentum."], ruled=False))
            p14 = os.path.join(tmpdir, "s14_mixed.pdf")
            d14 = pymupdf.open(p14_native)
            d14_i = d14.new_page(width=1250, height=300)
            d14_i.insert_image(d14_i.rect, filename=p14_img)
            d14.save(p14)
            d14.close()
            doc14 = extract_document(p14)
            _record(14, "Mixed native + scanned PDF", "Physics", {
                "time_ms": round((time.perf_counter() - t0) * 1000, 1),
                "methods": doc14["methods"],
                "pages": doc14["page_count"],
            }, len(doc14["methods"]) >= 2 and doc14["page_count"] == 2)

        # 15. Dynamic exam-derived terminology (Biology — ZERO CS hardcoding!)
        t0 = time.perf_counter()
        exam_texts = [
            "Q1. Explain photosynthesis, chlorophyll, and chloroplast function.",
            "Mitochondria synthesize ATP during cellular respiration.",
        ]
        dyn_terms = extract_domain_terms_from_texts(exam_texts)
        flags15 = inspect_line_for_flags(
            "Chloroplas and photosynthesi occur in leaves.",
            confidence=72.0,
            page_number=1,
            bbox=[0, 0, 200, 30],
            glossary=dyn_terms,
        )
        ok15 = (
            any(t.lower() == "photosynthesis" for t in dyn_terms)
            and any(t.lower() == "chloroplast" for t in dyn_terms)
            and any(f.get("kind") == "possible_truncation" for f in flags15)
        )
        _record(15, "Dynamic subject-agnostic terminology", "Biology", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "derived_terms_sample": dyn_terms[:8],
            "flags_count": len(flags15),
        }, ok15)

        # 16. Ambiguous / swapped alignment across subjects (Economics)
        t0 = time.perf_counter()
        qs16 = [
            {"section": "A", "question_number": 1, "text": "Explain fiscal policy and taxation"},
            {"section": "A", "question_number": 2, "text": "Explain monetary policy and interest rates"},
            {"section": "A", "question_number": 3, "text": "Explain inflation and price stability"},
        ]
        ans16 = [
            {"section": "A", "question_number": 1, "text": "Inflation is a sustained rise in prices reducing purchasing power."},
            {"section": "A", "question_number": 2, "text": "Fiscal policy uses government taxation and public spending."},
            {"section": "A", "question_number": 3, "text": "Monetary policy controls money supply and central bank interest rates."},
        ]
        al16 = align_model_answers_to_questions(qs16, ans16)
        used16 = [k for d in al16["details"] for k in d["source_answer_keys"]]
        ok16 = (
            al16["strategy"] == "semantic_alignment"
            and "taxation" in al16["mappings"][("A", 1)].lower()
            and "interest rates" in al16["mappings"][("A", 2)].lower()
            and "inflation" in al16["mappings"][("A", 3)].lower()
            and len(used16) == len(set(used16))
        )
        _record(16, "Swapped/ambiguous alignment", "Economics", {
            "time_ms": round((time.perf_counter() - t0) * 1000, 1),
            "strategy": al16["strategy"],
            "duplicates": len(used16) - len(set(used16)),
        }, ok16)

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    total_ms = round((time.perf_counter() - t_suite) * 1000, 1)
    passed_count = sum(1 for r in results if r["passed"])

    return {
        "total_scenarios": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "total_time_ms": total_ms,
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        "scenarios": results,
    }


if __name__ == "__main__":
    summary = run_all_16_scenarios(include_ocr_images=True)
    print(json.dumps(summary, indent=2))
