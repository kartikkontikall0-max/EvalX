# EvalX — AI-Powered Automated Answer Sheet Evaluation Platform

EvalX is a full-stack academic examination evaluation platform that combines handwritten & printed OCR extraction, diagram detection, semantic AI grading with transparent partial marking, and a teacher-in-the-loop review and approval workspace.

> **Core Grading Principle:** AI evaluates, explains, and recommends marks; **the teacher reviews, optionally edits, and approves the final marks.** Teacher-approved marks are never overwritten by automated reevaluation.

---

## Problem Statement

Manual evaluation of handwritten descriptive university examination scripts is slow, labor-intensive, and prone to evaluator fatigue and scoring inconsistency. Traditional automated graders are either limited to objective multiple-choice sheets, rigid keyword matching that penalizes valid paraphrasing, or single-engine OCR pipelines that drop handwritten lines, corrupt technical/numeric tokens, fail on rotated pages or two-page notebook spreads, and forward noisy or hallucinated text into grading without human verification. **EvalX** addresses these gaps with a local CPU-capable, teacher-in-the-loop automated evaluation platform.

---

## Main Features

- **Role-Based Academic Management (Admin / Teacher / Student):** Manage departments, faculty, students, subjects, exams, exam schedules, question papers, answer sheets, revaluation requests, and results.
- **Universal Ingestion & Hybrid Multi-Reader OCR:** Classifies each page (`native_text`, `scanned_printed`, `handwritten`, `mixed`, `blank`), corrects $0^\circ / 90^\circ / 180^\circ / 270^\circ$ rotation and landscape two-page spreads (`backend/ocr/layout_prep.py`), removes ruling lines cleanly (`backend/ocr/preprocessor.py`), runs fast-first **PP-OCRv6 Medium**, skips VLM inference on clean printed scans, transcribes handwriting via local **Qwen3-VL-2B** with streaming repetition-loop detection, and verifies flagged numeric/IP/code/disagreement lines selectively with **PP-OCRv5** (`backend/ocr/reconciler.py`) — with RapidOCR/Tesseract fallback and zero silent text invention.
- **Page-Level Progress & Failure Isolation:** Processes multi-page answer sheets progressively (`answer_sheet_pages`), caches repeated regions via SHA-256 hashes, continues unaffected pages when one page enters `OCR Review Required` / `Partial OCR Review`, and blocks AI semantic grading only on affected incomplete answers until verified by a teacher.
- **Diagram Detection & Evaluation:** Separates geometric diagrams/flowcharts/block sketches from ruled notebook lines, links diagrams to questions (`linked`, `ambiguous`, `unlinked`), and evaluates diagram relevance, structure, and labels.
- **Semantic AI Grading & Partial Marking:** Evaluates student answers for conceptual meaning, paraphrasing, valid alternative explanations, omissions, contradictions, and keyword stuffing using local CPU `all-MiniLM-L6-v2` ONNX embeddings + NLI/concept analysis + mathematical verification (SymPy), with optional Gemini, OpenAI, or Ollama LLM enhancement.
- **Teacher Evaluation & Approval Studio:** Clean one-student-at-a-time workspace (`/teacher/evaluation`) with side-by-side Model Answer vs. Extracted Student Answer panels, page-specific OCR review jump alerts, inline OCR correction & re-evaluation, multi-reader evidence drawer, partial marking (`0.25` step), diagram scoring, approval locking, and full `mark_audit_logs`.
- **Async Background Processing & Reports:** Background job queue with live progress polling (`/student-answer-sheets/<id>/process-async`, `/jobs/<job_uuid>`), result aggregation, and exportable PDF & Excel mark reports.

---

## System Architecture

```text
React 19 + MUI 9 Frontend (Vite)
        │  REST / JWT Bearer Auth
        ▼
Flask REST API (backend/app.py + backend/routes_v2.py)
  ├── backend/ocr/       -> PyMuPDF embedded text + OpenCV preprocessor + RapidOCR/Tesseract + Question/Answer parser
  ├── backend/diagrams/  -> OpenCV contour/layout detector + diagram-question linker + evaluator
  ├── backend/grading/   -> Local CPU ONNX MiniLM chunk embedder + concept/negation/math evaluator (+ optional LLM)
  ├── backend/jobs/      -> Thread-pool background job runner tracked in MySQL/MariaDB
  ├── backend/pipeline.py-> Orchestrates OCR, diagram extraction, grading, audit logging, and approval protection
  └── backend/database.py-> Connection-pooled MySQL/MariaDB access
        │
        ▼
MariaDB / MySQL Database (`ai_evaluator_new`)
```

---

## Technology Stack

