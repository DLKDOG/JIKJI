"""50Hz Uncompressed Contact Trajectory Preserver + `motion_active` Dead-Time Auto-Trimmer (`Strategy 03` 3.2)."""
from __future__ import annotations

from typing import Sequence
import numpy as np


def compute_motion_active_mask(
    eef_pos_m: np.ndarray,
    gripper_width_mm: np.ndarray,
    ext_force_n: np.ndarray,
    *,
    dt_s: float = 0.02,
    min_vel_mm_s: float = 2.0,
    min_grip_rate_mm_s: float = 0.5,
    min_force_rate_n_s: float = 0.5,
) -> np.ndarray:
    """Identify active motion/contact steps so pre/post hesitation dead-time is cleanly trimmed."""
    pos = np.asarray(eef_pos_m, dtype=np.float64)
    grip = np.asarray(gripper_width_mm, dtype=np.float64)
    force = np.asarray(ext_force_n, dtype=np.float64)
    n = pos.shape[0]
    if n <= 1:
        return np.ones(n, dtype=bool)

    v_mm_s = np.zeros(n, dtype=np.float64)
    v_mm_s[1:] = (np.linalg.norm(np.diff(pos, axis=0), axis=1) * 1000.0) / max(dt_s, 1e-6)

    g_rate = np.zeros(n, dtype=np.float64)
    g_rate[1:] = np.abs(np.diff(grip)) / max(dt_s, 1e-6)

    f_norm = np.linalg.norm(force, axis=1) if force.ndim == 2 else np.abs(force)
    f_rate = np.zeros(n, dtype=np.float64)
    f_rate[1:] = np.abs(np.diff(f_norm)) / max(dt_s, 1e-6)

    return (v_mm_s > min_vel_mm_s) | (g_rate > min_grip_rate_mm_s) | (f_rate > min_force_rate_n_s) | (f_norm >= 1.5)


def extract_micro_approach_keyposes_3mm(
    poses_m_zyz_deg: Sequence[Sequence[float]],
    *,
    min_step_mm: float = 3.0,
    min_rot_deg: float = 2.0,
) -> list[list[float]]:
    """Fine `2~5mm / 2~3deg` keypose extractor for non-contact approach (coarse `2cm RDP` strictly banned)."""
    if not poses_m_zyz_deg:
        return []
    kept: list[list[float]] = [[float(v) for v in poses_m_zyz_deg[0]]]
    for p in poses_m_zyz_deg[1:-1]:
        curr = [float(v) for v in p]
        prev = kept[-1]
        dist_mm = float(np.linalg.norm(np.asarray(curr[:3]) - np.asarray(prev[:3])) * 1000.0)
        rot_deg = float(np.max(np.abs(np.asarray(curr[3:]) - np.asarray(prev[3:]))))
        if dist_mm >= min_step_mm or rot_deg >= min_rot_deg:
            kept.append(curr)
    if len(poses_m_zyz_deg) > 1:
        kept.append([float(v) for v in poses_m_zyz_deg[-1]])
    return kept
