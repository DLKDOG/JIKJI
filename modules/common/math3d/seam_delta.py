"""Anchor Pose seam-error zero-reset (`seam_delta_6d`) and inclined Zone_R `Z_stack` geometry.

Guarantees 100% mathematical parity between offline training (`modules.training`) and
physical/simulated execution (`modules.robot_runtime`).
"""
from __future__ import annotations

from typing import Sequence
import numpy as np

from modules.common.math3d.transforms import matrix_to_rpy_rad, se3_inverse


def compute_seam_delta_6d(current_tcp_se3: np.ndarray, measured_target_se3: np.ndarray) -> np.ndarray:
    """Compute 6D relative seam offset `[dx_m, dy_m, dz_m, drx_rad, dry_rad, drz_rad]` in current TCP/Anchor frame."""
    t_tcp_target = se3_inverse(current_tcp_se3) @ np.asarray(measured_target_se3, dtype=np.float64)
    dx, dy, dz = float(t_tcp_target[0, 3]), float(t_tcp_target[1, 3]), float(t_tcp_target[2, 3])
    drx, dry, drz = matrix_to_rpy_rad(t_tcp_target[:3, :3])
    return np.array([dx, dy, dz, drx, dry, drz], dtype=np.float64)


def compute_z_stack_mm(
    surface_points_base_m: np.ndarray,
    floor_normal_base: Sequence[float],
    floor_d_m: float,
) -> float:
    """Compute perpendicular paper stack thickness `Z_stack` [mm] relative to inclined Zone_R floor plane.

    Floor plane equation: `n_floor_0^T * p + d_floor_0 = 0` with `||n_floor_0|| == 1` pointing upward
    from the ~10-15 deg backward-tilted collection box floor.
    """
    pts = np.asarray(surface_points_base_m, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 3 or pts.shape[0] == 0:
        raise ValueError("surface_points_base_m must have shape (N, 3) with N >= 1.")
    n = np.asarray(floor_normal_base, dtype=np.float64).reshape(3)
    norm = float(np.linalg.norm(n))
    if norm < 1e-12:
        raise ValueError("floor_normal_base must be non-zero.")
    n_unit = n / norm
    signed_dist_m = pts @ n_unit + float(floor_d_m)
    return float(max(0.0, float(np.median(signed_dist_m)) * 1000.0))
