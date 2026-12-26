import os
import re
import copy
import gc
import hashlib
import json
import base64
import threading
import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple, Callable

import cv2
import numpy as np
import pymupdf
import pytesseract
from PIL import Image

from config import Config
from .preprocessor import (
    preprocess_page_image,
    rotate_by_angle,
    make_tesseract_binary,
)
from .verifier import (
    build_glossary,
    count_ascii_alnum,
    count_cjk_chars,
    has_cjk_artifact,
    inspect_line_for_flags,
    is_line_suspect,
)

_rapid_lock = threading.Lock()
_rapid_ocr = None
_rapid_rec_label = "ch_ppocrv4"
_ppocr_v6_lock = threading.Lock()
_ppocr_v6_ocr = None
_trocr_lock = threading.Lock()
_trocr_processor = None
_trocr_model = None

_HYBRID_QWEN_PROMPT = (
    "Transcribe only the text visibly written in this handwritten document. "
    "Preserve the original words, spelling, punctuation, technical terms, code expressions, "
    "paragraph order and line order. Do not summarize, correct grammar, complete unfinished words, "
    "guess missing content, or add explanations. If a word cannot be read, mark it as [UNCLEAR]. "
    "Never invent text."
)


def get_active_rec_label() -> str:
    """Return the active RapidOCR recognition model identifier."""
    _get_rapid_ocr()
    return _rapid_rec_label


