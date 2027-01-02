"""Dataset Exporter targeting `~/datasets/team6_JIKJI/02_training_ready/` (`YOLO`, `LeRobot`, `Qwen3-VL SFT/Eval`)."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import shutil
from typing import Any
import yaml

from modules.common.contracts import load_workcell_ontology, parse_raw_capture_session_manifest
from modules.common.runtime_env import resolve_data_root
from modules.common.workcell import TARGET_DEVICE


def prepare_training_ready_layout(data_root: Path | None = None) -> dict[str, Path]:
    """Ensure standardized `02_training_ready` subdirectories exist and return their paths."""
    base = (data_root or resolve_data_root()) / "02_training_ready"
    subdirs = {
        "extracted_vision": base / "01_extracted_vision_frames",
        "yolo_golden": base / "02_golden_vision_dataset_yolo",
        "state_cls": base / "02b_state_classification_cls",
        "vlm_sft_eval": base / "03_vlm_sft_and_eval",
        "micro_lerobot": base / "04_robot_micro_lerobot",
    }
    for p in subdirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return subdirs


def export_yolo_data_yaml(
    dataset_dir: Path,
    class_names: dict[int, str] | None = None,
    *,
    kpt_shape: tuple[int, int] | None = None,
) -> Path:
    """Write Ultralytics YOLO `data.yaml` from Canonical Ontology (`0..15`) enforcing `fliplr: 0.0`."""
    dataset_dir.mkdir(parents=True, exist_ok=True)
    resolved_names = dict(class_names) if class_names is not None else load_workcell_ontology().yolo_class_map
    payload: dict[str, object] = {
        "project_device": TARGET_DEVICE,
        "ontology_contract": "C02_workcell_canonical_ontology_v1",
        "path": str(dataset_dir),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": resolved_names,
        "fliplr": 0.0,  # Mandatory 0.0: Zone_R right box vs Zone_L left scale & Y/M/C/K slot order are asymmetric!
        "flipud": 0.0,  # Mandatory 0.0: D405 180-deg inverted vs D455f upright coordinate space!
    }
    if kpt_shape is not None:
        payload["kpt_shape"] = list(kpt_shape)
        payload["flip_idx"] = []
    out_yaml = dataset_dir / "data.yaml"
    out_yaml.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out_yaml


def compile_scale_lcd_and_exception_datasets(
    staging_dir: Path,
    *,
    vlm_ready_dir: Path | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Compile Scale LCD burst sessions (`gt_weight_g`) & Exception scenes into `03_vlm_sft_and_eval/` (ADR-003 Tool #3)."""
    staging_dir = Path(staging_dir).resolve()
    out_root = (
        Path(vlm_ready_dir).resolve()
        if vlm_ready_dir is not None
        else (resolve_data_root() / "02_training_ready" / "03_vlm_sft_and_eval")
    )
    lcd_root = out_root / "scale_lcd_bursts"
    exc_img_dir = out_root / "anomaly_and_unknown_objects" / "images"
    lcd_root.mkdir(parents=True, exist_ok=True)
    exc_img_dir.mkdir(parents=True, exist_ok=True)

    scale_rows: list[dict[str, Any]] = []
    exception_records: list[dict[str, Any]] = []
    warnings: list[str] = []
    observed_digits: set[str] = set()

    session_dirs = sorted(p for p in staging_dir.iterdir() if p.is_dir()) if staging_dir.is_dir() else []
    for sdir in session_dirs:
        meta_path = sdir / "session_meta.json"
        if not meta_path.is_file():
            continue
        raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        manifest, m_warns = parse_raw_capture_session_manifest(raw_meta, strict=strict)
        warnings.extend(m_warns)

        # Discover primary RGB frames (prefer d405 for scale LCD, d455f for scene exception)
        rgb_candidates: list[tuple[str, list[Path]]] = []
        if (sdir / "cameras").is_dir():
            for cdir in sorted((sdir / "cameras").iterdir()):
                if cdir.is_dir() and (cdir / "rgb").is_dir():
                    rgb_candidates.append((cdir.name, sorted((cdir / "rgb").glob("*.png"))))
        elif (sdir / "rgb").is_dir():
            rgb_candidates.append((manifest.active_cameras[0], sorted((sdir / "rgb").glob("*.png"))))

        if not rgb_candidates:
            continue

        is_scale_lcd_session = manifest.capture_kind == "scale_lcd_burst" or (
            manifest.gt_weight_g is not None
            and (
                "scale" in (manifest.target_name or "").lower()
                or "scale" in manifest.session_id.lower()
            )
        )
        if is_scale_lcd_session:
            if manifest.gt_weight_g is None:
                continue
            preferred = next(((c, fps) for c, fps in rgb_candidates if c == "d405" and fps), rgb_candidates[0])
            cam_used, frames = preferred
            if not frames:
                continue
            event_dir = lcd_root / manifest.session_id
            event_dir.mkdir(parents=True, exist_ok=True)
            copied_names: list[str] = []
            for fp in frames[:10]:
                shutil.copy2(fp, event_dir / fp.name)
                copied_names.append(fp.name)

            weight_str = f"{manifest.gt_weight_g:.1f}"
            observed_digits.update(ch for ch in weight_str if ch.isdigit())
            scale_rows.append(
                {
                    "event_id": manifest.session_id,
                    "gt_weight_g": round(float(manifest.gt_weight_g), 1),
                    "num_frames": len(copied_names),
                    "camera_id": cam_used,
                    "notes": manifest.notes,
                }
            )

        elif manifest.capture_kind == "exception_scene" or manifest.expected_vllm_decision is not None:
            preferred = next(((c, fps) for c, fps in rgb_candidates if c == "d455f" and fps), rgb_candidates[0])
            cam_used, frames = preferred
            if not frames:
                continue
            decision = (manifest.expected_vllm_decision or "WAIT").upper()
            first_line = (manifest.first_line_safety_status or "UNKNOWN_OBJECT_PRESENT").upper()
            # RULE_G_01_ONE_WAY_FAILSAFE: HUMAN_PRESENT can NEVER be unlocked to PROCEED!
            if first_line == "HUMAN_PRESENT" and decision == "PROCEED":
                warnings.append(
                    f"[{manifest.session_id}] RULE_G_01_ONE_WAY_FAILSAFE enforced: overriding PROCEED -> STOP for HUMAN_PRESENT."
                )
                decision = "STOP"

            dst_name = f"{manifest.session_id}_{frames[0].name}"
            shutil.copy2(frames[0], exc_img_dir / dst_name)
            exception_records.append(
                {
                    "session_id": manifest.session_id,
                    "zone_id": manifest.zone_id,
                    "target_state": manifest.target_state,
                    "first_line_safety_status": first_line,
                    "expected_decision": decision,
                    "image_relpath": f"images/{dst_name}",
                    "notes": manifest.notes,
                }
            )

    valid_scale_ids = {str(r["event_id"]) for r in scale_rows}
    for existing_sub in sorted(lcd_root.iterdir()):
        if existing_sub.is_dir() and existing_sub.name not in valid_scale_ids:
            shutil.rmtree(existing_sub)

    csv_path = lcd_root / "scale_ocr_ground_truth.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["event_id", "gt_weight_g", "num_frames", "camera_id", "notes"])
        writer.writeheader()
        writer.writerows(scale_rows)

    missing_digits = sorted(set("0123456789") - observed_digits)
    if scale_rows and missing_digits:
        warnings.append(f"[Advisory] Scale LCD dataset missing digits {missing_digits} for full 0~9 coverage.")

    ont = load_workcell_ontology()
    for rec in exception_records:
        if "notes" in rec and rec["notes"]:
            rec["notes"] = str(rec["notes"]).replace(
                "color_laser_mfp",
                f"{ont.canonical_device_id} ({ont.device_display_name})",
            )
        rec["target_device"] = ont.canonical_device_id

    exc_json_path = out_root / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json"
    exc_json_path.write_text(
        json.dumps(
            {
                "schema_version": "1.1",
                "target_device": ont.canonical_device_id,
                "target_device_display_name": ont.device_display_name,
                "ontology_contract": ont.contract_id,
                "cases": exception_records,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return {
        "scale_events_compiled": len(scale_rows),
        "scale_csv_path": str(csv_path),
        "digit_coverage": sorted(observed_digits),
        "exception_cases_compiled": len(exception_records),
        "exception_json_path": str(exc_json_path),
        "warnings": warnings,
    }


def _partition_non_adjacent_sweep_indices(total_frames: int) -> tuple[list[int], list[int], list[int]]:
    """Partition sweep frames into `(train 70%, dropped buffer 10%, val 20%)` to avoid adjacent-frame leakage (`ADR-009` Q7)."""
    if total_frames <= 0:
        return [], [], []
    if total_frames == 1:
        return [0], [], []
    if total_frames < 5:
        return list(range(total_frames - 1)), [], [total_frames - 1]
    n_train = max(1, int(round(total_frames * 0.70)))
    n_buf = max(1, int(round(total_frames * 0.10)))
    if n_train + n_buf >= total_frames:
        n_buf = 1
        n_train = max(1, total_frames - 2)
    train_idx = list(range(0, n_train))
    buf_idx = list(range(n_train, n_train + n_buf))
    val_idx = list(range(n_train + n_buf, total_frames))
    return train_idx, buf_idx, val_idx


def _parse_classes_in_label_file(lbl_fp: Path) -> set[int]:
    cids: set[int] = set()
    for ln in lbl_fp.read_text(encoding="utf-8").splitlines():
        toks = ln.strip().split()
        if toks:
            try:
                cids.add(int(toks[0]))
            except ValueError:
                pass
    return cids


_HARD_NEGATIVE_STATE_KEYWORDS: tuple[str, ...] = (
    "left_side_90deg",
    "rear_180deg",
    "right_side_270deg",
    "waste_toner_collection_unit",
)


def _classify_composite_clip_policy(meta: dict[str, Any], instance_count: int) -> str:
    """Classify composite scenes to block Missing-Label Gradient Conflict (`01_객체인식_비전_전략` 2.3.3).

    Returns:
    - `"normal"`: dedicated single-part clip OR multi-instance (`>= 2`) annotated composite clip.
    - `"hard_negative"`: side/rear exterior or forbidden waste-toner/drum closeup containing 0 valid `0..15` targets.
    - `"skip_incomplete_composite"`: wide multi-part scene (`toner_bay_insitu`, `printer_global_state`) with only 1 part clicked.
    """
    tname = str(meta.get("target_name", "")).strip()
    tstate = str(meta.get("target_state", "")).strip().lower()
    if any(kw in tstate for kw in _HARD_NEGATIVE_STATE_KEYWORDS):
        return "hard_negative"
    if tname in ("toner_bay_insitu", "printer_global_state") and instance_count < 2:
        return "skip_incomplete_composite"
    return "normal"


def _regularize_yolo_pose_label_text(raw_text: str) -> str:
    """Stabilize extreme flat-panel flood-fill or border-clipped BBoxes around visible `K=3` keypoints."""
    out_lines: list[str] = []
    for ln in raw_text.splitlines():
        toks = ln.strip().split()
        if len(toks) != 14:
            if ln.strip():
                out_lines.append(ln.strip())
            continue
        cid = int(toks[0])
        cx, cy, bw, bh = float(toks[1]), float(toks[2]), float(toks[3]), float(toks[4])
        kps = [(float(toks[5 + 3 * i]), float(toks[6 + 3 * i]), int(float(toks[7 + 3 * i]))) for i in range(3)]
        vis_kps = [(x, y) for (x, y, v) in kps if v > 0]
        if vis_kps:
            xs = [p[0] for p in vis_kps]
            ys = [p[1] for p in vis_kps]
            k_xmin, k_xmax = min(xs), max(xs)
            k_ymin, k_ymax = min(ys), max(ys)
            k_span_w = k_xmax - k_xmin
            k_span_h = k_ymax - k_ymin

            if cid == 11:
                # `#20 Start` diamond button pair sits on a flat panel; prevent whole-panel depth flood-fill
                pad_w = max(0.045, 0.55 * max(k_span_w, 0.06))
                pad_h = max(0.055, 0.85 * max(k_span_w, k_span_h, 0.06))
                x1 = max(0.0, k_xmin - pad_w)
                x2 = min(1.0, k_xmax + pad_w)
                y1 = max(0.0, k_ymin - pad_h)
                y2 = min(1.0, k_ymax + pad_h)
                cx, cy, bw, bh = 0.5 * (x1 + x2), 0.5 * (y1 + y2), max(0.04, x2 - x1), max(0.05, y2 - y1)
            elif bw < 0.075 or bh < 0.075:
                # Recover border-clipped single-keypoint fallback boxes
                x1 = max(0.0, min(cx - 0.5 * bw, k_xmin - 0.045))
                x2 = min(1.0, max(cx + 0.5 * bw, k_xmax + 0.045))
                y1 = max(0.0, min(cy - 0.5 * bh, k_ymin - 0.055))
                y2 = min(1.0, max(cy + 0.5 * bh, k_ymax + 0.055))
                cx, cy, bw, bh = 0.5 * (x1 + x2), 0.5 * (y1 + y2), max(0.04, x2 - x1), max(0.04, y2 - y1)

        kp_str = " ".join(f"{x:.6f} {y:.6f} {v}" for (x, y, v) in kps)
        out_lines.append(f"{cid} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f} {kp_str}")
    return ("\n".join(out_lines) + "\n") if out_lines else ""


def export_balanced_golden_yolo_dataset(
    extracted_root: Path | None = None,
    yolo_dir: Path | None = None,
    *,
    only_approved: bool = False,
    balance_rare_classes: bool = True,
    stratify_unique_pose_states: bool = True,
    clean_composite_conflicts: bool = True,
) -> dict[str, Any]:
    """Package labeled `01_extracted_vision_frames` into `02_golden_vision_dataset_yolo` with rare-class & pose-state balancing."""
    base = resolve_data_root() / "02_training_ready"
    ext_dir = Path(extracted_root).resolve() if extracted_root is not None else (base / "01_extracted_vision_frames")
    out_dir = Path(yolo_dir).resolve() if yolo_dir is not None else (base / "02_golden_vision_dataset_yolo")

    for split in ("train", "val", "test"):
        (out_dir / "labels" / f"{split}.cache").unlink(missing_ok=True)
        for sub in ("images", "labels"):
            s_dir = out_dir / sub / split
            if s_dir.is_dir():
                shutil.rmtree(s_dir)
            s_dir.mkdir(parents=True, exist_ok=True)

    # 1. Collect all eligible clips, filtering incomplete wide-shot composites & harvesting pure Hard Negatives
    clip_records: list[dict[str, Any]] = []
    hard_negative_clips: list[dict[str, Any]] = []
    skipped_incomplete_composites: list[str] = []
    class_split_counts: dict[int, dict[str, int]] = {cid: {"train": 0, "val": 0, "test": 0} for cid in range(16)}
    sessions_per_target: dict[str, set[str]] = {}

    for split in ("train", "val", "test"):
        sdir = ext_dir / split
        if not sdir.is_dir():
            continue
        for cdir in sorted(sdir.iterdir()):
            if not cdir.is_dir() or not (cdir / "rgb").is_dir():
                continue
            qa = (
                json.loads((cdir / "qa_review.json").read_text(encoding="utf-8"))
                if (cdir / "qa_review.json").is_file()
                else {"verdict": "pending"}
            )
            verdict = str(qa.get("verdict", "pending")).lower()
            if verdict == "retake" or (only_approved and verdict != "approved"):
                continue

            meta = (
                json.loads((cdir / "session_meta.json").read_text(encoding="utf-8"))
                if (cdir / "session_meta.json").is_file()
                else {}
            )
            lm = (
                json.loads((cdir / "landmarks_3d.json").read_text(encoding="utf-8"))
                if (cdir / "landmarks_3d.json").is_file()
                else None
            )
            inst_cnt = len(lm.get("instances", [1])) if lm is not None else 0
            policy = _classify_composite_clip_policy(meta, inst_cnt) if clean_composite_conflicts else "normal"

            if policy == "hard_negative":
                rgbs = sorted((cdir / "rgb").glob("*.png"))
                if rgbs:
                    hard_negative_clips.append({"orig_split": split, "clip_name": cdir.name, "rgbs": rgbs})
                continue
            if policy == "skip_incomplete_composite":
                skipped_incomplete_composites.append(cdir.name)
                continue

            if not (cdir / "labels").is_dir():
                continue

            pairs: list[tuple[Path, Path, set[int]]] = []
            for lbl_fp in sorted((cdir / "labels").glob("*.txt")):
                rgb_fp = cdir / "rgb" / f"{lbl_fp.stem}.png"
                if not rgb_fp.is_file():
                    continue
                cids = _parse_classes_in_label_file(lbl_fp)
                if not cids:
                    continue
                pairs.append((rgb_fp, lbl_fp, cids))
                for cid in cids:
                    if cid in class_split_counts:
                        class_split_counts[cid][split] += 1

            if pairs:
                tname = str(meta.get("target_name", ""))
                sid = str(meta.get("session_id") or cdir.name.rsplit("_", 1)[0])
                sessions_per_target.setdefault(tname, set()).add(sid)
                clip_records.append(
                    {
                        "orig_split": split,
                        "clip_dir": cdir,
                        "clip_name": cdir.name,
                        "target_name": tname,
                        "pairs": pairs,
                    }
                )

    # 2. Identify classes needing non-adjacent `70/10/20` sweep balancing:
    #    - rare classes missing `train` or `val`, OR
    #    - small-session multi-orientation targets (`<= 3` sessions, e.g. 4-color toners `front/vertical/back180` & `copy_button` `ON/OFF`)
    imbalanced_classes: set[int] = set()
    if balance_rare_classes:
        for cid, cnts in class_split_counts.items():
            total_cid = cnts["train"] + cnts["val"] + cnts["test"]
            if total_cid > 0 and (cnts["train"] == 0 or cnts["val"] == 0):
                imbalanced_classes.add(cid)

    exported_frames = exported_clips = dropped_buffer_frames = hard_negative_frames = 0
    rebalanced_clips: list[str] = []
    final_counts: dict[int, dict[str, int]] = {cid: {"train": 0, "val": 0, "test": 0} for cid in range(16)}

    for rec in clip_records:
        pairs = rec["pairs"]
        clip_cids = set().union(*(p[2] for p in pairs))
        orig_split = rec["orig_split"]
        cname = rec["clip_name"]
        tname = rec["target_name"]
        n_target_sessions = len(sessions_per_target.get(tname, set()))

        needs_pose_stratify = (
            balance_rare_classes
            and stratify_unique_pose_states
            and orig_split != "test"
            and 1 <= n_target_sessions <= 3
        )
        if balance_rare_classes and ((clip_cids & imbalanced_classes) or needs_pose_stratify) and len(pairs) >= 2:
            tr_idx, buf_idx, va_idx = _partition_non_adjacent_sweep_indices(len(pairs))
            dropped_buffer_frames += len(buf_idx)
            rebalanced_clips.append(cname)
            assignments = [(i, "train") for i in tr_idx] + [(i, "val") for i in va_idx]
        else:
            assignments = [(i, orig_split) for i in range(len(pairs))]

        for idx, dst_split in assignments:
            rgb_fp, lbl_fp, cids = pairs[idx]
            flat_stem = f"{cname}__{lbl_fp.stem}"
            shutil.copy2(rgb_fp, out_dir / "images" / dst_split / f"{flat_stem}.png")
            reg_txt = _regularize_yolo_pose_label_text(lbl_fp.read_text(encoding="utf-8"))
            (out_dir / "labels" / dst_split / f"{flat_stem}.txt").write_text(reg_txt, encoding="utf-8")
            exported_frames += 1
            for cid in cids:
                if cid in final_counts:
                    final_counts[cid][dst_split] += 1
        exported_clips += 1

    # 3. Export pure Hard Negative background frames (empty `.txt` labels suppress false positives on rear/sides/forbidden parts)
    for hn in hard_negative_clips:
        dst_sp = hn["orig_split"] if hn["orig_split"] in ("train", "val", "test") else "train"
        cname = hn["clip_name"]
        for rgb_fp in hn["rgbs"]:
            flat_stem = f"{cname}__{rgb_fp.stem}"
            shutil.copy2(rgb_fp, out_dir / "images" / dst_sp / f"{flat_stem}.png")
            (out_dir / "labels" / dst_sp / f"{flat_stem}.txt").write_text("", encoding="utf-8")
            hard_negative_frames += 1
            exported_frames += 1
        exported_clips += 1

    ont = load_workcell_ontology()
    yaml_fp = export_yolo_data_yaml(out_dir, ont.yolo_class_map, kpt_shape=(3, 3))
    report = {
        "schema_version": "1.1",
        "only_approved": only_approved,
        "balance_rare_classes": balance_rare_classes,
        "stratify_unique_pose_states": stratify_unique_pose_states,
        "clean_composite_conflicts": clean_composite_conflicts,
        "exported_clips": exported_clips,
        "exported_frames": exported_frames,
        "hard_negative_frames": hard_negative_frames,
        "skipped_incomplete_composite_clips": skipped_incomplete_composites,
        "dropped_buffer_frames": dropped_buffer_frames,
        "rebalanced_clips": rebalanced_clips,
        "per_class_counts": {ont.yolo_class_map[cid]: final_counts[cid] for cid in sorted(final_counts)},
        "data_yaml": str(yaml_fp),
    }
    (out_dir / "golden_split_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, **report}


_ZERO_SHEET_RE = re.compile(r"(?:^|[_\s-])0_?sheets?(?:$|[_\s-])")


def _infer_state_cls_bucket(target_name: str, target_state: str) -> str | None:
    """Map session `(target_name, target_state)` into zero-bbox `YOLO11n-cls` canonical state folder (`ADR-009` Q9)."""
    tn = (target_name or "").lower()
    ts = (target_state or "").lower()
    is_zero_sheet = bool(_ZERO_SHEET_RE.search(ts)) or ("empty" in ts) or ("no_paper" in ts)
    if "mfp_anomaly_state" in tn:
        if "front_cover" in ts or "ajar" in ts:
            return "front_cover_ajar_unlatched"
        if "cassette" in ts or "tray" in ts or "protruding" in ts:
            return "input_tray_unlatched_33mm"
    if tn == "front_cover_grip":
        return "front_cover_closed"
    if tn == "toner_bay_insitu" or tn.startswith("toner_slot_"):
        return "front_cover_open"
    if tn == "input_tray_handle":
        if is_zero_sheet:
            return "tray_paper_empty"
        if "has_paper" in ts or "loaded" in ts or "sheet" in ts:
            return "tray_paper_loaded"
    if tn == "output_bin_paper":
        if is_zero_sheet:
            return "output_bin_empty"
        return "output_bin_paper_present"
    return None


def compile_state_classification_dataset(
    extracted_root: Path | None = None,
    cls_out_dir: Path | None = None,
) -> dict[str, Any]:
    """Build folder-structured Ultralytics `YOLO11n-cls` state dataset (`02b_state_classification_cls`) with non-adjacent balancing (`ADR-009` Q9)."""
    base = resolve_data_root() / "02_training_ready"
    ext_dir = Path(extracted_root).resolve() if extracted_root is not None else (base / "01_extracted_vision_frames")
    out_dir = Path(cls_out_dir).resolve() if cls_out_dir is not None else (base / "02b_state_classification_cls")
    if out_dir.is_dir():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    bucket_clips: dict[str, list[tuple[str, str, list[Path]]]] = {}
    for split in ("train", "val", "test"):
        sdir = ext_dir / split
        if not sdir.is_dir():
            continue
        for cdir in sorted(sdir.iterdir()):
            if not cdir.is_dir() or not (cdir / "rgb").is_dir() or not (cdir / "session_meta.json").is_file():
                continue
            meta = json.loads((cdir / "session_meta.json").read_text(encoding="utf-8"))
            bucket = _infer_state_cls_bucket(str(meta.get("target_name", "")), str(meta.get("target_state", "")))
            if bucket is None:
                continue
            rgbs = sorted((cdir / "rgb").glob("*.png"))
            if rgbs:
                bucket_clips.setdefault(bucket, []).append((split, cdir.name, rgbs))

    bucket_counts: dict[str, dict[str, int]] = {}
    for bucket, clips in sorted(bucket_clips.items()):
        bucket_counts[bucket] = {"train": 0, "val": 0, "test": 0}
        has_train = any(sp == "train" for sp, _, _ in clips)
        has_val = any(sp == "val" for sp, _, _ in clips)
        needs_balance = not (has_train and has_val)

        for sp, cname, rgbs in clips:
            if needs_balance and len(rgbs) >= 2:
                tr_i, _, va_i = _partition_non_adjacent_sweep_indices(len(rgbs))
                plan = [(i, "train") for i in tr_i] + [(i, "val") for i in va_i]
            else:
                plan = [(i, sp) for i in range(len(rgbs))]

            for idx, dst_sp in plan:
                dst_folder = out_dir / dst_sp / bucket
                dst_folder.mkdir(parents=True, exist_ok=True)
                src_fp = rgbs[idx]
                shutil.copy2(src_fp, dst_folder / f"{cname}__{src_fp.name}")
                bucket_counts[bucket][dst_sp] += 1

    summary = {
        "ok": True,
        "dataset_dir": str(out_dir),
        "state_buckets": sorted(bucket_counts),
        "counts_by_bucket": bucket_counts,
    }
    (out_dir / "state_cls_manifest.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def normalize_expected_vllm_decisions_file(exc_json_path: Path | None = None) -> dict[str, Any]:
    """Normalize existing `expected_vllm_decisions.json` device naming to `hp_color_laser_mfp_179` (`ADR-008` Task 3-2)."""
    ont = load_workcell_ontology()
    fp = (
        Path(exc_json_path).resolve()
        if exc_json_path is not None
        else (
            resolve_data_root()
            / "02_training_ready"
            / "03_vlm_sft_and_eval"
            / "anomaly_and_unknown_objects"
            / "expected_vllm_decisions.json"
        )
    )
    if not fp.is_file():
        return {"ok": False, "path": str(fp)}
    doc = json.loads(fp.read_text(encoding="utf-8"))
    for case in doc.get("cases", []):
        case["target_device"] = ont.canonical_device_id
        if case.get("notes"):
            # Avoid double-replacing if already normalized
            txt = str(case["notes"]).replace(
                f"{ont.canonical_device_id} ({ont.device_display_name})",
                "__CANON_DEV__",
            )
            txt = txt.replace("color_laser_mfp", "__CANON_DEV__")
            case["notes"] = txt.replace("__CANON_DEV__", f"{ont.canonical_device_id} ({ont.device_display_name})")
    out_doc = {
        "schema_version": "1.1",
        "target_device": ont.canonical_device_id,
        "target_device_display_name": ont.device_display_name,
        "ontology_contract": ont.contract_id,
        "cases": doc.get("cases", []),
    }
    fp.write_text(json.dumps(out_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "path": str(fp), "cases": len(out_doc["cases"])}


def build_dataset_handoff_manifest(data_root: Path | None = None) -> dict[str, Any]:
    """Generate `$JIKJI_DATA_ROOT/02_training_ready/dataset_handoff_v1.json` aligned with `C02` / `ADR-008` & `ADR-009`."""
    ont = load_workcell_ontology()
    root = (Path(data_root) if data_root is not None else resolve_data_root()).resolve()
    ready_dir = root / "02_training_ready"
    ext_dir = ready_dir / "01_extracted_vision_frames"
    sm_path = ext_dir / "splits_manifest_v1.json"
    sm_doc = json.loads(sm_path.read_text(encoding="utf-8")) if sm_path.is_file() else {"sessions": {}}
    sessions_map: dict[str, Any] = sm_doc.get("sessions", {})

    split_names = ("train", "val", "test", "deferred_tbd")
    split_totals: dict[str, dict[str, int]] = {
        sp: {"sessions": 0, "clips": 0, "frames": 0} for sp in split_names
    }
    targets_inv: dict[str, dict[str, Any]] = {}
    class_stats: dict[int, dict[str, Any]] = {}
    for cid, spec in sorted(ont.parts_by_class_id.items()):
        class_stats[cid] = {
            "class_id": cid,
            "canonical_id": spec.canonical_id,
            "manual_name_ko": spec.manual_name_ko,
            "k3_geometry_mode": spec.k3_geometry_mode,
            "source_target_names": [],
            "sessions": 0,
            "clips": 0,
            "frames": 0,
            "splits": {sp: {"sessions": 0, "clips": 0, "frames": 0} for sp in ("train", "val", "test")},
        }

    total_sessions = total_clips = total_frames = 0
    for sid, rec in sorted(sessions_map.items()):
        sp = str(rec.get("split", "train"))
        if sp not in split_totals:
            sp = "train"
        raw_tname = str(rec.get("target_name", ""))
        inv_key = f"exception_scene:{raw_tname}" if "exception_scene" in sid and not raw_tname.startswith("exception_scene:") else raw_tname
        cams: dict[str, Any] = rec.get("cameras", {})
        n_clips = len(cams)
        n_frames = sum(int(c.get("kept", 0)) for c in cams.values())

        total_sessions += 1
        total_clips += n_clips
        total_frames += n_frames
        split_totals[sp]["sessions"] += 1
        split_totals[sp]["clips"] += n_clips
        split_totals[sp]["frames"] += n_frames

        canon_cid = rec.get("canonical_class_id")
        canon_tid = rec.get("canonical_target_id")
        def_rule = rec.get("deferred_rule_id")
        t_rec = targets_inv.setdefault(
            inv_key,
            {
                "canonical_target_id": canon_tid,
                "canonical_class_id": canon_cid,
                "deferred_rule_id": def_rule,
                "sessions": 0,
                "clips": 0,
                "frames": 0,
                "splits": {s: 0 for s in split_names},
                "frame_splits": {s: 0 for s in split_names},
            },
        )
        t_rec["sessions"] += 1
        t_rec["clips"] += n_clips
        t_rec["frames"] += n_frames
        t_rec["splits"][sp] += 1
        t_rec["frame_splits"][sp] += n_frames

        if canon_cid is not None and int(canon_cid) in class_stats and sp in ("train", "val", "test"):
            cs = class_stats[int(canon_cid)]
            if raw_tname not in cs["source_target_names"]:
                cs["source_target_names"].append(raw_tname)
            cs["sessions"] += 1
            cs["clips"] += n_clips
            cs["frames"] += n_frames
            cs["splits"][sp]["sessions"] += 1
            cs["splits"][sp]["clips"] += n_clips
            cs["splits"][sp]["frames"] += n_frames

    # Scale LCD & exception summary
    scale_csv_fp = ready_dir / "03_vlm_sft_and_eval" / "scale_lcd_bursts" / "scale_ocr_ground_truth.csv"
    obs_digits: set[str] = set()
    scale_cnt = 0
    if scale_csv_fp.is_file():
        with scale_csv_fp.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                scale_cnt += 1
                obs_digits.update(ch for ch in f"{float(row['gt_weight_g']):.1f}" if ch.isdigit())
    exc_fp = ready_dir / "03_vlm_sft_and_eval" / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json"
    exc_cnt = len(json.loads(exc_fp.read_text(encoding="utf-8")).get("cases", [])) if exc_fp.is_file() else 0
    missing_d = sorted(set("0123456789") - obs_digits)

    handoff_doc = {
        "schema_version": "1.1",
        "project": "team6_JIKJI",
        "target_device": ont.canonical_device_id,
        "target_device_display_name": ont.device_display_name,
        "ontology_contract": ont.contract_id,
        "total_live_sessions": total_sessions,
        "total_active_sessions": total_sessions - split_totals["deferred_tbd"]["sessions"],
        "total_deferred_tbd_sessions": split_totals["deferred_tbd"]["sessions"],
        "total_cleaned_clips": total_clips,
        "total_cleaned_frames": total_frames,
        "total_active_frames": total_frames - split_totals["deferred_tbd"]["frames"],
        "split_totals": split_totals,
        "mandatory_training_rules": {
            "fliplr": 0.0,
            "flipud": 0.0,
            "flip_idx": [],
            "d405_physical_mount_roll_deg": 180,
            "d405_3d_projection_and_yolo_coord_space": "raw_unrotated_1280x720 (T_link6_cam_optical already includes 180-deg roll)",
            "k3_handedness_rule": "physical_part_frontal_left_kp1_right_kp2 (part-intrinsic 6DoF T_base_part, latched pre-contact)",
            "d405_vlm_ocr_crop_preprocessing": "cv2.ROTATE_180 / rotate_image_180 required ONLY for upright scale LCD digit reading",
            "digital_scale_anti_shortcut": "Never classify digital scale by platter color; bare silver platter verified at 0.0% mirror-depth phantom",
            "paper_sheet_c02_unification": "paper_sheet sweeps map to canonical class_id 15 (output_bin_paper)",
            "scanner_glass_platen_isolation": "Isolated under 01_extracted_vision_frames/deferred_tbd/ (DEFERRED_flatbed_scanner_copy)",
            "sibling_import_prohibition": "modules.training and modules.vllm_service must NEVER import modules.data; use modules.common + file artifacts",
        },
        "scale_ocr_summary": {
            "scale_events_compiled": scale_cnt,
            "scale_csv_path": str(scale_csv_fp),
            "digit_coverage": sorted(obs_digits),
            "exception_cases_compiled": exc_cnt,
            "exception_json_path": str(exc_fp),
            "warnings": [f"[Advisory] Scale LCD dataset missing digits {missing_d} for full 0~9 coverage."] if missing_d else [],
        },
        "canonical_classes_0_to_15": {str(cid): info for cid, info in sorted(class_stats.items())},
        "targets_inventory": dict(sorted(targets_inv.items())),
    }
    out_fp = ready_dir / "dataset_handoff_v1.json"
    out_fp.write_text(json.dumps(handoff_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return handoff_doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile Scale LCD OCR & Exception datasets into 03_vlm_sft_and_eval.")
    parser.add_argument("--staging-dir", type=Path, default=None)
    parser.add_argument("--vlm-ready-dir", type=Path, default=None)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)

    prepare_training_ready_layout()
    staging = args.staging_dir or (resolve_data_root() / "00_local_staging")
    res = compile_scale_lcd_and_exception_datasets(staging, vlm_ready_dir=args.vlm_ready_dir, strict=args.strict)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
