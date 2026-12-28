"""Dual RealSense Student Trainer (`D455f-State` + `D405-Manip` + `LCD-ROI`) with 70% Replay Guard."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from modules.common.runtime_env.resolver import resolve_data_root, resolve_training_runs_root
from modules.training.lineage import (
    allocate_run_dir,
    make_run_name,
    resolve_versioned_dataset_dir,
    write_run_lineage,
)
from modules.training.vision_distill.keypoint_merger.merge_keypoints import validate_no_horizontal_flip


@dataclass(frozen=True)
class StudentTrainSpec:
    student_name: str
    task_head: str  # "detect" | "pose" | "segment"
    imgsz: int
    epochs: int = 80
    replay_ratio: float = 0.70
    fliplr: float = 0.0
    hsv_v: float = 0.35

    def to_ultralytics_kwargs(self, dataset_yaml: Path, project_out: Path) -> dict[str, Any]:
        kwargs = {
            "data": str(dataset_yaml),
            "imgsz": self.imgsz,
            "epochs": self.epochs,
            "fliplr": self.fliplr,
            "hsv_v": self.hsv_v,
            "project": str(project_out),
            "name": self.student_name,
        }
        validate_no_horizontal_flip(kwargs)
        return kwargs


DUAL_STUDENT_SPECS: dict[str, StudentTrainSpec] = {
    "d455f_state_student": StudentTrainSpec(
        student_name="d455f_state_student",
        task_head="detect",
        imgsz=640,
    ),
    "d405_manip_pose_student": StudentTrainSpec(
        student_name="d405_manip_pose_student",
        task_head="pose",
        imgsz=640,
    ),
    "zone_l_lcd_roi_student": StudentTrainSpec(
        student_name="zone_l_lcd_roi_student",
        task_head="detect",
        imgsz=416,
    ),
}


def build_student_training_plan(
    student_key: str = "d405_manip_pose_student",
    *,
    dataset_version: str | None = None,
    runs_root: Path | None = None,
    run_tag: str = "v1",
    timestamp: str | None = None,
    allocate: bool = False,
    resume_from_pt: Path | None = None,
) -> dict[str, Any]:
    """Return validated plan reading immutable `02_training_ready` and saving `.pt` into `03_training_runs/vision_yolo`.

    Ultralytics writes `<project>/<name>/weights/{best.pt,last.pt}`, so we set
    `project=03_training_runs/vision_yolo/<student>` and `name=<TS>_<run_tag>` -> same run layout as the other pipelines.
    With `allocate=True` the run folder is created and `run_lineage.json` (status=running) is written up-front.
    """
    spec = DUAL_STUDENT_SPECS[student_key]
    category_dir = resolve_data_root() / "02_training_ready" / "02_golden_vision_dataset_yolo"
    data_dir, resolved_ver = resolve_versioned_dataset_dir(category_dir, dataset_version)
    dataset_yaml = data_dir / f"{student_key}.yaml"
    root = Path(runs_root) if runs_root is not None else resolve_training_runs_root()
    out_dir = root / "vision_yolo"
    student_dir = out_dir / student_key

    run_ts = timestamp or datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_name = make_run_name(run_tag, run_ts)
    kwargs = spec.to_ultralytics_kwargs(dataset_yaml, student_dir)
    kwargs["name"] = run_name
    kwargs["exist_ok"] = True  # never auto-suffix "name2"; our timestamped run name is already unique
    if resume_from_pt is not None:
        kwargs["model"] = str(resume_from_pt)  # fine-tune from a previous champion best.pt

    plan: dict[str, Any] = {
        "spec": asdict(spec),
        "dataset_version": resolved_ver,
        "dataset_dir": str(data_dir),
        "checkpoint_root": str(out_dir),
        "run_dir": str(student_dir / run_name),
        "ultralytics_kwargs": kwargs,
    }
    if allocate:
        run_dir = allocate_run_dir("vision_yolo", student_key, run_tag=run_tag, runs_root=root, timestamp=run_ts)
        lineage = write_run_lineage(
            run_dir,
            pipeline="vision_yolo",
            target_name=student_key,
            dataset_dir=data_dir,
            dataset_version=resolved_ver,
            resume_from_pt=resume_from_pt,
            hyperparams={k: v for k, v in kwargs.items() if k not in ("data", "project", "name")},
        )
        plan["run_dir"] = str(run_dir)
        plan["lineage_json"] = str(lineage)
    return plan
