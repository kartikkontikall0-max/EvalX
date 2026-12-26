import os
import re
from dataclasses import dataclass
from typing import List

from ocr import (
    extract_document,
    extract_numbered_items,
    align_model_answers_to_questions,
    segment_student_answers,
)

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass
class FakePage:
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


def _cer_wer(ref: str, hyp: str):
    rn = re.sub(r"\s+", " ", ref.strip())
    hn = re.sub(r"\s+", " ", hyp.strip())
    return _lev(rn, hn) / max(len(rn), 1), _lev(rn.split(), hn.split()) / max(len(rn.split()), 1)


def test_real_uploaded_bda_question_paper_and_model_answer_alignment():
    """Verify actual uploaded 3-question BDA paper + 4-section model answer PDF align correctly."""
    qp_path = os.path.join(
        BACKEND_DIR,
        "uploads",
        "question_papers",
        "39_5_58332bd216dc4a7882b37f5874097701_question_Questions_pdf.pdf",
    )
    ma_path = os.path.join(
        BACKEND_DIR,
        "uploads",
        "question_papers",
        "39_5_58332bd216dc4a7882b37f5874097701_model_BDA_Hadoop_HDFS_YARN_Key_Answers.pdf",
    )
    if not (os.path.exists(qp_path) and os.path.exists(ma_path)):
        return  # Skip safely if private upload isn't present in CI

    qp_items = extract_numbered_items(extract_document(qp_path)["full_text"])
    ma_items = extract_numbered_items(extract_document(ma_path)["full_text"])

    assert len(qp_items) == 3
    assert len(ma_items) == 4
    # Standalone page numbers & trailing Quick revision appendix must be stripped
    assert "quick revision" not in ma_items[3]["text"].lower()

    res = align_model_answers_to_questions(qp_items, ma_items)
    m = res["mappings"]

    assert res["strategy"] == "semantic_alignment"
    assert len(res["warnings"]) >= 1

    # Q1 -> Hadoop/HDFS architecture (MA Q1)
    assert "apache hadoop" in m[("A", 1)].lower()
    assert "namenode" in m[("A", 1)].lower()
    # Q2 -> BOTH HDFS write (MA Q2) AND HDFS read (MA Q3)
    assert "hdfs write operation" in m[("A", 2)].lower()
    assert "hdfs read operation" in m[("A", 2)].lower()
    assert "create()" in m[("A", 2)].lower()
    assert "open()" in m[("A", 2)].lower()
    # Q3 -> YARN architecture (MA Q4)
    assert "yet another resource negotiator" in m[("A", 3)].lower()
    assert "resourcemanager" in m[("A", 3)].lower()
    assert "nodemanager" in m[("A", 3)].lower()

    # Zero duplicate model answer reuse across questions
    details = {d["question_number"]: d["source_answer_keys"] for d in res["details"]}
    all_used = [k for ks in details.values() for k in ks]
    assert len(all_used) == len(set(all_used))


def test_student_sheet_preamble_never_shifts_q1_q2_q3():
    """Pre-Q1 headers ('Subject: ...', 'Big Data Analytics: Key Answers') must never shift Q1->Q2."""
    pages = [
        FakePage(
            1,
            "1\nBig Data Analytics: Key Answers\n"
            "Q1. HDFS architecture stores large files using NameNode and DataNode.\n"
            "1. NameNode manages metadata.\n"
            "2. DataNode stores blocks.\n",
        ),
        FakePage(
            2,
            "2\n"
            "Q2. File read and write operations use FSDataInputStream and FSDataOutputStream.\n"
            "1. Client calls create() for write.\n"
            "2. Client calls open() for read.\n"
            "3. packets flow through DataNode pipeline.\n",
        ),
        FakePage(
            3,
            "3\n"
            "Q3. YARN architecture separates resource management via ResourceManager and NodeManager.\n"
            "1. ApplicationMaster negotiates containers.\n",
        ),
    ]
    questions = [
        {"id": 1, "question_number": 1, "question_text": "HDFS architecture with a neat diagram"},
        {"id": 2, "question_number": 2, "question_text": "Anatomy of file read and write operations"},
        {"id": 3, "question_number": 3, "question_text": "Working of YARN architecture"},
    ]
    mapped = segment_student_answers(pages, questions)
    by_q = {m["question"]["id"]: m for m in mapped}

    assert set(by_q.keys()) == {1, 2, 3}
    assert "key answers" not in by_q[1]["answer_text"].lower()
    assert "namenode" in by_q[1]["answer_text"].lower()
    assert "fsdatainputstream" in by_q[2]["answer_text"].lower()
    assert "3. packets" in by_q[2]["answer_text"].lower()  # Step 3 did NOT truncate Q2!
    assert "resourcemanager" in by_q[3]["answer_text"].lower()
    assert "applicationmaster" in by_q[3]["answer_text"].lower()


