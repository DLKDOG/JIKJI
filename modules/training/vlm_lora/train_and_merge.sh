#!/usr/bin/env bash
# Pinpoint BF16 LoRA Fine-Tuning & Static FP16 Merge for Qwen/Qwen3-VL-4B-Instruct (DGX Spark only).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
DATA_ROOT="${JIKJI_DATA_ROOT:-$HOME/datasets/team6_JIKJI}"
ARTIFACTS_DIR="${JIKJI_ARTIFACTS_DIR:-$PROJECT_ROOT/artifacts}"
CFG_YAML="$SCRIPT_DIR/configs/qwen3_vl_4b_jikji_sft.yaml"
SFT_DIR="$DATA_ROOT/02_training_ready/03_vlm_sft_and_eval"
OUT_DIR="$ARTIFACTS_DIR/models/releases/vlm/qwen3_vl_4b_jikji_fp16"

echo "[vlm_lora] Config       : $CFG_YAML"
echo "[vlm_lora] SFT Data Dir : $SFT_DIR"
echo "[vlm_lora] Merged Out   : $OUT_DIR"
mkdir -p "$OUT_DIR"
echo "[vlm_lora] Prototype stub ready — invoke swift/llamafactory trainer in dedicated training .venv when SFT JSONL is populated."
