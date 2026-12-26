import math
from grading import evaluate_answer_semantically, compute_combined_score


DS_QUESTION = "Write a short note on Distributed Systems. Explain its key characteristics."
DS_MODEL = (
    "A distributed system is a computing system in which multiple independent computers or nodes "
    "communicate and coordinate over a network to achieve a common goal. Distributed systems improve "
    "performance, reliability, scalability, and resource sharing. "
    "1. Geographical Distribution: Nodes are located in different physical places and communicate via LAN or internet. "
    "2. Resource Sharing: Nodes share processing power, storage, and data efficiently. "
    "3. Concurrency: Multiple nodes perform tasks simultaneously. "
    "4. Scalability: Easy to expand by adding more nodes. "
    "5. Fault Tolerance: System continues operating even if some nodes fail via redundancy. "
    "6. Transparency: System hides internal complexity from users."
)


def test_exact_and_paraphrased_answers():
    exact = evaluate_answer_semantically(DS_QUESTION, DS_MODEL, DS_MODEL, 10.0)
    assert exact["ai_suggested_marks"] >= 9.5

    para = evaluate_answer_semantically(
        DS_QUESTION,
        DS_MODEL,
        "A distributed computing environment connects separate autonomous machines over a network so they collaborate "
        "toward shared tasks. Machines sit in different locations, pool CPU and disk storage, execute operations in parallel, "
        "grow by adding servers, stay online through replication when hardware breaks, and mask internal distribution from end users.",
        10.0,
    )
    print(f"\n[Paraphrase] marks={para['ai_suggested_marks']}/10 | {para['explanation']}")
    assert para["ai_suggested_marks"] >= 7.5


def test_computer_applications_partial_and_alternative_example():
    q = "Explain applications of computers in different fields."
    key = (
        "1. Education: Computers are used in e-learning, digital classrooms, and online research. "
        "2. Business: Used for accounting, inventory, and enterprise management. "
        "3. Healthcare: Used in medical imaging, patient records, and diagnostics. "
        "4. Banking: Used for ATMs, online transactions, and fraud detection. "
        "5. Communication: Used for email, video conferencing, and networking."
    )
    stu = "Computers are used in education for online learning, in banking for digital payments, and in social media to connect people globally."
    res = evaluate_answer_semantically(q, key, stu, 5.0)
    print(f"\n[Partial + Alternative] marks={res['ai_suggested_marks']}/5 | alt={res['valid_alternative_explanations']} | {res['explanation']}")
    assert 2.0 <= res["ai_suggested_marks"] <= 4.2


def test_contradiction_negation_and_keyword_stuffing_penalized():
    neg = evaluate_answer_semantically(
        DS_QUESTION,
        DS_MODEL,
        "A distributed system runs on a single isolated computer with no network communication, no concurrency, "
        "no scalability, and zero fault tolerance.",
        10.0,
    )
    print(f"\n[Negation] marks={neg['ai_suggested_marks']}/10 | incorrect={neg['incorrect_concepts']}")
    assert neg["ai_suggested_marks"] <= 3.5
    assert len(neg["incorrect_concepts"]) >= 1

    stuffing = evaluate_answer_semantically(
        DS_QUESTION,
        DS_MODEL,
        "distributed systems nodes network concurrency scalability fault tolerance transparency resource sharing",
        10.0,
    )
    print(f"\n[Keyword stuffing] marks={stuffing['ai_suggested_marks']}/10 | {stuffing['explanation']}")
    assert stuffing["ai_suggested_marks"] <= 3.0


def test_irrelevant_and_empty_get_zero():
    irr = evaluate_answer_semantically(
        DS_QUESTION,
        DS_MODEL,
        "Photosynthesis is the process by which green plants convert sunlight into chemical energy using chlorophyll.",
        10.0,
    )
    emp = evaluate_answer_semantically(DS_QUESTION, DS_MODEL, "   ", 10.0)
    print(f"\n[Irrelevant] marks={irr['ai_suggested_marks']}/10 | [Empty] marks={emp['ai_suggested_marks']}/10")
    assert irr["ai_suggested_marks"] == 0.0
    assert emp["ai_suggested_marks"] == 0.0


def test_math_complexity_wrong_vs_right():
    q = "What is the time and space complexity of binary search?"
    key = "The time complexity of binary search is O(log n) and space complexity is O(1)."
    wrong = evaluate_answer_semantically(q, key, "The time complexity of binary search is O(n^2) and space complexity is O(n).", 5.0)
    right = evaluate_answer_semantically(q, key, "Binary search runs in O(log n) time and O(1) auxiliary space.", 5.0)
    print(f"\n[Math wrong vs right] wrong={wrong['ai_suggested_marks']}/5 right={right['ai_suggested_marks']}/5")
    assert right["ai_suggested_marks"] >= 4.2
    assert wrong["ai_suggested_marks"] <= 1.5
    assert len(wrong["incorrect_concepts"]) >= 1


def test_combined_written_and_diagram_scoring_bounds():
    written = {"ai_suggested_marks": 6.0, "max_marks": 10.0}
    diags = [{"suggested_marks": 2.5, "max_diagram_marks": 3.0}]
    comb = compute_combined_score(written, diags, max_marks=10.0, diagram_expected=True, diagram_max_marks=3.0)
    assert comb["written_max_marks"] == 7.0
    assert comb["diagram_max_marks"] == 3.0
    assert comb["combined_marks"] <= 10.0
    assert math.isclose(comb["combined_marks"], round(0.6 * 7.0 + 2.5, 2), rel_tol=1e-5)