def _get_rapid_ocr():
    """
    Singleton RapidOCR tuned for handwritten exam sheets without edge clipping.
    Prefers the bundled offline English PP-OCRv5 mobile ONNX recognizer when present
    and Config.OCR_REC_ENGINE is 'auto' or 'en_ppocrv5', with automatic fallback to
    the default RapidOCR ch_PP-OCRv4 recognizer.
    """
    global _rapid_ocr, _rapid_rec_label
    if _rapid_ocr is None:
        with _rapid_lock:
            if _rapid_ocr is None:
                from rapidocr_onnxruntime import RapidOCR

                cpu_n = os.cpu_count() or 4
                intra = max(2, min(8, cpu_n // 2))
                kwargs: Dict[str, Any] = {
                    # Disable crop-level 180-deg classifier: on upright handwritten
                    # pages it silently flips short/cursive word crops upside-down
                    # (e.g. "It improves" -> "srnoedw tI", "Easy" -> "h003", "the" -> "0 Y").
                    # Page-level 0/90/180/270 orientation is handled safely below.
                    "use_cls": False,
                    "text_score": 0.25,
                    "det_limit_side_len": 1280,
                    "det_limit_type": "min",
                    "det_thresh": 0.18,
                    "det_box_thresh": 0.25,
                    "det_unclip_ratio": 1.90,
                    "max_side_len": 2400,
                    "intra_op_num_threads": intra,
                    "inter_op_num_threads": 2,
                }
                v5_onnx = os.path.join(Config.BASE_DIR, "models", "en_PP-OCRv5_mobile.onnx")
                v5_dict = os.path.join(Config.BASE_DIR, "models", "en_PP-OCRv5_dict.txt")
                if Config.OCR_REC_ENGINE in ("auto", "en_ppocrv5") and os.path.isfile(v5_onnx) and os.path.isfile(v5_dict):
                    kwargs["rec_model_path"] = v5_onnx
                    kwargs["rec_keys_path"] = v5_dict
                    _rapid_rec_label = "en_ppocrv5"
                else:
                    _rapid_rec_label = "ch_ppocrv4"

                try:
                    _rapid_ocr = RapidOCR(**kwargs)
                except Exception:
                    # Safe fallback to default bundled model if custom model fails to load
                    kwargs.pop("rec_model_path", None)
                    kwargs.pop("rec_keys_path", None)
                    _rapid_rec_label = "ch_ppocrv4"
                    _rapid_ocr = RapidOCR(**kwargs)
    return _rapid_ocr


def _get_trocr():
    global _trocr_processor, _trocr_model
    if _trocr_processor is None or _trocr_model is None:
        with _trocr_lock:
            if _trocr_processor is None or _trocr_model is None:
                from transformers import TrOCRProcessor, VisionEncoderDecoderModel

                _trocr_processor = TrOCRProcessor.from_pretrained(
                    "microsoft/trocr-base-handwritten", local_files_only=True
                )
                _trocr_model = VisionEncoderDecoderModel.from_pretrained(
                    "microsoft/trocr-base-handwritten", local_files_only=True
                )
                _trocr_model.eval()
    return _trocr_processor, _trocr_model


@dataclass
class OCRLine:
    text: str
    confidence: float  # 0..100
    bbox: List[int]    # [x1, y1, x2, y2]
    uncertain: bool = False
    source: str = "rapidocr"


@dataclass
class OCRPageResult:
    page_number: int
    text: str
    confidence: float
    method: str
    width: int
    height: int
    rotation_applied: float = 0.0
    page_type: str = "unknown"
    lines: List[OCRLine] = field(default_factory=list)
    tables: List[Any] = field(default_factory=list)
    flagged_regions: List[Dict[str, Any]] = field(default_factory=list)
    preprocessed_image: Optional[np.ndarray] = None
    original_image: Optional[np.ndarray] = None
    source_page_number: int = 1
    region_label: str = "full"
    was_split: bool = False
    crop_bbox_in_upright: Optional[List[int]] = None
    incomplete_ocr: bool = False
    fallback_used: bool = False
    abort_reason: Optional[str] = None
    reader_evidence: Dict[str, Any] = field(default_factory=dict)


def hybrid_assets_available() -> bool:
    """Return True when Qwen3-VL-2B GGUF + llama-server + PP-OCRv6 Medium are locally available."""
    if not Config.ENABLE_HYBRID_HANDWRITING_OCR:
        return False
    assets = Config.hybrid_ocr_assets()
    return bool(
        assets.get("llama_server_exe")
        and assets.get("qwen_model_gguf")
        and assets.get("qwen_mmproj_gguf")
        and assets.get("ppocrv6_rec_onnx")
        and assets.get("ppocrv6_rec_dict")
    )


def _get_ppocr_v6():
    """Singleton RapidOCR backed by PP-OCRv6 Medium recognizer when configured/present."""
    global _ppocr_v6_ocr
    if _ppocr_v6_ocr is None:
        with _ppocr_v6_lock:
            if _ppocr_v6_ocr is None:
                assets = Config.hybrid_ocr_assets()
                rec_p = assets.get("ppocrv6_rec_onnx")
                dict_p = assets.get("ppocrv6_rec_dict")
                if not (rec_p and dict_p):
                    return None
                from rapidocr_onnxruntime import RapidOCR

                cpu_n = os.cpu_count() or 4
                intra = max(2, min(6, cpu_n // 2))
                _ppocr_v6_ocr = RapidOCR(
                    rec_model_path=rec_p,
                    rec_keys_path=dict_p,
                    use_cls=False,
                    text_score=0.25,
                    det_limit_side_len=1280,
                    det_limit_type="min",
                    det_thresh=0.18,
                    det_box_thresh=0.25,
                    det_unclip_ratio=1.90,
                    max_side_len=2400,
                    intra_op_num_threads=intra,
                    inter_op_num_threads=2,
                )
    return _ppocr_v6_ocr


def _extract_paddle_lines_bgr(
    ocr_inst,
    img_bgr: np.ndarray,
    pre_img: Optional[np.ndarray] = None,
) -> Tuple[List[Dict[str, Any]], np.ndarray, Dict[str, Any]]:
    """Run stroke-preserving preprocessing + RapidOCR det/rec grouped into horizontal reading rows."""
    empty_stats: Dict[str, Any] = {
        "n_raw_boxes": 0,
        "mean_score": 0.0,
        "p25_score": 0.0,
        "frac_below_90": 1.0,
        "cjk_chars": 0,
    }
    if pre_img is None:
        pre_img, _ = preprocess_page_image(img_bgr, remove_ruling_lines=True, run_osd=False)
    boxes, _ = ocr_inst.text_det(pre_img)
    if boxes is None or len(boxes) == 0:
        return [], pre_img, empty_stats
    crops = ocr_inst.get_crop_img_list(pre_img, boxes)
    rec_res, _ = ocr_inst.text_rec(crops)
    raw_items: List[Dict[str, Any]] = []
    scores_kept: List[float] = []
    cjk_total = 0
    for box, (txt, score) in zip(boxes, rec_res):
        t = (txt or "").strip()
        sc = float(score)
        if not t or sc < 0.25:
            continue
        xs = [int(p[0]) for p in box]
        ys = [int(p[1]) for p in box]
        raw_items.append({"text": t, "score": sc, "bbox": [min(xs), min(ys), max(xs), max(ys)]})
        scores_kept.append(sc)
        cjk_total += count_cjk_chars(t)
    if not raw_items:
        return [], pre_img, empty_stats

    med_h = float(np.median([max(10, it["bbox"][3] - it["bbox"][1]) for it in raw_items]))
    y_tol = max(10.0, med_h * 0.52)
    raw_items.sort(key=lambda it: ((it["bbox"][1] + it["bbox"][3]) * 0.5, it["bbox"][0]))
    rows: List[List[Dict[str, Any]]] = []
    for it in raw_items:
        cy = (it["bbox"][1] + it["bbox"][3]) * 0.5
        if rows:
            rcy = float(np.mean([(x["bbox"][1] + x["bbox"][3]) * 0.5 for x in rows[-1]]))
            if abs(cy - rcy) <= y_tol:
                rows[-1].append(it)
                continue
        rows.append([it])

    out: List[Dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda it: it["bbox"][0])
        out.append(
            {
                "text": " ".join(it["text"] for it in row if it["text"]),
                "confidence": round(float(np.mean([it["score"] for it in row])), 4),
                "bbox": [
                    min(it["bbox"][0] for it in row),
                    min(it["bbox"][1] for it in row),
                    max(it["bbox"][2] for it in row),
                    max(it["bbox"][3] for it in row),
                ],
            }
        )
    stats = {
        "n_raw_boxes": len(scores_kept),
        "mean_score": round(float(np.mean(scores_kept)), 4),
        "p25_score": round(float(np.percentile(scores_kept, 25)), 4),
        "frac_below_90": round(sum(1 for s in scores_kept if s < 0.90) / max(len(scores_kept), 1), 4),
        "cjk_chars": cjk_total,
    }
    return out, pre_img, stats


def _run_selective_v5_on_line_boxes(
    ocr_v5,
    pre_img: np.ndarray,
    v6_lines: List[Dict[str, Any]],
    flagged_indices: List[int],
) -> Dict[int, str]:
    """
    Run PP-OCRv5 ONLY via batched text_rec() on pre-padded line crops from PP-OCRv6 boxes.
    Avoids running expensive full-page PP-OCRv5 detection or recognizing clean prose lines.
    """
    if ocr_v5 is None or not flagged_indices or pre_img is None or pre_img.size == 0:
        return {}
    h, w = pre_img.shape[:2]
    crop_indices: List[int] = []
    crops: List[np.ndarray] = []
    for vi in flagged_indices:
        if vi < 0 or vi >= len(v6_lines):
            continue
        bb = v6_lines[vi].get("bbox")
        if not bb or len(bb) != 4:
            continue
        x1, y1, x2, y2 = int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3])
        bh = max(12, y2 - y1)
        pad_x = max(8, int(bh * 0.20))
        pad_y = max(3, int(bh * 0.10))
        cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
        cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
        if cx2 <= cx1 + 4 or cy2 <= cy1 + 4:
            continue
        crop = pre_img[cy1:cy2, cx1:cx2]
        if crop.size == 0:
            continue
        crop_indices.append(vi)
        crops.append(crop)
    if not crops:
        return {}
    rec_out, _ = ocr_v5.text_rec(crops)
    v5_map: Dict[int, str] = {}
    for vi, (txt, sc) in zip(crop_indices, rec_out):
        t = (txt or "").strip()
        if t and float(sc) >= 0.25:
            v5_map[vi] = t
    return v5_map


def _should_skip_qwen(page_type: str, v6_stats: Dict[str, Any]) -> bool:
    """Skip Qwen safely on clean printed/typed scans where PP-OCRv6 is near-perfect."""
    if not Config.OCR_FAST_PRINTED_SKIP_QWEN:
        return False
    if page_type != "scanned_printed":
        return False
    return (
        int(v6_stats.get("n_raw_boxes", 0)) >= 3
        and float(v6_stats.get("mean_score", 0.0)) >= 0.965
        and float(v6_stats.get("p25_score", 0.0)) >= 0.940
        and float(v6_stats.get("frac_below_90", 1.0)) <= 0.05
        and int(v6_stats.get("cjk_chars", 0)) == 0
    )


def _create_qwen_client():
    from .qwen_client import QwenLocalClient

    assets = Config.hybrid_ocr_assets()
    log_p = os.path.join(Config.BASE_DIR, "logs", "qwen_ocr_server.log")
    return QwenLocalClient(
        llama_server_exe=assets["llama_server_exe"],
        model_gguf=assets["qwen_model_gguf"],
        mmproj_gguf=assets["qwen_mmproj_gguf"],
        port=Config.QWEN_PORT,
        threads=Config.QWEN_THREADS,
        ctx_size=Config.QWEN_CTX_SIZE,
        image_max_tokens=Config.QWEN_IMAGE_MAX_TOKENS,
        max_tokens=Config.QWEN_MAX_TOKENS,
        request_timeout_s=Config.QWEN_REQUEST_TIMEOUT_S,
        max_rss_mb=Config.QWEN_MAX_RSS_MB,
        repeat_penalty=Config.QWEN_REPEAT_PENALTY,
        repeat_last_n=Config.QWEN_REPEAT_LAST_N,
        dry_multiplier=Config.QWEN_DRY_MULTIPLIER,
        dry_base=Config.QWEN_DRY_BASE,
        dry_allowed_length=Config.QWEN_DRY_ALLOWED_LENGTH,
        dry_penalty_last_n=Config.QWEN_DRY_PENALTY_LAST_N,
        log_path=log_p,
    )


def clean_ocr_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Rejoin line-break hyphenated words (e.g. "refle-\ncts" -> "reflects")
    text = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)
    # Restore missing space after comma/semicolon/colon/period before a letter
    # while protecting IP addresses, decimals, abbreviations (e.g., i.e.), and extensions
    text = re.sub(r"([,;:])([A-Za-z])", r"\1 \2", text)
    text = re.sub(r"(?<=[a-z]{2})\.([A-Z][a-z])", r". \1", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _dedupe_row_lines(row: List[OCRLine]) -> List[OCRLine]:
    """Remove duplicate/heavily overlapping OCR fragments on the same horizontal row,
    and trim tiny 1-2 character seam duplicates when adjacent boxes physically overlap."""
    if len(row) <= 1:
        return row
    row_sorted = sorted(row, key=lambda ln: (ln.bbox[0], -ln.confidence))
    kept: List[OCRLine] = []
    for ln in row_sorted:
        if not kept:
            kept.append(ln)
            continue
        prev = kept[-1]
        ox1 = max(prev.bbox[0], ln.bbox[0])
        ox2 = min(prev.bbox[2], ln.bbox[2])
        overlap_w = max(0, ox2 - ox1)
        min_w = max(1, min(prev.bbox[2] - prev.bbox[0], ln.bbox[2] - ln.bbox[0]))
        if overlap_w / min_w > 0.65:
            # Keep the higher-confidence / longer fragment
            if (ln.confidence, len(ln.text)) > (prev.confidence, len(prev.text)):
                kept[-1] = ln
            continue
        # If an adjacent tiny box is an isolated duplicate of the seam character
        # (never slice characters off a multi-character word), drop the duplicate char box.
        if overlap_w > 0:
            pt = prev.text.rstrip()
            nt = ln.text.lstrip()
            if len(pt) >= 2 and len(nt) == 1 and pt[-1].lower() == nt.lower():
                continue
            if len(nt) >= 2 and len(pt) == 1 and nt[0].lower() == pt.lower():
                kept[-1] = ln
                continue
        kept.append(ln)
    return kept


def _cluster_lines_into_rows(lines: List[OCRLine]) -> Tuple[List[List[OCRLine]], float]:
    """Cluster bounding-box fragments into reading-order rows using running row center-Y."""
    if not lines:
        return [], 24.0
    heights = [max(10, ln.bbox[3] - ln.bbox[1]) for ln in lines]
    median_h = float(np.median(heights)) if heights else 24.0
    y_tol = max(10.0, median_h * 0.52)

    sorted_raw = sorted(lines, key=lambda ln: ((ln.bbox[1] + ln.bbox[3]) * 0.5, ln.bbox[0]))
    rows: List[List[OCRLine]] = []
    for ln in sorted_raw:
        cy = (ln.bbox[1] + ln.bbox[3]) * 0.5
        if rows:
            row_cy = float(np.mean([(x.bbox[1] + x.bbox[3]) * 0.5 for x in rows[-1]]))
            if abs(cy - row_cy) <= y_tol:
                rows[-1].append(ln)
                continue
        rows.append([ln])

    cleaned_rows = [_dedupe_row_lines(r) for r in rows]
    return cleaned_rows, median_h


def _reconstruct_paragraphs(lines: List[OCRLine]) -> str:
    """Sort bounding-box lines into reading order, preserving paragraph breaks and numbering."""
    if not lines:
        return ""

    rows, median_h = _cluster_lines_into_rows(lines)
    out_lines = []
    prev_bottom = None
    for row in rows:
        row.sort(key=lambda ln: ln.bbox[0])
        row_top = min(ln.bbox[1] for ln in row)
        row_bottom = max(ln.bbox[3] for ln in row)
        row_text = " ".join(ln.text.strip() for ln in row if ln.text.strip())
        if not row_text:
            continue
        if prev_bottom is not None and (row_top - prev_bottom) > median_h * 1.35:
            out_lines.append("")
        out_lines.append(row_text)
        prev_bottom = row_bottom

    return clean_ocr_text("\n".join(out_lines))


def _run_tesseract_with_boxes(image: np.ndarray, psm: int = 6) -> tuple[List[OCRLine], float]:
    binary = make_tesseract_binary(image)
    data = pytesseract.image_to_data(
        binary,
        config=f"--oem 3 --psm {psm}",
        output_type=pytesseract.Output.DICT,
    )
    lines_map: Dict[tuple, Dict[str, Any]] = {}
    confs = []
    n = len(data["text"])
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except Exception:
            conf = 0.0
        if conf >= 0:
            confs.append(conf)
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        entry = lines_map.setdefault(
            key,
            {"words": [], "confs": [], "x1": x, "y1": y, "x2": x + w, "y2": y + h},
        )
        entry["words"].append(word)
        if conf >= 0:
            entry["confs"].append(conf)
        entry["x1"] = min(entry["x1"], x)
        entry["y1"] = min(entry["y1"], y)
        entry["x2"] = max(entry["x2"], x + w)
        entry["y2"] = max(entry["y2"], y + h)

    ocr_lines = []
    for entry in lines_map.values():
        line_conf = float(sum(entry["confs"]) / len(entry["confs"])) if entry["confs"] else 0.0
        text = " ".join(entry["words"])
        ocr_lines.append(
            OCRLine(
                text=text,
                confidence=round(line_conf, 2),
                bbox=[int(entry["x1"]), int(entry["y1"]), int(entry["x2"]), int(entry["y2"])],
                uncertain=line_conf < 55.0,
                source="tesseract",
            )
        )
    avg_conf = float(sum(confs) / len(confs)) if confs else 0.0
    return ocr_lines, round(avg_conf, 2)


def _verify_line_with_trocr(crop_bgr: np.ndarray) -> Optional[str]:
    """Selective tight-line TrOCR verification with repetition guard."""
    if not Config.ENABLE_TROCR_FALLBACK:
        return None
    try:
        import torch

        proc, model = _get_trocr()
        pil = Image.fromarray(cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB))
        px = proc(images=pil, return_tensors="pt").pixel_values
        with torch.no_grad():
            ids = model.generate(
                px,
                max_new_tokens=48,
                no_repeat_ngram_size=3,
                early_stopping=True,
            )
        txt = proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        # Reject degenerate outputs
        if not txt or len(txt) > 180:
            return None
        return txt
    except Exception:
        return None


def _try_vision_llm_ocr(image: np.ndarray) -> Optional[Dict[str, Any]]:
    """Optional Google-Lens-class Vision LLM OCR when GEMINI_API_KEY / OPENAI_API_KEY / OLLAMA is set."""
    if not (Config.GEMINI_API_KEY or Config.OPENAI_API_KEY or (Config.OLLAMA_BASE_URL and Config.OLLAMA_VISION_MODEL)):
        return None
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return None
    img_bytes = buf.tobytes()

    prompt = (
        "Transcribe ALL printed and handwritten text from this exam answer sheet page accurately. "
        "Preserve question numbers (e.g. Q1., 10)), paragraph breaks, mathematical formulas/symbols, "
        "and bullet points. If a word is genuinely illegible, write [ILLEGIBLE]. "
        "Return strict JSON: {\"text\": \"...\", \"confidence\": 0-100, \"uncertain_phrases\": [\"...\"]}."
    )

    try:
        if Config.GEMINI_API_KEY:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=Config.GEMINI_API_KEY)
            resp = client.models.generate_content(
                model=Config.GEMINI_MODEL,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                    prompt,
                ],
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            data = json.loads(resp.text)
            if data.get("text"):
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
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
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
            if data.get("text"):
                return data
    except Exception:
        pass

    return None


