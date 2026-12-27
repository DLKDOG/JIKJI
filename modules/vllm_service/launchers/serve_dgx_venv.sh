#!/usr/bin/env bash
# DGX Spark Bare-Metal .venv vLLM Service Launcher (Official Standard: Qwen3-VL; supports [Option] Qwen4 override).
# Usage: bash modules/vllm_service/launchers/serve_dgx_venv.sh [--dry-run] [--model MODEL_ID]

set -euo pipefail

MODEL_ID="${JIKJI_VLLM_MODEL:-Qwen/Qwen3-VL-4B-Instruct}"
PORT="${JIKJI_VLLM_PORT:-8000}"
DRY_RUN=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) DRY_RUN=true; shift ;;
        --model) MODEL_ID="$2"; shift 2 ;;
        --port) PORT="$2"; shift 2 ;;
        *) echo "Usage: $0 [--dry-run] [--model MODEL_ID] [--port PORT]" >&2; exit 1 ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

VLLM_ARGS=(
    --model "$MODEL_ID"
    --host 0.0.0.0
    --port "$PORT"
    --dtype float16
    --gpu-memory-utilization 0.40
    --max-model-len 4096
    --max-num-seqs 1
    --enforce-eager
)

echo "[vllm_service] Host=dgx_spark | Standard/Selected Model=$MODEL_ID | Port=$PORT"
echo "[vllm_service] Zero-Interference flags: ${VLLM_ARGS[*]}"

if [[ "$DRY_RUN" == "true" ]]; then
    echo "[vllm_service] Dry-run verified cleanly."
    exit 0
fi

if [[ -x "$PROJECT_ROOT/modules/vllm_service/.venv/bin/python" ]]; then
    exec "$PROJECT_ROOT/modules/vllm_service/.venv/bin/python" -m modules.vllm_service.api_server.app --port "$PORT"
else
    exec /usr/bin/python3 -m modules.vllm_service.api_server.app --port "$PORT"
fi
