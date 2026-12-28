#!/usr/bin/env bash
# Train a JIKJI Contact Mini-Brain Residual RL policy in Isaac Lab 3.0 with Omniverse 5s teardown hang guard.
# ADR-005: Runs with cwd=$JIKJI_TRAINING_RUNS_ROOT/residual_rl so ALL model_*.pt checkpoints, TensorBoard logs,
#          and videos land in external storage (~/datasets/team6_JIKJI/03_training_runs/residual_rl/logs/rsl_rl/...)
#          with ZERO files created inside ~/IsaacLab/logs/.
# Usage: bash modules/training/residual_rl/scripts/train_skill.sh [TASK_ID] [EXP_NAME] [MAX_ITERS] [NUM_ENVS] [RUN_TAG]

set -euo pipefail

TASK_ID="${1:-Jikji-E0509-MicroResidual-3D-v0}"
EXP_NAME="${2:-subskill_3D_toner_insert}"
MAX_ITERS="${3:-400}"
NUM_ENVS="${4:-2048}"
RUN_TAG="${5:-v1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/IsaacLab}"
DATA_ROOT="${JIKJI_DATA_ROOT:-$HOME/datasets/team6_JIKJI}"
TRAINING_RUNS_ROOT="${JIKJI_TRAINING_RUNS_ROOT:-$DATA_ROOT/03_training_runs}"
RL_WORK_DIR="$TRAINING_RUNS_ROOT/residual_rl"
ARTIFACTS_DIR="${JIKJI_ARTIFACTS_DIR:-$PROJECT_ROOT/artifacts}"
LOG_DIR="$ARTIFACTS_DIR/logs/isaaclab"
mkdir -p "$RL_WORK_DIR/logs/rsl_rl/$EXP_NAME" "$LOG_DIR"

TS="$(date +%Y-%m-%d_%H-%M-%S)"
TRAIN_LOG="$LOG_DIR/train_${EXP_NAME}_${TS}_${RUN_TAG}.log"
DATASET_VER="${JIKJI_DATASET_VERSION:-unversioned_root}"
RESUME_PT="${JIKJI_RL_RESUME_PT:-}"

EXTRA_ARGS=()
if [[ -n "$RESUME_PT" ]]; then
    EXTRA_ARGS+=(--resume True --checkpoint "$RESUME_PT")
fi

unset VIRTUAL_ENV CONDA_PREFIX ROS_DISTRO AMENT_PREFIX_PATH COLCON_PREFIX_PATH
export PYTHONUNBUFFERED=1
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

echo "[jikji_train] External RL Run Root : $RL_WORK_DIR/logs/rsl_rl/$EXP_NAME/$TS"
echo "[jikji_train] Console Mirror Log   : $TRAIN_LOG"

# ADR-005 Rule 3: Execute from external RL_WORK_DIR (never cd into ~/IsaacLab!)
cd "$RL_WORK_DIR"
set +e
python3 -c '
import os, signal, subprocess, sys, time
cmd = sys.argv[1:]
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
saw_train_done = False
for line in p.stdout:
    sys.stdout.write(line)
    sys.stdout.flush()
    if "Training time:" in line:
        saw_train_done = True
    if saw_train_done and "SimulationContext cleared" in line:
        t0 = time.time()
        while p.poll() is None and (time.time() - t0) < 5.0:
            time.sleep(0.2)
        if p.poll() is None:
            print("[jikji_train] Guard: Omniverse teardown hung >5s; terminating process group cleanly.", flush=True)
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            sys.exit(0)
        break
rc = p.wait()
sys.exit(0 if saw_train_done else rc)
' "$ISAACLAB_DIR/isaaclab.sh" train --rl_library rsl_rl \
    --task "$TASK_ID" \
    --num_envs "$NUM_ENVS" \
    --max_iterations "$MAX_ITERS" \
    --experiment_name "$EXP_NAME" \
    --run_timestamp "$TS" \
    "${EXTRA_ARGS[@]}" \
    physics=isaacsim_physx 2>&1 | tee "$TRAIN_LOG"
TRAIN_RC="${PIPESTATUS[0]}"
set -e

# Stamp ADR-005 run_lineage.json directly inside the created RSL-RL run directory
/usr/bin/python3 - "$PROJECT_ROOT" "$RL_WORK_DIR/logs/rsl_rl/$EXP_NAME/$TS" "$EXP_NAME" "$DATA_ROOT/02_training_ready/04_robot_micro_lerobot/$EXP_NAME" "$DATASET_VER" "$RESUME_PT" "$TASK_ID" "$MAX_ITERS" "$NUM_ENVS" "$RUN_TAG" << 'PYEOF'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from modules.training.lineage import write_run_lineage

run_dir = Path(sys.argv[2])
write_run_lineage(
    run_dir,
    pipeline="residual_rl",
    target_name=sys.argv[3],
    dataset_dir=sys.argv[4],
    dataset_version=sys.argv[5],
    resume_from_pt=sys.argv[6] or None,
    hyperparams={
        "task_id": sys.argv[7],
        "max_iterations": int(sys.argv[8]),
        "num_envs": int(sys.argv[9]),
        "run_tag": sys.argv[10],
    },
)
PYEOF

exit "$TRAIN_RC"