def _verify_lines_with_trocr_batch(crops_bgr: List[np.ndarray]) -> List[Optional[str]]:
    """Optional batched TrOCR secondary reader for advisory teacher hints ONLY."""
    if not Config.ENABLE_TROCR_FALLBACK or not crops_bgr:
        return [None] * len(crops_bgr)
    try:
        import torch

        proc, model = _get_trocr()
        pils = [Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB)) for c in crops_bgr]
        px = proc(images=pils, return_tensors="pt").pixel_values
        with torch.inference_mode():
            ids = model.generate(
                px,
                max_new_tokens=56,
                no_repeat_ngram_size=3,
                early_stopping=True,
            )
        decoded = proc.batch_decode(ids, skip_special_tokens=True)
        out: List[Optional[str]] = []
        for txt in decoded:
            t = (txt or "").strip()
            out.append(t if (t and len(t) <= 180) else None)
        return out
    except Exception:
        return [None] * len(crops_bgr)


def _run_rapidocr_with_orientation(image: np.ndarray):
    """
    Run RapidOCR on the page, checking 90/270 only when text boxes look vertical
    or sparse, and checking 180 only when confidence is very low. Never flips an
    already-readable upright page upside-down (fixes catastrophic OSD 180 flips).
    """
    ocr = _get_rapid_ocr()

    def _run_once(img):
        res, _ = ocr(img)
        if not res:
            return [], 0.0, 0.0, 0.0
        lines = []
        upright_score = 0.0
        vertical_count = 0
        for box, txt, score in res:
            t = (txt or "").strip()
            if not t:
                continue
            xs = [int(p[0]) for p in box]
            ys = [int(p[1]) for p in box]
            x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
            conf = round(float(score) * 100.0, 2)
            bw, bh = max(1, x2 - x1), max(1, y2 - y1)
            ascii_len = count_ascii_alnum(t)
            cjk_penalty = count_cjk_chars(t) * 0.5
            if bw >= bh:
                upright_score += float(score) * max(1.0, ascii_len - cjk_penalty)
            else:
                vertical_count += 1
                upright_score -= float(score) * max(1, len(t)) * 0.5
            lines.append(
                OCRLine(
                    text=t,
                    confidence=conf,
                    bbox=[x1, y1, x2, y2],
                    uncertain=conf < 65.0 or has_cjk_artifact(t),
                    source="rapidocr",
                )
            )
        mean_c = sum(l.confidence for l in lines) / max(len(lines), 1)
        vert_ratio = vertical_count / max(len(lines), 1)
        return lines, round(mean_c, 2), upright_score, vert_ratio

    lines, mean_c, score0, vert_ratio = _run_once(image)
    h, w = image.shape[:2]

    # Check 90/270 if boxes look vertical, landscape without strong upright text, or sparse
    best = (lines, mean_c, score0, 0, image)
    if vert_ratio > 0.35 or (w > h * 1.15 and score0 < 40) or len(lines) < 3:
        for rot in (90, 270):
            cand = rotate_by_angle(image, rot)
            clines, cmean, cscore, _ = _run_once(cand)
            if cscore > best[2] * 1.15:
                best = (clines, cmean, cscore, rot, cand)
    # Check 180 ONLY when initial result is genuinely poor/unreadable
    elif mean_c < 52.0:
        cand = rotate_by_angle(image, 180)
        clines, cmean, cscore, _ = _run_once(cand)
        if cscore > best[2] * 1.35 and cmean > best[1] + 10.0:
            best = (clines, cmean, cscore, 180, cand)

    return best[0], best[1], best[3], best[4]


