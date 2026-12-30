#!/usr/bin/env bash
# Host Bare-Metal Launcher for [2/7] JIKJI Data Collection & K=3 QA Console (:8091).
# Zero motor actuation authority; works standalone offline or alongside RoboPendant (:8090).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}${PYTHONPATH:+:$PYTHONPATH}"

exec /usr/bin/python3 -m modules.data.console.server "$@"
