"""3D Geometry Engine: Hand-Eye back-projection, Level 3 3-Layer Guarded Grounding, `K=3` 6DoF Part Frame, `ANCHOR_RESET`, white paper plane fit & 3D occupancy."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence
import numpy as np

from modules.common.contracts.ontology import load_workcell_ontology
from modules.common.contracts.tier1_schemas import AffordanceType, SceneSafetyStatus, VisualGrounding2D
from modules.common.math3d.seam_delta import build_part_se3_from_k3_and_normal, compute_seam_delta_6d, compute_z_stack_mm


@dataclass(frozen=True)
class AnchorResetResult:
    anchor_pose_id: str
    seam_delta_6d: np.ndarray
    z_stack_mm: float


@dataclass(frozen=True)
class Guarded3DGroundingResult:
    """Result of projecting `[0, 1000]` 2D visual grounding (+ optional `K=3`) into Base 3D `[x, y, z]` & `T_base_part` (`ADR-007` / `ADR-009`)."""

    status: str  # "OK" | "REJECT_OUT_OF_ENVELOPE" | "REJECT_NO_VALID_DEPTH"
    point_cam_m: np.ndarray | None
    point_base_m: np.ndarray | None
    depth_source: str  # "foreground_quantile_30" | "white_paper_svd_plane" | "none"
    sampled_depth_m: float | None
    anchor_distance_mm: float | None
    pixel_uv: tuple[float, float]
    bbox_xyxy_px: tuple[int, int, int, int]
    k3_points_base_m: tuple[tuple[float, float, float] | None, ...] = ()
    part_frame_base_se3: np.ndarray | None = None
    k3_geometry_mode: str = "point_only"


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


def sample_foreground_quantile_depth_m(
    depth_mm: np.ndarray,
    u_px: float,
    v_px: float,
    *,
    patch_radius_px: int = 3,
    quantile: float = 0.30,
    min_depth_mm: float = 40.0,
    max_depth_mm: float = 2000.0,
    min_valid_pixels: int = 3,
) -> float | None:
    """Sample `7x7` foreground `30%` quantile depth [m] from `depth_mm` (`uint16`/`float` [mm]) to block edge bleeding."""
    arr = np.asarray(depth_mm, dtype=np.float64)
    h, w = arr.shape[:2]
    ui = int(round(float(u_px)))
    vi = int(round(float(v_px)))
    if ui < 0 or ui >= w or vi < 0 or vi >= h:
        return None
    r = max(1, int(patch_radius_px))
    patch = arr[max(0, vi - r) : min(h, vi + r + 1), max(0, ui - r) : min(w, ui + r + 1)]
    valid = patch[(patch >= min_depth_mm) & (patch <= max_depth_mm) & np.isfinite(patch)]
    if valid.size < int(min_valid_pixels):
        return None
    q = max(0.05, min(0.95, float(quantile)))
    return float(np.quantile(valid, q)) / 1000.0


def _collect_bbox_border_3d_points_cam_m(
    depth_mm: np.ndarray,
    bbox_xyxy_px: tuple[int, int, int, int],
    k_3x3: np.ndarray,
    *,
    border_band_px: int = 3,
    outward_pad_px: int = 2,
    min_depth_mm: float = 40.0,
    max_depth_mm: float = 2000.0,
) -> np.ndarray:
    """Collect valid 3D camera points along the high-contrast perimeter of `bbox_xyxy_px` for white-paper plane fit."""
    arr = np.asarray(depth_mm, dtype=np.float64)
    h, w = arr.shape[:2]
    x1 = max(0, int(bbox_xyxy_px[0]) - outward_pad_px)
    y1 = max(0, int(bbox_xyxy_px[1]) - outward_pad_px)
    x2 = min(w - 1, int(bbox_xyxy_px[2]) + outward_pad_px)
    y2 = min(h - 1, int(bbox_xyxy_px[3]) + outward_pad_px)
    if x2 <= x1 or y2 <= y1:
        return np.empty((0, 3), dtype=np.float64)

    band = max(1, int(border_band_px))
    mask = np.zeros((h, w), dtype=bool)
    mask[y1 : min(y2 + 1, y1 + band), x1 : x2 + 1] = True
    mask[max(y1, y2 - band + 1) : y2 + 1, x1 : x2 + 1] = True
    mask[y1 : y2 + 1, x1 : min(x2 + 1, x1 + band)] = True
    mask[y1 : y2 + 1, max(x1, x2 - band + 1) : x2 + 1] = True

    valid_mask = mask & (arr >= min_depth_mm) & (arr <= max_depth_mm) & np.isfinite(arr)
    ys, xs = np.nonzero(valid_mask)
    if xs.size == 0:
        return np.empty((0, 3), dtype=np.float64)

    step = max(1, int(xs.size // 128))
    xs_s = xs[::step]
    ys_s = ys[::step]
    zs_m = arr[ys_s, xs_s] / 1000.0

    k = np.asarray(k_3x3, dtype=np.float64)
    fx, fy, cx, cy = float(k[0, 0]), float(k[1, 1]), float(k[0, 2]), float(k[1, 2])
    pts_x = (xs_s.astype(np.float64) - cx) * zs_m / max(fx, 1e-9)
    pts_y = (ys_s.astype(np.float64) - cy) * zs_m / max(fy, 1e-9)
    return np.stack([pts_x, pts_y, zs_m], axis=-1)


def project_grounded_2d_to_3d_guarded(
    grounding_2d: VisualGrounding2D,
    depth_mm: np.ndarray,
    k_3x3: np.ndarray,
    t_base_cam: np.ndarray,
    *,
    expected_anchor_xyz_m: Sequence[float] | None = None,
    anchor_envelope_radius_m: float = 0.030,
    patch_radius_px: int = 3,
    foreground_quantile: float = 0.30,
) -> Guarded3DGroundingResult:
    """Convert `[0, 1000]` `VisualGrounding2D` into Base 3D `[x, y, z]` [m] with 3-Layer Depth & Envelope Guard (`C01`)."""
    arr = np.asarray(depth_mm)
    h, w = arr.shape[:2]
    bbox_px, (u_px, v_px) = grounding_2d.to_pixel_coords(width=w, height=h)
    k = np.asarray(k_3x3, dtype=np.float64).reshape(3, 3)
    t_bc = np.asarray(t_base_cam, dtype=np.float64).reshape(4, 4)

    depth_m = sample_foreground_quantile_depth_m(
        arr,
        u_px,
        v_px,
        patch_radius_px=patch_radius_px,
        quantile=foreground_quantile,
    )
    point_cam: np.ndarray | None = None
    depth_source = "none"

    if depth_m is not None:
        point_cam = backproject_pixel_to_camera_m(u_px, v_px, depth_m, k)
        depth_source = "foreground_quantile_30"
    elif grounding_2d.affordance_type == AffordanceType.PINCH_EDGE or (bbox_px[2] > bbox_px[0] and bbox_px[3] > bbox_px[1]):
        border_pts = _collect_bbox_border_3d_points_cam_m(arr, bbox_px, k)
        if border_pts.shape[0] >= 3:
            fx, fy, cx, cy = float(k[0, 0]), float(k[1, 1]), float(k[0, 2]), float(k[1, 2])
            ray_dir = np.array([(u_px - cx) / max(fx, 1e-9), (v_px - cy) / max(fy, 1e-9), 1.0], dtype=np.float64)
            cand_cam = interpolate_white_paper_center_m(border_pts, ray_dir)
            if float(cand_cam[2]) >= 0.040:
                point_cam = cand_cam
                depth_m = float(cand_cam[2])
                depth_source = "white_paper_svd_plane"

    if point_cam is None or depth_m is None:
        return Guarded3DGroundingResult(
            status="REJECT_NO_VALID_DEPTH",
            point_cam_m=None,
            point_base_m=None,
            depth_source="none",
            sampled_depth_m=None,
            anchor_distance_mm=None,
            pixel_uv=(u_px, v_px),
            bbox_xyxy_px=bbox_px,
        )

    p_base = (t_bc @ np.array([point_cam[0], point_cam[1], point_cam[2], 1.0], dtype=np.float64))[:3]
    anchor_dist_mm: float | None = None
    if expected_anchor_xyz_m is not None:
        anchor_vec = np.asarray(expected_anchor_xyz_m[:3], dtype=np.float64).reshape(3)
        dist_m = float(np.linalg.norm(p_base - anchor_vec))
        anchor_dist_mm = round(dist_m * 1000.0, 2)
        if dist_m > float(anchor_envelope_radius_m):
            return Guarded3DGroundingResult(
                status="REJECT_OUT_OF_ENVELOPE",
                point_cam_m=point_cam,
                point_base_m=p_base,
                depth_source=depth_source,
                sampled_depth_m=round(float(depth_m), 4),
                anchor_distance_mm=anchor_dist_mm,
                pixel_uv=(u_px, v_px),
                bbox_xyxy_px=bbox_px,
            )

    return Guarded3DGroundingResult(
        status="OK",
        point_cam_m=point_cam,
        point_base_m=p_base,
        depth_source=depth_source,
        sampled_depth_m=round(float(depth_m), 4),
        anchor_distance_mm=anchor_dist_mm,
        pixel_uv=(u_px, v_px),
        bbox_xyxy_px=bbox_px,
    )


def project_k3_keypoints_to_part_frame_guarded(
    grounding_2d: VisualGrounding2D,
    keypoints_xy_px: Sequence[Sequence[float]],
    depth_mm: np.ndarray,
    k_3x3: np.ndarray,
    t_base_cam: np.ndarray,
    *,
    target_label: str | None = None,
    approach_normal_base: Sequence[float] | None = None,
    expected_anchor_xyz_m: Sequence[float] | None = None,
    anchor_envelope_radius_m: float = 0.030,
    patch_radius_px: int = 3,
    foreground_quantile: float = 0.30,
) -> Guarded3DGroundingResult:
    """Deproject full `K=3` `(kp0, kp1, kp2)` in raw unrotated pixels into 6DoF `T_base_part` (`ADR-009` Q4/Q8)."""
    base_res = project_grounded_2d_to_3d_guarded(
        grounding_2d,
        depth_mm,
        k_3x3,
        t_base_cam,
        expected_anchor_xyz_m=expected_anchor_xyz_m,
        anchor_envelope_radius_m=anchor_envelope_radius_m,
        patch_radius_px=patch_radius_px,
        foreground_quantile=foreground_quantile,
    )
    if base_res.status != "OK" or base_res.point_base_m is None or len(keypoints_xy_px) < 3:
        return base_res

    ont = load_workcell_ontology()
    lbl = (target_label or grounding_2d.target_label or "").strip()
    part_spec = ont.parts_by_id.get(lbl)
    gmode = part_spec.k3_geometry_mode if part_spec is not None else "origin_and_lr_axis"

    arr = np.asarray(depth_mm)
    k = np.asarray(k_3x3, dtype=np.float64).reshape(3, 3)
    t_bc = np.asarray(t_base_cam, dtype=np.float64).reshape(4, 4)

    kp0_base = np.asarray(base_res.point_base_m, dtype=np.float64).reshape(3)
    aux_pts_base: list[np.ndarray | None] = []
    for idx in (1, 2):
        u_i, v_i = float(keypoints_xy_px[idx][0]), float(keypoints_xy_px[idx][1])
        z_i = sample_foreground_quantile_depth_m(
            arr,
            u_i,
            v_i,
            patch_radius_px=patch_radius_px,
            quantile=foreground_quantile,
        )
        if z_i is None and base_res.depth_source == "white_paper_svd_plane" and base_res.sampled_depth_m is not None:
            z_i = float(base_res.sampled_depth_m)
        if z_i is None:
            aux_pts_base.append(None)
        else:
            p_cam_i = backproject_pixel_to_camera_m(u_i, v_i, z_i, k)
            p_base_i = (t_bc @ np.array([p_cam_i[0], p_cam_i[1], p_cam_i[2], 1.0], dtype=np.float64))[:3]
            aux_pts_base.append(p_base_i)

    normal_vec = (
        np.asarray(approach_normal_base, dtype=np.float64).reshape(3)
        if approach_normal_base is not None
        else t_bc[:3, 2]
    )
    t_base_part = build_part_se3_from_k3_and_normal(
        kp0_base,
        aux_pts_base[0],
        aux_pts_base[1],
        approach_normal_base=normal_vec,
        k3_geometry_mode=gmode,
    )
    k3_tuple: tuple[tuple[float, float, float] | None, ...] = (
        (float(kp0_base[0]), float(kp0_base[1]), float(kp0_base[2])),
        (float(aux_pts_base[0][0]), float(aux_pts_base[0][1]), float(aux_pts_base[0][2])) if aux_pts_base[0] is not None else None,
        (float(aux_pts_base[1][0]), float(aux_pts_base[1][1]), float(aux_pts_base[1][2])) if aux_pts_base[1] is not None else None,
    )
    return replace(
        base_res,
        k3_points_base_m=k3_tuple,
        part_frame_base_se3=t_base_part,
        k3_geometry_mode=gmode,
    )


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
