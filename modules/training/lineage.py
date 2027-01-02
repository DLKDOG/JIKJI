"""Multi-run training directory allocator, immutable dataset version resolver, and `run_lineage.json` tracker (ADR-005)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from typing import Any

from modules.common.runtime_env.resolver import PROJECT_ROOT, resolve_training_runs_root

VALID_PIPELINES = ("residual_rl", "imitation_act", "vision_yolo", "vlm_lora")
LINEAGE_FILENAME = "run_lineage.json"
_MODEL_ITER_RE = re.compile(r"^model_(\d+)\.pt$")
_VERSION_DIR_RE = re.compile(r"^(?:[vV]|ds_v)\d|.*_v\d")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
        return base / dataset_version, dataset_version

    latest_link = base / "latest"
    if latest_link.exists():
        resolved = latest_link.resolve()
        return resolved, resolved.name

    if base.is_dir():
        subdirs = sorted(
            [d for d in base.iterdir() if d.is_dir() and not d.name.startswith(".") and d.name != "runs"]
        )
        versioned = [d for d in subdirs if _VERSION_DIR_RE.match(d.name)]
        if versioned:
            chosen = versioned[-1]
            return chosen, chosen.name

    return base, "unversioned_root"


def make_run_name(run_tag: str = "v1", timestamp: str | None = None) -> str:
    """Return the shared `<YYYY-MM-DD_HH-MM-SS>_<run_tag>` run folder naming used by all 4 pipelines."""
    ts = timestamp or datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe_tag = run_tag.strip().replace("/", "_") if run_tag and run_tag.strip() else "v1"
    return f"{ts}_{safe_tag}"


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
    run_dir = root / pipeline / target_name / make_run_name(run_tag, timestamp)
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
    status: str = "running",
) -> Path:
    """Write `run_lineage.json` BEFORE training starts so every `.pt` is traceable even if the run crashes."""
    out_dir = Path(run_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "schema_version": "JIKJI_RUN_LINEAGE_V1.0",
        "created_at_utc": _utc_now(),
        "git_commit": git_commit or detect_git_commit(),
        "pipeline": pipeline,
        "target_name": target_name,
        "run_name": out_dir.name,
        "dataset_dir": str(dataset_dir),
        "dataset_version": dataset_version,
        "resume_from_pt": str(resume_from_pt) if resume_from_pt else None,
        "hyperparams": hyperparams or {},
        "status": status,
    }
    lineage_path = out_dir / LINEAGE_FILENAME
    lineage_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return lineage_path


def list_checkpoints(run_dir: Path) -> list[Path]:
    """Return all `.pt` checkpoints inside a run folder (recursive), sorted by RSL-RL iteration then name."""
    root = Path(run_dir)
    if not root.is_dir():
        return []

    def _key(p: Path) -> tuple[int, str]:
        m = _MODEL_ITER_RE.match(p.name)
        return (int(m.group(1)) if m else -1, str(p))

    return sorted(root.rglob("*.pt"), key=_key)


def select_checkpoint(run_dir: Path, selector: str = "auto") -> Path:
    """Pick a champion checkpoint from a run folder.

    selector:
    - `auto`   : `best.pt` if present (YOLO/ACT), else the highest `model_<N>.pt` (RSL-RL), else newest `last.pt`.
    - `best`   : `best.pt` only.
    - `latest` : highest `model_<N>.pt`, else `last.pt`, else most recently modified `.pt`.
    - otherwise: a filename / relative path / absolute path to a specific `.pt` (e.g. `model_350.pt`).
    """
    root = Path(run_dir)
    ckpts = list_checkpoints(root)
    if selector not in ("auto", "best", "latest"):
        cand = Path(selector)
        cand = cand if cand.is_absolute() else root / cand
        if cand.exists():
            return cand
        by_name = [p for p in ckpts if p.name == Path(selector).name]
        if by_name:
            return by_name[-1]
        raise FileNotFoundError(f"Checkpoint '{selector}' not found in {root}")

    if not ckpts:
        raise FileNotFoundError(f"No .pt checkpoints found in {root}")

    best = [p for p in ckpts if p.name == "best.pt"]
    if selector in ("auto", "best") and best:
        return best[-1]
    if selector == "best":
        raise FileNotFoundError(f"No best.pt found in {root}")

    iters = [p for p in ckpts if _MODEL_ITER_RE.match(p.name)]
    if iters:
        return iters[-1]
    last = [p for p in ckpts if p.name == "last.pt"]
    if last:
        return last[-1]
    return max(ckpts, key=lambda p: p.stat().st_mtime)


def finalize_run_lineage(
    run_dir: Path,
    *,
    exit_code: int,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Update `run_lineage.json` after training with status, exit code and the discovered checkpoints."""
    root = Path(run_dir)
    lineage_path = root / LINEAGE_FILENAME
    payload: dict[str, Any] = {}
    if lineage_path.exists():
        try:
            payload = json.loads(lineage_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
    ckpts = list_checkpoints(root)
    latest: str | None = None
    if ckpts:
        try:
            latest = str(select_checkpoint(root, "latest").relative_to(root))
        except FileNotFoundError:
            latest = None
    payload.update(
        {
            "finished_at_utc": _utc_now(),
            "exit_code": int(exit_code),
            "status": "completed" if int(exit_code) == 0 else "failed",
            "num_checkpoints": len(ckpts),
            "latest_checkpoint": latest,
        }
    )
    if extra:
        payload.setdefault("extra", {}).update(extra)
    root.mkdir(parents=True, exist_ok=True)
    lineage_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return lineage_path


def mark_promoted(run_dir: Path, *, checkpoint: Path, bundle_dir: Path | str) -> Path:
    """Record which checkpoint of this run was promoted into `releases/` (`PROMOTED.json`)."""
    root = Path(run_dir)
    marker = root / "PROMOTED.json"
    history: list[dict[str, Any]] = []
    if marker.exists():
        try:
            history = json.loads(marker.read_text(encoding="utf-8")).get("history", [])
        except json.JSONDecodeError:
            history = []
    history.append(
        {
            "promoted_at_utc": _utc_now(),
            "checkpoint": str(checkpoint),
            "bundle_dir": str(bundle_dir),
        }
    )
    marker.write_text(json.dumps({"history": history}, indent=2, ensure_ascii=False), encoding="utf-8")
    return marker


def _cli(argv: list[str] | None = None) -> int:
    """Tiny shell bridge used by `train_skill.sh` / `train_and_merge.sh` (stdlib-only)."""
    import argparse

    parser = argparse.ArgumentParser(description="JIKJI run_lineage.json helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_start = sub.add_parser("start")
    p_start.add_argument("--run-dir", required=True, type=Path)
    p_start.add_argument("--pipeline", required=True, choices=VALID_PIPELINES)
    p_start.add_argument("--target", required=True)
    p_start.add_argument("--dataset-dir", required=True)
    p_start.add_argument("--dataset-version", default="unversioned_root")
    p_start.add_argument("--resume-from", default="")
    p_start.add_argument("--hp", action="append", default=[], help="key=value hyperparameter (repeatable)")

    p_fin = sub.add_parser("finish")
    p_fin.add_argument("--run-dir", required=True, type=Path)
    p_fin.add_argument("--exit-code", required=True, type=int)

    args = parser.parse_args(argv)
    if args.cmd == "start":
        hp: dict[str, Any] = {}
        for item in args.hp:
            k, _, v = item.partition("=")
            hp[k] = int(v) if v.isdigit() else v
        path = write_run_lineage(
            args.run_dir,
            pipeline=args.pipeline,
            target_name=args.target,
            dataset_dir=args.dataset_dir,
            dataset_version=args.dataset_version,
            resume_from_pt=args.resume_from or None,
            hyperparams=hp,
        )
    else:
        path = finalize_run_lineage(args.run_dir, exit_code=args.exit_code)
    print(f"[lineage] {args.cmd}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
