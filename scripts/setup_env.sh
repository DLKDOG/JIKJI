#!/usr/bin/env bash
# One-click Multi-PC Bare-Metal Environment Setup for Team 6 JIKJI (V1.0 7-Module Orthogonal Architecture).
# Safe to re-run (idempotent); zero modification to external roots (~/ros2_ws, ~/IsaacLab, ~/IsaacSim) source files.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ROS2_WS="${ROS2_WS:-$(cd "$PROJECT_ROOT/../.." && pwd)}"
ISAACLAB_DIR="${ISAACLAB_DIR:-$HOME/IsaacLab}"
DATA_ROOT="${JIKJI_DATA_ROOT:-$HOME/datasets/team6_JIKJI}"
SYS_PYTHON="/usr/bin/python3"

SKIP_ROS=false
SKIP_ISAAC=false
for arg in "$@"; do
    case "$arg" in
        --skip-ros) SKIP_ROS=true ;;
        --skip-isaac) SKIP_ISAAC=true ;;
        *)
            echo "Usage: bash scripts/setup_env.sh [--skip-ros] [--skip-isaac]" >&2
            exit 1
            ;;
    esac
done

echo "============================================================"
echo " Team 6 JIKJI V1.0 — 7-Module Orthogonal Environment Setup"
echo "  - Host / Arch  : $(hostname) / $(uname -m)"
echo "  - Project Root : $PROJECT_ROOT"
echo "  - Data Root    : $DATA_ROOT"
echo "  - ROS 2 WS     : $ROS2_WS"
echo "  - IsaacLab Dir : $ISAACLAB_DIR"
echo "============================================================"

# ---------------------------------------------------------------------------
# 0. External Dataset Storage Root (~/datasets/team6_JIKJI) & artifacts/data_pool Symlink
# ---------------------------------------------------------------------------
mkdir -p \
    "$DATA_ROOT/00_local_staging" \
    "$DATA_ROOT/01_drive_cache/01_객체인식_및_저울OCR" \
    "$DATA_ROOT/01_drive_cache/02_로봇모션_및_주행로그" \
    "$DATA_ROOT/01_drive_cache/03_공통_물리실측_및_HandEye" \
    "$DATA_ROOT/02_training_ready/01_extracted_vision_frames" \
    "$DATA_ROOT/02_training_ready/02_golden_vision_dataset_yolo" \
    "$DATA_ROOT/02_training_ready/03_vlm_sft_and_eval" \
    "$DATA_ROOT/02_training_ready/04_robot_micro_lerobot" \
    "$DATA_ROOT/03_training_runs/residual_rl" \
    "$DATA_ROOT/03_training_runs/imitation_act" \
    "$DATA_ROOT/03_training_runs/vision_yolo" \
    "$DATA_ROOT/03_training_runs/vlm_lora" \
    "$PROJECT_ROOT/artifacts/models/releases/vision" \
    "$PROJECT_ROOT/artifacts/models/releases/subskills" \
    "$PROJECT_ROOT/artifacts/models/trt_cache/dgx_spark" \
    "$PROJECT_ROOT/artifacts/models/trt_cache/jetson_orin" \
    "$PROJECT_ROOT/artifacts/toner_db" \
    "$PROJECT_ROOT/artifacts/logs"

ln -sfn "$DATA_ROOT" "$PROJECT_ROOT/artifacts/data_pool"
ln -sfn "$DATA_ROOT/03_training_runs" "$PROJECT_ROOT/artifacts/training_runs"
echo "[0/3] Verified data_pool symlink    : $PROJECT_ROOT/artifacts/data_pool -> $(readlink "$PROJECT_ROOT/artifacts/data_pool")"
echo "[0/3] Verified training_runs symlink: $PROJECT_ROOT/artifacts/training_runs -> $(readlink "$PROJECT_ROOT/artifacts/training_runs")"

# ---------------------------------------------------------------------------
# 1. .ros2_src/ Safe Gate (4 ROS 2 Packages ONLY) & ~/ros2_ws/src/team6_jikji Symlink
# ---------------------------------------------------------------------------
mkdir -p "$PROJECT_ROOT/.ros2_src"
ln -sfn "../modules/common/ros2_interfaces/jikji_interfaces" "$PROJECT_ROOT/.ros2_src/jikji_interfaces"
ln -sfn "../modules/robot_runtime/ros2/jikji_runtime_ros"    "$PROJECT_ROOT/.ros2_src/jikji_runtime_ros"
ln -sfn "../modules/robot_runtime/ros2/jikji_bringup"        "$PROJECT_ROOT/.ros2_src/jikji_bringup"
ln -sfn "../modules/control_tower/ros2/jikji_control_ros"    "$PROJECT_ROOT/.ros2_src/jikji_control_ros"

