"""1-Frame Click -> Multi-View 3D `K=3` Auto-Projector + `SAM 2` Point-Prompt & Preview Generator (ADR-003 Tool #2).

Workflow (Agenda 2):
1. Operator clicks `K=3` manipulation points `[(u0, v0), (u1, v1), (u2, v2)]` ONCE on a single reference frame
   (offline on PC; zero field robot waiting; re-runnable anytime if misclicked).
2. Deprojects the 3 points using the reference frame's 16-bit depth + `T_base_link6 @ T_link6_cam_optical`
   into canonical Base-frame 3D coordinates (`landmarks_3d.json`).
3. Projects those 3D points across ALL multi-angle sweep frames with Depth Z-Buffer occlusion check
   (`v=2` visible, `v=1` occluded behind cover/wall, `v=0` outside image).
4. Feeds projected visible 2D points into `SAM 2` Point-Prompt callback (or built-in 3D depth-surface region
   extractor when running without GPU weights) + `verify_mask_depth_plane` validation, writes 14-column
   YOLO-Pose labels (`fliplr=0.0`), and renders human QA overlay images (`preview/*.png`).
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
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
from modules.training.vision_distill.auto_labeler.distill_ensemble import verify_mask_depth_plane
from modules.training.vision_distill.keypoint_merger.merge_keypoints import merge_box_and_k3_keypoints

Sam2PointPromptFn = Callable[[np.ndarray, list[tuple[float, float]]], np.ndarray]

KP_COLORS_RGB: tuple[tuple[int, int, int], ...] = (
    (245, 55, 55),   # kp0: Red (primary center / grasp point)
    (45, 225, 95),   # kp1: Green (left rail / corner)
    (65, 145, 250),  # kp2: Blue (right rail / corner)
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


def _estimate_bbox_from_points_and_depth(
    rgb_u8: np.ndarray,
    depth_mm: np.ndarray | None,
    projected_k3: Sequence[tuple[float, float, int, float]],
    sam2_fn: Sam2PointPromptFn | None = None,
    margin_px: int = 24,
) -> tuple[tuple[float, float, float, float], bool]:
    """Obtain object BBox `[x1, y1, x2, y2]` via `SAM 2` positive point prompts or 3D depth-surface fallback."""
    h, w = rgb_u8.shape[:2]
    vis_pts = [(u, v) for (u, v, vis, _) in projected_k3 if vis == 2]
    in_frame_pts = [(u, v, z) for (u, v, vis, z) in projected_k3 if vis > 0]
    if not in_frame_pts:
        return (0.0, 0.0, 0.0, 0.0), False

    if sam2_fn is not None and vis_pts:
        mask = np.asarray(sam2_fn(rgb_u8, vis_pts), dtype=bool)
        if mask.shape[:2] == (h, w) and np.any(mask):
            ys, xs = np.where(mask)
            x1, y1, x2, y2 = float(np.min(xs)), float(np.min(ys)), float(np.max(xs)), float(np.max(ys))
            depth_ok = True
            if depth_mm is not None:
                depth_ok, _ = verify_mask_depth_plane(depth_mm[mask].astype(np.float64) / 1000.0)
            return (x1, y1, x2, y2), depth_ok

    # Built-in 3D Depth-Consistent Surface Region fallback around projected keypoints
    us = [p[0] for p in in_frame_pts]
    vs = [p[1] for p in in_frame_pts]
    zs_mm = [p[2] * 1000.0 for p in in_frame_pts]
    x1_seed = max(0, int(round(min(us))) - margin_px * 2)
    x2_seed = min(w - 1, int(round(max(us))) + margin_px * 2)
    y1_seed = max(0, int(round(min(vs))) - margin_px * 2)
    y2_seed = min(h - 1, int(round(max(vs))) + margin_px * 2)

    if depth_mm is not None and x2_seed > x1_seed and y2_seed > y1_seed:
        roi_d = depth_mm[y1_seed : y2_seed + 1, x1_seed : x2_seed + 1].astype(np.float64)
        ref_z_mm = float(np.median(zs_mm))
        inliers = np.abs(roi_d - ref_z_mm) <= 28.0
        if np.count_nonzero(inliers) >= 16:
            iy, ix = np.where(inliers)
            bx1 = float(max(0, x1_seed + int(np.min(ix)) - 4))
            by1 = float(max(0, y1_seed + int(np.min(iy)) - 4))
            bx2 = float(min(w - 1, x1_seed + int(np.max(ix)) + 4))
            by2 = float(min(h - 1, y1_seed + int(np.max(iy)) + 4))
            depth_ok, _ = verify_mask_depth_plane(roi_d[inliers] / 1000.0)
            return (bx1, by1, bx2, by2), depth_ok

    bx1 = float(max(0.0, min(us) - margin_px))
    by1 = float(max(0.0, min(vs) - margin_px))
    bx2 = float(min(float(w - 1), max(us) + margin_px))
    by2 = float(min(float(h - 1), max(vs) + margin_px))
    return (bx1, by1, bx2, by2), True


def render_qa_preview_overlay(
    rgb_u8: np.ndarray,
    bbox_xyxy: tuple[float, float, float, float],
    projected_k3: Sequence[tuple[float, float, int, float]],
) -> np.ndarray:
    """Draw BBox + color-coded `K=3` keypoints (`v=2` solid crosshair, `v=1` hollow occlusion box) in pure NumPy."""
    canvas = rgb_u8.copy()
    h, w = canvas.shape[:2]
    x1, y1, x2, y2 = [int(round(v)) for v in bbox_xyxy]
    if x2 > x1 and y2 > y1:
        x1c, x2c = max(0, min(w - 1, x1)), max(0, min(w - 1, x2))
        y1c, y2c = max(0, min(h - 1, y1)), max(0, min(h - 1, y2))
        box_col = np.array([60, 235, 130], dtype=np.uint8)
        canvas[y1c : min(h, y1c + 2), x1c : x2c + 1] = box_col
        canvas[max(0, y2c - 1) : y2c + 1, x1c : x2c + 1] = box_col
        canvas[y1c : y2c + 1, x1c : min(w, x1c + 2)] = box_col
        canvas[y1c : y2c + 1, max(0, x2c - 1) : x2c + 1] = box_col

    for idx, (u, v, vis, _) in enumerate(projected_k3[:3]):
        if vis == 0:
            continue
        ui, vi = int(round(u)), int(round(v))
        if not (0 <= ui < w and 0 <= vi < h):
            continue
        col = np.array(KP_COLORS_RGB[idx], dtype=np.uint8)
        if vis == 2:
            # Solid crosshair for visible keypoint
            canvas[max(0, vi - 1) : min(h, vi + 2), max(0, ui - 6) : min(w, ui + 7)] = col
            canvas[max(0, vi - 6) : min(h, vi + 7), max(0, ui - 1) : min(w, ui + 2)] = col
        elif vis == 1:
            # Hollow 9x9 square indicating Depth Z-Buffer detected occlusion
            x0, x1p = max(0, ui - 4), min(w - 1, ui + 4)
            y0, y1p = max(0, vi - 4), min(h - 1, vi + 4)
            canvas[y0, x0 : x1p + 1] = col
            canvas[y1p, x0 : x1p + 1] = col
            canvas[y0 : y1p + 1, x0] = col
            canvas[y0 : y1p + 1, x1p] = col
    return canvas


def auto_label_clip_from_single_frame_k3(
    clip_dir: Path,
    *,
    class_id: int,
    class_name: str,
    clicked_k3_uv_px: Sequence[Sequence[float]] | None = None,
    landmarks_base_m: Sequence[Sequence[float]] | None = None,
    ref_frame_stem: str | None = None,
    out_yolo_dir: Path | None = None,
    sam2_fn: Sam2PointPromptFn | None = None,
    occlusion_margin_m: float = 0.015,
) -> dict[str, Any]:
    """Propagate 1-frame `K=3` click across all frames of a robot sweep clip and emit YOLO-Pose + QA Previews."""
    clip_dir = Path(clip_dir).resolve()
    cam_info = json.loads((clip_dir / "camera_info.json").read_text(encoding="utf-8"))
    intr = PinholeIntrinsics.from_dict(cam_info)
    t_link6_cam = _extract_extrinsic_se3(cam_info)

    pose_by_stem: dict[str, np.ndarray] = {}
    for line in (clip_dir / "poses.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        stem = Path(str(obj["frame_id"])).stem
        pose_by_stem[stem] = _extract_link6_se3(obj)

    rgb_files = sorted((clip_dir / "rgb").glob("*.png"))
    if not rgb_files:
        raise FileNotFoundError(f"No RGB PNG frames found under {clip_dir / 'rgb'}")

    if landmarks_base_m is not None:
        pts_base = np.asarray(landmarks_base_m, dtype=np.float64).reshape(3, 3)
    else:
        if clicked_k3_uv_px is None or len(clicked_k3_uv_px) != 3:
            raise ValueError("Provide either `clicked_k3_uv_px` (3 [u, v] pixels) or `landmarks_base_m` (3 [x,y,z]).")
        ref_stem = ref_frame_stem or rgb_files[0].stem
        ref_depth = read_depth16_png(clip_dir / "depth_mm" / f"{ref_stem}.png")
        t_base_cam_ref = compose_camera_optical_se3_in_base(pose_by_stem[ref_stem], t_link6_cam)
        deprojected: list[np.ndarray] = []
        for u_px, v_px in clicked_k3_uv_px:
            z_m = sample_valid_depth_m(ref_depth, float(u_px), float(v_px), patch_radius_px=3)
            if z_m is None:
                raise ValueError(f"Invalid depth at clicked reference pixel ({u_px}, {v_px}) in {ref_stem}.png")
            deprojected.append(deproject_pixel_to_base_m(float(u_px), float(v_px), z_m, intr, t_base_cam_ref))
        pts_base = np.stack(deprojected, axis=0)

    landmarks_path = clip_dir / "landmarks_3d.json"
    landmarks_path.write_text(
        json.dumps(
            {
                "class_id": int(class_id),
                "class_name": class_name,
                "landmarks_base_m": pts_base.round(6).tolist(),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    target_root = Path(out_yolo_dir) if out_yolo_dir is not None else clip_dir
    labels_dir = target_root / "labels"
    preview_dir = target_root / "preview"
    labels_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    labeled_count = occluded_kp_count = skipped_frames = 0
    for rgb_fp in rgb_files:
        stem = rgb_fp.stem
        if stem not in pose_by_stem:
            skipped_frames += 1
            continue
        rgb = read_rgb8_png(rgb_fp)
        depth_fp = clip_dir / "depth_mm" / f"{stem}.png"
        depth_mm = read_depth16_png(depth_fp) if depth_fp.is_file() else None
        t_base_cam = compose_camera_optical_se3_in_base(pose_by_stem[stem], t_link6_cam)

        proj = project_base_points_with_zbuffer(
            pts_base,
            intr,
            t_base_cam,
            depth_mm=depth_mm,
            occlusion_margin_m=occlusion_margin_m,
        )
        if all(p[2] == 0 for p in proj):
            skipped_frames += 1
            continue

        occluded_kp_count += sum(1 for p in proj if p[2] == 1)
        bbox_xyxy, _ = _estimate_bbox_from_points_and_depth(rgb, depth_mm, proj, sam2_fn=sam2_fn)
        kps_xyv = [
            (
                float(np.clip(u, 0.0, intr.width - 1.0)) if vis > 0 else 0.0,
                float(np.clip(v, 0.0, intr.height - 1.0)) if vis > 0 else 0.0,
                int(vis),
            )
            for (u, v, vis, _) in proj
        ]
        ann = merge_box_and_k3_keypoints(
            class_id=class_id,
            bbox_xyxy_px=bbox_xyxy,
            keypoints_xyv_px=kps_xyv,
            image_wh=(intr.width, intr.height),
        )
        (labels_dir / f"{stem}.txt").write_text(ann.to_yolo_pose_line() + "\n", encoding="utf-8")

        overlay = render_qa_preview_overlay(rgb, bbox_xyxy, proj)
        write_rgb8_png(preview_dir / f"{stem}_preview.png", overlay)
        labeled_count += 1

    return {
        "clip_dir": str(clip_dir),
        "class_id": int(class_id),
        "class_name": class_name,
        "landmarks_base_m": pts_base.round(6).tolist(),
        "labeled_frames": labeled_count,
        "occluded_keypoint_instances": occluded_kp_count,
        "skipped_frames": skipped_frames,
        "labels_dir": str(labels_dir),
        "preview_dir": str(preview_dir),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="1-Frame K=3 Click -> Multi-View 3D Auto-Labeler + Preview Builder.")
    parser.add_argument("--clip-dir", type=Path, required=True, help="Extracted sweep clip directory")
    parser.add_argument("--class-id", type=int, required=True)
    parser.add_argument("--class-name", type=str, required=True)
    parser.add_argument("--ref-frame", type=str, default=None, help="Reference frame stem (default: frame_0000)")
    parser.add_argument(
        "--k3-uv",
        type=float,
        nargs=6,
        metavar=("U0", "V0", "U1", "V1", "U2", "V2"),
        help="3 clicked pixel coordinates on the reference frame",
    )
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    uvs = None
    if args.k3_uv is not None:
        uvs = [(args.k3_uv[0], args.k3_uv[1]), (args.k3_uv[2], args.k3_uv[3]), (args.k3_uv[4], args.k3_uv[5])]
    else:
        saved = args.clip_dir / "landmarks_3d.json"
        if not saved.is_file():
            raise SystemExit("Provide --k3-uv U0 V0 U1 V1 U2 V2 or an existing landmarks_3d.json in --clip-dir.")
        doc = json.loads(saved.read_text(encoding="utf-8"))
        summary = auto_label_clip_from_single_frame_k3(
            args.clip_dir,
            class_id=args.class_id,
            class_name=args.class_name,
            landmarks_base_m=doc["landmarks_base_m"],
            out_yolo_dir=args.out_dir,
        )
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    summary = auto_label_clip_from_single_frame_k3(
        args.clip_dir,
        class_id=args.class_id,
        class_name=args.class_name,
        clicked_k3_uv_px=uvs,
        ref_frame_stem=args.ref_frame,
        out_yolo_dir=args.out_dir,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
