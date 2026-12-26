import os
import secrets
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    BASE_DIR = BASE_DIR
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.environ.get(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]
    FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    PORT = int(os.environ.get("PORT", "5000"))

    # Database
    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_PORT = int(os.environ.get("DB_PORT", "3306"))
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_NAME = os.environ.get("DB_NAME", "ai_evaluator_new")
    DB_POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "10"))
    DB_CONNECT_TIMEOUT = int(os.environ.get("DB_CONNECT_TIMEOUT", "5"))

    # Storage folders (always absolute from BASE_DIR)
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    QUESTION_PAPER_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, "question_papers")
    ANSWER_SHEET_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, "answer_sheets")
    PAGE_IMAGES_FOLDER = os.path.join(UPLOAD_FOLDER, "pages")
    DIAGRAMS_FOLDER = os.path.join(UPLOAD_FOLDER, "diagrams")
    REPORT_FOLDER = os.path.join(BASE_DIR, "reports")

    MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "25"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024

    # AI / OCR options
    ENABLE_RAPIDOCR = os.environ.get("ENABLE_RAPIDOCR", "1") == "1"
    ENABLE_TROCR_FALLBACK = os.environ.get("ENABLE_TROCR_FALLBACK", "1") == "1"
    OCR_REC_ENGINE = os.environ.get("OCR_REC_ENGINE", "auto").strip().lower()

    # Hybrid Handwriting OCR (Qwen3-VL-2B + PP-OCRv6 Medium + selective PP-OCRv5)
    ENABLE_HYBRID_HANDWRITING_OCR = (
        os.environ.get("ENABLE_HYBRID_HANDWRITING_OCR", "1") == "1"
    )
    QWEN_MODEL_PATH = os.environ.get("QWEN_MODEL_PATH", "").strip()
    QWEN_MMPROJ_PATH = os.environ.get("QWEN_MMPROJ_PATH", "").strip()
    LLAMA_SERVER_EXE = os.environ.get("LLAMA_SERVER_EXE", "").strip()
    PPOCRV6_REC_MODEL_PATH = os.environ.get("PPOCRV6_REC_MODEL_PATH", "").strip()
    PPOCRV6_REC_DICT_PATH = os.environ.get("PPOCRV6_REC_DICT_PATH", "").strip()
    QWEN_PORT = int(os.environ.get("QWEN_PORT", "8095"))
    QWEN_THREADS = int(os.environ.get("QWEN_THREADS", "6"))
    QWEN_CTX_SIZE = int(os.environ.get("QWEN_CTX_SIZE", "3072"))
    QWEN_MAX_TOKENS = int(os.environ.get("QWEN_MAX_TOKENS", "768"))
    QWEN_IMAGE_MAX_TOKENS = int(os.environ.get("QWEN_IMAGE_MAX_TOKENS", "768"))
    QWEN_REQUEST_TIMEOUT_S = float(os.environ.get("QWEN_REQUEST_TIMEOUT_S", "50.0"))
    QWEN_MAX_RSS_MB = float(os.environ.get("QWEN_MAX_RSS_MB", "3200.0"))
    QWEN_REPEAT_PENALTY = float(os.environ.get("QWEN_REPEAT_PENALTY", "1.10"))
    QWEN_REPEAT_LAST_N = int(os.environ.get("QWEN_REPEAT_LAST_N", "96"))
    QWEN_DRY_MULTIPLIER = float(os.environ.get("QWEN_DRY_MULTIPLIER", "0.60"))
    QWEN_DRY_BASE = float(os.environ.get("QWEN_DRY_BASE", "1.75"))
    QWEN_DRY_ALLOWED_LENGTH = int(os.environ.get("QWEN_DRY_ALLOWED_LENGTH", "4"))
    QWEN_DRY_PENALTY_LAST_N = int(os.environ.get("QWEN_DRY_PENALTY_LAST_N", "128"))
    OCR_FAST_PRINTED_SKIP_QWEN = os.environ.get("OCR_FAST_PRINTED_SKIP_QWEN", "1") == "1"

    @classmethod
    def hybrid_ocr_assets(cls):
        """Resolve local hybrid handwriting OCR model/binary paths (backend/ or sibling sandbox)."""
        sandbox_root = os.path.join(os.path.dirname(cls.BASE_DIR), "ocr_research_sandbox")

        def _first_existing(*candidates):
            for cand in candidates:
                if cand and os.path.isfile(cand):
                    return cand
            return ""

        return {
            "llama_server_exe": _first_existing(
                cls.LLAMA_SERVER_EXE,
                os.path.join(cls.BASE_DIR, "bin", "llama_cpp", "llama-server.exe"),
                os.path.join(sandbox_root, "bin", "llama_cpp", "llama-server.exe"),
            ),
            "qwen_model_gguf": _first_existing(
                cls.QWEN_MODEL_PATH,
                os.path.join(cls.BASE_DIR, "models", "qwen3_vl_2b", "Qwen3VL-2B-Instruct-Q4_K_M.gguf"),
                os.path.join(sandbox_root, "models", "qwen3_vl_2b", "Qwen3VL-2B-Instruct-Q4_K_M.gguf"),
            ),
            "qwen_mmproj_gguf": _first_existing(
                cls.QWEN_MMPROJ_PATH,
                os.path.join(cls.BASE_DIR, "models", "qwen3_vl_2b", "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf"),
                os.path.join(sandbox_root, "models", "qwen3_vl_2b", "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf"),
            ),
            "ppocrv6_rec_onnx": _first_existing(
                cls.PPOCRV6_REC_MODEL_PATH,
                os.path.join(cls.BASE_DIR, "models", "ppocrv6_medium_rec", "inference.onnx"),
                os.path.join(sandbox_root, "models", "ppocrv6_medium_rec", "inference.onnx"),
            ),
            "ppocrv6_rec_dict": _first_existing(
                cls.PPOCRV6_REC_DICT_PATH,
                os.path.join(cls.BASE_DIR, "models", "ppocrv6_medium_rec", "dict.txt"),
                os.path.join(sandbox_root, "models", "ppocrv6_medium_rec", "dict.txt"),
            ),
            "ppocrv5_rec_onnx": _first_existing(
                os.path.join(cls.BASE_DIR, "models", "en_PP-OCRv5_mobile.onnx"),
                os.path.join(sandbox_root, "models", "en_PP-OCRv5_mobile.onnx"),
            ),
            "ppocrv5_rec_dict": _first_existing(
                os.path.join(cls.BASE_DIR, "models", "en_PP-OCRv5_dict.txt"),
                os.path.join(sandbox_root, "models", "en_PP-OCRv5_dict.txt"),
            ),
        }

    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
    OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "").strip()
    OLLAMA_VISION_MODEL = os.environ.get("OLLAMA_VISION_MODEL", "").strip()
    OLLAMA_TEXT_MODEL = os.environ.get("OLLAMA_TEXT_MODEL", "").strip()


for _folder in (
    Config.UPLOAD_FOLDER,
    Config.QUESTION_PAPER_UPLOAD_FOLDER,
    Config.ANSWER_SHEET_UPLOAD_FOLDER,
    Config.PAGE_IMAGES_FOLDER,
    Config.DIAGRAMS_FOLDER,
    Config.REPORT_FOLDER,
):
    os.makedirs(_folder, exist_ok=True)
