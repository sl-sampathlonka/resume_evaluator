#!/usr/bin/env bash
# Start Soulax CV Evaluation on DGX (host-native, recommended for vLLM docker control).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

if [[ ! -f .env ]]; then
  echo "Copy .env.example to .env and configure HF_TOKEN, SUDO_PASSWORD, etc."
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

BACKEND_PORT="${API_PORT:-8080}"
FRONTEND_PORT=5173

echo "=== Soulax CV Evaluation (DGX) ==="
echo "  Backend:  http://172.16.1.31:${BACKEND_PORT}"
echo "  Frontend: http://172.16.1.31:${FRONTEND_PORT}"
echo "  vLLM:     ${VLLM_BASE_URL:-http://127.0.0.1:8000/v1}"
echo ""

# Backend
if [[ ! -d backend/.venv ]]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -r backend/requirements.txt
fi

if ! pgrep -f "uvicorn app.main:app.*--port ${BACKEND_PORT}" >/dev/null 2>&1; then
  echo "Starting backend on port ${BACKEND_PORT}..."
  (
    cd backend
    exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${BACKEND_PORT}" --reload
  ) &
else
  echo "Backend already running on port ${BACKEND_PORT}."
fi

# Frontend
if ! pgrep -f "vite.*--port ${FRONTEND_PORT}" >/dev/null 2>&1; then
  echo "Starting frontend on port ${FRONTEND_PORT}..."
  (
    cd frontend
    npm install --silent
    VITE_API_PROXY_TARGET="http://127.0.0.1:${BACKEND_PORT}" \
      exec npm run dev -- --host 0.0.0.0 --port "${FRONTEND_PORT}"
  ) &
else
  echo "Frontend already running on port ${FRONTEND_PORT}."
fi

echo ""
echo "Open http://172.16.1.31:${FRONTEND_PORT} — use Load model if vLLM is not running."