def _refine_suspect_rows_with_padded_rec(
    pre_img: np.ndarray,
    lines: List[OCRLine],
    max_rows: int = 10,
) -> int:
    """
    Re-recognize suspect visual rows using generously padded full-line crops via
    RapidOCR's cached recognizer (no extra detection pass, fast ONNX batching).
    Replaces a row's fragment join ONLY when the padded full-line pass has higher
    confidence, fewer CJK artifacts, and preserves text length (no truncation).
    """
    if not lines:
        return 0
    ocr = _get_rapid_ocr()
    h, w = pre_img.shape[:2]
    rows, median_h = _cluster_lines_into_rows(lines)

    candidates = []
    for row in rows:
        if len(row) < 1:
            continue
        row_text = " ".join(ln.text.strip() for ln in row if ln.text.strip())
        row_conf = float(np.mean([ln.confidence for ln in row]))
        # Restrict axis-aligned re-recognition to genuinely weak/garbled rows so slanted
        # handwriting never regresses from vertical neighbor bleed.
        if not (row_conf < 65.0 or has_cjk_artifact(row_text)):
            continue
        x1 = min(ln.bbox[0] for ln in row)
        y1 = min(ln.bbox[1] for ln in row)
        x2 = max(ln.bbox[2] for ln in row)
        y2 = max(ln.bbox[3] for ln in row)
        bh = max(12, y2 - y1)
        if (x2 - x1) < bh * 1.4:
            continue
        pad_x = int(max(8, bh * 0.22))
        pad_y = int(max(2, bh * 0.06))
        cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
        cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
        crop = pre_img[cy1:cy2, cx1:cx2]
        if crop.size == 0:
            continue
        candidates.append((row, row_text, row_conf, [cx1, cy1, cx2, cy2], crop))

    if not candidates:
        return 0

    # Prioritize CJK-contaminated and lowest-confidence rows first
    candidates.sort(key=lambda c: (0 if has_cjk_artifact(c[1]) else 1, c[2]))
    candidates = candidates[:max_rows]

    try:
        rec_out, _ = ocr.text_rec([c[4] for c in candidates])
    except Exception:
        return 0

    improved_rows = 0
    to_remove = set()
    to_add: List[OCRLine] = []

    for (row, old_text, old_conf, bbox, _), rec_item in zip(candidates, rec_out):
        new_text = (rec_item[0] or "").strip()
        new_conf = round(float(rec_item[1]) * 100.0, 2)
        if not new_text:
            continue
        old_cjk = count_cjk_chars(old_text)
        new_cjk = count_cjk_chars(new_text)
        # Accept ONLY with clear evidence: fewer CJK artifacts or meaningfully higher confidence,
        # without silently truncating substantial content
        better_cjk = new_cjk < old_cjk and len(new_text) >= len(old_text) * 0.72 and new_conf >= 55.0
        better_conf = new_cjk <= old_cjk and new_conf >= max(75.0, old_conf + 6.0) and len(new_text) >= len(old_text) * 0.85
        if better_cjk or better_conf:
            for ln in row:
                to_remove.add(id(ln))
            to_add.append(
                OCRLine(
                    text=new_text,
                    confidence=new_conf,
                    bbox=bbox,
                    uncertain=new_conf < 65.0 or has_cjk_artifact(new_text),
                    source="rapidocr_padded_line",
                )
            )
            improved_rows += 1

    if improved_rows:
        lines[:] = [ln for ln in lines if id(ln) not in to_remove] + to_add
    return improved_rows


