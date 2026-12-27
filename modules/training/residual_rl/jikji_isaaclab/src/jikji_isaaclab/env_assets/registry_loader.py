"""Zero-coupling file-based loader for `modules/simulation/asset_manifest/usd_registry.yaml`."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import yaml

# `.../modules/training/residual_rl/jikji_isaaclab/src/jikji_isaaclab/env_assets/registry_loader.py`
PROJECT_ROOT: Path = Path(__file__).resolve().parents[7]
DEFAULT_REGISTRY_YAML: Path = PROJECT_ROOT / "modules" / "simulation" / "asset_manifest" / "usd_registry.yaml"


def load_usd_asset_registry(registry_path: Path | None = None) -> dict[str, Any]:
    """Load `usd_registry.yaml` and resolve relative USD paths against `PROJECT_ROOT`."""
    target = Path(registry_path) if registry_path is not None else DEFAULT_REGISTRY_YAML
    if not target.exists():
        raise FileNotFoundError(f"USD registry YAML not found: {target}")
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    resolved_assets: dict[str, str] = {}
    asset_table = raw.get("usd_assets") or raw.get("assets") or {}
    for key, rel_path in asset_table.items():
        val = rel_path.get("usd_path") if isinstance(rel_path, dict) else rel_path
        if isinstance(val, str):
            resolved_assets[key] = str((PROJECT_ROOT / val).resolve())
    return {"raw": raw, "resolved_usd_paths": resolved_assets}
