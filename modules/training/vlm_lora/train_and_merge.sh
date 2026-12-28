#!/usr/bin/env bash
# Pinpoint BF16 LoRA Fine-Tuning & Static FP16 Merge for Qwen/Qwen3-VL-4B-Instruct (DGX Spark only).
# ADR-005: Stores multi-run LoRA adapter checkpoints & run_lineage.json externally in $JIKJI_DATA_ROOT/03_training_runs/vlm_lora/
#          and writes ONLY the promoted static FP16 merged model into $JIKJI_ARTIFACTS_DIR/models/releases/vlm/.
set -euo pipefail

RUN_TAG="${1:-v1}"
DATASET_VER="${2:-unversioned_root}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
DATA_ROOT="${JIKJI_DATA_ROOT:-$HOME/datasets/team6_JIKJI}"
TRAINING_RUNS_ROOT="${JIKJI_TRAINING_RUNS_ROOT:-$DATA_ROOT/03_training_runs}"
ARTIFACTS_DIR="${JIKJI_ARTIFACTS_DIR:-$PROJECT_ROOT/artifacts}"
CFG_YAML="$SCRIPT_DIR/configs/qwen3_vl_4b_jikji_sft.yaml"

SFT_BASE="$DATA_ROOT/02_training_ready/03_vlm_sft_and_eval"
if [[ "$DATASET_VER" != "unversioned_root" && -d "$SFT_BASE/$DATASET_VER" ]]; then
    SFT_DIR="$SFT_BASE/$DATASET_VER"
else
    SFT_DIR="$SFT_BASE"
fi

TS="$(date +%Y-%m-%d_%H-%M-%S)"
LORA_CKPT_DIR="$TRAINING_RUNS_ROOT/vlm_lora/qwen3_vl_4b/${TS}_${RUN_TAG}"
OUT_DIR="$ARTIFACTS_DIR/models/releases/vlm/qwen3_vl_4b_jikji_fp16"

mkdir -p "$LORA_CKPT_DIR" "$OUT_DIR"
/usr/bin/python3 - "$PROJECT_ROOT" "$LORA_CKPT_DIR" "$SFT_DIR" "$DATASET_VER" "$RUN_TAG" << 'PYEOF'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from modules.training.lineage import write_run_lineage

write_run_lineage(
    Path(sys.argv[2]),
    pipeline="vlm_lora",
    target_name="qwen3_vl_4b",
    dataset_dir=sys.argv[3],
    dataset_version=sys.argv[4],
    hyperparams={"run_tag": sys.argv[5], "base_model": "Qwen/Qwen3-VL-4B-Instruct"},
)
PYEOF

echo "[vlm_lora] Config            : $CFG_YAML"
echo "[vlm_lora] SFT Data Dir      : $SFT_DIR (version=$DATASET_VER)"
echo "[vlm_lora] External LoRA Dir : $LORA_CKPT_DIR"
echo "[vlm_lora] Merged Release    : $OUT_DIR"
echo "[vlm_lora] Prototype stub ready — invoke swift/llamafactory trainer in dedicated training .venv when SFT JSONL is populated."
