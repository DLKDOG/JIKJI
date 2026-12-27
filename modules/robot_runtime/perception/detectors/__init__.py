"""Swappable 2D/Keypoint perception detector plugins."""
from modules.robot_runtime.perception.detectors.aruco_stub import ArUcoStubDetector
from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin
from modules.robot_runtime.perception.detectors.trt_student import TrtDualStudentDetector


def create_detector_plugin(backend_name: str) -> PerceptionDetectorPlugin:
    key = backend_name.strip().lower()
    if key == "aruco_stub":
        return ArUcoStubDetector()
    if key in ("trt_student", "sim_ros2_bridge"):
        return TrtDualStudentDetector()
    raise ValueError(f"Unsupported perception_backend: '{backend_name}'")


__all__ = [
    "ArUcoStubDetector",
    "DetectedPart2D",
    "PerceptionDetectorPlugin",
    "TrtDualStudentDetector",
    "create_detector_plugin",
]
