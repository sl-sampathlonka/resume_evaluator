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

## DGX deployment (172.16.1.31)

Gemma-4 runs in Docker (`vllm-vedic-gemma`) on port **8000**. The CV evaluation API uses port **8080** to avoid a conflict.

1. Copy and edit environment:

```bash
cp .env.example .env
# Set HF_TOKEN, SUDO_PASSWORD (for Stop model), optional GOOGLE_API_KEY for OCR fallback
```

2. **Recommended — host-native** (full Docker/sudo control for Load/Stop model):

```bash
chmod +x deploy/dgx-start.sh scripts/start_vllm_gemma4.sh
./deploy/dgx-start.sh
```

Open **http://172.16.1.31:5173**. Select **Soulax** → **Load model** if vLLM is not already running.

3. **Alternative — Docker Compose**:

```bash
docker compose -f docker-compose.dgx.yml up --build
```

Model weights are read from `MODEL_CACHE_DIR` (default `/home/svarupa2/model_cache`), including `models--nvidia--Gemma-4-31B-IT-NVFP4/`.

| Service | URL |
|---------|-----|
| UI | http://172.16.1.31:5173 |
| API | http://172.16.1.31:8080 |
| vLLM health | http://172.16.1.31:8000/health |

**Load model** runs `scripts/start_vllm_gemma4.sh` in the background. **Stop model** kills the container PID and removes `vllm-vedic-gemma` (uses `SUDO_PASSWORD` when set).

### Performance tuning (GPU utilization + quality)

The load script uses optimized defaults for DGX:

- Auto-detects GPU count for `VLLM_TENSOR_PARALLEL` when unset
- Enables continuous batching (`MAX_NUM_SEQS`, `MAX_NUM_BATCHED_TOKENS`)
- Enables prefix caching for repeated prompt prefixes
- Uses speculative decoding (`VLLM_SPECULATIVE_MODEL`, `VLLM_SPECULATIVE_TOKENS`)
- Uses `modelopt` quantization for higher throughput

Recommended tuning loop:

1. Start with defaults in `.env.example`.
2. If stable, increment `VLLM_GPU_MEMORY_UTILIZATION` gradually (`0.80` → `0.85`).
3. Increase `VLLM_MAX_NUM_SEQS` and `VLLM_MAX_NUM_BATCHED_TOKENS` for higher throughput.
4. If latency spikes or OOM happens, reduce memory utilization and `MAX_NUM_SEQS`.

Useful checks:

```bash
docker logs -f vllm-vedic-gemma
nvidia-smi
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/v1/models
```

### Throughput tuning for batch evaluation

Batch processing now runs evaluation items in parallel while keeping the same scoring prompt/JSON schema.

- `BATCH_EVAL_CONCURRENCY` controls worker count for `N CVs × M JDs`.
- Start with `6` and tune based on provider/GPU limits.
- If you see API throttling/timeouts, reduce this value.
- If GPU/provider has headroom, increase gradually (e.g. `8`, `10`, `12`).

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
