#!/usr/bin/env bash
# Host Bare-Metal Launcher for [6/7] Local vLLM Service (Docker-free .venv process).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
exec bash "$PROJECT_ROOT/modules/vllm_service/launchers/serve_dgx_venv.sh" "$@"
