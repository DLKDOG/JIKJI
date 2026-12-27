#!/usr/bin/env bash
# Train a JIKJI Contact Mini-Brain Residual RL policy in Isaac Lab 3.0 with Omniverse 5s teardown hang guard.
# Usage: bash modules/training/residual_rl/scripts/train_skill.sh [TASK_ID] [EXP_NAME] [MAX_ITERS] [NUM_ENVS]

set -euo pipefail

TASK_ID="${1:-Jikji-E0509-MicroResidual-3D-v0}"
EXP_NAME="${2:-subskill_3D_toner_insert}"
MAX_ITERS="${3:-400}"
NUM_ENVS="${4:-2048}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/IsaacLab}"
ARTIFACTS_DIR="${JIKJI_ARTIFACTS_DIR:-$PROJECT_ROOT/artifacts}"
LOG_DIR="$ARTIFACTS_DIR/logs/isaaclab"
mkdir -p "$LOG_DIR"

TS="$(date +%Y%m%d_%H%M%S)"
TRAIN_LOG="$LOG_DIR/train_${EXP_NAME}_${TS}.log"

unset VIRTUAL_ENV CONDA_PREFIX ROS_DISTRO AMENT_PREFIX_PATH COLCON_PREFIX_PATH
export PYTHONUNBUFFERED=1
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

cd "$ISAACLAB_DIR"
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
' ./isaaclab.sh train --rl_library rsl_rl \
    --task "$TASK_ID" \
    --num_envs "$NUM_ENVS" \
    --max_iterations "$MAX_ITERS" \
    --experiment_name "$EXP_NAME" \
    physics=isaacsim_physx 2>&1 | tee "$TRAIN_LOG"
