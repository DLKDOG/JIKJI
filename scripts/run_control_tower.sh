#!/usr/bin/env bash
# Host Bare-Metal Launcher for [7/7] Control Tower (Orchestrator + Mission Control Web UI + Toner Weight DB).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

exec /usr/bin/python3 -m modules.control_tower.web_ui.backend_fastapi "$@"
