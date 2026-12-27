#!/usr/bin/env bash
# Architecture-aware (aarch64 DGX Spark & x86_64 RTX PC) clean Isaac Sim 6.2 launcher helper.
# Usage:
#   source scripts/isaacsim_env.sh
#   bash scripts/isaacsim_env.sh [script.py] [args...]

resolve_isaacsim_root() {
    local arch
    arch="$(uname -m)"
    if [[ -n "${ISAACSIM_PATH:-}" && -x "${ISAACSIM_PATH}/python.sh" ]]; then
        echo "$ISAACSIM_PATH"
    elif [[ -x "$HOME/IsaacSim/_build/linux-${arch}/release/python.sh" ]]; then
        echo "$HOME/IsaacSim/_build/linux-${arch}/release"
    elif [[ -x "$HOME/isaacsim/python.sh" ]]; then
        echo "$HOME/isaacsim"
    elif [[ -L "$HOME/IsaacLab/_isaac_sim" && -x "$HOME/IsaacLab/_isaac_sim/python.sh" ]]; then
        readlink -f "$HOME/IsaacLab/_isaac_sim"
    else
        return 1
    fi
}

configure_libgomp_preload() {
    local arch gomp_path
    arch="$(uname -m)"
    for candidate in "/lib/${arch}-linux-gnu/libgomp.so.1" "/usr/lib/${arch}-linux-gnu/libgomp.so.1"; do
        if [[ -f "$candidate" ]]; then
            gomp_path="$candidate"
            break
        fi
    done
    if [[ -n "${gomp_path:-}" ]]; then
        case ":${LD_PRELOAD:-}:" in
            *libgomp.so.1*) ;;
            *) export LD_PRELOAD="${LD_PRELOAD:+$LD_PRELOAD:}${gomp_path}" ;;
        esac
    fi
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    set -euo pipefail
    unset VIRTUAL_ENV CONDA_PREFIX ROS_DISTRO AMENT_PREFIX_PATH COLCON_PREFIX_PATH
    ISAACSIM_PATH="$(resolve_isaacsim_root)" || {
        echo "[jikji-isaacsim] ERROR: Could not locate Isaac Sim 6.2 release directory." >&2
        exit 1
    }
    export ISAACSIM_PATH
    export ISAACSIM_PYTHON_EXE="${ISAACSIM_PATH}/python.sh"
    configure_libgomp_preload
    PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    USD_ROOT="$PROJECT_ROOT/modules/simulation/usd"
    if [[ ! -d "$USD_ROOT" ]]; then
        echo "[jikji-isaacsim] ERROR: Missing USD asset directory: $USD_ROOT" >&2
        exit 1
    fi
    export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"
    if [[ $# -eq 0 ]]; then
        echo "[jikji-isaacsim] Ready: ISAACSIM_PATH=${ISAACSIM_PATH} | USD_ROOT=${USD_ROOT} (arch=$(uname -m))"
        exit 0
    fi
    exec "${ISAACSIM_PYTHON_EXE}" "$@"
else
    if [[ -n "${ROS_DISTRO:-}" ]]; then
        echo "[jikji-isaacsim] ROS (${ROS_DISTRO})가 활성화된 셸입니다. 'bash scripts/isaacsim_env.sh <script.py>' 격리 서브셸로 실행하세요." >&2
        return 1
    fi
    ISAACSIM_PATH="$(resolve_isaacsim_root)" || return 1
    export ISAACSIM_PATH
    export ISAACSIM_PYTHON_EXE="${ISAACSIM_PATH}/python.sh"
    configure_libgomp_preload
    echo "[jikji-isaacsim] Ready: ${ISAACSIM_PATH} (arch=$(uname -m))"
fi
