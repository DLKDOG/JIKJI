"""Frozen ACT (`pi_IL`) + `alpha * pi_RL` Residual Combiner and 6-Term Contact Reward (`r_unjam` switch)."""
from __future__ import annotations

import numpy as np

from jikji_isaaclab.tasks.micro_residual_env_cfg import MicroResidualEnvCfg


def compute_six_term_contact_reward(
    *,
    prev_dist_m: float,
    curr_dist_m: float,
    tilt_err_rad: float,
    contact_force_n: float,
    force_limit_n: float,
    delta_z_backoff_m: float,
    action_jerk_norm: float,
    latched: bool,
    weights: dict[str, float],
) -> dict[str, float]:
    """Compute the 6-term contact reward with jam-recovery backoff switch (`r_unjam`)."""
    jammed = contact_force_n > (0.75 * force_limit_n)
    r_progress = 0.0 if jammed else (prev_dist_m - curr_dist_m) * 100.0
    r_align = float(np.exp(-4.0 * abs(tilt_err_rad)))
    excess_force = max(0.0, contact_force_n - 0.5 * force_limit_n)
    r_gentle_force = excess_force * excess_force
    # Jam backoff switch: rewards slight retreat (+backoff) & lateral micro-relief when jammed
    r_unjam = max(0.0, delta_z_backoff_m * 1000.0) if jammed else 0.0
    r_smooth = float(action_jerk_norm)
    r_latch = 1.0 if latched else 0.0

    total = (
        weights["w_progress"] * r_progress
        + weights["w_align"] * r_align
        + weights["w_gentle_force"] * r_gentle_force
        + weights["w_unjam"] * r_unjam
        + weights["w_smooth"] * r_smooth
        + weights["w_latch_bonus"] * r_latch
    )
    return {
        "total": float(total),
        "jammed": float(jammed),
        "r_progress": float(r_progress),
        "r_unjam": float(r_unjam),
    }


class MicroResidualStepEngine:
    """Combines frozen ACT base action `a_IL` with bounded RL residual `alpha * a_RL`."""

    def __init__(self, cfg: MicroResidualEnvCfg) -> None:
        cfg.validate()
        self.cfg = cfg

    def combine_actions(
        self,
        base_il_action: np.ndarray,
        residual_rl_action: np.ndarray,
        max_pos_step_mm: float = 2.0,
        max_rot_step_deg: float = 0.8,
    ) -> np.ndarray:
        a_il = np.asarray(base_il_action, dtype=np.float64)
        a_rl = np.clip(np.asarray(residual_rl_action, dtype=np.float64), -1.0, 1.0)
        combined = a_il.copy()
        scale = np.ones_like(a_rl)
        scale[:3] = (max_pos_step_mm / 1000.0)
        if scale.size >= 6:
            scale[3:6] = np.deg2rad(max_rot_step_deg)
        combined += float(self.cfg.residual_alpha) * (a_rl * scale)
        return combined
