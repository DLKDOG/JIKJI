"""Multi-run training directory allocator, immutable dataset version resolver, and `run_lineage.json` tracker (ADR-005)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Any

from modules.common.runtime_env.resolver import PROJECT_ROOT, resolve_training_runs_root

VALID_PIPELINES = ("residual_rl", "imitation_act", "vision_yolo", "vlm_lora")


def detect_git_commit(repo_root: Path = PROJECT_ROOT) -> str:
    """Return short Git commit hash of `team6_JIKJI` (never raises if git is unavailable)."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            text=True,
            capture_output=True,
            timeout=3.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except OSError:
        pass
    return "unknown"


def resolve_versioned_dataset_dir(
    category_dir: Path,
    dataset_version: str | None = None,
) -> tuple[Path, str]:
    """Resolve an immutable versioned dataset folder under `02_training_ready/...`.

    Resolution order:
    1. Explicit `dataset_version` (`category_dir / dataset_version`).
    2. `category_dir / "latest"` symlink if present.
    3. Sorted highest `v*` / `ds_v*` / `*_v*` subdirectory if present.
    4. Permissive fallback to `category_dir` itself (`version="unversioned_root"`).
    """
    base = Path(category_dir)
    if dataset_version:
        cand = base / dataset_version
        return cand, dataset_version

    latest_link = base / "latest"
    if latest_link.exists():
        resolved = latest_link.resolve()
        return resolved, resolved.name

    if base.is_dir():
        subdirs = sorted(
            [d for d in base.iterdir() if d.is_dir() and not d.name.startswith(".") and d.name != "runs"]
        )
        versioned = [
            d for d in subdirs if d.name.startswith(("v", "V", "ds_v")) or "_v" in d.name
        ]
        if versioned:
            chosen = versioned[-1]
            return chosen, chosen.name

    return base, "unversioned_root"


def allocate_run_dir(
    pipeline: str,
    target_name: str,
    *,
    run_tag: str = "v1",
    runs_root: Path | None = None,
    timestamp: str | None = None,
) -> Path:
    """Create `<03_training_runs>/<pipeline>/<target_name>/<YYYY-MM-DD_HH-MM-SS>_<run_tag>/`."""
    if pipeline not in VALID_PIPELINES:
        raise ValueError(f"Unsupported training pipeline '{pipeline}'; expected one of {VALID_PIPELINES}.")
    root = Path(runs_root) if runs_root is not None else resolve_training_runs_root()
    ts = timestamp or datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe_tag = run_tag.strip().replace("/", "_") if run_tag.strip() else "v1"
    run_dir = root / pipeline / target_name / f"{ts}_{safe_tag}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def write_run_lineage(
    run_dir: Path,
    *,
    pipeline: str,
    target_name: str,
    dataset_dir: Path | str,
    dataset_version: str = "unversioned_root",
    resume_from_pt: Path | str | None = None,
    hyperparams: dict[str, Any] | None = None,
    git_commit: str | None = None,
) -> Path:
    """Write `run_lineage.json` inside `run_dir` so any `.pt` checkpoint is 100% traceable to its data & parent `.pt`."""
    out_dir = Path(run_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "schema_version": "JIKJI_RUN_LINEAGE_V1.0",
        "created_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": git_commit or detect_git_commit(),
        "pipeline": pipeline,
        "target_name": target_name,
        "dataset_dir": str(dataset_dir),
        "dataset_version": dataset_version,
        "resume_from_pt": str(resume_from_pt) if resume_from_pt else None,
        "hyperparams": hyperparams or {},
    }
    lineage_path = out_dir / "run_lineage.json"
    lineage_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return lineage_path
