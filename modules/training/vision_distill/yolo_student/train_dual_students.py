"""Dual RealSense Student Trainer (`D455f-State` + `D405-Manip` + `LCD-ROI`) with 70% Replay Guard."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from modules.common.runtime_env.resolver import resolve_data_root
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


def build_student_training_plan(student_key: str = "d405_manip_pose_student") -> dict[str, Any]:
    """Return validated training plan linked to `$JIKJI_DATA_ROOT/02_training_ready/02_golden_vision_dataset_yolo`."""
    spec = DUAL_STUDENT_SPECS[student_key]
    data_dir = resolve_data_root() / "02_training_ready" / "02_golden_vision_dataset_yolo"
    dataset_yaml = data_dir / f"{student_key}.yaml"
    out_dir = data_dir / "runs"
    return {
        "spec": asdict(spec),
        "ultralytics_kwargs": spec.to_ultralytics_kwargs(dataset_yaml, out_dir),
    }