def ocr_image_array(image: np.ndarray, page_number: int = 1, extra_terms: Optional[List[str]] = None) -> OCRPageResult:
    """Run stroke-preserving preprocessing + tiered OCR + evidence-based verification."""
    pre_img, meta = preprocess_page_image(image, remove_ruling_lines=True, run_osd=False)
    h, w = pre_img.shape[:2]

    # Optional Vision LLM first when configured (Google Lens-class accuracy)
    vlm = _try_vision_llm_ocr(pre_img)
    if vlm and vlm.get("text"):
        v_text = clean_ocr_text(vlm["text"])
        v_conf = float(vlm.get("confidence", 90.0))
        flagged = [{"phrase": p, "reason": "Vision OCR marked uncertain"} for p in (vlm.get("uncertain_phrases") or [])]
        return OCRPageResult(
            page_number=page_number,
            text=v_text,
            confidence=round(v_conf, 2),
            method="vision_llm",
            width=w,
            height=h,
            rotation_applied=meta["rotation_applied"],
            lines=[OCRLine(text=v_text, confidence=v_conf, bbox=[0, 0, w, h], source="vision_llm")],
            flagged_regions=flagged,
            preprocessed_image=pre_img,
            original_image=image,
        )

    lines: List[OCRLine] = []
    avg_conf = 0.0
    method = "rapidocr"

    if Config.ENABLE_RAPIDOCR:
        lines, avg_conf, extra_rot, pre_img = _run_rapidocr_with_orientation(pre_img)
        if extra_rot:
            meta["rotation_applied"] = (meta["rotation_applied"] + extra_rot) % 360
            h, w = pre_img.shape[:2]

    # Fallback with Tesseract ONLY when RapidOCR is disabled or produced sparse/very weak output
    if not lines or avg_conf < 45.0:
        tess_lines, tess_conf = _run_tesseract_with_boxes(pre_img, psm=6)
        if not tess_lines:
            tess_lines, tess_conf = _run_tesseract_with_boxes(pre_img, psm=11)
        if len(tess_lines) > len(lines) or tess_conf > avg_conf:
            lines = tess_lines
            avg_conf = tess_conf
            method = "tesseract_fallback"

    # P1: Fast padded full-line re-recognition on suspect/CJK/low-conf rows (evidence-based)
    if method == "rapidocr" and lines:
        refined = _refine_suspect_rows_with_padded_rec(pre_img, lines, max_rows=10)
        if refined > 0:
            method = "rapidocr+padded_verify"
            avg_conf = round(sum(ln.confidence for ln in lines) / max(len(lines), 1), 2)

    # Secondary alternate-reading hints for the very worst lines (NEVER silent overwrite!)
    # Uses Tesseract line crop (fast) and optionally skips slow TrOCR unless explicitly needed
    alt_readings: Dict[int, Tuple[str, str]] = {}
    suspect_lines = sorted(
        [ln for ln in lines if (ln.confidence < 58.0 or has_cjk_artifact(ln.text)) and len(ln.text) >= 3],
        key=lambda ln: (0 if has_cjk_artifact(ln.text) else 1, ln.confidence),
    )[:4]
    for ln in suspect_lines:
        x1, y1, x2, y2 = ln.bbox
        bh = max(12, y2 - y1)
        if (x2 - x1) <= bh * 1.4:
            continue
        pad_x = int(max(14, bh * 0.35))
        pad_y = int(max(6, bh * 0.22))
        crop = pre_img[max(0, y1 - pad_y) : min(h, y2 + pad_y), max(0, x1 - pad_x) : min(w, x2 + pad_x)]
        if crop.size == 0:
            continue
        try:
            tess_line_txt = pytesseract.image_to_string(
                make_tesseract_binary(crop), config="--oem 3 --psm 7"
            ).strip()
            if tess_line_txt and len(tess_line_txt) >= max(3, int(len(ln.text) * 0.55)):
                alt_readings[id(ln)] = (tess_line_txt, "tesseract_hint")
                # Only replace truly unreadable (<30%) garbage when Tesseract gives clean ASCII
                if ln.confidence < 30.0 and count_cjk_chars(tess_line_txt) == 0 and count_ascii_alnum(tess_line_txt) >= 3:
                    ln.text = tess_line_txt
                    ln.source = "rapidocr+tesseract_line"
        except Exception:
            pass

    glossary = build_glossary(extra_terms)
    flagged_regions: List[Dict[str, Any]] = []
    for ln in lines:
        alt_txt, alt_src = alt_readings.get(id(ln), (None, None))
        ln_flags = inspect_line_for_flags(
            text=ln.text,
            confidence=ln.confidence,
            page_number=page_number,
            bbox=ln.bbox,
            glossary=glossary,
            alternate_reading=alt_txt,
            alternate_source=alt_src,
            low_conf_threshold=65.0,
        )
        if ln_flags:
            ln.uncertain = True
            flagged_regions.extend(ln_flags)

    full_text = _reconstruct_paragraphs(lines)
    return OCRPageResult(
        page_number=page_number,
        text=full_text,
        confidence=round(avg_conf, 2),
        method=method,
        width=w,
        height=h,
        rotation_applied=meta["rotation_applied"],
        lines=lines,
        flagged_regions=flagged_regions,
        preprocessed_image=pre_img,
        original_image=image,
    )


def _sha256_bgr(img_bgr: np.ndarray) -> str:
    return hashlib.sha256(img_bgr.tobytes()).hexdigest()