- **Frontend:** React 19, Vite 8, Material UI (MUI v9), React Router, Axios, React Hook Form, Recharts, React Toastify
- **Backend:** Python 3.11+, Flask 3, PyJWT, bcrypt, python-dotenv, `mysql-connector-python`
- **OCR & Computer Vision:** OpenCV, PyMuPDF (`pymupdf`), RapidOCR (`rapidocr-onnxruntime`), Tesseract (`pytesseract`), Pillow, optional `transformers` + PyTorch (`microsoft/trocr-base-handwritten` when cached locally)
- **AI & Math Grading:** ONNX Runtime (`all-MiniLM-L6-v2` embeddings), `tokenizers`, `rapidfuzz`, `sympy`, optional Gemini / OpenAI / Ollama providers
- **Reports & Documents:** ReportLab (PDF), `openpyxl` (Excel), `python-docx` (DOCX)
- **Database:** MariaDB 10.4+ / MySQL 8+

---

## Project Structure

```text
EvalX/
├── backend/
│   ├── .env.example              # Safe environment variable template (placeholders only)
│   ├── app.py                    # Core Flask API, auth, CRUD, and report endpoints
│   ├── routes_v2.py              # Teacher workspace, OCR correction, diagram review, jobs & /files API
│   ├── config.py                 # Environment-driven backend configuration
│   ├── database.py               # Connection-pooled MariaDB/MySQL wrapper
│   ├── pipeline.py               # End-to-end OCR, diagram extraction, grading & audit orchestrator
│   ├── ai_engine.py              # Embedding/semantic evaluation engine interface
│   ├── validators.py             # File extension, size, and magic-byte validation
│   ├── schema.sql                # Clean schema-only database definition (no records)
│   ├── migrations/
│   │   └── upgrade_from_original.sql  # Additive schema-only upgrade migration
│   ├── ocr/                      # Preprocessor, OCR engine, and question/answer parser
│   ├── diagrams/                 # Diagram detector and visual/structural evaluator
│   ├── grading/                  # Rubric parser, semantic grader, math verifier, combined scorer
│   ├── jobs/                     # Background evaluation job manager
│   ├── models/                   # Tokenizer & pooling config (binary *.onnx excluded)
│   ├── tests/                    # Automated pytest suite using synthetic data
│   └── requirements.txt          # Python dependencies
├── frontend/
│   ├── package.json              # React 19 / Vite 8 / MUI v9 dependencies
│   ├── vite.config.js            # Vite build & dev server config
│   └── src/
│       ├── components/
│       │   ├── evaluation/       # Redesigned Teacher Evaluation & Approval Studio components
│       │   ├── layout/           # App shell, navbar, and EvalX sidebar
│       │   ├── common/           # ErrorBoundary, ProtectedImage, shared UI controls
│       │   └── ...               # CRUD dialogs, tables, charts, forms
│       ├── pages/
│       │   ├── admin/            # Admin dashboard, exams, question papers, answer sheets, reports
│       │   ├── teacher/          # Teacher Evaluation Studio & revaluation review pages
│       │   ├── student/          # Student dashboard, exams, results, revaluation requests
│       │   └── auth/             # Login, registration, forgot/reset password screens
│       ├── services/             # Axios API service layer
│       ├── context/              # AuthContext (JWT session state)
│       └── routes/               # Protected role-based routing
├── .gitignore                    # Excludes secrets, DB dumps, uploads, reports & binaries
└── README.md
```

---

## Key Evaluation Workflows

### 1. OCR & Handwritten Text Extraction
1. **Native PDF / DOCX:** If embedded selectable text exists (`>= 25` chars), PyMuPDF extracts clean reading-order text at `100%` confidence.
2. **Scanned PDF / Image:** OpenCV performs deskewing/rotation check, resolution scaling, contrast normalization, and notebook ruling-line suppression before running RapidOCR / Tesseract (with optional TrOCR fallback on low-confidence handwritten lines).
3. **Question Alignment:** `backend/ocr/parser.py` segments multi-question sheets while keeping nested sub-points (e.g., `1..6` characteristics inside `Q10`) grouped with their parent question and flags uncertain OCR regions for teacher correction.

### 2. Diagram Recognition
`backend/diagrams/detector.py` detects connected component / geometric regions distinct from plain text lines, crops each diagram image, maps it to the closest preceding question/answer, and stores bounding boxes, labels, and per-diagram marks in `answer_diagrams`.

### 3. Semantic AI Evaluation & Partial Marking
Rather than pure keyword matching or raw cosine similarity:
- Model answers are broken into key concepts, rules, and marking criteria (`marking_criteria_json`).
- Long answers are chunked with overlapping windows (`encode_chunks`) and scored against conceptual alignment, valid paraphrasing/alternatives, contradiction/negation checks, mathematical equivalence (`sympy`), and anti-keyword-stuffing guards.
- Produces proportional partial marks, `correct_concepts`, `incorrect_concepts`, `missing_concepts`, `valid_alternative_explanations`, `ai_explanation`, `ai_confidence`, and a `needs_review` flag.

