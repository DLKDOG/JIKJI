"""Simulated ROS 2 interface contract mirror matching physical E0509 + RH-P12-RN + RealSense 3-camera topics."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SimRos2TopicMap:
    """100% parity topic/service names exposed to `modules.robot_runtime` when `--mode sim` is active."""

    joint_states_topic: str = "/dsr01/joint_states"
    external_wrench_topic: str = "/dsr01/external_wrench"
    gripper_cmd_topic: str = "/dsr01/gripper_controller/commands"
    gripper_state_topic: str = "/dsr01/gripper_controller/state"
    d405_rgb_topic: str = "/jikji/d405/color/image_raw"
    d405_depth_topic: str = "/jikji/d405/aligned_depth_to_color/image_raw"
    d455f_rgb_topic: str = "/jikji/d455f/color/image_raw"
    d455f_depth_topic: str = "/jikji/d455f/aligned_depth_to_color/image_raw"
    d555_rgb_topic: str = "/realsense/D555_sim_Color"
    active_publishers: list[str] = field(default_factory=list)
