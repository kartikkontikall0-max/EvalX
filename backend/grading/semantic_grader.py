import re
import json
from typing import Dict, Any, List, Optional
import numpy as np
from rapidfuzz import fuzz

from config import Config
from ai_engine import encode_text, calculate_similarity
from .rubric import extract_rubric_concepts
from .math_verifier import verify_math_and_numeric_claims

_NEGATION_WORDS = {
    "no", "not", "never", "none", "neither", "nor", "nothing", "nowhere",
    "without", "zero", "lack", "lacks", "lacking", "cannot", "can't", "dont",
    "don't", "doesnt", "doesn't", "isnt", "isn't", "arent", "aren't",
    "unable", "fail", "fails", "failed", "absent", "impossible",
}

_ANTONYM_PAIRS = [
    ({"single", "one", "isolated", "standalone", "centralized"}, {"multiple", "distributed", "network", "connected"}),
    ({"volatile", "temporary"}, {"non-volatile", "permanent", "retains"}),
    ({"synchronous", "sequential", "serial"}, {"asynchronous", "concurrent", "simultaneously", "parallel"}),
    ({"expensive", "costly", "slow"}, {"cheap", "efficient", "fast"}),
    ({"static", "fixed"}, {"dynamic", "scalable", "expandable"}),
]

_FUNCTION_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "can", "could", "will", "would",
    "shall", "should", "may", "might", "must", "in", "on", "at", "by", "for",
    "with", "from", "to", "of", "as", "into", "over", "under", "through", "between",
    "where", "when", "while", "which", "that", "who", "whom", "whose", "because",
    "since", "so", "if", "then", "than", "also", "and", "or", "but", "they", "it",
    "its", "their", "this", "these", "those", "such", "each", "other", "more",
}


def _has_negation(text: str) -> bool:
    tokens = set(re.findall(r"[a-z']+", (text or "").lower()))
    return bool(tokens & _NEGATION_WORDS)


def _detect_contradiction(model_clause: str, student_clause: str) -> Optional[str]:
    m_low = (model_clause or "").lower()
    s_low = (student_clause or "").lower()
    m_neg = _has_negation(m_low)
    s_neg = _has_negation(s_low)

    # Check shared topic keywords with flipped polarity
    m_words = set(re.findall(r"[a-z]{4,}", m_low)) - _NEGATION_WORDS
    s_words = set(re.findall(r"[a-z]{4,}", s_low)) - _NEGATION_WORDS
    overlap = m_words & s_words

    if s_neg != m_neg and len(overlap) >= 2:
        # Avoid false positives on phrases like "without needing to know" in transparency
        if "without needing" in m_low and "without" in s_low:
            return None
        return f"Negated/opposite claim regarding: {', '.join(sorted(overlap)[:4])}"

    for set_a, set_b in _ANTONYM_PAIRS:
        if (m_words & set_b) and (s_words & set_a) and not (s_words & set_b):
            return f"Contradictory concept ({', '.join(sorted(s_words & set_a)[:2])} vs {', '.join(sorted(m_words & set_b)[:2])})"
        if (m_words & set_a) and (s_words & set_b) and not (s_words & set_a):
            return f"Contradictory concept ({', '.join(sorted(s_words & set_b)[:2])} vs {', '.join(sorted(m_words & set_a)[:2])})"
    return None


def _is_keyword_stuffing(student_answer: str) -> bool:
    """Detect bare buzzword lists lacking grammatical function words or sentence structure."""
    tokens = re.findall(r"[A-Za-z]+", (student_answer or "").lower())
    if len(tokens) < 6:
        return False
    func_hits = sum(1 for t in tokens if t in _FUNCTION_WORDS)
    func_ratio = func_hits / len(tokens)
    has_sentence_end = bool(re.search(r"[.!?]", student_answer))
    # Pure keyword dumps have almost no function words (articles/prepositions/auxiliaries)
    if func_ratio < 0.09 and not has_sentence_end:
        return True
    if func_ratio < 0.06 and len(tokens) >= 8:
        return True
    return False


def _fuzzy_keyword_score(keywords: List[str], student_text: str) -> float:
    """OCR- and spelling-resilient keyword coverage using rapidfuzz."""
    if not keywords:
        return 0.0
    s_tokens = re.findall(r"[a-z0-9_]+", (student_text or "").lower())
    if not s_tokens:
        return 0.0
    hits = 0.0
    for kw in keywords:
        if kw in student_text.lower():
            hits += 1.0
            continue
        best = max(fuzz.ratio(kw, st) for st in s_tokens)
        if best >= 80:
            hits += 0.85
        elif best >= 70:
            hits += 0.5
    return hits / len(keywords)


