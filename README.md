# Soulax CV Evaluation

Batch resume/CV evaluator that scores multiple uploaded CVs against one or more job descriptions using Gemini, Claude Opus (Bedrock), or local Gemma via vLLM.

## Features

- Multi-JD batch evaluation (N CVs × M job descriptions)
- CV formats: PDF, DOCX, TXT, PNG, JPG, WEBP
- Vision OCR for scanned PDFs and images
- Structured scoring: skills, experience, education, role fit
- SQLite history with persistent file storage under `backend/data/`

## Quick start

```bash
cd resume_evaluator
cp .env.example .env
# Edit .env with GOOGLE_API_KEY and/or AWS Bedrock credentials

# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

## Docker

```bash
docker compose up --build
```

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/api/providers` | Available LLM providers |
| GET | `/api/jds` | Predefined job descriptions |
| POST | `/api/evaluate/batch` | Submit batch evaluation |
| GET | `/api/evaluations` | History |
| GET | `/api/evaluations/{id}` | Batch detail |

## Job descriptions (database)

Job descriptions live in the SQLite `job_descriptions` table:

| Field | Purpose |
|-------|---------|
| `key` | Stable ID (system or auto-generated for custom roles) |
| `name` | Display name |
| `text` | Full JD body |
| `evaluation_rubric` | Per-role scoring instructions |
| `is_system` | Built-in roles cannot be deleted |

**Manage JDs** tab in the UI (or API):

- `GET /api/jds` — list all
- `POST /api/jds` — create custom role
- `PUT /api/jds/{key}` — update name, text, rubric
- `DELETE /api/jds/{key}` — delete custom roles only

System roles seeded on first run: AI Architect, Jr. Data Scientist, Sr. Python Developer.
