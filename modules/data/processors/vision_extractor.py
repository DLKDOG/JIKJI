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

from modules.common.contracts import load_workcell_ontology, parse_raw_capture_session_manifest
from modules.common.io_png import read_depth16_png, read_rgb8_png
from modules.common.math3d import pose_zyz_to_se3, quat_wxyz_to_matrix, rotation_angle_deg_between
from modules.common.runtime_env import resolve_data_root


def resolve_c02_target_metadata(target_name: str, capture_kind: str = "vision_sweep") -> dict[str, Any]:
    """Map raw capture `target_name` onto Constitutional `C02` (`0..15` canonical classes + `DEFERRED_TBD`)."""
    ont = load_workcell_ontology()
    tname = (target_name or "").strip()
    ckind = (capture_kind or "vision_sweep").strip()

    base_info: dict[str, Any] = {
        "target_device": ont.canonical_device_id,
        "target_device_display_name": ont.device_display_name,
        "ontology_contract": ont.contract_id,
        "canonical_target_id": None,
        "canonical_class_id": None,
        "is_deferred_tbd": False,
        "deferred_rule_id": None,
        "composite_candidate_class_ids": None,
    }
    if tname in ont.parts_by_id:
        spec = ont.parts_by_id[tname]
        base_info["canonical_target_id"] = spec.canonical_id
        base_info["canonical_class_id"] = int(spec.class_id)
        return base_info
    if tname == "paper_sheet":
        # ADR-008 / C02: unify standalone pinchable A4 sheet sweeps into class 15 (`output_bin_paper`)
        spec = ont.parts_by_id["output_bin_paper"]
        base_info["canonical_target_id"] = spec.canonical_id
        base_info["canonical_class_id"] = int(spec.class_id)
        return base_info
    if tname == "scanner_glass_platen":
        # ADR-008: isolate flatbed glass platen into `deferred_tbd` so 0..15 YOLO training stays unpolluted
        base_info["is_deferred_tbd"] = True
        base_info["deferred_rule_id"] = "DEFERRED_flatbed_scanner_copy"
        return base_info
    if tname == "toner_bay_insitu":
        base_info["composite_candidate_class_ids"] = [0, 1, 2, 3, 4, 5, 6, 7]
        return base_info
    if tname == "printer_global_state":
        base_info["composite_candidate_class_ids"] = [10, 11, 12, 13, 14, 15]
        return base_info
    if ckind == "exception_scene" or "anomaly" in tname:
        base_info["is_exception_scene"] = True
    return base_info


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


def find_existing_session_clips(out_base: Path, session_id: str) -> dict[str, dict[str, Any]]:
    """Discover already-extracted clip directories for `session_id` across all splits to protect existing labels."""
    found: dict[str, dict[str, Any]] = {}
    prefix = f"{session_id}_"
    for sp in ("train", "val", "test", "deferred_tbd"):
        sdir = out_base / sp
        if not sdir.is_dir():
            continue
        for cdir in sorted(sdir.iterdir()):
            if not cdir.is_dir() or not cdir.name.startswith(prefix):
                continue
            cam_id = cdir.name[len(prefix) :]
            rgb_cnt = len(list((cdir / "rgb").glob("*.png"))) if (cdir / "rgb").is_dir() else 0
            lbl_cnt = len(list((cdir / "labels").glob("*.txt"))) if (cdir / "labels").is_dir() else 0
            has_landmarks = (cdir / "landmarks_3d.json").is_file()
            found[cam_id] = {
                "split": sp,
                "out_dir": cdir,
                "kept": rgb_cnt,
                "label_count": lbl_cnt,
                "has_landmarks": has_landmarks,
            }
    return found


