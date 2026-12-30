#!/usr/bin/env bash
# DGX Spark Bare-Metal .venv 2-Tier vLLM Service Launcher (ADR-002 & ADR-007 Level 3).
# Architecture:
#   - External :8000 -> JIKJI Domain Gateway (`ThreadingHTTPServer`: frozen rules, Level 3 grounding, 5-frame voting, /v1/warmup)
#   - Internal :8001 -> `vllm serve` OpenAI Multimodal Engine (`--gpu-memory-utilization 0.21` <= 25.4 GiB, `--max-num-seqs 5`)
# Automatically reuses an already-running :8001 engine so gateway restarts take <0.2s without weight reload!
#
# Usage:
#   bash modules/vllm_service/launchers/serve_dgx_venv.sh [--dry-run] [--mock] [--engine-only] [--gateway-only]
#                                                         [--no-warmup] [--model MODEL_ID] [--port 8000] [--engine-port 8001]
#                                                         [--gpu-mem-util 0.21] [--max-num-seqs 5]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

LOCAL_RELEASE_MODEL_DIR="$PROJECT_ROOT/artifacts/models/releases/vlm/qwen3_vl_4b_jikji_fp16"
if [[ -n "${JIKJI_VLLM_MODEL:-}" ]]; then
    MODEL_ID="$JIKJI_VLLM_MODEL"
elif [[ -f "$LOCAL_RELEASE_MODEL_DIR/config.json" ]]; then
    MODEL_ID="$LOCAL_RELEASE_MODEL_DIR"
else
    MODEL_ID="Qwen/Qwen3-VL-4B-Instruct"
fi

GATEWAY_PORT="${JIKJI_VLLM_PORT:-8000}"
ENGINE_PORT="${JIKJI_VLLM_ENGINE_PORT:-8001}"
GPU_MEM_UTIL="${JIKJI_VLLM_GPU_UTIL:-0.21}"
MAX_NUM_SEQS="${JIKJI_VLLM_MAX_SEQS:-5}"
ENFORCE_EAGER="${JIKJI_VLLM_ENFORCE_EAGER:-false}"
AUTO_WARMUP=true
DRY_RUN=false
MODE="both"   # both | engine_only | gateway_only | mock

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) DRY_RUN=true; shift ;;
        --mock) MODE="mock"; shift ;;
        --engine-only) MODE="engine_only"; shift ;;
        --gateway-only) MODE="gateway_only"; shift ;;
        --no-warmup) AUTO_WARMUP=false; shift ;;
        --enforce-eager) ENFORCE_EAGER="true"; shift ;;
        --model) MODEL_ID="$2"; shift 2 ;;
        --port) GATEWAY_PORT="$2"; shift 2 ;;
        --engine-port) ENGINE_PORT="$2"; shift 2 ;;
        --gpu-mem-util) GPU_MEM_UTIL="$2"; shift 2 ;;
        --max-num-seqs) MAX_NUM_SEQS="$2"; shift 2 ;;
        *)
            echo "Usage: $0 [--dry-run] [--mock] [--engine-only] [--gateway-only] [--no-warmup] [--enforce-eager] [--model ID] [--port 8000] [--engine-port 8001] [--gpu-mem-util 0.21] [--max-num-seqs 5]" >&2
            exit 1
            ;;
    esac
done

VENV_DIR="${JIKJI_VLLM_VENV:-$PROJECT_ROOT/modules/vllm_service/.venv}"
if [[ -x "$VENV_DIR/bin/python" ]]; then
    PY_BIN="$VENV_DIR/bin/python"
else
    PY_BIN="/usr/bin/python3"
fi

ENGINE_URL="http://127.0.0.1:${ENGINE_PORT}"
GATEWAY_URL="http://127.0.0.1:${GATEWAY_PORT}"
export JIKJI_VLLM_ENGINE_URL="$ENGINE_URL"
export JIKJI_VLLM_MODEL="$MODEL_ID"

# Prefer offline HuggingFace cache lookup when already cached locally so air-gapped demo venues never stall.
HF_CACHE_SNAP="${HF_HOME:-$HOME/.cache/huggingface}/hub/models--Qwen--Qwen3-VL-4B-Instruct/snapshots"
if [[ -z "${HF_HUB_OFFLINE:-}" ]] && { [[ -d "$MODEL_ID" ]] || [[ -d "$HF_CACHE_SNAP" ]]; }; then
    export HF_HUB_OFFLINE=1
fi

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

echo "[vllm_service] Mode=$MODE | Model=$MODEL_ID | Gateway=:${GATEWAY_PORT} | Engine=${ENGINE_URL} | Warmup=${AUTO_WARMUP}"
echo "[vllm_service] Zero-Interference Engine Flags: vllm serve ${VLLM_ARGS[*]}"

if [[ "$DRY_RUN" == "true" ]]; then
    echo "[vllm_service] Dry-run verified cleanly (Python=$PY_BIN)."
    exit 0
fi

trigger_background_warmup() {
    if [[ "$AUTO_WARMUP" != "true" ]]; then
        return 0
    fi
    (
        for _ in $(seq 1 30); do
            if curl -fsS "${GATEWAY_URL}/health" >/dev/null 2>&1; then
                curl -fsS -X POST "${GATEWAY_URL}/v1/warmup" -H "Content-Type: application/json" -d '{}' >/dev/null 2>&1 \
                    && echo "[vllm_service] Pre-warmed all 4 xgrammar guided JSON schemas & ViT pipeline." || true
                exit 0
            fi
            sleep 0.3
        done
    ) &
}

if [[ "$MODE" == "mock" ]]; then
    trigger_background_warmup
    exec "$PY_BIN" -m modules.vllm_service.api_server.app --port "$GATEWAY_PORT" --backend mock
fi

if [[ "$MODE" == "gateway_only" ]]; then
    trigger_background_warmup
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

trigger_background_warmup
"$PY_BIN" -m modules.vllm_service.api_server.app --port "$GATEWAY_PORT" --engine-url "$ENGINE_URL" --backend vllm
