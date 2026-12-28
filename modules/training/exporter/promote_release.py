"""Champion promotion CLI: pick a checkpoint from `03_training_runs/<run>` and bundle it into `models/releases/` (ADR-005).

Examples:
    # RSL-RL: highest model_<N>.pt of a run (+ already-exported policy.onnx if present)
    /usr/bin/python3 -m modules.training.exporter.promote_release \\
        --pipeline residual_rl --target 3-D \\
        --run-dir artifacts/training_runs/residual_rl/logs/rsl_rl/subskill_3D_toner_insert/2027-01-05_14-20-00_v1

    # YOLO: weights/best.pt of a student run
    /usr/bin/python3 -m modules.training.exporter.promote_release \\
        --pipeline vision_yolo --target d405_manip_pose_student \\
        --run-dir artifacts/training_runs/vision_yolo/d405_manip_pose_student/2027-01-03_10-00-00_v1

Effects:
    - copies `<stem>.onnx` (runtime) + `<stem>_best.pt` (future --resume seed) + `run_lineage.json` into releases/
    - writes `PROMOTED.json` into the source run folder (promotion history)
    - Jetson Orin consumes only the `.onnx`; Drive `08_` backup uses the whole bundle folder.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from modules.training.exporter.bundle_release import bundle_subskill_release, bundle_vision_release
from modules.training.lineage import mark_promoted, select_checkpoint

PROMOTABLE_PIPELINES = ("residual_rl", "imitation_act", "vision_yolo")


def find_onnx(run_dir: Path, explicit: Path | None = None) -> Path | None:
    """Return an explicit `.onnx`, else the newest `.onnx` inside the run folder (e.g. RSL-RL `exported/policy.onnx`)."""
    if explicit is not None:
        if not Path(explicit).exists():
            raise FileNotFoundError(f"ONNX file not found: {explicit}")
        return Path(explicit)
    cands = sorted(Path(run_dir).rglob("*.onnx"), key=lambda p: p.stat().st_mtime)
    return cands[-1] if cands else None


def promote(
    pipeline: str,
    target: str,
    run_dir: Path,
    *,
    checkpoint: str = "auto",
    onnx_path: Path | None = None,
    releases_root: Path | None = None,
    release_version: str = "V1.0",
    require_onnx: bool = False,
) -> dict[str, Any]:
    """Promote one champion checkpoint of a run into `models/releases/` and record it in `PROMOTED.json`."""
    if pipeline not in PROMOTABLE_PIPELINES:
        raise ValueError(f"Pipeline '{pipeline}' is not promotable here; expected one of {PROMOTABLE_PIPELINES}.")
    run = Path(run_dir).resolve()
    if not run.is_dir():
        raise FileNotFoundError(f"Run folder not found: {run}")

    best_pt = select_checkpoint(run, checkpoint)
    onnx = find_onnx(run, onnx_path)
    if require_onnx and onnx is None:
        raise FileNotFoundError(
            f"No .onnx found in {run}. Export the champion first (modules/training/exporter/export_onnx.py) or pass --onnx."
        )

    lineage = run / "run_lineage.json"
    common = {
        "onnx_source_path": onnx,
        "releases_root": releases_root,
        "release_version": release_version,
        "best_pt_source_path": best_pt,
        "lineage_source_path": lineage if lineage.exists() else None,
    }
    if pipeline == "vision_yolo":
        result = bundle_vision_release(target, **common)
    else:
        result = bundle_subskill_release(target, **common)

    marker = mark_promoted(run, checkpoint=best_pt, bundle_dir=result["bundle_dir"])
    result.update(
        {
            "pipeline": pipeline,
            "source_run_dir": str(run),
            "selected_checkpoint": str(best_pt),
            "onnx_included": onnx is not None,
            "promoted_marker": str(marker),
        }
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Promote a champion checkpoint from 03_training_runs into models/releases/.")
    parser.add_argument("--pipeline", required=True, choices=PROMOTABLE_PIPELINES)
    parser.add_argument("--target", required=True, help="Sub-skill ID (e.g. 3-D) or YOLO student key")
    parser.add_argument("--run-dir", required=True, type=Path, help="Source run folder inside 03_training_runs")
    parser.add_argument("--checkpoint", default="auto", help="auto | best | latest | <file name or path>")
    parser.add_argument("--onnx", type=Path, default=None, help="Explicit exported .onnx (default: newest *.onnx in run)")
    parser.add_argument("--release-version", default="V1.0")
    parser.add_argument("--require-onnx", action="store_true", help="Fail if no .onnx is available")
    args = parser.parse_args(argv)

    result = promote(
        args.pipeline,
        args.target,
        args.run_dir,
        checkpoint=args.checkpoint,
        onnx_path=args.onnx,
        release_version=args.release_version,
        require_onnx=args.require_onnx,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["onnx_included"]:
        print("[promote][WARN] No .onnx bundled yet -> runtime/Orin cannot use this release until ONNX export is added.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
