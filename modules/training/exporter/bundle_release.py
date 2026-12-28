"""Release Bundler & Champion `.pt` Promoter writing to `$JIKJI_ARTIFACTS_DIR/models/releases/` (ADR-004)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any

from modules.common.contracts.skill_specs import SubSkillId, get_subskill_spec
from modules.common.runtime_env.resolver import resolve_artifacts_dir


def _copy_lineage_if_present(
    target_dir: Path,
    lineage_source_path: Path | None = None,
    run_dir: Path | None = None,
) -> tuple[Path | None, dict[str, Any] | None]:
    src = Path(lineage_source_path) if lineage_source_path is not None else None
    if src is None and run_dir is not None:
        cand = Path(run_dir) / "run_lineage.json"
        if cand.exists():
            src = cand
    if src is not None and src.exists():
        dest = target_dir / "run_lineage.json"
        shutil.copy2(src, dest)
        try:
            return dest, json.loads(dest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return dest, None
    return None, None


def bundle_subskill_release(
    subskill_id: str | SubSkillId,
    onnx_source_path: Path | None = None,
    releases_root: Path | None = None,
    release_version: str = "V1.0",
    *,
    best_pt_source_path: Path | None = None,
    lineage_source_path: Path | None = None,
    run_dir: Path | None = None,
) -> dict[str, Any]:
    """Validate `SubSkillSpec` and promote `<stem>.onnx` (+ optional `<stem>_best.pt` & `run_lineage.json`) into `releases/subskills/`.

    Note (ADR-004):
    - Intermediate `.pt` snapshots remain isolated in `$JIKJI_DATA_ROOT/03_training_runs/`.
    - Only the single promoted champion `<stem>_best.pt` + `run_lineage.json` accompanies `<stem>.onnx` for Drive `08_`
      backup and future `--resume` fine-tuning, while `Jetson AGX Orin` runtime consumes ONLY `<stem>.onnx` -> `.trt`.
    """
    spec = get_subskill_spec(subskill_id)
    rel_root = Path(releases_root) if releases_root is not None else (resolve_artifacts_dir() / "models" / "releases")
    sub_dir = rel_root / "subskills" / spec.stem_name
    sub_dir.mkdir(parents=True, exist_ok=True)

    target_onnx = sub_dir / spec.onnx_filename
    if onnx_source_path is not None and Path(onnx_source_path).exists():
        shutil.copy2(onnx_source_path, target_onnx)

    target_best_pt: Path | None = None
    if best_pt_source_path is not None and Path(best_pt_source_path).exists():
        target_best_pt = sub_dir / f"{spec.stem_name}_best.pt"
        shutil.copy2(best_pt_source_path, target_best_pt)

    copied_lineage_path, lineage_meta = _copy_lineage_if_present(
        sub_dir,
        lineage_source_path=lineage_source_path,
        run_dir=run_dir,
    )

    spec_meta: dict[str, Any] = {
        "release_version": release_version,
        **spec.to_metadata_dict(),
    }
    if target_best_pt is not None:
        spec_meta["resume_seed_pt_filename"] = target_best_pt.name
    if lineage_meta is not None:
        spec_meta["lineage_summary"] = {
            "pipeline": lineage_meta.get("pipeline"),
            "dataset_version": lineage_meta.get("dataset_version"),
            "git_commit": lineage_meta.get("git_commit"),
            "resume_from_pt": lineage_meta.get("resume_from_pt"),
        }

    spec_json_path = sub_dir / "skill_spec.json"
    spec_json_path.write_text(json.dumps(spec_meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "subskill_id": spec.subskill_id.value,
        "bundle_dir": str(sub_dir),
        "skill_spec_json": str(spec_json_path),
        "onnx_path": str(target_onnx),
        "best_pt_path": str(target_best_pt) if target_best_pt is not None else None,
        "lineage_json": str(copied_lineage_path) if copied_lineage_path is not None else None,
    }


def bundle_vision_release(
    student_name: str,
    onnx_source_path: Path | None = None,
    releases_root: Path | None = None,
    release_version: str = "V1.0",
    *,
    best_pt_source_path: Path | None = None,
    lineage_source_path: Path | None = None,
    run_dir: Path | None = None,
) -> dict[str, Any]:
    """Promote a YOLO vision student `<student_name>.onnx` (+ optional `<student_name>_best.pt` & `run_lineage.json`)."""
    rel_root = Path(releases_root) if releases_root is not None else (resolve_artifacts_dir() / "models" / "releases")
    vis_dir = rel_root / "vision" / student_name
    vis_dir.mkdir(parents=True, exist_ok=True)

    target_onnx = vis_dir / f"{student_name}.onnx"
    if onnx_source_path is not None and Path(onnx_source_path).exists():
        shutil.copy2(onnx_source_path, target_onnx)

    target_best_pt: Path | None = None
    if best_pt_source_path is not None and Path(best_pt_source_path).exists():
        target_best_pt = vis_dir / f"{student_name}_best.pt"
        shutil.copy2(best_pt_source_path, target_best_pt)

    copied_lineage_path, _ = _copy_lineage_if_present(
        vis_dir,
        lineage_source_path=lineage_source_path,
        run_dir=run_dir,
    )
    meta_path = vis_dir / "vision_release_meta.json"
    meta_path.write_text(
        json.dumps(
            {
                "student_name": student_name,
                "release_version": release_version,
                "onnx_filename": target_onnx.name,
                "resume_seed_pt_filename": target_best_pt.name if target_best_pt else None,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {
        "student_name": student_name,
        "bundle_dir": str(vis_dir),
        "onnx_path": str(target_onnx),
        "best_pt_path": str(target_best_pt) if target_best_pt is not None else None,
        "lineage_json": str(copied_lineage_path) if copied_lineage_path is not None else None,
    }
