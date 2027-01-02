"""1-Frame Click -> Multi-View 3D `K=3` Auto-Projector + `SAM 3` Point-Prompt & Preview Generator (`ADR-009`).

Workflow:
1. Operator clicks `K=3` part-intrinsic landmarks `[(u0, v0), (u1, v1), (u2, v2)]` ONCE on a single reference frame
   (offline on PC; zero field robot waiting; re-runnable anytime if misclicked).
2. Deprojects the 3 points using the reference frame's 16-bit depth + `T_base_link6 @ T_link6_cam_optical`
   into canonical Base-frame 3D coordinates (`landmarks_3d.json`), supporting multi-instance composite scenes.
3. Projects those 3D points across ALL multi-angle sweep frames (and optional twin `D405 <-> D455f` clip) with
   Depth Z-Buffer occlusion check (`v=2` visible, `v=1` occluded behind cover/wall, `v=0` outside image).
4. Feeds projected visible 2D points into optional `SAM 3` (`facebook/sam3`) refiner (or built-in 3D depth-surface
   region extractor when offline) + `verify_mask_depth_plane` validation, writes 14-column YOLO-Pose labels
   (`fliplr=0.0, flipud=0.0`), and renders human QA overlay images (`preview/*.png`).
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
from modules.training.vision_distill.auto_labeler.distill_ensemble import Sam3ConceptRefiner, verify_mask_depth_plane
from modules.training.vision_distill.keypoint_merger.merge_keypoints import merge_box_and_k3_keypoints

SamPointPromptFn = Callable[[np.ndarray, list[tuple[float, float]]], np.ndarray]
# Backward-compatible alias
Sam2PointPromptFn = SamPointPromptFn

KP_COLORS_RGB: tuple[tuple[int, int, int], ...] = (
    (245, 55, 55),   # kp0: Red (part-intrinsic origin)
    (45, 225, 95),   # kp1: Green (physical frontal left / LCD top-left)
    (65, 145, 250),  # kp2: Blue (physical frontal right / LCD bottom-right)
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


def _find_twin_clip_dir(clip_dir: Path) -> Path | None:
    p = Path(clip_dir).resolve()
    if p.name.endswith("_d405"):
        cand = p.parent / f"{p.name[:-5]}_d455f"
        return cand if cand.is_dir() else None
    if p.name.endswith("_d455f"):
        cand = p.parent / f"{p.name[:-6]}_d405"
        return cand if cand.is_dir() else None
    return None


def _infer_camera_id(clip_dir: Path, cam_info: dict[str, Any]) -> str:
    short_id = str(cam_info.get("short_id") or cam_info.get("camera_id") or "")
    if short_id:
        return short_id
    return "d455f" if clip_dir.name.endswith("_d455f") else "d405"


def _upsert_yolo_pose_line(label_fp: Path, class_id: int, line_str: str, *, append_instance: bool) -> None:
    if not append_instance or not label_fp.is_file():
        label_fp.write_text(line_str + "\n", encoding="utf-8")
        return
    existing = [ln.strip() for ln in label_fp.read_text(encoding="utf-8").splitlines() if ln.strip()]
    prefix = f"{int(class_id)} "
    kept = [ln for ln in existing if not ln.startswith(prefix)]
    kept.append(line_str)
    label_fp.write_text("\n".join(kept) + "\n", encoding="utf-8")


def _estimate_bbox_from_points_and_depth(
    rgb_u8: np.ndarray,
    depth_mm: np.ndarray | None,
    projected_k3: Sequence[tuple[float, float, int, float]],
    sam2_fn: SamPointPromptFn | None = None,
    *,
    sam3_refiner: Sam3ConceptRefiner | None = None,
    class_id: int | None = None,
    camera_id: str = "d405",
    margin_px: int = 24,
) -> tuple[tuple[float, float, float, float], bool]:
    """Obtain object BBox `[x1, y1, x2, y2]` via `SAM 3` / callback mask or 3D depth-surface fallback."""
    h, w = rgb_u8.shape[:2]
    vis_pts = [(u, v) for (u, v, vis, _) in projected_k3 if vis == 2]
    in_frame_pts = [(u, v, z) for (u, v, vis, z) in projected_k3 if vis > 0]
    if not in_frame_pts:
        return (0.0, 0.0, 0.0, 0.0), False

    mask_cand: np.ndarray | None = None
    if sam2_fn is not None and vis_pts:
        mask_cand = np.asarray(sam2_fn(rgb_u8, vis_pts), dtype=bool)
    elif sam3_refiner is not None and vis_pts:
        raw_mask = sam3_refiner.refine_mask_from_k3_seed(
            rgb_u8,
            vis_pts,
            class_id=class_id,
            camera_id=camera_id,
        )
        if raw_mask is not None:
            mask_cand = np.asarray(raw_mask, dtype=bool)

    if mask_cand is not None and mask_cand.shape[:2] == (h, w) and np.any(mask_cand):
        ys, xs = np.where(mask_cand)
        x1, y1, x2, y2 = float(np.min(xs)), float(np.min(ys)), float(np.max(xs)), float(np.max(ys))
        depth_ok = True
        if depth_mm is not None:
            depth_ok, _ = verify_mask_depth_plane(depth_mm[mask_cand].astype(np.float64) / 1000.0)
        if depth_ok:
            return (x1, y1, x2, y2), True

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
            canvas[max(0, vi - 1) : min(h, vi + 2), max(0, ui - 6) : min(w, ui + 7)] = col
            canvas[max(0, vi - 6) : min(h, vi + 7), max(0, ui - 1) : min(w, ui + 2)] = col
        elif vis == 1:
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
    sam2_fn: SamPointPromptFn | None = None,
    use_sam3: bool = False,
    sam3_refiner: Sam3ConceptRefiner | None = None,
    append_instance: bool = False,
    auto_propagate_twin: bool = False,
    occlusion_margin_m: float = 0.015,
) -> dict[str, Any]:
    """Propagate 1-frame `K=3` click across all frames of a robot sweep clip and emit YOLO-Pose + QA Previews."""
    clip_dir = Path(clip_dir).resolve()
    cam_info = json.loads((clip_dir / "camera_info.json").read_text(encoding="utf-8"))
    intr = PinholeIntrinsics.from_dict(cam_info)
    t_link6_cam = _extract_extrinsic_se3(cam_info)
    camera_id = _infer_camera_id(clip_dir, cam_info)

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
        resolved_ref_stem = ref_frame_stem or "propagated_3d"
    else:
        if clicked_k3_uv_px is None or len(clicked_k3_uv_px) != 3:
            raise ValueError("Provide either `clicked_k3_uv_px` (3 [u, v] pixels) or `landmarks_base_m` (3 [x,y,z]).")
        resolved_ref_stem = ref_frame_stem or rgb_files[0].stem
        ref_depth = read_depth16_png(clip_dir / "depth_mm" / f"{resolved_ref_stem}.png")
        t_base_cam_ref = compose_camera_optical_se3_in_base(pose_by_stem[resolved_ref_stem], t_link6_cam)
        deprojected: list[np.ndarray] = []
        for u_px, v_px in clicked_k3_uv_px:
            z_m = sample_valid_depth_m(ref_depth, float(u_px), float(v_px), patch_radius_px=3)
            if z_m is None:
                raise ValueError(f"Invalid depth at clicked reference pixel ({u_px}, {v_px}) in {resolved_ref_stem}.png")
            deprojected.append(deproject_pixel_to_base_m(float(u_px), float(v_px), z_m, intr, t_base_cam_ref))
        pts_base = np.stack(deprojected, axis=0)

    landmarks_path = clip_dir / "landmarks_3d.json"
    instances: list[dict[str, Any]] = []
    if append_instance and landmarks_path.is_file():
        prev_doc = json.loads(landmarks_path.read_text(encoding="utf-8"))
        prev_insts = prev_doc.get("instances") or [
            {
                "class_id": prev_doc["class_id"],
                "class_name": prev_doc["class_name"],
                "landmarks_base_m": prev_doc["landmarks_base_m"],
            }
        ]
        instances = [inst for inst in prev_insts if int(inst["class_id"]) != int(class_id)]

    curr_entry = {
        "class_id": int(class_id),
        "class_name": class_name,
        "ref_frame_stem": resolved_ref_stem,
        "landmarks_base_m": pts_base.round(6).tolist(),
    }
    instances.append(curr_entry)
    landmarks_path.write_text(
        json.dumps({**curr_entry, "instances": instances}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    active_sam3 = sam3_refiner if sam3_refiner is not None else (Sam3ConceptRefiner() if use_sam3 else None)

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
        bbox_xyxy, _ = _estimate_bbox_from_points_and_depth(
            rgb,
            depth_mm,
            proj,
            sam2_fn=sam2_fn,
            sam3_refiner=active_sam3,
            class_id=class_id,
            camera_id=camera_id,
        )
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
        _upsert_yolo_pose_line(labels_dir / f"{stem}.txt", class_id, ann.to_yolo_pose_line(), append_instance=append_instance)

        prev_fp = preview_dir / f"{stem}_preview.png"
        base_canvas = read_rgb8_png(prev_fp) if (append_instance and prev_fp.is_file()) else rgb
        overlay = render_qa_preview_overlay(base_canvas, bbox_xyxy, proj)
        write_rgb8_png(prev_fp, overlay)
        labeled_count += 1

    twin_summary: dict[str, Any] | None = None
    if auto_propagate_twin and out_yolo_dir is None:
        twin_dir = _find_twin_clip_dir(clip_dir)
        if twin_dir is not None and (twin_dir / "camera_info.json").is_file() and (twin_dir / "poses.jsonl").is_file():
            twin_summary = auto_label_clip_from_single_frame_k3(
                twin_dir,
                class_id=class_id,
                class_name=class_name,
                landmarks_base_m=pts_base,
                ref_frame_stem=f"twin_from_{clip_dir.name}",
                sam2_fn=sam2_fn,
                sam3_refiner=active_sam3,
                append_instance=append_instance,
                auto_propagate_twin=False,
                occlusion_margin_m=occlusion_margin_m,
            )

    return {
        "clip_dir": str(clip_dir),
        "class_id": int(class_id),
        "class_name": class_name,
        "landmarks_base_m": pts_base.round(6).tolist(),
        "instance_count_in_clip": len(instances),
        "labeled_frames": labeled_count,
        "occluded_keypoint_instances": occluded_kp_count,
        "skipped_frames": skipped_frames,
        "labels_dir": str(labels_dir),
        "preview_dir": str(preview_dir),
        "twin_propagation": twin_summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="1-Frame K=3 Click -> Multi-View 3D Auto-Labeler + SAM 3 Refiner.")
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
    parser.add_argument("--use-sam3", action="store_true", help="Refine BBox via facebook/sam3 + 16-bit depth gate")
    parser.add_argument("--append-instance", action="store_true", help="Preserve other classes in composite scenes")
    parser.add_argument("--propagate-twin", action="store_true", help="Propagate 3D K=3 points to twin D405/D455f clip")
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
            use_sam3=args.use_sam3,
            append_instance=args.append_instance,
            auto_propagate_twin=args.propagate_twin,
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
        use_sam3=args.use_sam3,
        append_instance=args.append_instance,
        auto_propagate_twin=args.propagate_twin,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