def ocr_image_hybrid_regions(
    image: np.ndarray,
    source_page_number: int = 1,
    start_page_number: int = 1,
    page_type: str = "handwritten",
    extra_terms: Optional[List[str]] = None,
    qwen_client=None,
    qwen_holder: Optional[List[Any]] = None,
    region_cache: Optional[Dict[str, OCRPageResult]] = None,
) -> List[OCRPageResult]:
    """
    Fast-first hybrid handwriting & printed OCR on one raster page:
      1. Orientation check (0/90/180/270) + landscape two-page spread split using PP-OCRv6 probe.
      2. Run PP-OCRv6 FIRST to extract lines & bounding boxes.
      3. Skip Qwen when page is crisp printed typography (`_should_skip_qwen`) OR cache hits.
      4. When Qwen runs, enforce streaming repetition-loop abort & no-retry PaddleOCR fallback.
      5. Run PP-OCRv5 ONLY on cropped boxes of flagged lines (numbers/IPs/code/tech/disagreement).
    """
    from .layout_prep import prepare_page_regions
    from .reconciler import (
        reconcile_handwriting_page,
        build_loop_fallback_record,
        select_v6_line_indices_for_v5,
        build_fast_printed_record,
    )

    ocr_v6 = _get_ppocr_v6()
    ocr_v5 = _get_rapid_ocr()
    if ocr_v6 is None or (qwen_client is None and qwen_holder is None):
        res = ocr_image_array(image, page_number=start_page_number, extra_terms=extra_terms)
        res.source_page_number = source_page_number
        res.page_type = page_type
        return [res]

    raw_cache_key = f"RAW:{_sha256_bgr(image)}"
    if region_cache is not None and raw_cache_key in region_cache:
        cached_list: List[OCRPageResult] = []
        for off, cached_src in enumerate(region_cache[raw_cache_key]):
            c = copy.deepcopy(cached_src)
            c.page_number = start_page_number + off
            c.source_page_number = source_page_number
            c.original_image = image
            c.preprocessed_image = image
            for fl in c.flagged_regions:
                fl["page"] = c.page_number
            c.reader_evidence = dict(c.reader_evidence or {})
            c.reader_evidence["cache_hit"] = True
            c.reader_evidence["qwen_avoided"] = True
            cached_list.append(c)
        return cached_list

    t_prep0 = time.perf_counter()
    regions, prep_info = prepare_page_regions(image, ocr_v6, rec_probe=ocr_v5)
    prep_s = round(time.perf_counter() - t_prep0, 3)

    glossary = build_glossary(extra_terms)
    results: List[OCRPageResult] = []
    rot_applied = int(prep_info.get("orientation", {}).get("chosen_rotation", 0))

    for offset, reg in enumerate(regions):
        cur_pnum = start_page_number + offset
        reg_t0 = time.perf_counter()
        reg_h, reg_w = reg.image_bgr.shape[:2]
        reg_sha = _sha256_bgr(reg.image_bgr)

        # Intra-job / pre-existing hash cache hit -> avoid repeating inference completely
        if region_cache is not None and reg_sha in region_cache:
            cached = copy.deepcopy(region_cache[reg_sha])
            cached.page_number = cur_pnum
            cached.source_page_number = source_page_number
            cached.region_label = reg.region_label
            cached.was_split = reg.was_split
            cached.crop_bbox_in_upright = reg.crop_bbox_in_upright
            cached.original_image = reg.image_bgr
            cached.preprocessed_image = reg.image_bgr
            for fl in cached.flagged_regions:
                fl["page"] = cur_pnum
            cached.reader_evidence = dict(cached.reader_evidence or {})
            cached.reader_evidence["cache_hit"] = True
            cached.reader_evidence["qwen_avoided"] = True
            results.append(cached)
            continue

        # Step 1: PP-OCRv6 FIRST
        t_v6 = time.perf_counter()
        v6_lines, pre_img, v6_stats = _extract_paddle_lines_bgr(ocr_v6, reg.image_bgr)
        v6_s = round(time.perf_counter() - t_v6, 3)

        sample_tag = f"page_{source_page_number}_{reg.region_label}"
        qwen_avoided = False
        qres: Dict[str, Any] = {}
        fallback_used = False
        incomplete_ocr = False
        abort_reason: Optional[str] = None
        v5_s = 0.0
        v5_line_count = 0

        if _should_skip_qwen(page_type, v6_stats):
            # Step 2a: Fast-first printed path — avoid slow Qwen call safely!
            qwen_avoided = True
            flagged_vi, _ = select_v6_line_indices_for_v5(None, v6_lines)
            t_v5 = time.perf_counter()
            v5_by_idx = _run_selective_v5_on_line_boxes(ocr_v5, pre_img, v6_lines, flagged_vi)
            v5_s = round(time.perf_counter() - t_v5, 3)
            v5_line_count = len(v5_by_idx)
            rec = build_fast_printed_record(sample_tag, v6_lines, v5_by_idx)
            method = "ppocrv6_fast_printed"
        else:
            # Step 2b: Handwritten / complex page -> lazy-start Qwen client ONCE and run single pass (never retry on loop!)
            active_qwen = qwen_client
            if active_qwen is None and qwen_holder is not None:
                if qwen_holder[0] is None:
                    qwen_holder[0] = _create_qwen_client()
                active_qwen = qwen_holder[0]

            if active_qwen is None:
                qres = {"text": "", "loop_detected": False, "timed_out": True, "abort_reason": "qwen_unavailable", "elapsed_s": 0.0}
            else:
                qres = active_qwen.transcribe_region(reg.image_bgr, _HYBRID_QWEN_PROMPT)

            q_text = (qres.get("text") or "").strip()
            abort_reason = qres.get("abort_reason")
            loop_or_fail = bool(qres.get("loop_detected") or qres.get("timed_out") or not q_text)

            if loop_or_fail:
                # Immediately fall back to PP-OCRv6 + selective PP-OCRv5 evidence without retrying Qwen!
                reason = abort_reason or "qwen_empty_or_timeout"
                flagged_vi, _ = select_v6_line_indices_for_v5(None, v6_lines)
                if not flagged_vi and v6_lines:
                    flagged_vi = list(range(len(v6_lines)))
                t_v5 = time.perf_counter()
                v5_by_idx = _run_selective_v5_on_line_boxes(ocr_v5, pre_img, v6_lines, flagged_vi)
                v5_s = round(time.perf_counter() - t_v5, 3)
                v5_line_count = len(v5_by_idx)
                v5_text = "\n".join(v5_by_idx[i] for i in sorted(v5_by_idx))
                rec = build_loop_fallback_record(sample_tag, q_text, reason, v6_lines, v5_text)
                fallback_used = True
                incomplete_ocr = True
                method = "hybrid_loop_fallback_v6"
            else:
                # Step 3: Selective PP-OCRv5 ONLY on cropped boxes of lines flagged by Qwen-vs-v6 or numbers/code/tech!
                flagged_vi, _ = select_v6_line_indices_for_v5(q_text, v6_lines)
                t_v5 = time.perf_counter()
                v5_by_idx = _run_selective_v5_on_line_boxes(ocr_v5, pre_img, v6_lines, flagged_vi)
                v5_s = round(time.perf_counter() - t_v5, 3)
                v5_line_count = len(v5_by_idx)
                v5_text = "\n".join(v5_by_idx[i] for i in sorted(v5_by_idx))

                rec = reconcile_handwriting_page(sample_tag, q_text, v6_lines, v5_text)
                fallback_used = False
                method = "hybrid_qwen_ppocrv6"
                ver_ratio = float(rec["summary"].get("verified_ratio", 0.0))
                tot_toks = int(rec["summary"].get("total_tokens", 0))
                unclear_hits = len(re.findall(r"\[unclear\]", rec["readable_text"] or "", re.I))
                if (tot_toks >= 20 and ver_ratio < 0.12) or (tot_toks > 0 and unclear_hits >= max(6, int(tot_toks * 0.25))):
                    incomplete_ocr = True
                    abort_reason = f"low_agreement_or_high_unclear(ver={ver_ratio*100:.1f}%,unclear={unclear_hits})"

        ocr_lines: List[OCRLine] = []
        flagged_regions: List[Dict[str, Any]] = []
        if incomplete_ocr:
            flagged_regions.append(
                {
                    "page": cur_pnum,
                    "source_page_number": source_page_number,
                    "region_label": reg.region_label,
                    "text": (rec["readable_text"] or "")[:140],
                    "confidence": 0.0,
                    "bbox": [0, 0, reg_w, reg_h],
                    "reason": (
                        f"Page {cur_pnum} ({reg.region_label}): OCR stopped/flagged incomplete ({abort_reason or 'low agreement'}). "
                        "Inspect scan & verify text before semantic grading."
                    ),
                    "kind": "ocr_loop_fallback" if fallback_used else "ocr_incomplete_or_looped",
                    "abort_reason": abort_reason,
                }
            )

        token_flags_added = 0
        for ln in rec.get("lines") or []:
            ln_txt = (ln.get("text") or "").strip()
            if not ln_txt:
                continue
            bbox = ln.get("bbox") or [0, 0, reg_w, reg_h]
            is_unc = ln.get("status") == "uncertain"
            toks = ln.get("tokens") or []
            ver_in_ln = sum(1 for t in toks if t.get("status") == "verified")
            ln_conf = round((ver_in_ln / max(len(toks), 1)) * 100.0, 2) if not fallback_used else 40.0
            ocr_lines.append(
                OCRLine(
                    text=ln_txt,
                    confidence=max(35.0, min(99.0, 50.0 + ln_conf * 0.48)) if not fallback_used else 35.0,
                    bbox=bbox,
                    uncertain=is_unc,
                    source=method,
                )
            )
            if not fallback_used and is_unc and token_flags_added < 28:
                for tok in toks:
                    if tok.get("status") != "uncertain":
                        continue
                    ttxt = (tok.get("text") or "").strip()
                    if len(ttxt) < 3 or token_flags_added >= 28:
                        continue
                    readers = tok.get("readers") or {}
                    alt_parts = []
                    if readers.get("ppocr_v6_medium"):
                        alt_parts.append(f"PP-OCRv6: {readers['ppocr_v6_medium']}")
                    if readers.get("ppocr_v5_en"):
                        alt_parts.append(f"PP-OCRv5: {readers['ppocr_v5_en']}")
                    flagged_regions.append(
                        {
                            "page": cur_pnum,
                            "source_page_number": source_page_number,
                            "region_label": reg.region_label,
                            "text": ttxt,
                            "confidence": ln_conf,
                            "bbox": tok.get("bbox") or bbox,
                            "reason": ", ".join(tok.get("reasons") or ["uncertain_word"]),
                            "kind": "hybrid_uncertain_token",
                            "alternate_reading": " | ".join(alt_parts) if alt_parts else None,
                            "alternate_source": "ppocr_readers" if alt_parts else None,
                        }
                    )
                    token_flags_added += 1

        if glossary and ocr_lines:
            for oln in ocr_lines:
                extra_f = inspect_line_for_flags(
                    text=oln.text,
                    confidence=oln.confidence,
                    page_number=cur_pnum,
                    bbox=oln.bbox,
                    glossary=glossary,
                    low_conf_threshold=50.0,
                )
                for ef in extra_f:
                    if ef.get("kind") != "low_confidence":
                        flagged_regions.append(ef)

        raw_readers = rec.get("raw_readers") or {}
        region_elapsed_s = round(time.perf_counter() - reg_t0 + (prep_s if offset == 0 else 0.0), 3)
        reader_evidence = {
            "source_page_number": source_page_number,
            "region_label": reg.region_label,
            "region_sha256": reg_sha,
            "was_split": reg.was_split,
            "rotation_applied": rot_applied,
            "crop_bbox_in_upright": reg.crop_bbox_in_upright,
            "fallback_used": fallback_used,
            "incomplete_ocr": incomplete_ocr,
            "abort_reason": abort_reason,
            "qwen_avoided": qwen_avoided,
            "cache_hit": False,
            "v5_crops_checked": v5_line_count,
            "timings": {
                "prep_s": prep_s if offset == 0 else 0.0,
                "v6_s": v6_s,
                "v5_s": v5_s,
                "qwen_s": round(float(qres.get("elapsed_s", 0.0)), 3),
                "total_s": region_elapsed_s,
            },
            "summary": rec.get("summary") or {},
            "qwen_meta": {
                k: qres.get(k)
                for k in ("elapsed_s", "loop_detected", "timed_out", "abort_reason", "slot_erased", "rss_after_mb")
            },
            "raw_readers_preview": {
                k: (v or "")[:2500] for k, v in raw_readers.items()
            },
            "review_annotated_text": (rec.get("review_annotated_text") or "")[:3500],
            "ppocrv6_extra_unmapped": (rec.get("ppocrv6_extra_unmapped") or [])[:15],
        }

        summary = rec.get("summary") or {}
        ver_ratio_pct = round(float(summary.get("verified_ratio", 0.0)) * 100.0, 2)
        if qwen_avoided:
            page_conf = round(float(v6_stats.get("mean_score", 0.95)) * 100.0, 2)
        elif fallback_used:
            page_conf = 0.0
        else:
            page_conf = round(min(98.0, 42.0 + ver_ratio_pct * 0.56), 2)

        page_res = OCRPageResult(
            page_number=cur_pnum,
            text=(rec.get("readable_text") or "").strip(),
            confidence=page_conf,
            method=method,
            width=reg_w,
            height=reg_h,
            rotation_applied=float(rot_applied),
            page_type=page_type,
            lines=ocr_lines,
            flagged_regions=flagged_regions,
            preprocessed_image=pre_img,
            original_image=reg.image_bgr,
            source_page_number=source_page_number,
            region_label=reg.region_label,
            was_split=reg.was_split,
            crop_bbox_in_upright=reg.crop_bbox_in_upright,
            incomplete_ocr=incomplete_ocr,
            fallback_used=fallback_used,
            abort_reason=abort_reason,
            reader_evidence=reader_evidence,
        )
        results.append(page_res)

        if region_cache is not None and not incomplete_ocr and not fallback_used:
            cache_copy = copy.deepcopy(page_res)
            cache_copy.original_image = None
            cache_copy.preprocessed_image = None
            region_cache[reg_sha] = cache_copy

    if region_cache is not None and results and all((not r.incomplete_ocr and not r.fallback_used) for r in results):
        raw_copies = []
        for r in results:
            rc = copy.deepcopy(r)
            rc.original_image = None
            rc.preprocessed_image = None
            raw_copies.append(rc)
        region_cache[raw_cache_key] = raw_copies

    return results


