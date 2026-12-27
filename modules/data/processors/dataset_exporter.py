"""Dataset Exporter targeting `~/datasets/team6_JIKJI/02_training_ready/` (`YOLO`, `LeRobot`, `Qwen3-VL SFT`)."""
from __future__ import annotations

from pathlib import Path
import yaml

from modules.common.runtime_env import resolve_data_root
from modules.common.workcell import TARGET_DEVICE


def prepare_training_ready_layout(data_root: Path | None = None) -> dict[str, Path]:
    """Ensure standardized `02_training_ready` subdirectories exist and return their paths."""
    base = (data_root or resolve_data_root()) / "02_training_ready"
    subdirs = {
        "extracted_vision": base / "01_extracted_vision_frames",
        "yolo_golden": base / "02_golden_vision_dataset_yolo",
        "vlm_sft_eval": base / "03_vlm_sft_and_eval",
        "micro_lerobot": base / "04_robot_micro_lerobot",
    }
    for p in subdirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return subdirs


def export_yolo_data_yaml(
    dataset_dir: Path,
    class_names: dict[int, str],
    *,
    kpt_shape: tuple[int, int] | None = None,
) -> Path:
    """Write Ultralytics YOLO `data.yaml` enforcing `fliplr: 0.0` for asymmetric 5-zone workcell."""
    dataset_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, object] = {
        "project_device": TARGET_DEVICE,
        "path": str(dataset_dir),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": class_names,
        "fliplr": 0.0,  # Mandatory 0.0: Zone_R right box vs Zone_L left scale & K/C/M/Y slot order are asymmetric!
    }
    if kpt_shape is not None:
        payload["kpt_shape"] = list(kpt_shape)
        payload["flip_idx"] = []
    out_yaml = dataset_dir / "data.yaml"
    out_yaml.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out_yaml
