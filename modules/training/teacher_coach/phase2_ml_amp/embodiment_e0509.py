"""Single-Arm Doosan E0509 + RH-P12-RN + Dual RealSense Embodiment Specification for Teacher Coaching."""
from __future__ import annotations

from dataclasses import dataclass

from modules.common.workcell.collision_spec import CollisionSphere, DEFAULT_LINK6_SPHERES
from modules.common.workcell.zones import TARGET_DEVICE


@dataclass(frozen=True)
class E0509EmbodimentSpec:
    robot_id: str = "doosan_e0509_single_arm"
    dof: int = 6
    gripper_id: str = "robotis_rh_p12_rn_silicone_pad"
    target_device: str = TARGET_DEVICE
    link6_spheres: tuple[CollisionSphere, ...] = DEFAULT_LINK6_SPHERES
    wrist_cam: str = "intel_realsense_d455f"
    gripper_cam: str = "intel_realsense_d405"
    global_cam: str = "intel_realsense_d555_poe"
