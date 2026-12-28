"""Unit tests for ADR-005 external `03_training_runs` isolation, dataset versioning, `run_lineage.json`, and `best.pt` promotion."""
from __future__ import annotations

import json
from pathlib import Path

from modules.common.runtime_env.resolver import resolve_training_runs_root
from modules.training.exporter.bundle_release import bundle_subskill_release, bundle_vision_release
from modules.training.imitation_act.train_act import ACTTrainingJob
from modules.common.contracts.skill_specs import get_subskill_spec
from modules.training.lineage import (
    allocate_run_dir,
    resolve_versioned_dataset_dir,
    write_run_lineage,
)
from modules.training.vision_distill.yolo_student.train_dual_students import build_student_training_plan


def test_resolve_training_runs_root_uses_external_data_root(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("JIKJI_TRAINING_RUNS_ROOT", raising=False)
    monkeypatch.setenv("JIKJI_DATA_ROOT", str(tmp_path / "ext_datasets"))
    runs_root = resolve_training_runs_root()
    assert runs_root == (tmp_path / "ext_datasets" / "03_training_runs").resolve()


def test_versioned_dataset_resolution_and_permissive_fallback(tmp_path: Path) -> None:
    cat = tmp_path / "02_training_ready" / "04_robot_micro_lerobot" / "subskill_3D_toner_insert"
    cat.mkdir(parents=True)

    # 1. Permissive fallback when no versioned subfolders exist yet
    resolved_dir, ver = resolve_versioned_dataset_dir(cat)
    assert resolved_dir == cat
    assert ver == "unversioned_root"

    # 2. Automatic selection of highest immutable version folder
    (cat / "ds_v1_clean40").mkdir()
    v2 = cat / "ds_v2_dagger60"
    v2.mkdir()
    resolved_dir2, ver2 = resolve_versioned_dataset_dir(cat)
    assert resolved_dir2 == v2
    assert ver2 == "ds_v2_dagger60"

    # 3. Explicit version override
    resolved_dir1, ver1 = resolve_versioned_dataset_dir(cat, "ds_v1_clean40")
    assert resolved_dir1 == cat / "ds_v1_clean40"
    assert ver1 == "ds_v1_clean40"


def test_allocate_run_dir_and_lineage_and_champion_promotion(tmp_path: Path) -> None:
    runs_root = tmp_path / "03_training_runs"
    ds_dir = tmp_path / "02_training_ready" / "ds_v2_dagger60"
    ds_dir.mkdir(parents=True)

    run_dir = allocate_run_dir(
        "residual_rl",
        "subskill_3D_toner_insert",
        run_tag="v2_unjam",
        runs_root=runs_root,
        timestamp="2026-12-28_17-00-00",
    )
    assert run_dir == runs_root / "residual_rl" / "subskill_3D_toner_insert" / "2026-12-28_17-00-00_v2_unjam"

    fake_parent_pt = runs_root / "imitation_act" / "subskill_3D_toner_insert" / "act_base.pt"
    lineage_path = write_run_lineage(
        run_dir,
        pipeline="residual_rl",
        target_name="subskill_3D_toner_insert",
        dataset_dir=ds_dir,
        dataset_version="ds_v2_dagger60",
        resume_from_pt=fake_parent_pt,
        hyperparams={"max_iterations": 400, "num_envs": 2048},
        git_commit="abc1234",
    )
    lineage = json.loads(lineage_path.read_text(encoding="utf-8"))
    assert lineage["schema_version"] == "JIKJI_RUN_LINEAGE_V1.0"
    assert lineage["dataset_version"] == "ds_v2_dagger60"
    assert lineage["git_commit"] == "abc1234"
    assert lineage["resume_from_pt"] == str(fake_parent_pt)

    # Simulate champion model_400.pt + exported .onnx promotion into releases/
    model_400_pt = run_dir / "model_400.pt"
    model_400_pt.write_bytes(b"PT_WEIGHTS")
    exported_onnx = run_dir / "policy.onnx"
    exported_onnx.write_bytes(b"ONNX_GRAPH")

    releases_root = tmp_path / "artifacts" / "models" / "releases"
    promo = bundle_subskill_release(
        "3-D",
        onnx_source_path=exported_onnx,
        releases_root=releases_root,
        best_pt_source_path=model_400_pt,
        run_dir=run_dir,
    )
    assert Path(promo["onnx_path"]).read_bytes() == b"ONNX_GRAPH"
    assert Path(promo["best_pt_path"]).name == "subskill_3D_toner_insert_best.pt"
    assert Path(promo["best_pt_path"]).read_bytes() == b"PT_WEIGHTS"
    assert Path(promo["lineage_json"]).exists()

    spec_meta = json.loads(Path(promo["skill_spec_json"]).read_text(encoding="utf-8"))
    assert spec_meta["resume_seed_pt_filename"] == "subskill_3D_toner_insert_best.pt"
    assert spec_meta["lineage_summary"]["dataset_version"] == "ds_v2_dagger60"


def test_yolo_and_act_use_external_03_training_runs(monkeypatch, tmp_path: Path) -> None:
    ext_root = tmp_path / "ext_warehouse"
    monkeypatch.setenv("JIKJI_DATA_ROOT", str(ext_root))
    monkeypatch.delenv("JIKJI_TRAINING_RUNS_ROOT", raising=False)

    yolo_plan = build_student_training_plan("d405_manip_pose_student")
    assert yolo_plan["checkpoint_root"] == str((ext_root / "03_training_runs" / "vision_yolo").resolve())
    assert "02_training_ready" not in yolo_plan["ultralytics_kwargs"]["project"]

    act_job = ACTTrainingJob(
        spec=get_subskill_spec("3-D"),
        dataset_dir=ext_root / "02_training_ready" / "04_robot_micro_lerobot" / "subskill_3D_toner_insert",
        dataset_version="ds_v1_clean40",
        run_tag="pilot",
    )
    ws = act_job.prepare_run_workspace()
    assert str((ext_root / "03_training_runs" / "imitation_act").resolve()) in ws["run_dir"]
    assert Path(ws["lineage_json"]).exists()

    vis_onnx = tmp_path / "yolo.onnx"
    vis_pt = tmp_path / "best.pt"
    vis_onnx.write_bytes(b"YOLO_ONNX")
    vis_pt.write_bytes(b"YOLO_PT")
    vis_promo = bundle_vision_release(
        "d405_manip_pose_student",
        onnx_source_path=vis_onnx,
        releases_root=tmp_path / "releases",
        best_pt_source_path=vis_pt,
        lineage_source_path=Path(ws["lineage_json"]),
    )
    assert Path(vis_promo["best_pt_path"]).name == "d405_manip_pose_student_best.pt"