def _infer_split_for_new_session(session_id: str, target_state: str | None, is_deferred_tbd: bool) -> str:
    if is_deferred_tbd:
        return "deferred_tbd"
    st = (target_state or "").strip().lower()
    if st.endswith(("_val", "_val2")):
        return "val"
    if st.endswith(("_test", "_test2")):
        return "test"
    return assign_clip_level_split(session_id)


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
    skip_existing_labeled: bool = True,
    skip_if_extracted: bool = False,
) -> dict[str, Any]:
    """Clean a raw capture session across all recorded cameras and assign a deterministic clip split.

    When `skip_existing_labeled=True` (default), any session that already has `labels/*.txt` or
    `landmarks_3d.json` in `01_extracted_vision_frames/{train,val,test,deferred_tbd}` is 100% protected
    and skipped without touching its files or overwriting its stratified split in `splits_manifest_v1.json`.
    """
    session_dir = Path(session_dir).resolve()
    meta_path = session_dir / "session_meta.json"
    if not meta_path.is_file():
        meta_path = session_dir / "capture_session.json"
    raw_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {"session_id": session_dir.name}
    manifest, warnings = parse_raw_capture_session_manifest(raw_meta, strict=strict)

    c02_meta = resolve_c02_target_metadata(manifest.target_name or "", manifest.capture_kind)
    out_base = Path(ready_root) if ready_root is not None else (resolve_data_root() / "02_training_ready" / "01_extracted_vision_frames")
    out_base.mkdir(parents=True, exist_ok=True)
    splits_manifest_path = out_base / "splits_manifest_v1.json"

    existing_clips = find_existing_session_clips(out_base, manifest.session_id)
    if existing_clips:
        has_any_labels = any(
            int(info["label_count"]) > 0 or bool(info["has_landmarks"])
            for info in existing_clips.values()
        )
        has_any_extracted_rgb = any(int(info["kept"]) > 0 for info in existing_clips.values())
        if (skip_existing_labeled and has_any_labels) or (skip_if_extracted and has_any_extracted_rgb):
            existing_split = next(iter(existing_clips.values()))["split"]
            reason = "existing_labels_protected" if (skip_existing_labeled and has_any_labels) else "already_extracted"
            existing_cam_summaries = {
                cid: {
                    "out_dir": str(info["out_dir"]),
                    "kept": int(info["kept"]),
                    "dropped_blur": 0,
                    "dropped_dup": 0,
                    "dropped_invalid_depth": 0,
                }
                for cid, info in sorted(existing_clips.items())
            }
            return {
                "session_id": manifest.session_id,
                "split": existing_split,
                "skipped_existing": True,
                "skip_reason": reason,
                "cameras": existing_cam_summaries,
                "warnings": warnings,
                "splits_manifest": str(splits_manifest_path),
            }
        # Preserve already-assigned split on disk if re-extracting an unlabeled session
        split = next(iter(existing_clips.values()))["split"]
    else:
        # Split is keyed strictly on session_id (with explicit `_val` / `_test` suffix support)
        split = _infer_split_for_new_session(manifest.session_id, manifest.target_state, bool(c02_meta["is_deferred_tbd"]))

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
        enriched_meta = {
            **raw_meta,
            **{k: v for k, v in c02_meta.items() if v is not None or k in ("canonical_target_id", "canonical_class_id")},
            "assigned_split": split,
            "camera_id": cam_id,
        }
        (clip_out / "session_meta.json").write_text(
            json.dumps(enriched_meta, indent=2, ensure_ascii=False),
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
        else {"schema_version": "1.1", "sessions": {}}
    )
    splits_doc["target_device"] = c02_meta["target_device"]
    splits_doc["ontology_contract"] = c02_meta["ontology_contract"]
    splits_doc.setdefault("sessions", {})[manifest.session_id] = {
        "split": split,
        "target_name": manifest.target_name,
        "target_state": manifest.target_state,
        "canonical_target_id": c02_meta["canonical_target_id"],
        "canonical_class_id": c02_meta["canonical_class_id"],
        "deferred_rule_id": c02_meta["deferred_rule_id"],
        "cameras": camera_summaries,
    }
    splits_manifest_path.write_text(json.dumps(splits_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "session_id": manifest.session_id,
        "split": split,
        "skipped_existing": False,
        "cameras": camera_summaries,
        "warnings": warnings,
        "splits_manifest": str(splits_manifest_path),
    }


def _pick_preferred_val_sessions(
    target_name: str,
    unlocked_sessions: list[tuple[str, str, str]],
    needed_val: int,
) -> list[str]:
    """Deterministically choose informative `val` sessions without touching already-labeled pilot clips."""
    if needed_val <= 0 or not unlocked_sessions:
        return []
    # Prefer `test` pool first when `train` only has 2 sessions so `train` retains >= 2 sessions
    train_cnt = sum(1 for _, sp, _ in unlocked_sessions if sp == "train")
    chosen: list[str] = []

    if target_name == "toner_bay_insitu":
        # Prefer all-4-empty-slots session in `val` to cover rare slot classes 4..7 (`ADR-008` Task 1-3)
        for sid, _, st in unlocked_sessions:
            if "all_4_slots_empty" in st:
                return [sid]
    if target_name == "printer_global_state":
        # Prefer front0deg top/panel session + side270 test session for 2 `val` sessions (`ADR-008` Task 1-3)
        for kw in ("front0deg", "side270deg"):
            for sid, _, st in unlocked_sessions:
                if kw in st and sid not in chosen:
                    chosen.append(sid)
                    break
        if len(chosen) >= needed_val:
            return chosen[:needed_val]
    if target_name == "input_tray_handle" and needed_val >= 2:
        # Pick 1 empty + 1 has_paper session so `val` evaluates both binary tray paper states
        empty_cand = next((sid for sid, sp, st in unlocked_sessions if sp == "train" and "empty" in st), None)
        loaded_cand = next(
            (sid for sid, sp, st in unlocked_sessions if sp == "train" and ("has_paper" in st or "loaded" in st)),
            None,
        )
        for c in (empty_cand, loaded_cand):
            if c and c not in chosen:
                chosen.append(c)
        if len(chosen) >= needed_val:
            return chosen[:needed_val]

    # General deterministic fallback: move from `test` if `train_cnt <= 2`, else move middle/second `train` session
    ordered = sorted(
        unlocked_sessions,
        key=lambda x: (0 if (x[1] == "test" and train_cnt <= 2) else (1 if x[1] == "train" else 2), x[0]),
    )
    for sid, _, _ in ordered:
        if sid not in chosen:
            chosen.append(sid)
        if len(chosen) >= needed_val:
            break
    return chosen


def rebalance_extracted_splits_stratified(ready_root: Path | None = None) -> dict[str, Any]:
    """Stratify `01_extracted_vision_frames/` into `train/val/test/deferred_tbd` without modifying any PNG/pose/pilot label."""
    base = (
        Path(ready_root).resolve()
        if ready_root is not None
        else (resolve_data_root() / "02_training_ready" / "01_extracted_vision_frames").resolve()
    )
    sm_path = base / "splits_manifest_v1.json"
    sm_doc: dict[str, Any] = (
        json.loads(sm_path.read_text(encoding="utf-8")) if sm_path.is_file() else {"schema_version": "1.1", "sessions": {}}
    )
    manifest_sessions: dict[str, Any] = sm_doc.get("sessions", {})

    # 1. Discover all physical clip directories across train/val/test/deferred_tbd
    all_splits = ("train", "val", "test", "deferred_tbd")
    for sp in all_splits:
        (base / sp).mkdir(parents=True, exist_ok=True)

    clip_dirs_by_session: dict[str, dict[str, tuple[str, Path]]] = {}
    session_meta_sample: dict[str, dict[str, Any]] = {}
    locked_split_by_session: dict[str, str] = {}

    for sp in all_splits:
        sdir = base / sp
        for cdir in sorted(sdir.iterdir()):
            if not cdir.is_dir():
                continue
            mp = cdir / "session_meta.json"
            meta = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else {}
            sid = str(meta.get("session_id") or cdir.name.rsplit("_", 1)[0])
            cam_id = str(meta.get("camera_id") or cdir.name.rsplit("_", 1)[-1])
            clip_dirs_by_session.setdefault(sid, {})[cam_id] = (sp, cdir)
            if meta and sid not in session_meta_sample:
                session_meta_sample[sid] = meta
            lbls = list((cdir / "labels").glob("*.txt")) if (cdir / "labels").is_dir() else []
            if lbls:
                locked_split_by_session[sid] = sp

    # Repair missing `session_meta.json` or mark non-manifest incomplete orphan retakes so `:8091` stays clean
    active_session_ids = sorted(manifest_sessions.keys()) if manifest_sessions else sorted(clip_dirs_by_session.keys())
    orphan_sids = sorted(set(clip_dirs_by_session.keys()) - set(active_session_ids))
    for osid in orphan_sids:
        sample_meta = dict(session_meta_sample.get(osid, {"session_id": osid}))
        for cam_id, (sp, cdir) in clip_dirs_by_session[osid].items():
            if not (cdir / "session_meta.json").is_file():
                (cdir / "session_meta.json").write_text(
                    json.dumps({**sample_meta, "assigned_split": sp, "camera_id": cam_id}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            if not (cdir / "poses.jsonl").is_file() and not (cdir / "qa_review.json").is_file():
                for _, (_, peer_cdir) in clip_dirs_by_session[osid].items():
                    if not (peer_cdir / "qa_review.json").is_file():
                        (peer_cdir / "qa_review.json").write_text(
                            json.dumps(
                                {
                                    "verdict": "retake",
                                    "notes": "splits_manifest_v1 외 불완전 재촬영 이전 클립 (d455f poses.jsonl 누락)",
                                },
                                indent=2,
                                ensure_ascii=False,
                            ),
                            encoding="utf-8",
                        )

    # 2. Group active sessions by target_name and compute desired split per session
    desired_split: dict[str, str] = {}
    by_target: dict[str, list[str]] = {}
    for sid in active_session_ids:
        if sid not in clip_dirs_by_session:
            continue
        m_entry = manifest_sessions.get(sid, {})
        sample_meta = session_meta_sample.get(sid, {})
        tname = str(m_entry.get("target_name") or sample_meta.get("target_name") or "")
        ckind = str(sample_meta.get("capture_kind") or ("exception_scene" if "exception_scene" in sid else "vision_sweep"))
        c02 = resolve_c02_target_metadata(tname, ckind)

        # Ensure twin cameras start from a consistent current split (locked split wins)
        curr_splits = [sp for (sp, _) in clip_dirs_by_session[sid].values()]
        curr_sp = locked_split_by_session.get(sid, curr_splits[0])

        if c02["is_deferred_tbd"]:
            desired_split[sid] = "deferred_tbd"
        else:
            desired_split[sid] = "train" if curr_sp == "deferred_tbd" else curr_sp
            by_target.setdefault(tname, []).append(sid)

    for tname, sids in sorted(by_target.items()):
        if len(sids) == 1:
            # Rare 1-session fixed parts MUST live in `train` (`train: 0` strictly forbidden!)
            only_sid = sids[0]
            if only_sid not in locked_split_by_session:
                desired_split[only_sid] = "train"
            continue

        # Multi-session targets (`len(sids) >= 2`): guarantee `train >= 1` AND `val >= 1`
        train_sids = [s for s in sids if desired_split[s] == "train"]
        val_sids = [s for s in sids if desired_split[s] == "val"]

        if not train_sids:
            unlocked = [s for s in sids if s not in locked_split_by_session and desired_split[s] != "train"]
            if unlocked:
                desired_split[unlocked[0]] = "train"
                train_sids = [s for s in sids if desired_split[s] == "train"]
                val_sids = [s for s in sids if desired_split[s] == "val"]

        target_min_val = 2 if tname in ("input_tray_handle", "printer_global_state") and len(sids) >= 7 else 1
        if len(val_sids) < target_min_val:
            needed = target_min_val - len(val_sids)
            unlocked_tuples = [
                (
                    s,
                    desired_split[s],
                    str(
                        manifest_sessions.get(s, {}).get("target_state")
                        or session_meta_sample.get(s, {}).get("target_state")
                        or ""
                    ),
                )
                for s in sids
                if s not in locked_split_by_session and desired_split[s] != "val"
            ]
            # Never drain the last `train` session
            picks = _pick_preferred_val_sessions(tname, unlocked_tuples, needed)
            for psid in picks:
                rem_train = sum(1 for s in sids if (desired_split[s] == "train" and s != psid))
                if desired_split[psid] == "train" and rem_train < 1:
                    continue
                desired_split[psid] = "val"

    # 3. Execute physical clip moves (preserving 100% of files inside each clip) & enrich metadata
    moved_clips: list[dict[str, str]] = []
    ont = load_workcell_ontology()
    for sid in active_session_ids:
        if sid not in clip_dirs_by_session:
            continue
        dst_split = desired_split[sid]
        m_entry = manifest_sessions.setdefault(sid, {})
        sample_meta = session_meta_sample.get(sid, {})
        tname = str(m_entry.get("target_name") or sample_meta.get("target_name") or "")
        tstate = str(m_entry.get("target_state") or sample_meta.get("target_state") or "")
        ckind = str(sample_meta.get("capture_kind") or ("exception_scene" if "exception_scene" in sid else "vision_sweep"))
        c02 = resolve_c02_target_metadata(tname, ckind)

        m_entry["split"] = dst_split
        m_entry["target_name"] = tname
        m_entry["target_state"] = tstate
        m_entry["canonical_target_id"] = c02["canonical_target_id"]
        m_entry["canonical_class_id"] = c02["canonical_class_id"]
        m_entry["deferred_rule_id"] = c02["deferred_rule_id"]
        cams_manifest = m_entry.setdefault("cameras", {})

        for cam_id, (curr_sp, curr_dir) in sorted(clip_dirs_by_session[sid].items()):
            dst_dir = base / dst_split / curr_dir.name
            if curr_dir.resolve() != dst_dir.resolve():
                if dst_dir.exists():
                    raise FileExistsError(f"Destination clip already exists: {dst_dir}")
                shutil.move(str(curr_dir), str(dst_dir))
                moved_clips.append({"clip": curr_dir.name, "from": curr_sp, "to": dst_split})

            mp = dst_dir / "session_meta.json"
            orig_meta = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else dict(sample_meta)
            updated_meta = {
                **orig_meta,
                "target_device": ont.canonical_device_id,
                "target_device_display_name": ont.device_display_name,
                "ontology_contract": ont.contract_id,
                "canonical_target_id": c02["canonical_target_id"],
                "canonical_class_id": c02["canonical_class_id"],
                "assigned_split": dst_split,
                "camera_id": cam_id,
            }
            if c02["deferred_rule_id"] is not None:
                updated_meta["deferred_rule_id"] = c02["deferred_rule_id"]
            if c02["composite_candidate_class_ids"] is not None:
                updated_meta["composite_candidate_class_ids"] = c02["composite_candidate_class_ids"]
            mp.write_text(json.dumps(updated_meta, indent=2, ensure_ascii=False), encoding="utf-8")

            rgb_cnt = len(list((dst_dir / "rgb").glob("*.png"))) if (dst_dir / "rgb").is_dir() else 0
            cam_rec = cams_manifest.setdefault(cam_id, {"kept": rgb_cnt, "dropped_blur": 0, "dropped_dup": 0, "dropped_invalid_depth": 0})
            cam_rec["out_dir"] = str(dst_dir)
            cam_rec["kept"] = rgb_cnt

    sm_doc["schema_version"] = "1.1"
    sm_doc["target_device"] = ont.canonical_device_id
    sm_doc["target_device_display_name"] = ont.device_display_name
    sm_doc["ontology_contract"] = ont.contract_id
    sm_path.write_text(json.dumps(sm_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "ok": True,
        "ready_root": str(base),
        "total_manifest_sessions": len(active_session_ids),
        "locked_pilot_sessions": locked_split_by_session,
        "moved_clips_count": len(moved_clips),
        "moved_clips": moved_clips,
        "splits_manifest": str(sm_path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clean raw robot RGB-D sweep sessions into 80/10/10 clip splits.")
    parser.add_argument("--session-dir", type=Path, help="Single raw capture session directory")
    parser.add_argument("--staging-dir", type=Path, help="Batch directory containing multiple session folders")
    parser.add_argument("--ready-root", type=Path, default=None, help="Override 01_extracted_vision_frames output root")
    parser.add_argument("--min-sharpness", type=float, default=85.0)
    parser.add_argument("--min-diff", type=float, default=6.5)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument(
        "--force-overwrite-labeled",
        action="store_true",
        help="Override default label protection (DANGEROUS: default protects existing labels/*.txt & landmarks_3d.json)",
    )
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
            skip_existing_labeled=not args.force_overwrite_labeled,
            skip_if_extracted=(args.session_dir is None and not args.force_overwrite_labeled),
        )
        for t in targets
    ]
    skipped_cnt = sum(1 for r in results if r.get("skipped_existing"))
    extracted_cnt = len(results) - skipped_cnt
    print(
        json.dumps(
            {
                "processed_sessions": len(results),
                "newly_extracted_sessions": extracted_cnt,
                "skipped_existing_sessions": skipped_cnt,
                "results": results,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
