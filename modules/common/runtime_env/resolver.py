"""Zero-hardcoding environment & `host (dgx_spark | jetson_orin) x mode (sim | real)` config resolver."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any
import yaml

# `modules/common/runtime_env/resolver.py` -> parents[3] is `team6_JIKJI/`
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]
CONFIG_DIR: Path = PROJECT_ROOT / "config"


def resolve_project_path(rel_path: str | Path) -> Path:
    p = Path(rel_path)
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


def resolve_artifacts_dir() -> Path:
    env_val = os.environ.get("JIKJI_ARTIFACTS_DIR")
    return Path(env_val).expanduser().resolve() if env_val else (PROJECT_ROOT / "artifacts")


def resolve_data_root() -> Path:
    """Resolve high-speed local dataset root (`$JIKJI_DATA_ROOT` or `~/datasets/team6_JIKJI`)."""
    env_val = os.environ.get("JIKJI_DATA_ROOT")
    if env_val:
        return Path(env_val).expanduser().resolve()
    return (Path.home() / "datasets" / "team6_JIKJI").resolve()


def resolve_training_runs_root() -> Path:
    """Resolve external multi-run training checkpoint warehouse (`$JIKJI_TRAINING_RUNS_ROOT` or `$JIKJI_DATA_ROOT/03_training_runs`)."""
    env_val = os.environ.get("JIKJI_TRAINING_RUNS_ROOT")
    if env_val:
        return Path(env_val).expanduser().resolve()
    return (resolve_data_root() / "03_training_runs").resolve()


def resolve_vllm_url(cfg: dict[str, Any] | None = None) -> str:
    env_val = os.environ.get("VLLM_URL")
    if env_val:
        return env_val.rstrip("/")
    if cfg and "vllm_service" in cfg and "endpoint_url" in cfg["vllm_service"]:
        return str(cfg["vllm_service"]["endpoint_url"]).rstrip("/")
    return "http://127.0.0.1:8000"


def deep_merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = deep_merge_dicts(merged[k], v)
        else:
            merged[k] = deepcopy(v)
    return merged


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Configuration YAML not found: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


@dataclass(frozen=True)
class RuntimeContext:
    host: str
    mode: str
    project_root: Path
    artifacts_dir: Path
    data_root: Path
    vllm_url: str
    config: dict[str, Any]

    @property
    def trt_cache_dir(self) -> Path:
        sub = self.config.get("paths", {}).get("trt_cache_subdir", f"models/trt_cache/{self.host}")
        return self.artifacts_dir / sub

    @property
    def releases_dir(self) -> Path:
        sub = self.config.get("paths", {}).get("releases_subdir", "models/releases")
        return self.artifacts_dir / sub

    @property
    def training_runs_dir(self) -> Path:
        return self.data_root / "03_training_runs"

    @property
    def toner_db_path(self) -> Path:
        sub = self.config.get("paths", {}).get("toner_db_subdir", "toner_db")
        return self.artifacts_dir / sub / "toner_history.db"


def load_runtime_config(
    host: str | None = None,
    mode: str | None = None,
) -> RuntimeContext:
    """Merge `workcell_common.yaml` + `hosts/<host>.yaml` + `modes/<mode>.yaml` (+ optional `calib_real.yaml`)."""
    resolved_host = host or os.environ.get("JIKJI_HOST", "dgx_spark")
    resolved_mode = mode or os.environ.get("JIKJI_MODE", "sim")

    cfg = _read_yaml(CONFIG_DIR / "workcell_common.yaml")
    cfg = deep_merge_dicts(cfg, _read_yaml(CONFIG_DIR / "hosts" / f"{resolved_host}.yaml"))
    cfg = deep_merge_dicts(cfg, _read_yaml(CONFIG_DIR / "modes" / f"{resolved_mode}.yaml"))

    calib_rel = cfg.get("calib_yaml")
    if calib_rel:
        calib_path = resolve_project_path(calib_rel)
        if calib_path.exists():
            cfg["calibration"] = _read_yaml(calib_path)

    return RuntimeContext(
        host=resolved_host,
        mode=resolved_mode,
        project_root=PROJECT_ROOT,
        artifacts_dir=resolve_artifacts_dir(),
        data_root=resolve_data_root(),
        vllm_url=resolve_vllm_url(cfg),
        config=cfg,
    )
