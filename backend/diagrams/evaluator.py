import os
import re
import json
import base64
from typing import Dict, Any, List, Optional

import cv2
from rapidfuzz import fuzz

from config import Config
from ai_engine import calculate_similarity


def _extract_expected_diagram_elements(question_text: str, model_answer: str) -> List[str]:
    """Extract likely component/label names from question + model answer."""
    combined = f"{question_text or ''}\n{model_answer or ''}"
    # Look for capitalized terms, acronyms (CPU, ALU, RAM, HDFS), or noun phrases after "components/labels/parts"
    acronyms = re.findall(r"\b[A-Z]{2,8}(?:\d+)?\b", combined)
    # Capitalized multi-word phrases inside model answer (e.g. Control Unit, DataNode)
    cap_phrases = re.findall(r"\b[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2}\b", combined)
    stop = {
        "Question", "Answer", "Maximum", "Marks", "Draw", "Explain", "Write",
        "Suggested", "Model", "Note", "Section", "The", "This", "These", "Key",
    }
    elements = []
    seen = set()
    for item in acronyms + cap_phrases:
        clean = item.strip()
        low = clean.lower()
        if len(clean) >= 2 and clean not in stop and low not in seen:
            seen.add(low)
            elements.append(clean)
    return elements[:12]


def _try_vlm_diagram_eval(
    image_path: str,
    question_text: str,
    model_answer: str,
    max_diagram_marks: float,
) -> Optional[Dict[str, Any]]:
    if not (Config.GEMINI_API_KEY or Config.OPENAI_API_KEY):
        return None
    if not os.path.isfile(image_path):
        return None
    with open(image_path, "rb") as f:
        img_bytes = f.read()

    prompt = (
        f"You are an academic examiner evaluating a student's drawn diagram.\n"
        f"Question: {question_text}\n"
        f"Reference Answer/Components: {model_answer}\n"
        f"Maximum Diagram Marks: {max_diagram_marks}\n\n"
        "Visually inspect the diagram image and return strict JSON with:\n"
        "{\n"
        '  "is_relevant": true/false,\n'
        '  "diagram_type": "flowchart|architecture|circuit|graph|illustration",\n'
        '  "correct_elements": ["..."],\n'
        '  "missing_elements": ["..."],\n'
        '  "incorrect_elements": ["..."],\n'
        '  "structural_accuracy": 0.0-1.0,\n'
        '  "suggested_marks": 0.0-max_diagram_marks,\n'
        '  "confidence": 0.0-1.0,\n'
        '  "explanation": "Concise visual critique explaining marks and deductions."\n'
        "}"
    )

    try:
        if Config.GEMINI_API_KEY:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=Config.GEMINI_API_KEY)
            resp = client.models.generate_content(
                model=Config.GEMINI_MODEL,
                contents=[types.Part.from_bytes(data=img_bytes, mime_type="image/png"), prompt],
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            data = json.loads(resp.text)
            data["suggested_marks"] = round(
                max(0.0, min(float(max_diagram_marks), float(data.get("suggested_marks", 0)))), 2
            )
            data["method"] = "vision_llm"
            return data
    except Exception:
        pass

    try:
        if Config.OPENAI_API_KEY:
            import urllib.request

            b64 = base64.b64encode(img_bytes).decode("ascii")
            payload = json.dumps(
                {
                    "model": Config.OPENAI_MODEL,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                            ],
                        }
                    ],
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
            data["suggested_marks"] = round(
                max(0.0, min(float(max_diagram_marks), float(data.get("suggested_marks", 0)))), 2
            )
            data["method"] = "vision_llm"
            return data
    except Exception:
        pass

    return None


