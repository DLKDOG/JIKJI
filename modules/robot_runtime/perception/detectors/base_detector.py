"""Common detector plugin interface for zero-code-change `W2 ArUco` <-> `W3+ Unified YOLO .trt/.onnx` swap."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class DetectedPart2D:
    label: str
    confidence: float
    bbox_xyxy_px: tuple[float, float, float, float]
    keypoints_xy_px: tuple[tuple[float, float], ...] = ()
    is_human_or_hand: bool = False
    keypoints_vis_conf: tuple[float, ...] = ()
    predicted_device_state: str | None = None


class PerceptionDetectorPlugin(ABC):
    """Abstract 30Hz perception detector contract."""

    backend_id: str = "base"

    @abstractmethod
    def detect(self, rgb_uint8: np.ndarray, camera_role: str = "d405_gripper") -> list[DetectedPart2D]:
        """Run single-frame 2D part/keypoint + safety detection."""
