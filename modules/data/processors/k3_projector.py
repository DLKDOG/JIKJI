"""Pure-Data 1-Frame `K=3` Click -> Multi-View 3D Auto-Projector & Preview Renderer (`modules.data` orthogonal).

Uses ONLY `modules.common` (`PinholeIntrinsics`, `project_base_points_with_zbuffer`, `io_png`) so
`Data Collection Console (:8091)` inside `modules/data/console/` executes sub-100ms interactive
3D keypoint projection & QA preview generation with zero sibling imports (`[Boundary 3]` compliant).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence
import numpy as np

from modules.common.io_png import read_depth16_png, read_rgb8_png, write_rgb8_png
from modules.common.math3d import (
    PinholeIntrinsics,
    compose_camera_optical_se3_in_base,
    deproject_pixel_to_base_m,
    pose_zyz_to_se3,
    project_base_points_with_zbuffer,
    quat_wxyz_to_matrix,
    sample_valid_depth_m,
)

KP_COLORS_RGB: tuple[tuple[int, int, int], ...] = (
    (245, 55, 55),   # kp0: Red (Origin / CoM)
    (45, 225, 95),   # kp1: Green (Left / Ref 1)
    (65, 145, 250),  # kp2: Blue (Right / Ref 2)
)


def _extract_link6_se3(rec: dict[str, Any]) -> np.ndarray:
    if "T_base_link6" in rec:
        return np.asarray(rec["T_base_link6"], dtype=np.float64).reshape(4, 4)
    if "T_base_flange" in rec:
        return np.asarray(rec["T_base_flange"], dtype=np.float64).reshape(4, 4)
    if "link6_pose_m_zyz_deg" in rec:
        return pose_zyz_to_se3(rec["link6_pose_m_zyz_deg"])
    if "link6_pos_m" in rec and "link6_quat_wxyz" in rec:
        t = np.eye(4, dtype=np.float64)
        t[:3, :3] = quat_wxyz_to_matrix(rec["link6_quat_wxyz"])
        t[:3, 3] = [float(v) for v in rec["link6_pos_m"][:3]]
        return t
    raise KeyError("Pose record missing T_base_link6 / T_base_flange / link6_pose_m_zyz_deg")


def _extract_extrinsic_se3(cam_info: dict[str, Any]) -> np.ndarray:
    if "T_link6_cam_optical" in cam_info:
        return np.asarray(cam_info["T_link6_cam_optical"], dtype=np.float64).reshape(4, 4)
    if "T_tool0_cam" in cam_info:
        return np.asarray(cam_info["T_tool0_cam"], dtype=np.float64).reshape(4, 4)
    return np.eye(4, dtype=np.float64)


def _connected_mask_around_seeds(
    mask_2d: np.ndarray,
    seeds_rc: Sequence[tuple[int, int]],
    seed_radius: int = 4,
) -> np.ndarray:
    """Pure NumPy/BFS 8-connected component extraction on downsampled (~320x180) 3D object mask."""
    gh, gw = mask_2d.shape
    visited = np.zeros_like(mask_2d, dtype=bool)
    queue: list[tuple[int, int]] = []
    for sr, sc in seeds_rc:
        for dr in range(-seed_radius, seed_radius + 1):
            for dc in range(-seed_radius, seed_radius + 1):
                rr, cc = sr + dr, sc + dc
                if 0 <= rr < gh and 0 <= cc < gw and mask_2d[rr, cc] and not visited[rr, cc]:
                    visited[rr, cc] = True
                    queue.append((rr, cc))
    head = 0
    while head < len(queue):
        r, c = queue[head]
        head += 1
        for nr in (r - 1, r, r + 1):
            if nr < 0 or nr >= gh:
                continue
            for nc in (c - 1, c, c + 1):
                if 0 <= nc < gw and mask_2d[nr, nc] and not visited[nr, nc]:
                    visited[nr, nc] = True
                    queue.append((nr, nc))
    return visited


def _depth_surface_bbox(
    img_hw: tuple[int, int],
    depth_mm: np.ndarray | None,
    proj_k3: Sequence[tuple[float, float, int, float]],
    margin_px: int = 24,
    *,
    intr: PinholeIntrinsics | None = None,
    t_base_cam: np.ndarray | None = None,
    pts_base: np.ndarray | None = None,
) -> tuple[float, float, float, float]:
    h, w = img_hw
    in_frame = [(u, v, z) for (u, v, vis, z) in proj_k3 if vis > 0]
    if not in_frame:
        return (0.0, 0.0, 0.0, 0.0)
    us = [p[0] for p in in_frame]
    vs = [p[1] for p in in_frame]
    zs_mm = [p[2] * 1000.0 for p in in_frame]

    # 1. Full 3D Base-elevation connected object segmentation (handles oblique tilted D405 cameras cleanly!)
    if depth_mm is not None and intr is not None and t_base_cam is not None and pts_base is not None:
        step = 4
        d_sub = depth_mm[::step, ::step].astype(np.float64) * 0.001
        valid = (d_sub >= 0.04) & (d_sub <= 2.00)
        if np.count_nonzero(valid) >= 64:
            gh, gw = d_sub.shape
            vv, uu = np.mgrid[0:gh, 0:gw]
            u_px = uu.astype(np.float64) * step
            v_px = vv.astype(np.float64) * step
            x_c = ((u_px - intr.cx) / intr.fx) * d_sub
            y_c = ((v_px - intr.cy) / intr.fy) * d_sub
            r_bc = t_base_cam[:3, :3]
            p_bc = t_base_cam[:3, 3]
            xb = r_bc[0, 0] * x_c + r_bc[0, 1] * y_c + r_bc[0, 2] * d_sub + p_bc[0]
            yb = r_bc[1, 0] * x_c + r_bc[1, 1] * y_c + r_bc[1, 2] * d_sub + p_bc[1]
            zb = r_bc[2, 0] * x_c + r_bc[2, 1] * y_c + r_bc[2, 2] * d_sub + p_bc[2]

            # Distance in Base XY to the segment spanning the two farthest keypoints
            best_pair = (0, min(1, len(pts_base) - 1))
            best_len = 0.0
            for ia in range(len(pts_base)):
                for ib in range(ia + 1, len(pts_base)):
                    d_ab = float(np.hypot(pts_base[ia, 0] - pts_base[ib, 0], pts_base[ia, 1] - pts_base[ib, 1]))
                    if d_ab > best_len:
                        best_len = d_ab
                        best_pair = (ia, ib)
            ax, ay = float(pts_base[best_pair[0], 0]), float(pts_base[best_pair[0], 1])
            bx, by = float(pts_base[best_pair[1], 0]), float(pts_base[best_pair[1], 1])
            abx, aby = bx - ax, by - ay
            ab2 = max(abx * abx + aby * aby, 1e-6)
            t_seg = np.clip(((xb - ax) * abx + (yb - ay) * aby) / ab2, 0.0, 1.0)
            d_seg = np.hypot(xb - (ax + t_seg * abx), yb - (ay + t_seg * aby))

            kp_z_min = float(np.min(pts_base[:, 2]))
            kp_z_med = float(np.median(pts_base[:, 2]))
            # Detect immediate local support plane (table OR elevated riser top) within 65mm below keypoints
            support_ring = (
                valid
                & (d_seg >= 0.060)
                & (d_seg <= 0.165)
                & (zb >= kp_z_min - 0.065)
                & (zb <= kp_z_min - 0.006)
            )
            near_vicinity = valid & (d_seg <= 0.20) & (zb >= kp_z_min - 0.065)
            z_floor: float | None = None
            if np.count_nonzero(support_ring) >= 20:
                z_floor = float(np.percentile(zb[support_ring], 30))
            elif np.count_nonzero(near_vicinity) >= 40:
                z_floor = float(np.percentile(zb[near_vicinity], 25))

            if z_floor is not None and (kp_z_med - z_floor) >= 0.010:
                elev_mask = (
                    valid
                    & (d_seg <= 0.115)
                    & (zb >= z_floor + 0.010)
                    & (zb <= float(np.max(pts_base[:, 2])) + 0.065)
                )
                seeds = [
                    (max(0, min(gh - 1, int(round(v / step)))), max(0, min(gw - 1, int(round(u / step)))))
                    for (u, v, _) in in_frame
                ]
                comp = _connected_mask_around_seeds(elev_mask, seeds, seed_radius=4)
                if np.count_nonzero(comp) >= 20:
                    cy_idx, cx_idx = np.where(comp)
                    return (
                        float(max(0, int(np.min(cx_idx)) * step - 6)),
                        float(max(0, int(np.min(cy_idx)) * step - 6)),
                        float(min(w - 1, int(np.max(cx_idx)) * step + 6)),
                        float(min(h - 1, int(np.max(cy_idx)) * step + 6)),
                    )

    x1s = max(0, int(round(min(us))) - margin_px * 2)
    x2s = min(w - 1, int(round(max(us))) + margin_px * 2)
    y1s = max(0, int(round(min(vs))) - margin_px * 2)
    y2s = min(h - 1, int(round(max(vs))) + margin_px * 2)

    if depth_mm is not None and x2s > x1s and y2s > y1s:
        roi = depth_mm[y1s : y2s + 1, x1s : x2s + 1].astype(np.float64)
        inliers = np.abs(roi - float(np.median(zs_mm))) <= 28.0
        if np.count_nonzero(inliers) >= 16:
            iy, ix = np.where(inliers)
            return (
                float(max(0, x1s + int(np.min(ix)) - 4)),
                float(max(0, y1s + int(np.min(iy)) - 4)),
                float(min(w - 1, x1s + int(np.max(ix)) + 4)),
                float(min(h - 1, y1s + int(np.max(iy)) + 4)),
            )

    return (
        float(max(0.0, min(us) - margin_px)),
        float(max(0.0, min(vs) - margin_px)),
        float(min(float(w - 1), max(us) + margin_px)),
        float(min(float(h - 1), max(vs) + margin_px)),
    )


def _format_yolo_pose_14col(
    class_id: int,
    bbox_xyxy: tuple[float, float, float, float],
    kps_xyv: Sequence[tuple[float, float, int]],
    img_wh: tuple[int, int],
) -> str:
    w, h = float(img_wh[0]), float(img_wh[1])
    x1, y1, x2, y2 = bbox_xyxy
    cx = ((x1 + x2) * 0.5) / w
    cy = ((y1 + y2) * 0.5) / h
    bw = max(0.0, (x2 - x1) / w)
    bh = max(0.0, (y2 - y1) / h)
    kp_str = " ".join(f"{(x / w):.6f} {(y / h):.6f} {int(vis)}" for (x, y, vis) in kps_xyv[:3])
    return f"{int(class_id)} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f} {kp_str}"


def _draw_preview_rgb(
    rgb_u8: np.ndarray,
    bbox_xyxy: tuple[float, float, float, float],
    proj_k3: Sequence[tuple[float, float, int, float]],
) -> np.ndarray:
    canvas = rgb_u8.copy()
    h, w = canvas.shape[:2]
    x1, y1, x2, y2 = [int(round(v)) for v in bbox_xyxy]
    if x2 > x1 and y2 > y1:
        x1c, x2c = max(0, min(w - 1, x1)), max(0, min(w - 1, x2))
        y1c, y2c = max(0, min(h - 1, y1)), max(0, min(h - 1, y2))
        bcol = np.array([60, 235, 130], dtype=np.uint8)
        canvas[y1c : min(h, y1c + 2), x1c : x2c + 1] = bcol
        canvas[max(0, y2c - 1) : y2c + 1, x1c : x2c + 1] = bcol
        canvas[y1c : y2c + 1, x1c : min(w, x1c + 2)] = bcol
        canvas[y1c : y2c + 1, max(0, x2c - 1) : x2c + 1] = bcol

    for idx, (u, v, vis, _) in enumerate(proj_k3[:3]):
        if vis == 0:
            continue
        ui, vi = int(round(u)), int(round(v))
        if not (0 <= ui < w and 0 <= vi < h):
            continue
        col = np.array(KP_COLORS_RGB[idx], dtype=np.uint8)
        if vis == 2:
            canvas[max(0, vi - 1) : min(h, vi + 2), max(0, ui - 7) : min(w, ui + 8)] = col
            canvas[max(0, vi - 7) : min(h, vi + 8), max(0, ui - 1) : min(w, ui + 2)] = col
        elif vis == 1:
            x0, x1p = max(0, ui - 5), min(w - 1, ui + 5)
            y0, y1p = max(0, vi - 5), min(h - 1, vi + 5)
            canvas[y0, x0 : x1p + 1] = col
            canvas[y1p, x0 : x1p + 1] = col
            canvas[y0 : y1p + 1, x0] = col
            canvas[y0 : y1p + 1, x1p] = col
    return canvas


def project_k3_clip_interactive(
    clip_dir: Path,
    *,
    class_id: int,
    class_name: str,
    clicked_k3_uv_px: Sequence[Sequence[float]],
    ref_frame_stem: str | None = None,
    occlusion_margin_m: float = 0.015,
) -> dict[str, Any]:
    """Deproject 3 clicked pixels on `ref_frame_stem` and project across all frames with Z-buffer occlusion & previews."""
    clip_dir = Path(clip_dir).resolve()
    if len(clicked_k3_uv_px) != 3:
        raise ValueError(f"Expected exactly 3 clicked keypoints, got {len(clicked_k3_uv_px)}")

    cam_info = json.loads((clip_dir / "camera_info.json").read_text(encoding="utf-8"))
    intr = PinholeIntrinsics.from_dict(cam_info)
    t_link6_cam = _extract_extrinsic_se3(cam_info)

    pose_by_stem: dict[str, np.ndarray] = {}
    for line in (clip_dir / "poses.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            obj = json.loads(line)
            pose_by_stem[Path(str(obj["frame_id"])).stem] = _extract_link6_se3(obj)

    rgb_files = sorted((clip_dir / "rgb").glob("*.png"))
    if not rgb_files:
        raise FileNotFoundError(f"No RGB PNG frames found in {clip_dir / 'rgb'}")

    ref_stem = ref_frame_stem or rgb_files[0].stem
    if ref_stem not in pose_by_stem:
        raise KeyError(f"Reference frame '{ref_stem}' has no entry in poses.jsonl")

    ref_depth_fp = clip_dir / "depth_mm" / f"{ref_stem}.png"
    if not ref_depth_fp.is_file():
        raise FileNotFoundError(f"Missing 16-bit depth PNG for reference frame: {ref_depth_fp}")
    ref_depth = read_depth16_png(ref_depth_fp)
    t_base_cam_ref = compose_camera_optical_se3_in_base(pose_by_stem[ref_stem], t_link6_cam)

    pts_base_list: list[np.ndarray] = []
    for u_px, v_px in clicked_k3_uv_px:
        z_m = sample_valid_depth_m(ref_depth, float(u_px), float(v_px), patch_radius_px=4)
        if z_m is None:
            raise ValueError(f"Invalid depth (0 mm) around clicked pixel ({u_px:.1f}, {v_px:.1f}) on {ref_stem}")
        pts_base_list.append(deproject_pixel_to_base_m(float(u_px), float(v_px), z_m, intr, t_base_cam_ref))
    pts_base = np.stack(pts_base_list, axis=0)

    (clip_dir / "landmarks_3d.json").write_text(
        json.dumps(
            {
                "class_id": int(class_id),
                "class_name": class_name,
                "ref_frame_stem": ref_stem,
                "clicked_k3_uv_px": [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in clicked_k3_uv_px],
                "landmarks_base_m": pts_base.round(6).tolist(),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    labels_dir = clip_dir / "labels"
    preview_dir = clip_dir / "preview"
    labels_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    labeled = occluded_instances = 0
    preview_files: list[str] = []
    for rgb_fp in rgb_files:
        stem = rgb_fp.stem
        if stem not in pose_by_stem:
            continue
        rgb = read_rgb8_png(rgb_fp)
        d_fp = clip_dir / "depth_mm" / f"{stem}.png"
        depth_mm = read_depth16_png(d_fp) if d_fp.is_file() else None
        t_base_cam = compose_camera_optical_se3_in_base(pose_by_stem[stem], t_link6_cam)

        proj = project_base_points_with_zbuffer(
            pts_base,
            intr,
            t_base_cam,
            depth_mm=depth_mm,
            occlusion_margin_m=occlusion_margin_m,
        )
        if all(p[2] == 0 for p in proj):
            continue

        occluded_instances += sum(1 for p in proj if p[2] == 1)
        bbox = _depth_surface_bbox(
            (intr.height, intr.width),
            depth_mm,
            proj,
            intr=intr,
            t_base_cam=t_base_cam,
            pts_base=pts_base,
        )
        kps_xyv = [
            (
                float(np.clip(u, 0.0, intr.width - 1.0)) if vis > 0 else 0.0,
                float(np.clip(v, 0.0, intr.height - 1.0)) if vis > 0 else 0.0,
                int(vis),
            )
            for (u, v, vis, _) in proj
        ]
        line_str = _format_yolo_pose_14col(class_id, bbox, kps_xyv, (intr.width, intr.height))
        (labels_dir / f"{stem}.txt").write_text(line_str + "\n", encoding="utf-8")

        prev_name = f"{stem}_preview.png"
        write_rgb8_png(preview_dir / prev_name, _draw_preview_rgb(rgb, bbox, proj))
        preview_files.append(prev_name)
        labeled += 1

    return {
        "ok": True,
        "clip_dir": str(clip_dir),
        "class_id": int(class_id),
        "class_name": class_name,
        "ref_frame_stem": ref_stem,
        "landmarks_base_m": pts_base.round(6).tolist(),
        "labeled_frames": labeled,
        "occluded_keypoint_instances": occluded_instances,
        "preview_files": preview_files,
    }