def evaluate_diagram(
    diagram: Dict[str, Any],
    question_text: str,
    model_answer: str,
    max_diagram_marks: float,
) -> Dict[str, Any]:
    """
    Evaluate an extracted diagram visually + structurally.
    Uses Vision LLM when configured; otherwise performs OpenCV structural topology,
    connectivity, and component-label analysis (never relying on OCR text alone).
    """
    max_diagram_marks = max(0.0, float(max_diagram_marks or 0.0))
    image_path = diagram.get("image_path", "")

    vlm_res = _try_vlm_diagram_eval(image_path, question_text, model_answer, max_diagram_marks)
    if vlm_res is not None:
        return vlm_res

    feats = diagram.get("structural_features") or {}
    if isinstance(feats, str):
        try:
            feats = json.loads(feats)
        except Exception:
            feats = {}

    # Re-inspect visual image directly if structural features were not supplied
    if not feats and image_path and os.path.isfile(image_path):
        img = cv2.imread(image_path)
        if img is not None:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 50, 150)
            lines = cv2.HoughLinesP(edges, 1, 3.14159 / 180.0, 30, minLineLength=20, maxLineGap=8)
            cnts, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            rect_c = sum(
                1 for c in cnts
                if cv2.contourArea(c) > 200 and len(cv2.approxPolyDP(c, 0.03 * cv2.arcLength(c, True), True)) == 4
            )
            feats = {
                "rect_count": rect_c,
                "circle_count": 0,
                "poly_count": max(0, len([c for c in cnts if cv2.contourArea(c) > 200]) - rect_c),
                "horiz_lines": 0 if lines is None else len(lines) // 2,
                "vert_lines": 0 if lines is None else len(lines) // 2,
                "diag_lines": 0,
            }

    labels = diagram.get("labels") or diagram.get("detected_labels") or []
    if isinstance(labels, str):
        try:
            labels = json.loads(labels)
        except Exception:
            labels = [labels] if labels else []

    expected = _extract_expected_diagram_elements(question_text, model_answer)
    label_blob = " ".join(str(x) for x in labels).lower()

    correct_elements = []
    missing_elements = []
    for exp in expected:
        if exp.lower() in label_blob or any(fuzz.partial_ratio(exp.lower(), str(lb).lower()) >= 78 for lb in labels):
            correct_elements.append(exp)
        else:
            missing_elements.append(exp)

    # Structural richness & connectivity check
    shapes = int(feats.get("rect_count", 0)) + int(feats.get("circle_count", 0)) + int(feats.get("poly_count", 0))
    connectors = int(feats.get("horiz_lines", 0)) + int(feats.get("vert_lines", 0)) + int(feats.get("diag_lines", 0))

    struct_score = min(1.0, (shapes * 0.16) + (connectors * 0.08))
    if shapes >= 2 and connectors >= 2:
        struct_score = max(struct_score, 0.65)

    label_ratio = (len(correct_elements) / len(expected)) if expected else (0.7 if labels else 0.35)
    # Also check semantic relevance of diagram labels to question/model answer
    sem_rel = 0.5
    if labels:
        sem_rel = max(0.0, calculate_similarity(f"{question_text} {model_answer}", " ".join(labels)))

    is_relevant = bool(struct_score >= 0.35 and (sem_rel >= 0.22 or len(correct_elements) > 0 or not expected))
    if not is_relevant and struct_score < 0.25:
        combined_ratio = 0.0
    else:
        combined_ratio = min(1.0, (0.50 * struct_score) + (0.35 * label_ratio) + (0.15 * sem_rel))

    suggested_marks = round(combined_ratio * max_diagram_marks, 2) if max_diagram_marks > 0 else 0.0
    confidence = round(min(0.82, 0.40 + 0.25 * struct_score + 0.20 * (1.0 if labels else 0.0)), 3)

    notes = []
    notes.append(
        f"Detected {diagram.get('diagram_type', 'diagram')} with {shapes} structural shape(s) and {connectors} connecting line/edge segment(s)."
    )
    if correct_elements:
        notes.append(f"Matched labels: {', '.join(correct_elements[:6])}.")
    if missing_elements:
        notes.append(f"Expected elements not clearly labelled: {', '.join(missing_elements[:5])}.")
    if not is_relevant:
        notes.append("Low visual/label alignment with the question; teacher visual inspection required.")

    return {
        "is_relevant": is_relevant,
        "diagram_type": diagram.get("diagram_type", "labelled_illustration"),
        "correct_elements": correct_elements,
        "missing_elements": missing_elements,
        "incorrect_elements": [] if is_relevant else ["Diagram relevance or labels unclear"],
        "structural_accuracy": round(struct_score, 3),
        "suggested_marks": suggested_marks,
        "confidence": confidence,
        "explanation": " ".join(notes),
        "method": "cv_structural_and_label",
        "needs_review": confidence < 0.72 or not is_relevant,
    }
