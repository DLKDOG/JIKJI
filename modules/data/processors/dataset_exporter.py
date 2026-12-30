"""Dataset Exporter targeting `~/datasets/team6_JIKJI/02_training_ready/` (`YOLO`, `LeRobot`, `Qwen3-VL SFT/Eval`)."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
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
        "fliplr": 0.0,  # Mandatory 0.0: Zone_R right box vs Zone_L left scale & K/C/M/Y slot order are asymmetric!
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

    exc_json_path = out_root / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json"
    exc_json_path.write_text(
        json.dumps({"schema_version": "1.0", "cases": exception_records}, indent=2, ensure_ascii=False),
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