def _try_llm_judge(
    question_text: str,
    max_marks: float,
    model_answer: str,
    marking_criteria: Dict[str, Any],
    student_answer: str,
    subject_name: str,
    academic_level: str,
) -> Optional[Dict[str, Any]]:
    if not (Config.GEMINI_API_KEY or Config.OPENAI_API_KEY or (Config.OLLAMA_BASE_URL and Config.OLLAMA_TEXT_MODEL)):
        return None

    prompt = (
        "You are an expert academic examiner. Grade the student's answer fairly based on conceptual "
        "accuracy, relevance, completeness, logical consistency, and depth. Accept valid alternative "
        "explanations or examples not in the answer key. Penalize factual contradictions, wrong math, "
        "and keyword stuffing.\n\n"
        f"Subject: {subject_name or 'General'} ({academic_level or 'Undergraduate'})\n"
        f"Question: {question_text}\n"
        f"Maximum Marks: {max_marks}\n"
        f"Teacher Answer Key: {model_answer}\n"
        f"Marking Criteria: {json.dumps(marking_criteria or {})}\n"
        f"Student Answer: {student_answer}\n\n"
        "Return strict JSON:\n"
        "{\n"
        '  "ai_suggested_marks": <float 0..max_marks>,\n'
        '  "correct_concepts": ["..."],\n'
        '  "incorrect_concepts": ["..."],\n'
        '  "missing_concepts": ["..."],\n'
        '  "valid_alternative_explanations": ["..."],\n'
        '  "explanation": "Clear academic justification of marks and deductions.",\n'
        '  "confidence": <float 0..1>\n'
        "}"
    )

    try:
        if Config.GEMINI_API_KEY:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=Config.GEMINI_API_KEY)
            resp = client.models.generate_content(
                model=Config.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            data = json.loads(resp.text)
            data["ai_suggested_marks"] = round(
                max(0.0, min(float(max_marks), float(data.get("ai_suggested_marks", 0)))), 2
            )
            data["max_marks"] = float(max_marks)
            data["confidence"] = round(max(0.0, min(1.0, float(data.get("confidence", 0.85)))), 3)
            data["needs_review"] = data["confidence"] < 0.70
            data["method"] = "llm_judge"
            return data
    except Exception:
        pass

    try:
        if Config.OPENAI_API_KEY:
            import urllib.request

            payload = json.dumps(
                {
                    "model": Config.OPENAI_MODEL,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {Config.OPENAI_API_KEY}",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read().decode("utf-8"))
            data = json.loads(body["choices"][0]["message"]["content"])
            data["ai_suggested_marks"] = round(
                max(0.0, min(float(max_marks), float(data.get("ai_suggested_marks", 0)))), 2
            )
            data["max_marks"] = float(max_marks)
            data["confidence"] = round(max(0.0, min(1.0, float(data.get("confidence", 0.85)))), 3)
            data["needs_review"] = data["confidence"] < 0.70
            data["method"] = "llm_judge"
            return data
    except Exception:
        pass

    return None


def evaluate_answer_semantically(
    question_text: str,
    model_answer: str,
    student_answer: str,
    max_marks: float,
    marking_criteria: Optional[Dict[str, Any]] = None,
    subject_name: str = "",
    academic_level: str = "",
) -> Dict[str, Any]:
    """
    Hybrid Academic Semantic Evaluator returning transparent partial marks,
    concept coverage, contradictions, valid alternatives, confidence, and explanation.
    """
    max_marks = max(0.0, float(max_marks or 0.0))
    stu = (student_answer or "").strip()
    mod = (model_answer or "").strip()
    que = (question_text or "").strip()

    if not stu or len(re.findall(r"[A-Za-z0-9]+", stu)) == 0:
        return {
            "max_marks": max_marks,
            "ai_suggested_marks": 0.0,
            "similarity": 0.0,
            "correct_concepts": [],
            "incorrect_concepts": [],
            "missing_concepts": ["No student answer provided."],
            "valid_alternative_explanations": [],
            "explanation": "Answer is blank or contains no recognizable content (0 marks).",
            "confidence": 1.0,
            "needs_review": False,
            "method": "empty_guard",
        }

    # Optional external LLM-as-a-Judge when configured
    llm_res = _try_llm_judge(que, max_marks, mod, marking_criteria or {}, stu, subject_name, academic_level)
    if llm_res is not None:
        return llm_res

    # 1. Whole & chunked semantic similarity (answer-key and question relevance)
    overall_sim = max(0.0, calculate_similarity(mod, stu)) if mod else 0.0
    q_relevance = max(0.0, calculate_similarity(que, stu)) if que else 0.5

    # 2. Math / complexity / numeric verification
    math_res = verify_math_and_numeric_claims(mod, stu)

    # 3. Decompose student answer into sentences AND sub-clauses (do not split after "1." / "2.")
    base_clauses = [
        c.strip()
        for c in re.split(r"(?<!\b\d)(?<!\b\d\d)(?<=[.!?])\s+|\n+|;\s*", stu)
        if len(c.strip()) >= 6
    ]
    stu_clauses: List[str] = []
    for bc in base_clauses:
        stu_clauses.append(bc)
        if len(bc.split()) >= 14:
            for sub in re.split(r",\s+(?:and\s+)?|\band\b\s+(?=[a-z])", bc):
                sub = sub.strip(" ,.")
                if len(sub.split()) >= 3 and sub != bc:
                    stu_clauses.append(sub)
    if not stu_clauses:
        stu_clauses = [stu]

    # 4. Concept-level rubric alignment
    concepts = extract_rubric_concepts(que, mod, max_marks, marking_criteria)
    correct_concepts: List[str] = []
    missing_concepts: List[str] = []
    incorrect_concepts: List[str] = list(math_res["mismatches"])
    valid_alternatives: List[str] = []

    concept_scores: List[float] = []
    matched_stu_indices = set()

    stu_vecs = [encode_text(c) for c in stu_clauses]
    q_vec = encode_text(que) if que else None

    for c in concepts:
        c_vec = encode_text(c["text"])
        best_sim = -1.0
        best_idx = -1
        for idx, sv in enumerate(stu_vecs):
            sim = float(np.dot(c_vec, sv))
            if sim > best_sim:
                best_sim = sim
                best_idx = idx

        best_clause = stu_clauses[best_idx] if best_idx >= 0 else stu
        kw_score = _fuzzy_keyword_score(c["keywords"], stu)

        # Check negation/contradiction against best-aligned student clause
        contradiction = _detect_contradiction(c["text"], best_clause)
        if contradiction:
            incorrect_concepts.append(contradiction)
            concept_scores.append(0.0)
            continue

        # Combine semantic + OCR-tolerant fuzzy keyword match
        combined_c = max(best_sim, (0.70 * best_sim + 0.30 * kw_score))
        if combined_c >= 0.48 or (best_sim >= 0.40 and kw_score >= 0.45):
            correct_concepts.append(c["label"])
            matched_stu_indices.add(best_idx)
            # Full concept credit above 0.65, partial above 0.48
            c_credit = 1.0 if combined_c >= 0.65 else (0.55 + (combined_c - 0.48) / (0.65 - 0.48) * 0.45)
            concept_scores.append(min(1.0, c_credit))
        elif combined_c >= 0.39 and kw_score >= 0.32:
            correct_concepts.append(f"{c['label']} (partially addressed)")
            matched_stu_indices.add(best_idx)
            concept_scores.append(0.45)
        else:
            missing_concepts.append(c["label"])
            concept_scores.append(0.0)

    # 5. Recognize valid alternative explanations/examples relevant to the question
    if q_vec is not None:
        for idx, clause in enumerate(stu_clauses):
            if idx in matched_stu_indices:
                continue
            if _has_negation(clause):
                continue
            rel_to_q = float(np.dot(q_vec, stu_vecs[idx]))
            # Valid elaboration relevant to question even if absent from answer key
            if rel_to_q >= 0.38 and len(clause.split()) >= 4 and not _is_keyword_stuffing(clause):
                valid_alternatives.append(clause[:110] + ("..." if len(clause) > 110 else ""))

    # 6. Compute calibrated raw score
    concept_coverage = (sum(concept_scores) / len(concept_scores)) if concept_scores else overall_sim

    # Whole-answer semantic alignment protects paraphrased answers with different vocabulary
    if overall_sim >= 0.88 and not incorrect_concepts:
        raw_ratio = min(1.0, max(overall_sim, 0.85 * concept_coverage + 0.15))
    elif overall_sim >= 0.72 and concept_coverage >= 0.55 and not incorrect_concepts:
        raw_ratio = max(overall_sim, 0.55 * concept_coverage + 0.45 * overall_sim)
    elif concept_coverage > overall_sim and not incorrect_concepts:
        raw_ratio = 0.72 * concept_coverage + 0.28 * overall_sim
    else:
        raw_ratio = 0.60 * concept_coverage + 0.40 * overall_sim

    # Alternative-answer bonus (up to +0.15) when student provides valid non-key ideas
    if valid_alternatives and raw_ratio > 0.25:
        raw_ratio = min(1.0, raw_ratio + min(0.15, 0.07 * len(valid_alternatives)))

    # 7. Penalties & Safety Guards
    deduction_reasons: List[str] = []

    # Irrelevant / off-topic floor
    if overall_sim < 0.26 and q_relevance < 0.28 and len(correct_concepts) == 0:
        raw_ratio = 0.0
        deduction_reasons.append("Answer is unrelated to the question and model concepts.")

    # Contradiction penalty
    if incorrect_concepts:
        penalty = min(0.75, 0.28 * len(incorrect_concepts))
        raw_ratio = max(0.0, raw_ratio * (1.0 - penalty))
        deduction_reasons.append(f"Factual contradiction/error detected ({len(incorrect_concepts)} issue(s)).")

    # Math/Complexity override
    if math_res["has_math_claims"] and math_res["mismatches"]:
        raw_ratio = min(raw_ratio, 0.25 * math_res["math_accuracy"])
        deduction_reasons.append("; ".join(math_res["mismatches"]))

    # Keyword-stuffing cap
    stuffing = _is_keyword_stuffing(stu)
    if stuffing and raw_ratio > 0.25:
        raw_ratio = min(raw_ratio, 0.22)
        deduction_reasons.append("Keyword list detected without sufficient conceptual explanation.")

    # Depth/length adequacy check for high-mark questions
    stu_word_count = len(stu.split())
    if max_marks >= 5 and stu_word_count < 12 and raw_ratio > 0.45 and not math_res["has_math_claims"]:
        raw_ratio = min(raw_ratio, 0.40)
        deduction_reasons.append("Answer is too brief for the expected depth of a multi-mark question.")

    if missing_concepts:
        deduction_reasons.append(f"Missing {len(missing_concepts)} key concept(s).")

    raw_ratio = max(0.0, min(1.0, raw_ratio))
    # Snap near-perfect answers (>= 0.94 with zero errors) to full marks
    if raw_ratio >= 0.94 and not incorrect_concepts and not missing_concepts:
        raw_ratio = 1.0

    ai_marks = round(raw_ratio * max_marks, 2)

    # Confidence estimation
    margin_uncertainty = 0.12 if (0.35 <= raw_ratio <= 0.70) else 0.0
    conflict_uncertainty = 0.18 if (incorrect_concepts and overall_sim > 0.55) else 0.0
    confidence = round(max(0.35, min(0.96, 0.88 - margin_uncertainty - conflict_uncertainty)), 3)

    explanation_parts = [f"Suggested {ai_marks:.2f}/{max_marks:.2f} (concept coverage {concept_coverage*100:.0f}%, semantic match {overall_sim*100:.0f}%)."]
    if correct_concepts:
        explanation_parts.append(f"Correct: {'; '.join(correct_concepts[:5])}.")
    if valid_alternatives:
        explanation_parts.append(f"Valid additional/alternative points: {'; '.join(valid_alternatives[:3])}.")
    if deduction_reasons:
        explanation_parts.append("Deductions: " + " ".join(deduction_reasons))

    return {
        "max_marks": max_marks,
        "ai_suggested_marks": ai_marks,
        "similarity": round(overall_sim, 4),
        "correct_concepts": correct_concepts,
        "incorrect_concepts": incorrect_concepts,
        "missing_concepts": missing_concepts,
        "valid_alternative_explanations": valid_alternatives,
        "explanation": " ".join(explanation_parts),
        "confidence": confidence,
        "needs_review": confidence < 0.70 or bool(incorrect_concepts),
        "method": "hybrid_semantic_rubric_v1",
    }
