"""Standard OpenCV/ROS Optical-Frame (`+X right, +Y down, +Z forward`) 3D Pinhole & Z-Buffer Math.

Pure Python + NumPy kernel shared across `modules.data`, `modules.training`, and `modules.robot_runtime`
with zero `cv2` / `torch` dependency (ADR-003).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
import numpy as np

from modules.common.math3d.transforms import se3_inverse


@dataclass(frozen=True)
class PinholeIntrinsics:
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> PinholeIntrinsics:
        w = int(payload.get("width", 640))  # type: ignore[arg-type]
        h = int(payload.get("height", 480))  # type: ignore[arg-type]
        k = payload.get("K") or payload.get("k")
        if isinstance(k, (list, tuple)) and len(k) == 9:
            fx, fy, cx, cy = float(k[0]), float(k[4]), float(k[2]), float(k[5])
        elif isinstance(k, (list, tuple)) and len(k) == 3 and isinstance(k[0], (list, tuple)):
            fx, fy, cx, cy = float(k[0][0]), float(k[1][1]), float(k[0][2]), float(k[1][2])
        else:
            fx = float(payload.get("fx", 600.0))  # type: ignore[arg-type]
            fy = float(payload.get("fy", fx))     # type: ignore[arg-type]
            cx = float(payload.get("cx", w * 0.5))  # type: ignore[arg-type]
            cy = float(payload.get("cy", h * 0.5))  # type: ignore[arg-type]
        return cls(width=w, height=h, fx=fx, fy=fy, cx=cx, cy=cy)


def compose_camera_optical_se3_in_base(
    t_base_link6: np.ndarray,
    t_link6_cam_optical: np.ndarray,
) -> np.ndarray:
    """Compute `T_base_cam_optical = T_base_link6 @ T_link6_cam_optical` (4x4 SE(3))."""
    return np.asarray(t_base_link6, dtype=np.float64).reshape(4, 4) @ np.asarray(
        t_link6_cam_optical, dtype=np.float64
    ).reshape(4, 4)


def sample_valid_depth_m(
    depth_mm: np.ndarray,
    u_px: float,
    v_px: float,
    *,
    patch_radius_px: int = 2,
    min_depth_mm: int = 40,
    max_depth_mm: int = 2000,
) -> float | None:
    """Sample median valid depth [m] around `(u_px, v_px)` from a `uint16/float` depth_mm array."""
    arr = np.asarray(depth_mm, dtype=np.float64)
    h, w = arr.shape[:2]
    ui = int(round(float(u_px)))
    vi = int(round(float(v_px)))
    if ui < 0 or ui >= w or vi < 0 or vi >= h:
        return None
    center_val = arr[vi, ui]
    if min_depth_mm <= center_val <= max_depth_mm and np.isfinite(center_val):
        return float(center_val) / 1000.0

    r = max(1, int(patch_radius_px))
    patch = arr[max(0, vi - r) : min(h, vi + r + 1), max(0, ui - r) : min(w, ui + r + 1)]
    valid = patch[(patch >= min_depth_mm) & (patch <= max_depth_mm) & np.isfinite(patch)]
    if valid.size == 0:
        return None
    return float(np.median(valid)) / 1000.0


def deproject_pixel_to_base_m(
    u_px: float,
    v_px: float,
    depth_m: float,
    intrinsics: PinholeIntrinsics,
    t_base_cam_optical: np.ndarray,
) -> np.ndarray:
    """Deproject `(u_px, v_px, depth_m)` in standard optical frame (`+X right, +Y down, +Z fwd`) to Base `[x, y, z]` [m]."""
    if depth_m <= 0.0:
        raise ValueError(f"depth_m must be > 0, got {depth_m}")
    x_opt = ((float(u_px) - intrinsics.cx) / intrinsics.fx) * float(depth_m)
    y_opt = ((float(v_px) - intrinsics.cy) / intrinsics.fy) * float(depth_m)
    p_opt_h = np.array([x_opt, y_opt, float(depth_m), 1.0], dtype=np.float64)
    p_base = (np.asarray(t_base_cam_optical, dtype=np.float64).reshape(4, 4) @ p_opt_h)[:3]
    return p_base


def project_base_points_with_zbuffer(
    points_base_m: Sequence[Sequence[float]] | np.ndarray,
    intrinsics: PinholeIntrinsics,
    t_base_cam_optical: np.ndarray,
    depth_mm: np.ndarray | None = None,
    *,
    occlusion_margin_m: float = 0.015,
) -> list[tuple[float, float, int, float]]:
    """Project 3D Base points `[x, y, z]` [m] into image `(u_px, v_px, visibility, z_opt_m)`.

    YOLO-Pose visibility code `v`:
    - `0`: behind camera (`z <= 0.02m`) or outside image bounds `[0, width) x [0, height)`
    - `1`: inside image bounds, but occluded in Z-buffer (`measured_depth_m < z_opt_m - occlusion_margin_m`)
    - `2`: inside image bounds and unoccluded (`visible`)
    """
    pts = np.asarray(points_base_m, dtype=np.float64).reshape(-1, 3)
    t_cam_base = se3_inverse(np.asarray(t_base_cam_optical, dtype=np.float64).reshape(4, 4))

    results: list[tuple[float, float, int, float]] = []
    for pt in pts:
        p_h = np.array([pt[0], pt[1], pt[2], 1.0], dtype=np.float64)
        p_opt = (t_cam_base @ p_h)[:3]
        z_m = float(p_opt[2])
        if z_m <= 0.02:
            results.append((0.0, 0.0, 0, z_m))
            continue

        u_px = (intrinsics.fx * (float(p_opt[0]) / z_m)) + intrinsics.cx
        v_px = (intrinsics.fy * (float(p_opt[1]) / z_m)) + intrinsics.cy
        if not (0.0 <= u_px < float(intrinsics.width) and 0.0 <= v_px < float(intrinsics.height)):
            results.append((u_px, v_px, 0, z_m))
            continue

        vis = 2
        if depth_mm is not None:
            meas_z = sample_valid_depth_m(depth_mm, u_px, v_px, patch_radius_px=2)
            if meas_z is not None and meas_z < (z_m - float(occlusion_margin_m)):
                vis = 1
        results.append((float(u_px), float(v_px), vis, z_m))
    return results
