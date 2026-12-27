"""3D Geometry Engine: Hand-Eye back-projection, `ANCHOR_RESET`, white paper plane fit & 3D occupancy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
import numpy as np

from modules.common.contracts.tier1_schemas import SceneSafetyStatus
from modules.common.math3d.seam_delta import compute_seam_delta_6d, compute_z_stack_mm


@dataclass(frozen=True)
class AnchorResetResult:
    anchor_pose_id: str
    seam_delta_6d: np.ndarray
    z_stack_mm: float


def backproject_pixel_to_camera_m(u_px: float, v_px: float, depth_m: float, k_3x3: np.ndarray) -> np.ndarray:
    """Back-project aligned `(u, v, depth_m)` into 3D camera coordinates `[X, Y, Z]` [m]."""
    k = np.asarray(k_3x3, dtype=np.float64)
    fx, fy, cx, cy = float(k[0, 0]), float(k[1, 1]), float(k[0, 2]), float(k[1, 2])
    z = float(depth_m)
    x = (float(u_px) - cx) * z / max(fx, 1e-9)
    y = (float(v_px) - cy) * z / max(fy, 1e-9)
    return np.array([x, y, z], dtype=np.float64)


def interpolate_white_paper_center_m(
    border_points_cam_m: np.ndarray,
    center_ray_dir_cam: Sequence[float],
) -> np.ndarray:
    """Estimate 3D center on textureless white A4 paper by intersecting camera ray with SVD border plane."""
    pts = np.asarray(border_points_cam_m, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 3 or pts.shape[0] < 3:
        raise ValueError("Need at least 3 valid 3D border points to fit paper plane.")
    centroid = pts.mean(axis=0)
    _, _, vh = np.linalg.svd(pts - centroid, full_matrices=False)
    normal = vh[-1]
    ray = np.asarray(center_ray_dir_cam, dtype=np.float64).reshape(3)
    ray /= max(float(np.linalg.norm(ray)), 1e-12)
    denom = float(np.dot(normal, ray))
    if abs(denom) < 1e-8:
        return centroid
    t = float(np.dot(normal, centroid)) / denom
    return ray * max(0.0, t)


def execute_anchor_seam_reset(
    anchor_pose_id: str,
    current_tcp_se3: np.ndarray,
    measured_target_se3: np.ndarray,
    *,
    zone_r_points_base_m: np.ndarray | None = None,
    zone_r_floor_normal: Sequence[float] = (-0.2079, 0.0, 0.9781),
    zone_r_floor_d_m: float = -0.045,
) -> AnchorResetResult:
    """Zero-out cumulative macro delivery drift at Anchor Pose using close-range D405 measurement."""
    delta6 = compute_seam_delta_6d(current_tcp_se3, measured_target_se3)
    z_stack = 0.0
    if zone_r_points_base_m is not None and len(zone_r_points_base_m) > 0:
        z_stack = compute_z_stack_mm(zone_r_points_base_m, zone_r_floor_normal, zone_r_floor_d_m)
    return AnchorResetResult(anchor_pose_id=anchor_pose_id, seam_delta_6d=delta6, z_stack_mm=z_stack)


def classify_zone_occupancy(
    *,
    human_or_hand_detected: bool,
    residual_occupied_voxels: int,
    unknown_object_voxel_threshold: int = 25,
    blocked_voxel_threshold: int = 120,
) -> SceneSafetyStatus:
    """1st-line pure vision + 3D voxel subtraction classifier (0ms safety source of truth)."""
    if human_or_hand_detected:
        return SceneSafetyStatus.HUMAN_PRESENT
    if residual_occupied_voxels >= blocked_voxel_threshold:
        return SceneSafetyStatus.SCENE_BLOCKED
    if residual_occupied_voxels >= unknown_object_voxel_threshold:
        return SceneSafetyStatus.UNKNOWN_OBJECT_PRESENT
    return SceneSafetyStatus.CLEAR
