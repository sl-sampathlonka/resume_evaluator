#!/usr/bin/env bash
# Start Gemma-4-31B-IT-NVFP4 via vLLM in Docker (detached).
# Optimized defaults for DGX throughput + stable quality.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${REPO_ROOT}/.env"

if [[ -f "$ENV_FILE" ]]; then
  set -o allexport
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +o allexport
fi

CONTAINER_NAME="${VLLM_CONTAINER_NAME:-vllm-vedic-gemma}"
CONTAINER_IMAGE="${VLLM_CONTAINER_IMAGE:-vllm/vllm-openai:gemma4-0505-cu130}"
MODEL="${VLLM_MODEL:-nvidia/Gemma-4-31B-IT-NVFP4}"
CACHE_DIR="${MODEL_CACHE_DIR:-/home/svarupa2/model_cache}"
PORT="${VLLM_PORT:-8000}"
DTYPE="${VLLM_DTYPE:-auto}"
GPU_MEM="${VLLM_GPU_MEMORY_UTILIZATION:-0.76}"
MAX_LEN="${VLLM_MAX_MODEL_LEN:-20480}"
MAX_SEQS="${VLLM_MAX_NUM_SEQS:-48}"
MAX_BATCHED_TOKENS="${VLLM_MAX_NUM_BATCHED_TOKENS:-20480}"
LIMIT_MM_PER_PROMPT="${VLLM_LIMIT_MM_PER_PROMPT:-{\"image\":0,\"audio\":0}}"
QUANT="${VLLM_QUANTIZATION:-modelopt}"
ENABLE_PREFIX="${VLLM_ENABLE_PREFIX_CACHING:-true}"
SPEC_MODEL="${VLLM_SPECULATIVE_MODEL:-google/gemma-4-31b-it-assistant}"
SPEC_TOKENS="${VLLM_SPECULATIVE_TOKENS:-4}"
ENABLE_SPEC="${VLLM_ENABLE_SPECULATIVE:-false}"

if [[ -z "${HF_TOKEN:-}" ]]; then
  echo "HF_TOKEN not set. Add HF_TOKEN=... to ${ENV_FILE}"
  exit 1
fi

detect_gpu_count() {
  if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=index --format=csv,noheader 2>/dev/null | wc -l | tr -d ' '
  else
    echo "1"
  fi
}

TP="${VLLM_TENSOR_PARALLEL:-}"
if [[ -z "$TP" ]]; then
  TP="$(detect_gpu_count)"
  [[ -z "$TP" || "$TP" -lt 1 ]] && TP="1"
fi

mkdir -p "$CACHE_DIR"

if docker ps --format '{{.Names}}' 2>/dev/null | grep -q "^${CONTAINER_NAME}$"; then
  echo "Container '${CONTAINER_NAME}' is already running."
  exit 0
fi

docker rm -f "${CONTAINER_NAME}" 2>/dev/null || true

echo "Starting ${CONTAINER_NAME} (${CONTAINER_IMAGE})"
echo "  model=${MODEL}"
echo "  port=${PORT}"
echo "  tensor_parallel=${TP}"
echo "  gpu_mem_util=${GPU_MEM}"
echo "  max_len=${MAX_LEN}, max_seqs=${MAX_SEQS}, max_batched_tokens=${MAX_BATCHED_TOKENS}"

EXTRA_ARGS=()
if [[ "${ENABLE_PREFIX}" == "true" ]]; then
  EXTRA_ARGS+=(--enable-prefix-caching)
fi
if [[ "${ENABLE_SPEC}" == "true" ]]; then
  EXTRA_ARGS+=(--speculative-config "{\"model\":\"${SPEC_MODEL}\",\"num_speculative_tokens\":${SPEC_TOKENS}}")
fi

docker run -d \
  --runtime=nvidia \
  --network host \
  --ipc=host \
  --ulimit memlock=-1 \
  --ulimit stack=67108864 \
  --name "${CONTAINER_NAME}" \
  -v "${CACHE_DIR}:/root/.cache/huggingface" \
  -e "HF_TOKEN=${HF_TOKEN}" \
  -e "HUGGING_FACE_HUB_TOKEN=${HF_TOKEN}" \
  -e "HF_HOME=/root/.cache/huggingface" \
  -e "TRANSFORMERS_CACHE=/root/.cache/huggingface" \
  "${CONTAINER_IMAGE}" \
  "${MODEL}" \
  --port "${PORT}" \
  --tensor-parallel-size "${TP}" \
  --dtype "${DTYPE}" \
  --gpu-memory-utilization "${GPU_MEM}" \
  --max-model-len "${MAX_LEN}" \
  --max-num-seqs "${MAX_SEQS}" \
  --max-num-batched-tokens "${MAX_BATCHED_TOKENS}" \
  --limit-mm-per-prompt "${LIMIT_MM_PER_PROMPT}" \
  --trust-remote-code \
  --quantization "${QUANT}" \
  "${EXTRA_ARGS[@]}"

echo "Container started. Health: http://localhost:${PORT}/health"
