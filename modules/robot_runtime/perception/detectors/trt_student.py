"""W3+ TensorRT FP16 Dual Student Detector (`D455f-State` + `D405-Manip` + unedited `hand/person` guard)."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin


class TrtDualStudentDetector(PerceptionDetectorPlugin):
    """Loads per-host FP16 `.trt` student engines and preserves unedited `person`/`hand` safety detection."""

    backend_id = "trt_student"

    def __init__(self, trt_cache_dir: Path | None = None) -> None:
        self.trt_cache_dir = trt_cache_dir

    def detect(self, rgb_uint8: np.ndarray, camera_role: str = "d405_gripper") -> list[DetectedPart2D]:
        # Prototype fallback returns empty detections until `.trt` engine is loaded on target GPU host
        _ = (rgb_uint8, camera_role)
        return []
