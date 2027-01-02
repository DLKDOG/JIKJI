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


def build_part_se3_from_k3_and_normal(
    kp0_base_m: Sequence[float],
    kp1_base_m: Sequence[float] | None = None,
    kp2_base_m: Sequence[float] | None = None,
    *,
    approach_normal_base: Sequence[float] = (0.0, 1.0, 0.0),
    k3_geometry_mode: str = "origin_and_lr_axis",
) -> np.ndarray:
    """Construct right-handed orthonormal 4x4 Part Frame `T_base_part` from `K=3` 3D points (`ADR-009` / `C02`).

    - Origin `T_base_part[:3, 3]` is strictly `kp0_base_m`.
    - `+Z` axis aligns with `approach_normal_base` (inward tool approach / surface normal).
    - When `k3_geometry_mode == "origin_and_lr_axis"` and `kp1_base_m`, `kp2_base_m` are valid,
      `+X` is the Gram-Schmidt orthogonalized `kp1 -> kp2` (physical left-to-right) vector and `+Y = Z x X`.
    - When `k3_geometry_mode == "platter_and_lcd_roi"` (`class 8` digital scale), `kp1~kp2` is an LCD ROI box
      and MUST NEVER be used as a rotation axis; a gravity-aligned horizontal frame is constructed instead.
    """
    p0 = np.asarray(kp0_base_m, dtype=np.float64).reshape(3)
    z_raw = np.asarray(approach_normal_base, dtype=np.float64).reshape(3)
    z_norm = float(np.linalg.norm(z_raw))
    z_axis = (z_raw / z_norm) if z_norm > 1e-9 else np.array([0.0, 1.0, 0.0], dtype=np.float64)

    x_axis: np.ndarray | None = None
    if (
        k3_geometry_mode == "origin_and_lr_axis"
        and kp1_base_m is not None
        and kp2_base_m is not None
    ):
        p1 = np.asarray(kp1_base_m, dtype=np.float64).reshape(3)
        p2 = np.asarray(kp2_base_m, dtype=np.float64).reshape(3)
        v_lr = p2 - p1
        x_proj = v_lr - float(np.dot(v_lr, z_axis)) * z_axis
        xp_norm = float(np.linalg.norm(x_proj))
        if xp_norm > 1e-5:
            x_axis = x_proj / xp_norm

    if x_axis is None:
        up_ref = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        if abs(float(np.dot(z_axis, up_ref))) > 0.95:
            up_ref = np.array([1.0, 0.0, 0.0], dtype=np.float64)
        x_cand = np.cross(up_ref, z_axis)
        x_axis = x_cand / max(float(np.linalg.norm(x_cand)), 1e-9)

    y_axis = np.cross(z_axis, x_axis)
    y_axis = y_axis / max(float(np.linalg.norm(y_axis)), 1e-9)
    x_axis = np.cross(y_axis, z_axis)
    x_axis = x_axis / max(float(np.linalg.norm(x_axis)), 1e-9)

    t_part = np.eye(4, dtype=np.float64)
    t_part[:3, 0] = x_axis
    t_part[:3, 1] = y_axis
    t_part[:3, 2] = z_axis
    t_part[:3, 3] = p0
    return t_part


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