def test_computer_networks_handwritten_no_q1_shift():
    """Exact reproduction of SHEET 24 bug: 'Subject: Computer Networks' must not consume Q1."""
    pages = [
        FakePage(
            1,
            "Subject: Computer Networks\n"
            "Q1. Explain the TCP/IP model and its layers. (5 Marks)\n"
            "The TCP/IP model has four layers: Application, Transport, Internet, Network Access.\n"
            "Q2. What is subnetting? Explain with an example. (5 Marks)\n"
            "Subnetting divides a large network into smaller subnets like 192.168.1.0/25.\n",
        )
    ]
    questions = [
        {"id": 126, "question_number": 1, "question_text": "Explain the TCP/IP reference model."},
        {"id": 127, "question_number": 2, "question_text": "What is subnetting? Explain with an IPv4 example."},
    ]
    mapped = segment_student_answers(pages, questions)
    by_q = {m["question"]["id"]: m for m in mapped}

    assert set(by_q.keys()) == {126, 127}
    assert "four layers" in by_q[126]["answer_text"].lower()
    assert "subject: computer networks" not in by_q[126]["answer_text"].lower()
    assert "192.168.1.0/25" in by_q[127]["answer_text"].lower()


def test_multipage_answer_continuation_tracked():
    """An answer spanning pages 1 and 2 must remain intact and record both page numbers."""
    pages = [
        FakePage(
            1,
            "Q1. HDFS architecture.\n"
            "NameNode stores metadata and namespace.\n"
            "DataNode stores actual data blocks across cluster nodes.\n",
        ),
        FakePage(
            2,
            "Secondary NameNode periodically merges FsImage and EditLog.\n"
            "Replication factor defaults to 3 copies for fault tolerance.\n"
            "Q2. YARN architecture.\n"
            "ResourceManager allocates containers across NodeManagers.\n",
        ),
    ]
    questions = [
        {"id": 10, "question_number": 1, "question_text": "Explain HDFS architecture"},
        {"id": 20, "question_number": 2, "question_text": "Explain YARN architecture"},
    ]
    mapped = segment_student_answers(pages, questions)
    by_q = {m["question"]["id"]: m for m in mapped}

    assert "secondary namenode" in by_q[10]["answer_text"].lower()
    assert "replication factor" in by_q[10]["answer_text"].lower()
    assert by_q[10]["page_numbers"] == [1, 2]
    assert by_q[20]["page_number"] == 2
    assert "resourcemanager" in by_q[20]["answer_text"].lower()


def test_synthetic_three_question_model_answer_exact_cer_wer():
    """Exact 3-question extraction check measuring CER/WER against known ground truth."""
    q1_gt = "HDFS follows a master-slave architecture with NameNode managing metadata and DataNode storing replicated blocks."
    q2_gt = "File write calls create() and streams packets through DataNodes. File read calls open() and reads directly from nearest DataNode."
    q3_gt = "YARN separates resource management using ResourceManager, NodeManager, ApplicationMaster, and Containers."
    doc_text = (
        "Big Data Key Answers\n"
        f"Q1. {q1_gt}\n"
        f"Q2. {q2_gt}\n"
        f"Q3. {q3_gt}\n"
    )
    items = extract_numbered_items(doc_text)
    assert len(items) == 3
    for idx, gt in enumerate((q1_gt, q2_gt, q3_gt)):
        cer, wer = _cer_wer(gt, items[idx]["text"])
        assert cer == 0.0
        assert wer == 0.0
        assert items[idx]["question_number"] == idx + 1


