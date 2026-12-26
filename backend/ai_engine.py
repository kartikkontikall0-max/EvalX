import os
import json
import threading
import hashlib
from collections import OrderedDict
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
MODEL_PATH = os.path.join(MODELS_DIR, "model.onnx")

# Prefer bundled tokenizer/pooling config inside backend/models; fallback to HF cache if absent
_BUNDLED_TOKENIZER = os.path.join(MODELS_DIR, "tokenizer.json")
_BUNDLED_POOLING = os.path.join(MODELS_DIR, "1_Pooling", "config.json")

_HF_CACHE = os.path.join(
    os.path.expanduser("~"),
    ".cache",
    "huggingface",
    "hub",
    "models--sentence-transformers--all-MiniLM-L6-v2",
    "snapshots",
    "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
)

TOKENIZER_PATH = _BUNDLED_TOKENIZER if os.path.isfile(_BUNDLED_TOKENIZER) else os.path.join(_HF_CACHE, "tokenizer.json")
POOLING_CONFIG_PATH = _BUNDLED_POOLING if os.path.isfile(_BUNDLED_POOLING) else os.path.join(_HF_CACHE, "1_Pooling", "config.json")

if not os.path.isfile(MODEL_PATH):
    raise FileNotFoundError(f"ONNX model not found: {MODEL_PATH}")

if not os.path.isfile(TOKENIZER_PATH):
    raise FileNotFoundError(f"Tokenizer not found: {TOKENIZER_PATH}")

with open(POOLING_CONFIG_PATH, "r", encoding="utf-8") as file:
    pooling_config = json.load(file)

if not pooling_config.get("pooling_mode_mean_tokens", True):
    raise ValueError("This implementation expects mean-token pooling.")

tokenizer = Tokenizer.from_file(TOKENIZER_PATH)
tokenizer.enable_truncation(max_length=256)
tokenizer.enable_padding(length=None)

session = ort.InferenceSession(
    MODEL_PATH,
    providers=["CPUExecutionProvider"],
)

INPUT_NAMES = {item.name for item in session.get_inputs()}

# Thread-safe LRU cache for encoded sentence embeddings (avoids re-encoding model answers)
_EMBED_CACHE_MAX = 2048
_embed_cache = OrderedDict()
_embed_lock = threading.Lock()


def _cache_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def encode_text(text):
    if not isinstance(text, str):
        text = str(text or "")

    key = _cache_key(text)
    with _embed_lock:
        cached = _embed_cache.get(key)
        if cached is not None:
            _embed_cache.move_to_end(key)
            return cached

    encoded = tokenizer.encode(text)

    input_ids = np.asarray([encoded.ids], dtype=np.int64)
    attention_mask = np.asarray([encoded.attention_mask], dtype=np.int64)

    inputs = {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
    }

    if "token_type_ids" in INPUT_NAMES:
        inputs["token_type_ids"] = np.asarray([encoded.type_ids], dtype=np.int64)

    output = session.run(None, inputs)[0]

    mask = attention_mask.astype(np.float32)[..., None]
    summed = (output * mask).sum(axis=1)
    counts = np.maximum(mask.sum(axis=1), 1e-9)
    embedding = summed / counts

    norm = np.linalg.norm(embedding, axis=1, keepdims=True)
    embedding = (embedding / np.maximum(norm, 1e-12))[0]

    with _embed_lock:
        _embed_cache[key] = embedding
        _embed_cache.move_to_end(key)
        if len(_embed_cache) > _EMBED_CACHE_MAX:
            _embed_cache.popitem(last=False)

    return embedding


def encode_chunks(text, chunk_words=160, overlap_words=35):
    """Encode long texts into overlapping chunk embeddings so nothing after 256 tokens is dropped."""
    words = str(text or "").split()
    if len(words) <= chunk_words:
        return [encode_text(text)]
    step = max(1, chunk_words - overlap_words)
    chunks = []
    for start in range(0, len(words), step):
        segment = " ".join(words[start : start + chunk_words])
        if segment.strip():
            chunks.append(encode_text(segment))
        if start + chunk_words >= len(words):
            break
    return chunks or [encode_text("")]


def calculate_similarity(answer_key, student_answer):
    """Backwards-compatible cosine similarity using chunk-aware coverage for long answers."""
    key_chunks = encode_chunks(answer_key)
    stu_chunks = encode_chunks(student_answer)

    if len(key_chunks) == 1 and len(stu_chunks) == 1:
        similarity = float(np.dot(key_chunks[0], stu_chunks[0]))
        return max(-1.0, min(1.0, similarity))

    # For multi-chunk answers, compute mean of best-matching student chunk per model chunk
    best_per_key = []
    for kc in key_chunks:
        best = max(float(np.dot(kc, sc)) for sc in stu_chunks)
        best_per_key.append(best)
    similarity = float(sum(best_per_key) / len(best_per_key))
    return max(-1.0, min(1.0, similarity))
