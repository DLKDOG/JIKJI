"""Synchronize real-world measured mass, CoM, rail friction, and button force YAML into USD registry/stage."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import yaml

from modules.common.runtime_env import deep_merge_dicts, resolve_project_path


def build_calibrated_twin_spec(
    measured_specs: dict[str, Any],
    registry_rel_path: str = "modules/simulation/asset_manifest/usd_registry.yaml",
) -> dict[str, Any]:
    """Merge field-measured physical parameters (`Strategy 05` Axis 3) onto the base USD registry."""
    reg_path: Path = resolve_project_path(registry_rel_path)
    base_reg = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
    return deep_merge_dicts(base_reg, {"calibrated_physical_overrides": measured_specs})
