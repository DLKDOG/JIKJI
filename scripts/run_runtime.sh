#!/usr/bin/env bash
# Host Bare-Metal Launcher for [5/7] Robot Runtime (supports standalone_cli / direct_vllm / control_tower_ros).
# Examples:
#   bash scripts/run_runtime.sh --subskill 3-D --host dgx_spark --mode sim
#   bash scripts/run_runtime.sh --task TASK_3_TONER_WEIGH --host dgx_spark --mode real --supervisor standalone_cli

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

for arg in "$@"; do
    if [[ "$arg" == "--subskill" ]]; then
        exec /usr/bin/python3 -m modules.robot_runtime.cli.run_subskill "$@"
    fi
done

exec /usr/bin/python3 -m modules.robot_runtime.cli.run_task "$@"
