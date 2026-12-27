"""W1~W2 ArUco Fiducial Stub Detector enabling early motion & calibration bring-up before student training."""
from __future__ import annotations

import numpy as np

from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin


class ArUcoStubDetector(PerceptionDetectorPlugin):
    backend_id = "aruco_stub"

    def detect(self, rgb_uint8: np.ndarray, camera_role: str = "d405_gripper") -> list[DetectedPart2D]:
        h, w = rgb_uint8.shape[:2]
        cx, cy = w * 0.5, h * 0.5
        return [
            DetectedPart2D(
                label=f"aruco_anchor_{camera_role}",
                confidence=0.99,
                bbox_xyxy_px=(cx - 30.0, cy - 30.0, cx + 30.0, cy + 30.0),
                keypoints_xy_px=((cx - 15.0, cy), (cx, cy), (cx + 15.0, cy)),
                is_human_or_hand=False,
            )
        ]