if [[ "$SKIP_ROS" == "false" ]]; then
    if [[ ! -d "$ROS2_WS/src" ]]; then
        echo "[ERROR] ROS 2 workspace src directory not found: $ROS2_WS/src" >&2
        exit 1
    fi
    if [[ ! -f "/opt/ros/jazzy/setup.bash" ]]; then
        echo "[ERROR] ROS 2 Jazzy (/opt/ros/jazzy/setup.bash) not found." >&2
        exit 1
    fi

    REL_TARGET="$("$SYS_PYTHON" -c 'import os, sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' \
        "$PROJECT_ROOT/.ros2_src" "$ROS2_WS/src")"
    LINK_PATH="$ROS2_WS/src/team6_jikji"

    ln -sfn "$REL_TARGET" "$LINK_PATH"
    echo "[1/3] Linked relative symlink: $LINK_PATH -> $(readlink "$LINK_PATH")"

    echo "[1/3] Building 4 JIKJI ROS 2 packages with Python fixed to $SYS_PYTHON..."
    # Auto-clean legacy jikji_ros_bridge or stale CMakeCache from pre-7-module layout
    rm -rf "$ROS2_WS/build/jikji_ros_bridge" "$ROS2_WS/install/jikji_ros_bridge"
    if [[ -f "$ROS2_WS/build/jikji_interfaces/CMakeCache.txt" ]] && ! grep -q "modules/common/ros2_interfaces" "$ROS2_WS/build/jikji_interfaces/CMakeCache.txt"; then
        rm -rf "$ROS2_WS/build/jikji_interfaces" "$ROS2_WS/install/jikji_interfaces" \
               "$ROS2_WS/build/jikji_bringup" "$ROS2_WS/install/jikji_bringup"
    fi
    (
        set +u
        unset CONDA_PREFIX AMENT_PREFIX_PATH CMAKE_PREFIX_PATH COLCON_PREFIX_PATH
        source /opt/ros/jazzy/setup.bash
        set -u
        cd "$ROS2_WS"
        colcon build --symlink-install \
            --packages-select jikji_interfaces jikji_runtime_ros jikji_bringup jikji_control_ros \
            --cmake-args -DPython3_EXECUTABLE="$SYS_PYTHON"
    )
    echo "[1/3] ROS 2 Jazzy build complete."
else
    echo "[1/3] Skipped ROS 2 colcon build (--skip-ros); .ros2_src gate refreshed."
fi

# ---------------------------------------------------------------------------
# 2. IsaacLab Out-of-Tree Editable Package Registration (modules/training/residual_rl/jikji_isaaclab)
# ---------------------------------------------------------------------------
if [[ "$SKIP_ISAAC" == "false" ]]; then
    if [[ -x "$ISAACLAB_DIR/isaaclab.sh" ]]; then
        echo "[2/3] Registering modules/training/residual_rl/jikji_isaaclab Out-of-Tree package into IsaacLab..."
        (
            unset VIRTUAL_ENV CONDA_PREFIX ROS_DISTRO AMENT_PREFIX_PATH COLCON_PREFIX_PATH PYTHONPATH
            "$ISAACLAB_DIR/isaaclab.sh" -p -m pip install \
                --no-build-isolation --no-deps -e "$PROJECT_ROOT/modules/training/residual_rl/jikji_isaaclab"
        )
        echo "[2/3] jikji_isaaclab editable registration complete."
    else
        echo "[WARN] IsaacLab not found at $ISAACLAB_DIR/isaaclab.sh — skipping Out-of-Tree registration."
    fi

    echo "[3/3] Verifying IsaacSim 6.2 environment & modules/simulation/usd directories..."
    bash "$PROJECT_ROOT/scripts/isaacsim_env.sh"
else
    echo "[2/3] Skipped IsaacLab & IsaacSim setup (--skip-isaac)."
fi

echo "============================================================"
echo " [SUCCESS] Team 6 JIKJI setup finished cleanly!"
echo "  - Run architecture & unit tests : $SYS_PYTHON -m pytest $PROJECT_ROOT/tests"
echo "============================================================"
