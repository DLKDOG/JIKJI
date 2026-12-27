#!/usr/bin/env bash
# Jetson AGX Orin 64GB Unified Runtime + Control Tower Container Entrypoint (`ADR-002 Gate 6`).
# Launches Tier-2 `jikji_runtime_node` AND Tier-1 single-process `Control Tower` (`:8088` Web/SSE + ROS 2 + SQLite).
set -euo pipefail

set +u
source /opt/ros/jazzy/setup.bash
if [[ -f /workspace/ros2_ws/install/setup.bash ]]; then
    source /workspace/ros2_ws/install/setup.bash
fi
set -u

export PYTHONPATH="/workspace/team6_JIKJI${PYTHONPATH:+:$PYTHONPATH}"

echo "[orin_entrypoint] Starting Tier-2 Robot Runtime ROS 2 node..."
/usr/bin/python3 -m modules.robot_runtime.ros2.jikji_runtime_ros.jikji_runtime_ros.runtime_node &
RUNTIME_PID=$!

cleanup() {
    if kill -0 "$RUNTIME_PID" 2>/dev/null; then
        kill "$RUNTIME_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

echo "[orin_entrypoint] Starting Tier-1 Control Tower (:8088 Web/SSE + embedded ROS 2 bridge + Toner DB)..."
exec /usr/bin/python3 -m modules.control_tower.web_ui.backend_fastapi --host 0.0.0.0 --port 8088
