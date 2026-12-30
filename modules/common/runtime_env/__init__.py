"""Container-Ready, Bare-Metal Native path & `host x mode` configuration resolver."""
from __future__ import annotations

from modules.common.runtime_env.resolver import (
    CONFIG_DIR,
    PROJECT_ROOT,
    RuntimeContext,
    deep_merge_dicts,
    load_runtime_config,
    resolve_artifacts_dir,
    resolve_data_root,
    resolve_project_path,
    resolve_training_runs_root,
    resolve_vllm_url,
)

__all__ = [
    "CONFIG_DIR",
    "PROJECT_ROOT",
    "RuntimeContext",
    "deep_merge_dicts",
    "load_runtime_config",
    "resolve_artifacts_dir",
    "resolve_data_root",
    "resolve_project_path",
    "resolve_training_runs_root",
    "resolve_vllm_url",
]
