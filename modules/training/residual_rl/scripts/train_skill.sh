#!/usr/bin/env bash
# Train a JIKJI Contact Mini-Brain Residual RL policy in Isaac Lab 3.0 with Omniverse 5s teardown hang guard.
#
# ADR-005 (external multi-run checkpoint warehouse):
#   - Runs with cwd=$JIKJI_TRAINING_RUNS_ROOT/residual_rl so ALL model_*.pt checkpoints, TensorBoard logs and
#     videos land in  ~/datasets/team6_JIKJI/03_training_runs/residual_rl/logs/rsl_rl/<EXP_NAME>/<TS>_<RUN_TAG>/
#     with ZERO files created inside ~/IsaacLab/logs/.
#   - run_lineage.json is written BEFORE training (status=running) and finalized AFTER (status/exit_code/checkpoints).
#
# Usage:
#   bash modules/training/residual_rl/scripts/train_skill.sh [TASK_ID] [EXP_NAME] [MAX_ITERS] [NUM_ENVS] [RUN_TAG]
# Optional env:
#   JIKJI_DATASET_VERSION=ds_v2_dagger60     # dataset version recorded in lineage
#   JIKJI_RL_RESUME_PT=/abs/path/model_400.pt # continue training from a parent checkpoint (Isaac Lab --checkpoint)
#   JIKJI_DRY_RUN=1                           # print the resolved command & write lineage only (no Isaac Lab launch)

set -euo pipefail

TASK_ID="${1:-Jikji-E0509-MicroResidual-3D-v0}"
EXP_NAME="${2:-subskill_3D_toner_insert}"
MAX_ITERS="${3:-400}"
NUM_ENVS="${4:-2048}"
RUN_TAG="${5:-v1}"
RUN_TAG="${RUN_TAG//\//_}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/IsaacLab}"
DATA_ROOT="${JIKJI_DATA_ROOT:-$HOME/datasets/team6_JIKJI}"
TRAINING_RUNS_ROOT="${JIKJI_TRAINING_RUNS_ROOT:-$DATA_ROOT/03_training_runs}"
RL_WORK_DIR="$TRAINING_RUNS_ROOT/residual_rl"
ARTIFACTS_DIR="${JIKJI_ARTIFACTS_DIR:-$PROJECT_ROOT/artifacts}"
LOG_DIR="$ARTIFACTS_DIR/logs/isaaclab"
SYS_PYTHON="/usr/bin/python3"

TS="$(date +%Y-%m-%d_%H-%M-%S)"
# Isaac Lab 3.0 names the folder "<run_timestamp>_<run_name>" -> identical to the other 3 pipelines' "<TS>_<TAG>".
RUN_DIR="$RL_WORK_DIR/logs/rsl_rl/$EXP_NAME/${TS}_${RUN_TAG}"
TRAIN_LOG="$LOG_DIR/train_${EXP_NAME}_${TS}_${RUN_TAG}.log"
DATASET_VER="${JIKJI_DATASET_VERSION:-unversioned_root}"
RESUME_PT="${JIKJI_RL_RESUME_PT:-}"
mkdir -p "$RUN_DIR" "$LOG_DIR"

ISAAC_ARGS=(train --rl_library rsl_rl
    --task "$TASK_ID"
    --num_envs "$NUM_ENVS"
    --max_iterations "$MAX_ITERS"
    --experiment_name "$EXP_NAME"
    --run_timestamp "$TS"
    --run_name "$RUN_TAG")
if [[ -n "$RESUME_PT" ]]; then
    if [[ ! -f "$RESUME_PT" ]]; then
        echo "[jikji_train][ERROR] JIKJI_RL_RESUME_PT not found: $RESUME_PT" >&2
        exit 2
    fi
    # Isaac Lab 3.0 has no --resume flag; providing --checkpoint loads the parent policy and continues training.
    ISAAC_ARGS+=(--checkpoint "$RESUME_PT")
fi
ISAAC_ARGS+=(physics=isaacsim_physx)

lineage() { (cd "$PROJECT_ROOT" && PYTHONPATH="$PROJECT_ROOT" "$SYS_PYTHON" -m modules.training.lineage "$@"); }

lineage start \
    --run-dir "$RUN_DIR" \
    --pipeline residual_rl \
    --target "$EXP_NAME" \
    --dataset-dir "$DATA_ROOT/02_training_ready/04_robot_micro_lerobot/$EXP_NAME" \
    --dataset-version "$DATASET_VER" \
    --resume-from "$RESUME_PT" \
    --hp "task_id=$TASK_ID" --hp "max_iterations=$MAX_ITERS" --hp "num_envs=$NUM_ENVS" --hp "run_tag=$RUN_TAG"

echo "[jikji_train] External RL Run Dir : $RUN_DIR"
echo "[jikji_train] Console Mirror Log  : $TRAIN_LOG"
echo "[jikji_train] Command             : (cd $RL_WORK_DIR && $ISAACLAB_DIR/isaaclab.sh ${ISAAC_ARGS[*]})"

if [[ "${JIKJI_DRY_RUN:-0}" == "1" ]]; then
    echo "[jikji_train] JIKJI_DRY_RUN=1 -> skipping Isaac Lab launch."
    exit 0
fi

if [[ ! -x "$ISAACLAB_DIR/isaaclab.sh" ]]; then
    echo "[jikji_train][ERROR] Isaac Lab launcher not found: $ISAACLAB_DIR/isaaclab.sh" >&2
    lineage finish --run-dir "$RUN_DIR" --exit-code 127
    exit 127
fi

unset VIRTUAL_ENV CONDA_PREFIX ROS_DISTRO AMENT_PREFIX_PATH COLCON_PREFIX_PATH
export PYTHONUNBUFFERED=1
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

# ADR-005 Rule 3: execute from external RL_WORK_DIR (never cd into ~/IsaacLab!)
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
' "$ISAACLAB_DIR/isaaclab.sh" "${ISAAC_ARGS[@]}" 2>&1 | tee "$TRAIN_LOG"
TRAIN_RC="${PIPESTATUS[0]}"
set -e

lineage finish --run-dir "$RUN_DIR" --exit-code "$TRAIN_RC"
exit "$TRAIN_RC"
