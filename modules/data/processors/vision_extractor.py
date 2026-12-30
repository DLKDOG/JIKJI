"""RGB-D Sweep Keyframe Extractor & Raw Session Processor (ADR-003 Tool #1).

Ingests `robo_pendant` / `JIKJI` Raw Capture Session folders (`session_meta.json`, `poses.jsonl`,
`cameras/<cam_id>/{camera_info.json, rgb/*.png, depth_mm/*.png}`), filters blur/invalid-depth/duplicate
frames, and exports deterministic clip-level `train(80%) / val(10%) / test(10%)` splits into
`$JIKJI_DATA_ROOT/02_training_ready/01_extracted_vision_frames/`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from typing import Any, Iterable, Sequence
import numpy as np

from modules.common.contracts import parse_raw_capture_session_manifest
from modules.common.io_png import read_depth16_png, read_rgb8_png
from modules.common.math3d import pose_zyz_to_se3, quat_wxyz_to_matrix, rotation_angle_deg_between
from modules.common.runtime_env import resolve_data_root


def compute_laplacian_variance_gray(gray_2d: np.ndarray) -> float:
    """Pure NumPy 2D discrete Laplacian variance sharpness metric (usable even without OpenCV installed)."""
    img = np.asarray(gray_2d, dtype=np.float64)
    if img.ndim == 3:
        img = img.mean(axis=2)
    if img.shape[0] < 3 or img.shape[1] < 3:
        return 0.0
    lap = (
        img[:-2, 1:-1]
        + img[2:, 1:-1]
        + img[1:-1, :-2]
        + img[1:-1, 2:]
        - 4.0 * img[1:-1, 1:-1]
    )
    return float(np.var(lap))


def compute_scene_diff_l1(prev_img: np.ndarray, curr_img: np.ndarray) -> float:
    a = np.asarray(prev_img, dtype=np.float32)
    b = np.asarray(curr_img, dtype=np.float32)
    return float(np.mean(np.abs(a - b)))


def assign_clip_level_split(clip_id: str, ratios: tuple[float, float, float] = (0.8, 0.1, 0.1)) -> str:
    """Deterministic clip-level split (`train` / `val` / `test`) preventing adjacent-frame data leakage."""
    digest = hashlib.sha256(clip_id.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:4], "big") / float(2**32)
    if bucket < ratios[0]:
        return "train"
    if bucket < ratios[0] + ratios[1]:
        return "val"
    return "test"


def select_clean_keyframe_indices(
    frames: Sequence[np.ndarray] | Iterable[np.ndarray],
    *,
    stride: int = 4,
    min_laplacian_var: float = 85.0,
    min_scene_diff: float = 6.5,
    max_frames: int = 35,
) -> list[int]:
    kept_indices: list[int] = []
    last_kept: np.ndarray | None = None
    for idx, frame in enumerate(frames):
        if idx % max(stride, 1) != 0:
            continue
        if compute_laplacian_variance_gray(frame) < min_laplacian_var:
            continue
        if last_kept is not None and compute_scene_diff_l1(last_kept, frame) < min_scene_diff:
            continue
        kept_indices.append(idx)
        last_kept = np.asarray(frame)
        if len(kept_indices) >= max_frames:
            break
    return kept_indices


def parse_flange_se3_from_pose_record(rec: dict[str, Any]) -> np.ndarray | None:
    """Extract 4x4 `T_base_link6` SE(3) matrix from flexible `poses.jsonl` fields."""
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
    return None


def _load_pose_records(session_dir: Path) -> dict[str, dict[str, Any]]:
    poses_path = session_dir / "poses.jsonl"
    by_frame: dict[str, dict[str, Any]] = {}
    if not poses_path.is_file():
        return by_frame
    for idx, line in enumerate(poses_path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        obj = json.loads(line)
        key = str(obj.get("frame_id") or obj.get("stem") or f"frame_{idx:04d}")
        by_frame[Path(key).stem] = obj
    return by_frame


def _discover_camera_dirs(session_dir: Path) -> dict[str, Path]:
    cams_root = session_dir / "cameras"
    discovered: dict[str, Path] = {}
    if cams_root.is_dir():
        for child in sorted(cams_root.iterdir()):
            if child.is_dir() and (child / "rgb").is_dir():
                discovered[child.name] = child
    elif (session_dir / "rgb").is_dir():
        discovered["d405"] = session_dir
    return discovered


def process_raw_vision_session(
    session_dir: Path,
    *,
    ready_root: Path | None = None,
    stride: int = 1,
    min_laplacian_var: float = 40.0,
    min_scene_diff: float = 6.5,
    min_pose_disp_mm: float = 15.0,
    min_pose_rot_deg: float = 4.0,
    min_valid_depth_ratio: float = 0.15,
    max_frames_per_cam: int = 40,
    strict: bool = False,
) -> dict[str, Any]:
    """Clean a raw capture session across all recorded cameras and assign a deterministic clip split."""
    session_dir = Path(session_dir).resolve()
    meta_path = session_dir / "session_meta.json"
    if not meta_path.is_file():
        meta_path = session_dir / "capture_session.json"
    raw_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {"session_id": session_dir.name}
    manifest, warnings = parse_raw_capture_session_manifest(raw_meta, strict=strict)

    # Split is keyed strictly on session_id so simultaneous D405+D455f captures stay in the SAME split!
    split = assign_clip_level_split(manifest.session_id)
    out_base = Path(ready_root) if ready_root is not None else (resolve_data_root() / "02_training_ready" / "01_extracted_vision_frames")
    out_base.mkdir(parents=True, exist_ok=True)

    pose_map = _load_pose_records(session_dir)
    cam_dirs = _discover_camera_dirs(session_dir)
    if not cam_dirs:
        warnings.append(f"No camera rgb/ folders discovered in {session_dir}")

    camera_summaries: dict[str, Any] = {}
    for cam_id, cam_dir in cam_dirs.items():
        rgb_files = sorted((cam_dir / "rgb").glob("*.png"))
        depth_dir = cam_dir / "depth_mm"
        clip_out = out_base / split / f"{manifest.session_id}_{cam_id}"
        out_rgb = clip_out / "rgb"
        out_depth = clip_out / "depth_mm"
        out_rgb.mkdir(parents=True, exist_ok=True)
        out_depth.mkdir(parents=True, exist_ok=True)

        cam_info_src = cam_dir / "camera_info.json"
        if cam_info_src.is_file():
            shutil.copy2(cam_info_src, clip_out / "camera_info.json")

        kept = dropped_blur = dropped_dup = dropped_depth = 0
        last_rgb: np.ndarray | None = None
        last_se3: np.ndarray | None = None
        kept_pose_lines: list[str] = []

        for idx, rgb_fp in enumerate(rgb_files):
            if idx % max(stride, 1) != 0:
                continue
            rgb = read_rgb8_png(rgb_fp)
            sharpness = compute_laplacian_variance_gray(rgb)
            if sharpness < min_laplacian_var:
                dropped_blur += 1
                continue

            stem = rgb_fp.stem
            depth_fp = depth_dir / f"{stem}.png"
            if depth_fp.is_file():
                d_u16 = read_depth16_png(depth_fp)
                valid_ratio = float(np.mean((d_u16 >= 40) & (d_u16 <= 2500)))
                if valid_ratio < min_valid_depth_ratio:
                    dropped_depth += 1
                    warnings.append(
                        f"[{cam_id}:{stem}] Valid depth ratio {valid_ratio:.2f} < {min_valid_depth_ratio:.2f} "
                        "(e.g. D455f closer than 52cm Min-Z); frame skipped."
                    )
                    continue

            pose_rec = pose_map.get(stem)
            curr_se3 = parse_flange_se3_from_pose_record(pose_rec) if pose_rec else None

            if last_rgb is not None:
                l1_diff = compute_scene_diff_l1(last_rgb, rgb)
                pose_moved = False
                if last_se3 is not None and curr_se3 is not None:
                    disp_mm = float(np.linalg.norm(curr_se3[:3, 3] - last_se3[:3, 3]) * 1000.0)
                    rot_deg = rotation_angle_deg_between(last_se3[:3, :3], curr_se3[:3, :3])
                    pose_moved = (disp_mm >= min_pose_disp_mm) or (rot_deg >= min_pose_rot_deg)
                if (l1_diff < min_scene_diff) and not pose_moved:
                    dropped_dup += 1
                    continue

            new_stem = f"frame_{kept:04d}"
            shutil.copy2(rgb_fp, out_rgb / f"{new_stem}.png")
            if depth_fp.is_file():
                shutil.copy2(depth_fp, out_depth / f"{new_stem}.png")
            if pose_rec is not None:
                rec_copy = {**pose_rec, "frame_id": new_stem, "source_stem": stem}
                kept_pose_lines.append(json.dumps(rec_copy, ensure_ascii=False))

            last_rgb = rgb
            if curr_se3 is not None:
                last_se3 = curr_se3
            kept += 1
            if kept >= max_frames_per_cam:
                break

        if kept_pose_lines:
            (clip_out / "poses.jsonl").write_text("\n".join(kept_pose_lines) + "\n", encoding="utf-8")
        (clip_out / "session_meta.json").write_text(
            json.dumps({**raw_meta, "assigned_split": split, "camera_id": cam_id}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        camera_summaries[cam_id] = {
            "out_dir": str(clip_out),
            "kept": kept,
            "dropped_blur": dropped_blur,
            "dropped_dup": dropped_dup,
            "dropped_invalid_depth": dropped_depth,
        }

    splits_manifest_path = out_base / "splits_manifest_v1.json"
    splits_doc: dict[str, Any] = (
        json.loads(splits_manifest_path.read_text(encoding="utf-8"))
        if splits_manifest_path.is_file()
        else {"schema_version": "1.0", "sessions": {}}
    )
    splits_doc.setdefault("sessions", {})[manifest.session_id] = {
        "split": split,
        "target_name": manifest.target_name,
        "target_state": manifest.target_state,
        "cameras": camera_summaries,
    }
    splits_manifest_path.write_text(json.dumps(splits_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "session_id": manifest.session_id,
        "split": split,
        "cameras": camera_summaries,
        "warnings": warnings,
        "splits_manifest": str(splits_manifest_path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clean raw robot RGB-D sweep sessions into 80/10/10 clip splits.")
    parser.add_argument("--session-dir", type=Path, help="Single raw capture session directory")
    parser.add_argument("--staging-dir", type=Path, help="Batch directory containing multiple session folders")
    parser.add_argument("--ready-root", type=Path, default=None, help="Override 01_extracted_vision_frames output root")
    parser.add_argument("--min-sharpness", type=float, default=85.0)
    parser.add_argument("--min-diff", type=float, default=6.5)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)

    targets: list[Path] = []
    if args.session_dir:
        targets.append(args.session_dir)
    elif args.staging_dir and args.staging_dir.is_dir():
        targets.extend(sorted(p for p in args.staging_dir.iterdir() if p.is_dir()))
    else:
        default_staging = resolve_data_root() / "00_local_staging"
        if default_staging.is_dir():
            targets.extend(sorted(p for p in default_staging.iterdir() if p.is_dir() and (p / "cameras").is_dir()))

    results = [
        process_raw_vision_session(
            t,
            ready_root=args.ready_root,
            min_laplacian_var=args.min_sharpness,
            min_scene_diff=args.min_diff,
            strict=args.strict,
        )
        for t in targets
    ]
    print(json.dumps({"processed_sessions": len(results), "results": results}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
