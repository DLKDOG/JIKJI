"""Stage 1 Foundation Teacher Auto-Labeling (`Grounding DINO + SAM 2 + 3D Depth Plane Filter`)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
import numpy as np

from modules.common.workcell.zones import TARGET_DEVICE


@dataclass(frozen=True)
class PseudoLabelMask:
    frame_id: str
    class_name: str
    bbox_xyxy: tuple[float, float, float, float]
    teacher_confidence: float
    depth_plane_inlier_ratio: float
    accepted: bool
    target_device: str = TARGET_DEVICE

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def verify_mask_depth_plane(
    depth_roi_m: np.ndarray,
    *,
    min_valid_z_m: float = 0.07,
    max_valid_z_m: float = 1.50,
    inlier_threshold_m: float = 0.015,
    min_inlier_ratio: float = 0.65,
) -> tuple[bool, float]:
    """Filter 2D teacher hallucinations using aligned 3D depth plane consistency."""
    valid = np.asarray(depth_roi_m, dtype=np.float64)
    valid = valid[(valid >= min_valid_z_m) & (valid <= max_valid_z_m)]
    if valid.size < 16:
        return False, 0.0
    median_z = float(np.median(valid))
    inlier_ratio = float(np.mean(np.abs(valid - median_z) <= inlier_threshold_m))
    return inlier_ratio >= min_inlier_ratio, round(inlier_ratio, 4)


class EnsembleDistiller:
    """Orchestrates offline Foundation Teacher (`Grounding DINO + SAM 2`) pseudo-label generation."""

    DEFAULT_CLASSES: tuple[str, ...] = (
        "mfp_output_paper",
        "mfp_adf_slot",
        "mfp_copy_button",
        "mfp_front_cover",
        "toner_cartridge_handle",
        "toner_bay_slot",
        "lower_paper_cassette",
        "zone_r_collection_box",
        "zone_l_digital_scale_lcd",
    )

    def __init__(self, classes: tuple[str, ...] = DEFAULT_CLASSES, min_conf: float = 0.45) -> None:
        self.classes = classes
        self.min_conf = float(min_conf)

    def filter_candidate(
        self,
        frame_id: str,
        class_name: str,
        bbox_xyxy: tuple[float, float, float, float],
        teacher_confidence: float,
        depth_roi_m: np.ndarray,
    ) -> PseudoLabelMask:
        depth_ok, ratio = verify_mask_depth_plane(depth_roi_m)
        accepted = (float(teacher_confidence) >= self.min_conf) and depth_ok and (class_name in self.classes)
        return PseudoLabelMask(
            frame_id=frame_id,
            class_name=class_name,
            bbox_xyxy=bbox_xyxy,
            teacher_confidence=float(teacher_confidence),
            depth_plane_inlier_ratio=ratio,
            accepted=accepted,
        )

    def summarize_directory(self, frames_dir: Path) -> dict[str, Any]:
        png_count = len(list(Path(frames_dir).glob("*.png"))) if Path(frames_dir).exists() else 0
        return {
            "frames_dir": str(frames_dir),
            "discovered_rgb_frames": png_count,
            "target_classes": list(self.classes),
        }