def extract_document(
    file_path: str,
    page_output_dir: Optional[str] = None,
    extra_terms: Optional[List[str]] = None,
    enable_hybrid_handwriting: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cached_pages_by_hash: Optional[Dict[str, OCRPageResult]] = None,
    on_page_completed: Optional[Callable[[OCRPageResult, int, int], None]] = None,
) -> Dict[str, Any]:
    """
    Unified extractor for PDFs (embedded text or scanned pages) and Images (JPG/JPEG/PNG).
    - Fast-first PP-OCRv6 -> selective Qwen3-VL-2B -> selective cropped PP-OCRv5.
    - Progressive per-page persistence & memory cleanup (`on_page_completed`).
    - Intra-job region cache & valid page reuse (`cached_pages_by_hash`).
    - Per-page failure isolation (one failing page never drops unaffected pages).
    """
    from ingestion.classifier import PageType, classify_image_page, classify_pdf_page
    from .qwen_client import get_qwen_execution_lock

    t_doc0 = time.perf_counter()
    ext = os.path.splitext(file_path)[1].lower()
    pages: List[OCRPageResult] = []
    use_hybrid = bool(enable_hybrid_handwriting and hybrid_assets_available())
    region_cache: Dict[str, OCRPageResult] = dict(cached_pages_by_hash or {})
    qwen_avoided_count = 0
    cache_hits_count = 0
    loop_fallbacks_recovered = 0
    qwen_peak_rss_mb = 0.0
    qwen_restarts = 0
    qwen_slot_erases = 0

    def _emit_page(page_res: OCRPageResult, cur_idx: int, total_est: int):
        nonlocal qwen_avoided_count, cache_hits_count, loop_fallbacks_recovered
        ev = getattr(page_res, "reader_evidence", {}) or {}
        if ev.get("qwen_avoided"):
            qwen_avoided_count += 1
        if ev.get("cache_hit"):
            cache_hits_count += 1
        if getattr(page_res, "fallback_used", False):
            loop_fallbacks_recovered += 1
        if page_output_dir:
            os.makedirs(page_output_dir, exist_ok=True)
            pn = page_res.page_number
            if page_res.original_image is not None:
                cv2.imwrite(os.path.join(page_output_dir, f"page_{pn}_original.png"), page_res.original_image)
            if page_res.preprocessed_image is not None:
                cv2.imwrite(os.path.join(page_output_dir, f"page_{pn}.png"), page_res.preprocessed_image)
        if on_page_completed is not None:
            on_page_completed(page_res, cur_idx, total_est)
            # Release large numpy buffers immediately once progressive persistence consumed them!
            page_res.original_image = None
            page_res.preprocessed_image = None
            gc.collect()
        pages.append(page_res)

    if ext in (".jpg", ".jpeg", ".png"):
        img = cv2.imread(file_path)
        if img is None:
            raise ValueError(f"Unable to read image file: {file_path}")
        cls_info = classify_image_page(img, page_number=1)
        if cls_info.page_type == PageType.BLANK:
            res = OCRPageResult(
                page_number=1,
                text="",
                confidence=100.0,
                method="blank_skip",
                width=cls_info.width,
                height=cls_info.height,
                page_type=cls_info.page_type.value,
                original_image=img,
                preprocessed_image=img,
                reader_evidence={"qwen_avoided": True},
            )
            _emit_page(res, 1, 1)
        elif use_hybrid:
            if progress_cb:
                progress_cb(20, "Running orientation check, PP-OCRv6 probe & selective hybrid OCR")
            with get_qwen_execution_lock():
                qwen_holder: List[Any] = [None]
                try:
                    hybrid_pages = ocr_image_hybrid_regions(
                        img,
                        source_page_number=1,
                        start_page_number=1,
                        page_type=cls_info.page_type.value,
                        extra_terms=extra_terms,
                        qwen_holder=qwen_holder,
                        region_cache=region_cache,
                    )
                except Exception as exc:
                    fallback_res = ocr_image_array(img, page_number=1, extra_terms=extra_terms)
                    fallback_res.page_type = cls_info.page_type.value
                    fallback_res.incomplete_ocr = True
                    fallback_res.fallback_used = True
                    fallback_res.abort_reason = f"hybrid_error:{exc}"
                    hybrid_pages = [fallback_res]
                finally:
                    if qwen_holder[0] is not None:
                        qwen_peak_rss_mb = max(qwen_peak_rss_mb, qwen_holder[0].rss_mb())
                        qwen_restarts += qwen_holder[0].restarts
                        qwen_slot_erases += qwen_holder[0].slot_erases
                        qwen_holder[0].stop()
            for hp in hybrid_pages:
                _emit_page(hp, 1, 1)
        else:
            res = ocr_image_array(img, page_number=1, extra_terms=extra_terms)
            res.page_type = cls_info.page_type.value
            res.reader_evidence = {"qwen_avoided": True}
            _emit_page(res, 1, 1)

    elif ext == ".pdf":
        doc = pymupdf.open(file_path)
        lock_ctx = get_qwen_execution_lock() if use_hybrid else None
        qwen_holder = [None]
        if lock_ctx is not None:
            lock_ctx.acquire()
        try:
            total_pdf_pages = max(len(doc), 1)
            next_out_pnum = 1
            for idx, page in enumerate(doc, start=1):
                if progress_cb:
                    pct = 12 + int(((idx - 1) / total_pdf_pages) * 52)
                    progress_cb(pct, f"Processing page {idx}/{total_pdf_pages}")

                bgr = None
                try:
                    embedded = clean_ocr_text(page.get_text("text"))
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                    bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR)

                    cls_info = classify_pdf_page(page, page_number=idx, rendered_bgr=bgr)
                    if cls_info.page_type in (PageType.NATIVE_TEXT, PageType.MIXED):
                        from layout.analyzer import extract_pdf_line_boxes, detect_pdf_tables

                        h, w = bgr.shape[:2]
                        rect = page.rect
                        sx = float(w) / max(float(rect.width), 1.0)
                        sy = float(h) / max(float(rect.height), 1.0)
                        line_dicts = extract_pdf_line_boxes(page, sx, sy)
                        native_tables = detect_pdf_tables(page, idx, sx, sy)
                        pdf_lines = [
                            OCRLine(
                                text=ld["text"],
                                confidence=100.0,
                                bbox=ld["bbox"],
                                uncertain=False,
                                source="pdf_embedded",
                            )
                            for ld in line_dicts
                        ] or [OCRLine(text=embedded, confidence=100.0, bbox=[0, 0, w, h], source="pdf_embedded")]
                        page_res = OCRPageResult(
                            page_number=next_out_pnum,
                            source_page_number=idx,
                            text=embedded,
                            confidence=100.0,
                            method="pdf_embedded",
                            width=w,
                            height=h,
                            page_type=cls_info.page_type.value,
                            lines=pdf_lines,
                            tables=native_tables,
                            preprocessed_image=bgr,
                            original_image=bgr,
                            reader_evidence={"qwen_avoided": True},
                        )
                        _emit_page(page_res, idx, total_pdf_pages)
                        next_out_pnum += 1
                    elif cls_info.page_type == PageType.BLANK:
                        h, w = bgr.shape[:2]
                        page_res = OCRPageResult(
                            page_number=next_out_pnum,
                            source_page_number=idx,
                            text="",
                            confidence=100.0,
                            method="blank_skip",
                            width=w,
                            height=h,
                            page_type=cls_info.page_type.value,
                            preprocessed_image=bgr,
                            original_image=bgr,
                            reader_evidence={"qwen_avoided": True},
                        )
                        _emit_page(page_res, idx, total_pdf_pages)
                        next_out_pnum += 1
                    elif use_hybrid:
                        if progress_cb:
                            pct = 15 + int(((idx - 0.5) / total_pdf_pages) * 52)
                            progress_cb(pct, f"Running Hybrid OCR on page {idx}/{total_pdf_pages}")
                        hybrid_pages = ocr_image_hybrid_regions(
                            bgr,
                            source_page_number=idx,
                            start_page_number=next_out_pnum,
                            page_type=cls_info.page_type.value,
                            extra_terms=extra_terms,
                            qwen_holder=qwen_holder,
                            region_cache=region_cache,
                        )
                        for hp in hybrid_pages:
                            _emit_page(hp, idx, total_pdf_pages)
                        next_out_pnum += len(hybrid_pages)
                    else:
                        page_res = ocr_image_array(bgr, page_number=next_out_pnum, extra_terms=extra_terms)
                        page_res.source_page_number = idx
                        page_res.page_type = cls_info.page_type.value
                        page_res.reader_evidence = {"qwen_avoided": True}
                        _emit_page(page_res, idx, total_pdf_pages)
                        next_out_pnum += 1
                except Exception as page_exc:
                    # Page failure isolation: preserve fallback or error placeholder & continue unaffected pages!
                    if bgr is not None:
                        try:
                            fb_res = ocr_image_array(bgr, page_number=next_out_pnum, extra_terms=extra_terms)
                        except Exception:
                            fb_res = OCRPageResult(
                                page_number=next_out_pnum,
                                text="",
                                confidence=0.0,
                                method="page_error_fallback",
                                width=int(bgr.shape[1]),
                                height=int(bgr.shape[0]),
                            )
                    else:
                        fb_res = OCRPageResult(
                            page_number=next_out_pnum,
                            text="",
                            confidence=0.0,
                            method="page_error_fallback",
                            width=0,
                            height=0,
                        )
                    fb_res.source_page_number = idx
                    fb_res.incomplete_ocr = True
                    fb_res.fallback_used = True
                    fb_res.abort_reason = f"page_processing_error:{page_exc}"
                    fb_res.flagged_regions.append(
                        {
                            "page": next_out_pnum,
                            "source_page_number": idx,
                            "region_label": fb_res.region_label,
                            "text": (fb_res.text or "")[:120],
                            "confidence": 0.0,
                            "reason": f"Page {next_out_pnum} encountered an OCR error ({page_exc}); other pages unaffected.",
                            "kind": "ocr_loop_fallback",
                            "abort_reason": fb_res.abort_reason,
                        }
                    )
                    _emit_page(fb_res, idx, total_pdf_pages)
                    next_out_pnum += 1
                finally:
                    del bgr
                    gc.collect()
        finally:
            if qwen_holder[0] is not None:
                qwen_peak_rss_mb = max(qwen_peak_rss_mb, qwen_holder[0].rss_mb())
                qwen_restarts += qwen_holder[0].restarts
                qwen_slot_erases += qwen_holder[0].slot_erases
                qwen_holder[0].stop()
            if lock_ctx is not None:
                lock_ctx.release()
            doc.close()

    elif ext == ".docx":
        from docx import Document

        doc = Document(file_path)
        text = clean_ocr_text("\n".join(p.text for p in doc.paragraphs if p.text.strip()))
        res = OCRPageResult(
            page_number=1,
            text=text,
            confidence=100.0,
            method="docx_xml",
            width=0,
            height=0,
            reader_evidence={"qwen_avoided": True},
        )
        _emit_page(res, 1, 1)
    else:
        raise ValueError(f"Unsupported file format: {ext}")

    full_text = clean_ocr_text("\n\n".join(p.text for p in pages if p.text))
    avg_conf = round(sum(p.confidence for p in pages) / max(len(pages), 1), 2)
    all_flags = [f for p in pages for f in p.flagged_regions]
    methods = sorted({p.method for p in pages})
    incomplete_pages = [
        {
            "page_number": p.page_number,
            "source_page_number": p.source_page_number,
            "region": p.region_label,
            "reason": p.abort_reason,
        }
        for p in pages
        if getattr(p, "incomplete_ocr", False) or getattr(p, "fallback_used", False)
    ]

    return {
        "full_text": full_text,
        "average_confidence": avg_conf,
        "page_count": len(pages),
        "methods": methods,
        "flagged_regions": all_flags,
        "pages": pages,
        "has_incomplete_ocr": bool(incomplete_pages),
        "incomplete_pages": incomplete_pages,
        "metrics": {
            "total_elapsed_s": round(time.perf_counter() - t_doc0, 2),
            "qwen_avoided_count": qwen_avoided_count,
            "cache_hits_count": cache_hits_count,
            "loop_fallbacks_recovered": loop_fallbacks_recovered,
            "qwen_peak_rss_mb": round(qwen_peak_rss_mb, 1),
            "qwen_restarts": qwen_restarts,
            "qwen_slot_erases": qwen_slot_erases,
        },
    }
