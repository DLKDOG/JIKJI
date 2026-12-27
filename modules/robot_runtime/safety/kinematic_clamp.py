"""[Safety Layer 1] Per-step displacement clamp (`<= 2.5mm / 1.0deg`) and contact creep speed (`<= 35mm/s`)."""
from __future__ import annotations

from typing import Sequence
import numpy as np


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
        cur = np.asarray(current_pose_zyz, dtype=np.float64)
        prop = np.asarray(proposed_pose_zyz, dtype=np.float64)
        max_p = min(self.max_pos_step_m, float(step_pos_override_m)) if step_pos_override_m else self.max_pos_step_m
        max_r = min(self.max_rot_step_deg, float(step_rot_override_deg)) if step_rot_override_deg else self.max_rot_step_deg

        clamped = False
        dp = prop[:3] - cur[:3]
        dist = float(np.linalg.norm(dp))
        if dist > max_p and dist > 1e-12:
            dp = dp * (max_p / dist)
            clamped = True

        dr = prop[3:6] - cur[3:6]
        dr_clipped = np.clip(dr, -max_r, max_r)
        if not np.allclose(dr, dr_clipped):
            clamped = True

        safe = np.concatenate([cur[:3] + dp, cur[3:6] + dr_clipped])
        return safe.tolist(), clamped

    def cap_speed_mps(self, requested_mps: float | None, *, within_contact_3cm: bool) -> float:
        cap = self.max_contact_speed_mps if within_contact_3cm else self.max_free_speed_mps
        if requested_mps is None:
            return cap
        return max(0.001, min(float(requested_mps), cap))
