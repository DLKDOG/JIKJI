#!/usr/bin/env bash
# Host Bare-Metal Launcher for [2/7] JIKJI Data Collection & K=3 QA Console (:8091).
# Zero motor actuation authority; works standalone offline or alongside RoboPendant (:8090).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

# Automatically stop any prior JIKJI Data Console instance holding the target port (default 8091)
if pgrep -u "$(id -u)" -f "modules\.data\.console\.server" >/dev/null 2>&1; then
  echo "[run_data_console] Stopping previous modules.data.console.server instance to free port..."
  pkill -u "$(id -u)" -f "modules\.data\.console\.server" || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    pgrep -u "$(id -u)" -f "modules\.data\.console\.server" >/dev/null 2>&1 || break
    sleep 0.15
  done
fi

exec /usr/bin/python3 -m modules.data.console.server "$@"