### 4. Teacher Review & Audit Trail
Teachers open **Teacher Evaluation** (`/teacher/evaluation`) to inspect original sheet pages, correct OCR mistakes (`PUT /teacher/answers/<id>/ocr-correction`), score diagrams (`PUT /teacher/diagrams/<id>/review`), adjust/approve marks (`PUT /teacher_review/<answer_id>`), and inspect every score change in `mark_audit_logs` (`GET /teacher/answers/<id>/audit-log`). Approved answers remain locked against automated reevaluation overwrites.

---

## Installation & Setup

### Prerequisites
- Python **3.11+**
- Node.js **18+** and `npm`
- **MariaDB 10.4+** or **MySQL 8+**
- **Tesseract OCR** installed on the system PATH (if using Tesseract fallback)
- **Local ONNX Embedding Model:** Place the `all-MiniLM-L6-v2` ONNX model files inside `backend/models/`:
  - `backend/models/model.onnx`
  - `backend/models/tokenizer.json`
  - `backend/models/1_Pooling/config.json`

### 1. Database Setup
Run the canonical schema script on a fresh database:
```bash
mysql -u root -p < backend/schema.sql
```
If upgrading an existing legacy database schema non-destructively:
```bash
mysql -u root -p your_database_name < backend/migrations/upgrade_from_original.sql
```

### 2. Environment Configuration
Copy `backend/.env.example` to `backend/.env` and configure your local values:
```bash
cd backend
cp .env.example .env
```
Key variables in `backend/.env.example`:
- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
- `SECRET_KEY` — set a strong random secret before running in production (when omitted, `config.py` generates an ephemeral per-process secret)
- `CORS_ORIGINS`, `PORT`, `FLASK_DEBUG`
- Optional AI API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_BASE_URL`) — leave blank to run fully locally on CPU

> **Never commit `backend/.env`, real database dumps (`*.sql` with user rows), or uploaded exam/student files.**

### 3. Backend Setup & Run
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Backend listens at `http://127.0.0.1:5000` (`GET /health` verifies DB connectivity).

### 4. Frontend Setup & Run
```bash
cd frontend
npm install
npm run dev
```
Frontend runs at `http://localhost:5173`.

---

## Running Tests

All automated backend tests use synthetic data and clean up temporary DB records afterward:
```bash
cd backend
pytest tests -v --tb=short
```
Verify frontend production bundle compilation:
```bash
cd frontend
npm run build
```

---

## Security & Privacy Notes

- Passwords are stored exclusively as salted `bcrypt` hashes; authentication uses HS256 JWT tokens.
- Public `/register` restricts self-registration to `student` and `teacher` roles (`403` for unauthenticated `admin` creation).
- Uploaded files undergo extension, non-empty, and magic-byte signature validation (`backend/validators.py`) and are served strictly via role-authenticated `/files/<path>` endpoints (`backend/routes_v2.py`) with path-traversal protection.
- Real database dumps, `.env` secrets, `backend/uploads/`, generated reports, legacy one-off scripts (`backend/fix_passwords.py`), `ocr_research_sandbox/`, and large binary weights (`*.onnx`, `*.gguf`) are excluded from version control via `.gitignore`.
- Admin student creation (`students.jsx`) enforces explicit password input (`>= 6` characters) with zero hardcoded defaults, while teacher profile creation (`teachers.jsx`) separates directory metadata from self-service account registration (`/register`).

---

## Known Limitations

- **Diagram Visual Grading:** Without an external vision LLM provider (`GEMINI_API_KEY` / `OPENAI_API_KEY` / local Ollama vision model), diagram evaluation relies on local OpenCV geometric/label heuristics + OCR text matching rather than full multimodal semantic reasoning.
- **Handwriting & Dense Scan OCR:** Very dense scanned multi-page PDFs or cursive handwriting can exhibit word-spacing merges or missed lines in local CPU RapidOCR mode; teachers can inspect original images and correct OCR text directly in the Teacher Evaluation Workspace before final grading.
- **Public Password Reset:** `POST /forgot-password` is currently a placeholder endpoint without live email/OTP delivery.

---

## Future Enhancements

- **Hardware-Accelerated Inference:** Optional DirectML / CUDA / OpenVINO acceleration to reduce per-page handwritten OCR latency on large examination batches.
- **Deep Diagram Topology Understanding:** Dedicated visual reasoning models to score labeled flowcharts, ER diagrams, FSMs, and circuit schematics offline.
- **Live Institutional Notifications & ERP Integration:** Real SMTP/OTP password recovery (`POST /forgot-password`), automated student notifications, and examination portal mark exports.
- **Calibration & Agreement Analytics:** Longitudinal comparison of AI-recommended vs. teacher-finalized marks per subject to refine rubric weighting automatically.
