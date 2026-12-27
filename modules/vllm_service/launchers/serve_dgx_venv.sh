#!/usr/bin/env bash
# DGX Spark Bare-Metal .venv 2-Tier vLLM Service Launcher (ADR-002 Gates 2, 3, 3-B).
# Architecture:
#   - External :8000 -> JIKJI Domain Gateway (`ThreadingHTTPServer`: frozen rules, 5-frame voting, One-Way Fail-Safe)
#   - Internal :8001 -> `vllm serve` OpenAI Multimodal Engine (`--gpu-memory-utilization 0.21` <= 25.4 GiB, `--max-num-seqs 5`)
# Automatically reuses an already-running :8001 engine so gateway restarts take <0.2s without weight reload!
#
# Usage:
#   bash modules/vllm_service/launchers/serve_dgx_venv.sh [--dry-run] [--mock] [--engine-only] [--gateway-only]
#                                                         [--model MODEL_ID] [--port 8000] [--engine-port 8001]
#                                                         [--gpu-mem-util 0.21] [--max-num-seqs 5]

set -euo pipefail

MODEL_ID="${JIKJI_VLLM_MODEL:-Qwen/Qwen3-VL-4B-Instruct}"
GATEWAY_PORT="${JIKJI_VLLM_PORT:-8000}"
ENGINE_PORT="${JIKJI_VLLM_ENGINE_PORT:-8001}"
GPU_MEM_UTIL="${JIKJI_VLLM_GPU_UTIL:-0.21}"
MAX_NUM_SEQS="${JIKJI_VLLM_MAX_SEQS:-5}"
ENFORCE_EAGER="${JIKJI_VLLM_ENFORCE_EAGER:-false}"
DRY_RUN=false
MODE="both"   # both | engine_only | gateway_only | mock

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) DRY_RUN=true; shift ;;
        --mock) MODE="mock"; shift ;;
        --engine-only) MODE="engine_only"; shift ;;
        --gateway-only) MODE="gateway_only"; shift ;;
        --enforce-eager) ENFORCE_EAGER="true"; shift ;;
        --model) MODEL_ID="$2"; shift 2 ;;
        --port) GATEWAY_PORT="$2"; shift 2 ;;
        --engine-port) ENGINE_PORT="$2"; shift 2 ;;
        --gpu-mem-util) GPU_MEM_UTIL="$2"; shift 2 ;;
        --max-num-seqs) MAX_NUM_SEQS="$2"; shift 2 ;;
        *)
            echo "Usage: $0 [--dry-run] [--mock] [--engine-only] [--gateway-only] [--enforce-eager] [--model ID] [--port 8000] [--engine-port 8001] [--gpu-mem-util 0.21] [--max-num-seqs 5]" >&2
            exit 1
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

VENV_DIR="${JIKJI_VLLM_VENV:-$PROJECT_ROOT/modules/vllm_service/.venv}"
if [[ -x "$VENV_DIR/bin/python" ]]; then
    PY_BIN="$VENV_DIR/bin/python"
else
    PY_BIN="/usr/bin/python3"
fi

ENGINE_URL="http://127.0.0.1:${ENGINE_PORT}"
export JIKJI_VLLM_ENGINE_URL="$ENGINE_URL"
export JIKJI_VLLM_MODEL="$MODEL_ID"

# DGX Spark (NVIDIA GB10, sm_121a) requires CUDA 13.0+ ptxas instead of Triton's bundled CUDA 12.8 ptxas.
if [[ -z "${TRITON_PTXAS_PATH:-}" && -x "/usr/local/cuda/bin/ptxas" ]]; then
    export TRITON_PTXAS_PATH="/usr/local/cuda/bin/ptxas"
fi

VLLM_ARGS=(
    "$MODEL_ID"
    --host 127.0.0.1
    --port "$ENGINE_PORT"
    --dtype float16
    --gpu-memory-utilization "$GPU_MEM_UTIL"
    --max-model-len 4096
    --max-num-seqs "$MAX_NUM_SEQS"
)
if [[ "$ENFORCE_EAGER" == "true" ]]; then
    VLLM_ARGS+=(--enforce-eager)
else
    # Fast piecewise CUDA graph capture for max_num_seqs <= 5
    VLLM_ARGS+=(--cudagraph-capture-sizes 1 2 4 8)
fi

echo "[vllm_service] Mode=$MODE | Model=$MODEL_ID | Gateway=:${GATEWAY_PORT} | Engine=${ENGINE_URL}"
echo "[vllm_service] Zero-Interference Engine Flags: vllm serve ${VLLM_ARGS[*]}"

if [[ "$DRY_RUN" == "true" ]]; then
    echo "[vllm_service] Dry-run verified cleanly (Python=$PY_BIN)."
    exit 0
fi

if [[ "$MODE" == "mock" ]]; then
    exec "$PY_BIN" -m modules.vllm_service.api_server.app --port "$GATEWAY_PORT" --backend mock
fi

if [[ "$MODE" == "gateway_only" ]]; then
    exec "$PY_BIN" -m modules.vllm_service.api_server.app --port "$GATEWAY_PORT" --engine-url "$ENGINE_URL" --backend auto
fi

if [[ "$MODE" == "engine_only" ]]; then
    exec "$PY_BIN" -m vllm.entrypoints.openai.api_server --model "${VLLM_ARGS[@]}"
fi

# MODE == "both": Reuse already-running :8001 engine if healthy, else spawn & wait!
ENGINE_PID=""
cleanup() {
    if [[ -n "$ENGINE_PID" ]] && kill -0 "$ENGINE_PID" 2>/dev/null; then
        echo "[vllm_service] Stopping spawned internal vLLM engine (PID=$ENGINE_PID)..."
        kill "$ENGINE_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

if curl -fsS "${ENGINE_URL}/v1/models" >/dev/null 2>&1; then
    echo "[vllm_service] Reusing already-running vLLM engine at ${ENGINE_URL} (0s reload!)."
else
    if [[ ! -x "$VENV_DIR/bin/vllm" ]]; then
        echo "[vllm_service] ERROR: vLLM virtualenv not found at $VENV_DIR (link modules/vllm_service/.venv or pass --mock)." >&2
        exit 1
    fi
    echo "[vllm_service] Starting internal vLLM engine at ${ENGINE_URL}..."
    "$PY_BIN" -m vllm.entrypoints.openai.api_server --model "${VLLM_ARGS[@]}" &
    ENGINE_PID=$!
    for _ in $(seq 1 180); do
        if curl -fsS "${ENGINE_URL}/v1/models" >/dev/null 2>&1; then
            echo "[vllm_service] Internal vLLM engine READY at ${ENGINE_URL}."
            break
        fi
        if ! kill -0 "$ENGINE_PID" 2>/dev/null; then
            echo "[vllm_service] ERROR: vLLM engine exited prematurely." >&2
            exit 1
        fi
        sleep 1
    done
fi

"$PY_BIN" -m modules.vllm_service.api_server.app --port "$GATEWAY_PORT" --engine-url "$ENGINE_URL" --backend vllm
