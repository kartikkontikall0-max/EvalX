import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ocr import (
    extract_hierarchical_items,
    extract_max_marks_and_criteria,
    extract_domain_terms_from_texts,
    align_model_answers_to_questions,
)
from ocr.verifier import inspect_line_for_flags


def test_universal_max_marks_formats_and_wrapped_lines():
    cases = [
        ("Explain TCP/IP reference model.\nGive suitable examples. (5 Marks)", "A", 5.0),
        ("What is subnetting? Explain its purpose,\nIPv4 example. [7 marks]", "A", 7.0),
        ("Write a short note on fiscal policy.\nSuggested marks: 10", "A", 10.0),
        ("Explain cell division.\nMaximum Marks: 12", "B", 12.0),
        ("State Newton's laws. [8M]", "A", 8.0),
        ("Derive the lens formula. (2+3=5 marks)", "A", 5.0),
        ("Discuss monetary policy in 2026. Weightage: 6 marks", "A", 6.0),
        ("Explain photosynthesis with neat diagram (10)", "A", 10.0),
    ]
    for text, sec, expected in cases:
        got, crit = extract_max_marks_and_criteria(text, sec)
        assert got == expected, f"Expected {expected} got {got} (src={crit['marks_source']}) for {text!r}"
        assert crit["marks_source"] != "section_default"


def test_rubric_bullets_do_not_override_question_total():
    txt = (
        "Explain cellular respiration.\n"
        "Maximum Marks: 10\n"
        "Suggested marking scheme:\n"
        "• Glycolysis – 3 marks\n"
        "• Krebs cycle – 4 marks\n"
        "• Electron transport chain – 3 marks\n"
    )
    marks, crit = extract_max_marks_and_criteria(txt, "A")
    assert marks == 10.0
    assert len(crit["rubric_points"]) == 3


def test_hierarchical_subquestions_and_sum():
    paper = (
        "PART B\n"
        "Q2(a). Derive kinetic energy. (3 Marks)\n"
        "Q2(b). Compute momentum of a 2kg ball at 5 m/s. (4 Marks)\n"
        "Q3. Explain optics:\n"
        "(i) Define refraction. (2 marks)\n"
        "(ii) State Snell's law. (3 marks)\n"
    )
    items = extract_hierarchical_items(paper)
    assert len(items) == 2
    assert items[0]["question_number"] == 2
    assert len(items[0]["subquestions"]) == 2
    assert items[0]["max_marks"] == 7.0
    assert items[1]["question_number"] == 3
    assert len(items[1]["subquestions"]) == 2
    assert items[1]["max_marks"] == 5.0


def test_dynamic_exam_terminology_no_cs_hardcoding():
    # Biology exam — zero CS terms should be needed or returned
    bio_texts = [
        "Explain photosynthesis in chloroplast organelles.",
        "ATP and NADPH are synthesized during the light reaction.",
    ]
    terms = extract_domain_terms_from_texts(bio_texts)
    lows = {t.lower() for t in terms}
    assert "photosynthesis" in lows
    assert "chloroplast" in lows
    assert "atp" in lows
    assert "hadoop" not in lows
    assert "namenode" not in lows

    flags = inspect_line_for_flags(
        "Light hits the chloroplas during photosynthesi.",
        confidence=70.0,
        page_number=1,
        bbox=[0, 0, 100, 20],
        glossary=terms,
    )
    assert any(f.get("kind") == "possible_truncation" for f in flags)


def test_universal_alignment_non_cs_subjects():
    qs = [
        {"section": "A", "question_number": 1, "text": "Explain fiscal policy and taxation"},
        {"section": "A", "question_number": 2, "text": "Explain monetary policy and interest rates"},
        {"section": "A", "question_number": 3, "text": "Explain inflation and price stability"},
    ]
    ans = [
        {"section": "A", "question_number": 1, "text": "Inflation is a sustained rise in prices reducing purchasing power."},
        {"section": "A", "question_number": 2, "text": "Fiscal policy uses government taxation and public spending."},
        {"section": "A", "question_number": 3, "text": "Monetary policy controls money supply and central bank interest rates."},
    ]
    res = align_model_answers_to_questions(qs, ans)
    assert res["strategy"] == "semantic_alignment"
    assert "taxation" in res["mappings"][("A", 1)].lower()
    assert "interest rates" in res["mappings"][("A", 2)].lower()
    assert "inflation" in res["mappings"][("A", 3)].lower()
