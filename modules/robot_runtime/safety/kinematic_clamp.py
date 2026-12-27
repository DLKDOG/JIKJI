"""[Safety Layer 1] Per-step SE(3) displacement/geodesic rotation clamp (`<= 2.5mm / 1.0deg`) & creep speed (`<= 35mm/s`)."""
from __future__ import annotations

from typing import Sequence
import numpy as np

from modules.common.math3d.transforms import (
    matrix_to_quat_wxyz,
    pose_zyz_to_se3,
    quat_slerp_wxyz,
    quat_wxyz_to_matrix,
    rotation_angle_deg_between,
    se3_to_pose_zyz,
)


class KinematicStepClamp:
    def __init__(
        self,
        max_pos_step_m: float = 0.0025,
        max_rot_step_deg: float = 1.0,
        max_free_speed_mps: float = 0.20,
        max_contact_speed_mps: float = 0.035,
    ) -> None:
        self.max_pos_step_m = float(max_pos_step_m)
        self.max_rot_step_deg = float(max_rot_step_deg)
        self.max_free_speed_mps = float(max_free_speed_mps)
        self.max_contact_speed_mps = float(max_contact_speed_mps)

    def clamp_step(
        self,
        current_pose_zyz: Sequence[float],
        proposed_pose_zyz: Sequence[float],
        *,
        step_pos_override_m: float | None = None,
        step_rot_override_deg: float | None = None,
    ) -> tuple[list[float], bool]:
        """Clamp step translation in R^3 and rotation along SO(3) SLERP geodesic (immune to ZYZ B=180 gimbal lock)."""
        t_cur = pose_zyz_to_se3(current_pose_zyz)
        t_prop = pose_zyz_to_se3(proposed_pose_zyz)
        max_p = min(self.max_pos_step_m, float(step_pos_override_m)) if step_pos_override_m else self.max_pos_step_m
        max_r = min(self.max_rot_step_deg, float(step_rot_override_deg)) if step_rot_override_deg else self.max_rot_step_deg

        clamped = False
        dp = t_prop[:3, 3] - t_cur[:3, 3]
        dist = float(np.linalg.norm(dp))
        if dist > max_p and dist > 1e-12:
            dp = dp * (max_p / dist)
            clamped = True

        rot_angle_deg = rotation_angle_deg_between(t_cur[:3, :3], t_prop[:3, :3])
        if rot_angle_deg > max_r and rot_angle_deg > 1e-9:
            alpha = max_r / rot_angle_deg
            q_safe = quat_slerp_wxyz(matrix_to_quat_wxyz(t_cur[:3, :3]), matrix_to_quat_wxyz(t_prop[:3, :3]), alpha)
            r_safe = quat_wxyz_to_matrix(q_safe)
            clamped = True
        else:
            r_safe = t_prop[:3, :3]

        if not clamped:
            return [float(v) for v in proposed_pose_zyz], False

        t_safe = np.eye(4, dtype=np.float64)
        t_safe[:3, :3] = r_safe
        t_safe[:3, 3] = t_cur[:3, 3] + dp
        return se3_to_pose_zyz(t_safe), True

    def cap_speed_mps(self, requested_mps: float | None, *, within_contact_3cm: bool) -> float:
        cap = self.max_contact_speed_mps if within_contact_3cm else self.max_free_speed_mps
        if requested_mps is None:
            return cap
        return max(0.001, min(float(requested_mps), cap))
