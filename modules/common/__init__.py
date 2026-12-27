"""[1/7] `modules.common` — Shared Lightweight Geometry, Workcell Constants, Schemas & Env Resolver.

IMPORTANT BOUNDARY RULE:
Only pure Python standard library, `numpy`, and `PyYAML` may be imported inside `modules.common`
so that every host (`DGX Spark`, dev PCs, `Jetson AGX Orin`) and every isolated environment
(ROS 2, Isaac Lab, vLLM `.venv`, Orin Docker) can import `modules.common` with zero missing-dependency errors.
Heavy frameworks (`torch`, `cv2`, `isaacsim`, `vllm`, `rclpy`) belong in their respective specialist modules.
"""
from __future__ import annotations