def test_swapped_model_answer_numbering_auto_corrected():
    """If MA Q2 and Q3 are swapped relative to QP Q2 and Q3, semantic alignment fixes it."""
    questions = [
        {"section": "A", "question_number": 1, "text": "Explain HDFS architecture"},
        {"section": "A", "question_number": 2, "text": "Anatomy of file read and write operations"},
        {"section": "A", "question_number": 3, "text": "Working of YARN architecture"},
    ]
    answers = [
        {"section": "A", "question_number": 1, "text": "HDFS architecture uses NameNode and DataNode clusters."},
        {"section": "A", "question_number": 2, "text": "YARN architecture uses ResourceManager, NodeManager, and ApplicationMaster."},
        {"section": "A", "question_number": 3, "text": "File read and write operations stream blocks via FSDataInputStream and FSDataOutputStream."},
    ]
    res = align_model_answers_to_questions(questions, answers)
    assert res["strategy"] == "semantic_alignment"
    assert "fsdatainputstream" in res["mappings"][("A", 2)].lower()
    assert "resourcemanager" in res["mappings"][("A", 3)].lower()
    assert len(res["warnings"]) >= 1


def test_real_uploaded_four_section_student_sheet_maps_yarn_to_q3():
    """SHEET 35 exact replay: 4-section PDF (Q1 Hadoop, Q2 Write, Q3 Read, Q4 YARN) -> 3 questions."""
    qp_path = os.path.join(
        BACKEND_DIR,
        "uploads",
        "question_papers",
        "39_5_58332bd216dc4a7882b37f5874097701_question_Questions_pdf.pdf",
    )
    stu_path = os.path.join(
        BACKEND_DIR,
        "uploads",
        "answer_sheets",
        "9_39_5_4f5c5afce8ab_BDA_Hadoop_HDFS_YARN_Key_Answers_1.pdf",
    )
    if not (os.path.exists(qp_path) and os.path.exists(stu_path)):
        return

    qp_items = extract_numbered_items(extract_document(qp_path)["full_text"])
    qs_db = [
        {"id": 132 + i, "section": q["section"], "question_number": q["question_number"], "question_text": q["text"]}
        for i, q in enumerate(qp_items)
    ]
    stu_doc = extract_document(stu_path)
    mapped = segment_student_answers(stu_doc["pages"], qs_db)
    by_q = {m["question"]["question_number"]: m for m in mapped}

    assert set(by_q.keys()) == {1, 2, 3}
    # Q1 -> Hadoop architecture ONLY
    assert "apache hadoop" in by_q[1]["answer_text"].lower()
    assert "yarn architecture" not in by_q[1]["answer_text"].lower()
    # Q2 -> BOTH HDFS write AND HDFS read
    assert "hdfs write operation" in by_q[2]["answer_text"].lower()
    assert "hdfs read operation" in by_q[2]["answer_text"].lower()
    assert "yet another resource negotiator" not in by_q[2]["answer_text"].lower()
    # Q3 -> COMPLETE YARN architecture (NOT HDFS read, NOT Quick revision appendix!)
    assert by_q[3]["answer_text"].lower().startswith("explain yarn architecture")
    assert "resourcemanager" in by_q[3]["answer_text"].lower()
    assert "nodemanager" in by_q[3]["answer_text"].lower()
    assert "quick revision" not in by_q[3]["answer_text"].lower()
    assert "hdfs read operation" not in by_q[3]["answer_text"].lower()


def test_missing_student_q3_never_fabricated_or_filled_with_q2():
    """If student only answered Q1 and Q2, Q3 must stay absent (never filled with Q2)."""
    pages = [
        FakePage(1, "Q1. HDFS architecture uses NameNode and DataNode.\n"),
        FakePage(2, "Q2. File read and write operations use FSDataInputStream and FSDataOutputStream.\n"),
    ]
    questions = [
        {"id": 1, "section": "A", "question_number": 1, "question_text": "HDFS architecture"},
        {"id": 2, "section": "A", "question_number": 2, "question_text": "Anatomy of file read and write operations"},
        {"id": 3, "section": "A", "question_number": 3, "question_text": "Working of YARN architecture"},
    ]
    mapped = segment_student_answers(pages, questions)
    qnums = {m["question"]["question_number"] for m in mapped}
    assert qnums == {1, 2}
    assert 3 not in qnums
