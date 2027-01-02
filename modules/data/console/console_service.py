"""Core backend service for `JIKJI Data Collection Console (:8091)`.

SAFETY & ARCHITECTURE INVARIANTS:
1. ZERO motor actuation authority: never connects to `dsr_msgs2` or RoboPendant jog/ghost/macro endpoints.
   Optional HTTP bridge to `RoboPendant (:8090)` touches ONLY `/api/raw_session/{status,start,stop}`.
2. 100% offline standalone capable: functions completely on contributor laptops or headless DGX sessions
   even when `RoboPendant (:8090)` and ROS 2 are offline.
3. Strict `[Boundary 3]` compliance: imports ONLY `modules.common` and `modules.data`.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any
import urllib.error
import urllib.request
import numpy as np
import yaml

from modules.common.contracts import SEVEN_SUBSKILL_SPECS, get_subskill_spec, load_workcell_ontology
from modules.common.io_png import read_depth16_png as _pure_read_depth16, read_rgb8_png as _pure_read_rgb8

try:
    import cv2 as _cv2  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001
    _cv2 = None


def read_rgb8_png(path: Path) -> np.ndarray:
    if _cv2 is not None:
        bgr = _cv2.imread(str(path), _cv2.IMREAD_COLOR)
        if bgr is not None:
            return np.ascontiguousarray(bgr[..., ::-1])
    return _pure_read_rgb8(path)


def read_depth16_png(path: Path) -> np.ndarray:
    if _cv2 is not None:
        arr = _cv2.imread(str(path), _cv2.IMREAD_UNCHANGED)
        if arr is not None:
            return (arr[..., 0] if arr.ndim == 3 else arr).astype(np.uint16)
    return _pure_read_depth16(path)
from modules.common.runtime_env import CONFIG_DIR, PROJECT_ROOT, resolve_data_root
from modules.data.processors.contact_trimmer import (
    export_physical_resistance_yaml,
    extract_physical_resistance_metrics,
)
from modules.data.processors.dataset_exporter import (
    build_dataset_handoff_manifest,
    compile_scale_lcd_and_exception_datasets,
    compile_state_classification_dataset,
    export_balanced_golden_yolo_dataset,
    export_yolo_data_yaml,
    prepare_training_ready_layout,
)
from modules.data.processors.k3_projector import project_k3_clip_interactive
from modules.data.processors.subskill_compiler import compile_subskill_episode
from modules.data.processors.vision_extractor import (
    compute_laplacian_variance_gray,
    process_raw_vision_session,
    rebalance_extracted_splits_stratified,
    resolve_c02_target_metadata,
)
from modules.data.qc_gates.field_quick_qc import summarize_clip_quality


class DataConsoleService:
    """Manages YAML Shot-Plan progress, Staging Quick-QC, Interactive `K=3` Labeling, and Dataset Health."""

    def __init__(
        self,
        *,
        data_root: Path | None = None,
        plan_yaml_path: Path | None = None,
        pendant_url: str | None = None,
    ) -> None:
        self.data_root: Path = (Path(data_root) if data_root is not None else resolve_data_root()).resolve()
        self.staging_dir: Path = self.data_root / "00_local_staging"
        self.ready_dir: Path = self.data_root / "02_training_ready"
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        prepare_training_ready_layout(self.data_root)

        self.plan_yaml_path: Path = (
            Path(plan_yaml_path) if plan_yaml_path is not None else (CONFIG_DIR / "data_collection_plan.yaml")
        ).resolve()
        self._plan_doc: dict[str, Any] = (
            yaml.safe_load(self.plan_yaml_path.read_text(encoding="utf-8"))
            if self.plan_yaml_path.is_file()
            else {"k3_classes": {}, "shot_items": []}
        )
        default_url = str(self._plan_doc.get("default_pendant_url", "http://127.0.0.1:8090"))
        self.pendant_url: str = (pendant_url or default_url).rstrip("/")
        self._staging_qc_cache: dict[tuple[str, float], dict[str, Any]] = {}

    def get_k3_classes(self) -> dict[int, dict[str, Any]]:
        ont = load_workcell_ontology()
        raw_plan = self._plan_doc.get("k3_classes") or {}
        plan_by_cid = {int(k): dict(v) for k, v in raw_plan.items()}
        merged: dict[int, dict[str, Any]] = {}
        for cid, spec in sorted(ont.parts_by_class_id.items()):
            p_entry = plan_by_cid.get(cid, {})
            merged[cid] = {
                "name": spec.canonical_id,
                "manual_name_ko": spec.manual_name_ko,
                "k3_geometry_mode": spec.k3_geometry_mode,
                "kp0": str(p_entry.get("kp0") or spec.kp0),
                "kp1": str(p_entry.get("kp1") or spec.kp1),
                "kp2": str(p_entry.get("kp2") or spec.kp2),
            }
        return merged

    # ------------------------------------------------------------------
    # 1. Shot Plan & Live Progress + Optional Non-Motor `:8090` Bridge
    # ------------------------------------------------------------------
    def _scan_staging_metas(self) -> list[tuple[Path, dict[str, Any]]]:
        items: list[tuple[Path, dict[str, Any]]] = []
        if not self.staging_dir.is_dir():
            return items
        for child in sorted(self.staging_dir.iterdir()):
            if not child.is_dir():
                continue
            mp = child / "session_meta.json"
            if not mp.is_file():
                mp = child / "capture_session.json"
            meta = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else {"session_id": child.name}
            meta.setdefault("session_id", child.name)
            items.append((child, meta))
        return items

    def get_plan_and_progress(self) -> dict[str, Any]:
        metas = self._scan_staging_metas()
        count_by_target: dict[tuple[str, str], int] = {}
        states_by_target: dict[tuple[str, str], list[str]] = {}
        for _, m in metas:
            kind = str(m.get("capture_kind", "vision_sweep"))
            tname = str(m.get("target_name", ""))
            tstate = str(m.get("target_state", "") or "").strip()
            key = (kind, tname)
            count_by_target[key] = count_by_target.get(key, 0) + 1
            states_by_target.setdefault(key, []).append(tstate)

        enriched_items: list[dict[str, Any]] = []
        total_quota = total_collected = 0
        next_recommended: dict[str, Any] | None = None

        for raw_item in self._plan_doc.get("shot_items", []):
            item = dict(raw_item)
            quota = int(item.get("quota", 1))
            key = (str(item.get("capture_kind", "")), str(item.get("target_name", "")))
            req_state = str(item.get("target_state", "") or "").strip()
            if bool(item.get("match_target_state", False)) and req_state:
                collected = sum(
                    1
                    for st in states_by_target.get(key, [])
                    if st == req_state or st.startswith(f"{req_state}_")
                )
            else:
                collected = count_by_target.get(key, 0)
            pct = min(100.0, round((collected / max(quota, 1)) * 100.0, 1))
            item["collected"] = collected
            item["progress_pct"] = pct
            item["completed"] = collected >= quota
            enriched_items.append(item)

            total_quota += quota
            total_collected += min(collected, quota)
            if next_recommended is None and not item["completed"]:
                next_recommended = item

        return {
            "data_root": str(self.data_root),
            "pendant_url": self.pendant_url,
            "total_quota": total_quota,
            "total_collected_capped": total_collected,
            "overall_pct": round((total_collected / max(total_quota, 1)) * 100.0, 1),
            "next_recommended": next_recommended,
            "k3_classes": self.get_k3_classes(),
            "shot_items": enriched_items,
        }

    def query_pendant_status(self, timeout_sec: float = 0.8) -> dict[str, Any]:
        """Read-only status check on `RoboPendant (:8090)` `/api/raw_session/status`."""
        req = urllib.request.Request(f"{self.pendant_url}/api/raw_session/status", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return {"pendant_online": True, "raw_session": data}
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return {"pendant_online": False, "raw_session": None}

    def prepare_pendant_session(self, body: dict[str, Any], timeout_sec: float = 1.5) -> dict[str, Any]:
        """Send non-motor `POST /api/raw_session/start` metadata pre-fill to `RoboPendant (:8090)`."""
        payload = {
            "capture_kind": str(body.get("capture_kind", "vision_sweep")),
            "camera_scope": str(body.get("camera_scope", "ALL")),
            "trigger_mode": str(body.get("trigger_mode", "settle_snapshot")),
            "zone_id": str(body.get("zone_id", "")),
            "target_name": str(body.get("target_name", "")),
            "target_state": str(body.get("target_state", "")),
            "gt_weight_g": float(body["gt_weight_g"]) if body.get("gt_weight_g") not in (None, "") else None,
            "notes": str(body.get("notes", "")),
        }
        raw_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.pendant_url}/api/raw_session/start",
            data=raw_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                return {"ok": True, "pendant_online": True, "response": res}
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return {
                "ok": False,
                "pendant_online": False,
                "error": f"RoboPendant ({self.pendant_url}) 연결 실패: {exc}",
            }

    def stop_pendant_session(self, timeout_sec: float = 1.5) -> dict[str, Any]:
        """Send non-motor `POST /api/raw_session/stop` to close the active recording session on `:8090`."""
        req = urllib.request.Request(
            f"{self.pendant_url}/api/raw_session/stop",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                return {"ok": True, "pendant_online": True, "response": res}
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return {"ok": False, "pendant_online": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # 2. Live Staging Quick-QC Inspector
    # ------------------------------------------------------------------
    def list_staging_sessions(self, sample_frames_max: int = 1, *, fast_meta_only: bool = False) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        scanned = list(reversed(self._scan_staging_metas()))
        effective_samples = 0 if fast_meta_only else sample_frames_max
        for sdir, meta in scanned:
            cache_key = (sdir.name, sdir.stat().st_mtime)
            if not fast_meta_only and cache_key in self._staging_qc_cache:
                out.append(self._staging_qc_cache[cache_key])
                continue
            poses_fp = sdir / "poses.jsonl"
            pose_count = (
                sum(1 for ln in poses_fp.read_text(encoding="utf-8").splitlines() if ln.strip())
                if poses_fp.is_file()
                else 0
            )

            cam_reports: dict[str, Any] = {}
            first_thumb_rel: str | None = None
            warnings: list[str] = []

            cams_root = sdir / "cameras"
            cam_dirs = (
                [(c.name, c) for c in sorted(cams_root.iterdir()) if c.is_dir()]
                if cams_root.is_dir()
                else ([("d405", sdir)] if (sdir / "rgb").is_dir() else [])
            )

            for cid, cdir in cam_dirs:
                rgb_files = sorted((cdir / "rgb").glob("*.png")) if (cdir / "rgb").is_dir() else []
                depth_files = sorted((cdir / "depth_mm").glob("*.png")) if (cdir / "depth_mm").is_dir() else []
                if rgb_files and first_thumb_rel is None:
                    first_thumb_rel = str(rgb_files[0].relative_to(self.data_root))

                # Sample up to N frames for fast sharpness & depth validity inspection (skipped when fast_meta_only=True)
                sharp_scores: list[float] = []
                depth_ratios: list[float] = []
                if effective_samples > 0 and rgb_files:
                    step = max(1, len(rgb_files) // max(effective_samples, 1))
                    for fp in rgb_files[::step][:effective_samples]:
                        sharp_scores.append(compute_laplacian_variance_gray(read_rgb8_png(fp)[::2, ::2]))
                        dfp = cdir / "depth_mm" / fp.name
                        if dfp.is_file():
                            d_arr = read_depth16_png(dfp)[::2, ::2]
                            depth_ratios.append(float(np.mean((d_arr >= 40) & (d_arr <= 2500))))

                qc = summarize_clip_quality(sharp_scores) if sharp_scores else None
                mean_depth_pct = round((sum(depth_ratios) / len(depth_ratios)) * 100.0, 1) if depth_ratios else 100.0
                if rgb_files and pose_count > 0 and len(rgb_files) != pose_count:
                    warnings.append(f"[{cid}] RGB 장수({len(rgb_files)}) != poses.jsonl({pose_count})")
                if effective_samples > 0 and depth_files and mean_depth_pct < 15.0:
                    warnings.append(f"[{cid}] 유효 Depth 비율 낮음 ({mean_depth_pct}% < 15%)")
                if qc and qc.warnings:
                    warnings.extend(qc.warnings)

                cam_reports[cid] = {
                    "rgb_count": len(rgb_files),
                    "depth_count": len(depth_files),
                    "mean_sharpness": round(qc.mean_sharpness, 1) if qc else 0.0,
                    "valid_depth_pct": mean_depth_pct,
                }

            contact_fp = sdir / "raw_contact_50hz.jsonl"
            contact_summary: dict[str, Any] | None = None
            if contact_fp.is_file():
                c_rows = [json.loads(ln) for ln in contact_fp.read_text(encoding="utf-8").splitlines() if ln.strip()]
                metrics = extract_physical_resistance_metrics(c_rows)
                contact_summary = {"samples_50hz": len(c_rows), **metrics}

            if not bool(meta.get("optical_lock_applied", True)):
                warnings.append("광학 잠금(WB/노출/Emitter) 미적용 표시")

            rec_item = {
                "session_id": sdir.name,
                "capture_kind": str(meta.get("capture_kind", "vision_sweep")),
                "zone_id": str(meta.get("zone_id", "")),
                "target_name": str(meta.get("target_name", "")),
                "target_state": str(meta.get("target_state", "")),
                "gt_weight_g": meta.get("gt_weight_g"),
                "optical_lock_applied": bool(meta.get("optical_lock_applied", False)),
                "pose_count": pose_count,
                "cameras": cam_reports,
                "contact_50hz": contact_summary,
                "thumbnail_rel": first_thumb_rel,
                "warnings": warnings,
            }
            if not fast_meta_only:
                self._staging_qc_cache[cache_key] = rec_item
            out.append(rec_item)
        return out

    # ------------------------------------------------------------------
    # 3. Interactive `K=3` Click Labeler & `preview/` QA Gallery
    # ------------------------------------------------------------------
    def _extracted_root(self) -> Path:
        return self.ready_dir / "01_extracted_vision_frames"

    def list_extracted_clips(self) -> list[dict[str, Any]]:
        base = self._extracted_root()
        clips: list[dict[str, Any]] = []
        k3_map = self.get_k3_classes()
        name_to_cid = {v["name"]: cid for cid, v in k3_map.items()}

        # Note: `deferred_tbd` (`scanner_glass_platen`) is intentionally excluded from active K=3 labeling!
        for split in ("train", "val", "test"):
            sdir = base / split
            if not sdir.is_dir():
                continue
            for cdir in sorted(sdir.iterdir()):
                if not cdir.is_dir() or not (cdir / "rgb").is_dir():
                    continue
                rgb_files = sorted((cdir / "rgb").glob("*.png"))
                label_files = sorted((cdir / "labels").glob("*.txt")) if (cdir / "labels").is_dir() else []
                prev_files = sorted((cdir / "preview").glob("*.png")) if (cdir / "preview").is_dir() else []
                meta = (
                    json.loads((cdir / "session_meta.json").read_text(encoding="utf-8"))
                    if (cdir / "session_meta.json").is_file()
                    else {}
                )
                qa = (
                    json.loads((cdir / "qa_review.json").read_text(encoding="utf-8"))
                    if (cdir / "qa_review.json").is_file()
                    else {"verdict": "pending", "notes": ""}
                )
                lm = (
                    json.loads((cdir / "landmarks_3d.json").read_text(encoding="utf-8"))
                    if (cdir / "landmarks_3d.json").is_file()
                    else None
                )

                tname = str(meta.get("target_name", ""))
                ckind = str(meta.get("capture_kind", "vision_sweep"))
                c02 = resolve_c02_target_metadata(tname, ckind)
                if c02["is_deferred_tbd"]:
                    continue

                cam_id = "d455f" if cdir.name.endswith("_d455f") else "d405"
                twin_name: str | None = None
                twin_labeled = 0
                if cdir.name.endswith("_d405"):
                    cand = sdir / f"{cdir.name[:-5]}_d455f"
                    if cand.is_dir():
                        twin_name = cand.name
                        twin_labeled = len(list((cand / "labels").glob("*.txt"))) if (cand / "labels").is_dir() else 0
                elif cdir.name.endswith("_d455f"):
                    cand = sdir / f"{cdir.name[:-6]}_d405"
                    if cand.is_dir():
                        twin_name = cand.name
                        twin_labeled = len(list((cand / "labels").glob("*.txt"))) if (cand / "labels").is_dir() else 0

                canon_cid = meta.get("canonical_class_id") if "canonical_class_id" in meta else c02["canonical_class_id"]
                if lm is not None and "class_id" in lm:
                    suggested_cid = int(lm["class_id"])
                elif canon_cid is not None:
                    suggested_cid = int(canon_cid)
                elif tname in name_to_cid:
                    suggested_cid = int(name_to_cid[tname])
                elif tname == "toner_bay_insitu":
                    suggested_cid = 4
                elif tname == "printer_global_state":
                    suggested_cid = 12
                else:
                    suggested_cid = 0

                labeled_instances: list[dict[str, Any]] = []
                if lm is not None:
                    raw_insts = lm.get("instances") or [
                        {"class_id": lm.get("class_id", suggested_cid), "class_name": lm.get("class_name", "")}
                    ]
                    labeled_instances = [
                        {"class_id": int(inst["class_id"]), "class_name": str(inst.get("class_name", ""))}
                        for inst in raw_insts
                    ]

                clips.append(
                    {
                        "split": split,
                        "clip_name": cdir.name,
                        "camera_id": cam_id,
                        "twin_clip_name": twin_name,
                        "twin_labeled_count": twin_labeled,
                        "target_name": tname,
                        "target_state": str(meta.get("target_state", "")),
                        "canonical_target_id": meta.get("canonical_target_id") or c02["canonical_target_id"],
                        "canonical_class_id": canon_cid,
                        "is_composite_scene": tname in ("toner_bay_insitu", "printer_global_state"),
                        "composite_candidate_class_ids": c02["composite_candidate_class_ids"],
                        "is_exception_scene": bool(c02.get("is_exception_scene", False)),
                        "suggested_class_id": int(suggested_cid),
                        "frame_count": len(rgb_files),
                        "labeled_count": len(label_files),
                        "labeled_instances": labeled_instances,
                        "preview_count": len(prev_files),
                        "has_poses": (cdir / "poses.jsonl").is_file(),
                        "has_camera_info": (cdir / "camera_info.json").is_file(),
                        "qa_verdict": str(qa.get("verdict", "pending")),
                        "qa_notes": str(qa.get("notes", "")),
                        "frames": [fp.stem for fp in rgb_files],
                        "rgb_rels": [str(fp.relative_to(self.data_root)) for fp in rgb_files],
                        "preview_rels": [str(fp.relative_to(self.data_root)) for fp in prev_files],
                        "landmarks_3d": lm,
                    }
                )
        return clips

    def list_unlabeled_primary_clips(self) -> list[dict[str, Any]]:
        """Return clips matching `:8091` Tab 3 default filter (`unlabeled_primary`: unlabeled `d405` sweeps, non-exception, non-retake)."""
        return [
            c
            for c in self.list_extracted_clips()
            if bool(c["has_poses"])
            and c["qa_verdict"] != "retake"
            and not bool(c["is_exception_scene"])
            and int(c["labeled_count"]) == 0
            and (c["camera_id"] == "d405" or not c["twin_clip_name"])
        ]

    def _resolve_clip_dir(self, split: str, clip_name: str) -> Path:
        if split not in ("train", "val", "test"):
            raise ValueError(f"Invalid split: {split!r}")
        base = (self._extracted_root() / split).resolve()
        target = (base / clip_name).resolve()
        if not target.is_relative_to(base) or not target.is_dir():
            raise FileNotFoundError(f"Extracted clip not found: {split}/{clip_name}")
        return target

    def apply_k3_click(self, body: dict[str, Any]) -> dict[str, Any]:
        split = str(body["split"])
        clip_name = str(body["clip_name"])
        class_id = int(body["class_id"])
        k3_map = self.get_k3_classes()
        class_name = str(body.get("class_name") or k3_map.get(class_id, {}).get("name", f"class_{class_id}"))
        ref_frame = str(body.get("ref_frame_stem") or "frame_0000")
        k3_uv = body["clicked_k3_uv_px"]

        clip_dir = self._resolve_clip_dir(split, clip_name)
        res = project_k3_clip_interactive(
            clip_dir,
            class_id=class_id,
            class_name=class_name,
            clicked_k3_uv_px=k3_uv,
            ref_frame_stem=ref_frame,
            append_instance=bool(body.get("append_instance", False)),
            auto_propagate_twin=bool(body.get("auto_propagate_twin", True)),
        )
        prev_files = sorted((clip_dir / "preview").glob("*.png"))
        res["preview_rels"] = [str(fp.relative_to(self.data_root)) for fp in prev_files]
        return res

    def set_clip_qa_verdict(self, body: dict[str, Any]) -> dict[str, Any]:
        split = str(body["split"])
        clip_name = str(body["clip_name"])
        verdict = str(body["verdict"]).lower()
        if verdict not in ("pending", "approved", "retake"):
            raise ValueError(f"Invalid QA verdict: {verdict!r}")
        clip_dir = self._resolve_clip_dir(split, clip_name)
        doc = {"verdict": verdict, "notes": str(body.get("notes", ""))}
        (clip_dir / "qa_review.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "split": split, "clip_name": clip_name, **doc}

    # ------------------------------------------------------------------
    # 4. Dataset Health Board & 1-Click Processor Jobs
    # ------------------------------------------------------------------
    def get_dataset_health(self) -> dict[str, Any]:
        clips = self.list_extracted_clips()
        split_stats: dict[str, dict[str, int]] = {
            s: {"clips": 0, "frames": 0, "labeled_clips": 0, "qa_approved": 0, "qa_retake": 0}
            for s in ("train", "val", "test", "deferred_tbd")
        }
        for c in clips:
            st = split_stats[c["split"]]
            st["clips"] += 1
            st["frames"] += int(c["frame_count"])
            if int(c["labeled_count"]) > 0:
                st["labeled_clips"] += 1
            if c["qa_verdict"] == "approved":
                st["qa_approved"] += 1
            elif c["qa_verdict"] == "retake":
                st["qa_retake"] += 1

        def_dir = self._extracted_root() / "deferred_tbd"
        if def_dir.is_dir():
            for cdir in sorted(def_dir.iterdir()):
                if cdir.is_dir() and (cdir / "rgb").is_dir():
                    split_stats["deferred_tbd"]["clips"] += 1
                    split_stats["deferred_tbd"]["frames"] += len(list((cdir / "rgb").glob("*.png")))

        # Scale LCD 0~9 digit frequency matrix
        digit_counts: dict[str, int] = {d: 0 for d in "0123456789"}
        scale_events = 0
        csv_fp = self.ready_dir / "03_vlm_sft_and_eval" / "scale_lcd_bursts" / "scale_ocr_ground_truth.csv"
        if csv_fp.is_file():
            with csv_fp.open("r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    scale_events += 1
                    w_str = f"{float(row['gt_weight_g']):.1f}"
                    for ch in w_str:
                        if ch in digit_counts:
                            digit_counts[ch] += 1

        exc_fp = self.ready_dir / "03_vlm_sft_and_eval" / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json"
        exc_count = (
            len(json.loads(exc_fp.read_text(encoding="utf-8")).get("cases", [])) if exc_fp.is_file() else 0
        )
        sft_fp = self.ready_dir / "03_vlm_sft_and_eval" / "qwen3_vl_jikji_sft.jsonl"
        sft_lines = (
            sum(1 for ln in sft_fp.read_text(encoding="utf-8").splitlines() if ln.strip()) if sft_fp.is_file() else 0
        )

        # 7 Contact Mini-Brains compiled episode counts
        subskill_quotas = {"1-A": 40, "1-C": 30, "2-A": 30, "2-C": 20, "3-B": 32, "3-D": 40, "4-B": 35}
        subskills_health: list[dict[str, Any]] = []
        micro_root = self.ready_dir / "04_robot_micro_lerobot"
        for sid, spec in SEVEN_SUBSKILL_SPECS.items():
            s_dir = micro_root / spec.stem_name
            ep_count = len(list(s_dir.glob("episode_*.npz"))) if s_dir.is_dir() else 0
            q = subskill_quotas.get(sid.value, 30)
            subskills_health.append(
                {
                    "subskill_id": sid.value,
                    "stem_name": spec.stem_name,
                    "obs_dim": spec.low_dim_obs_size,
                    "action_dim": spec.action_dim,
                    "compiled_episodes": ep_count,
                    "quota": q,
                    "progress_pct": min(100.0, round((ep_count / max(q, 1)) * 100.0, 1)),
                }
            )

        return {
            "vision_splits": split_stats,
            "scale_lcd": {
                "events": scale_events,
                "quota": 60,
                "digit_counts": digit_counts,
                "missing_digits": [d for d, cnt in digit_counts.items() if cnt == 0],
            },
            "vlm_sft": {
                "exception_cases": exc_count,
                "sft_jsonl_samples": sft_lines,
                "sft_jsonl_exists": sft_fp.is_file(),
            },
            "subskills": subskills_health,
        }

    def run_processor_job(self, body: dict[str, Any]) -> dict[str, Any]:
        job = str(body.get("job", "")).strip()
        ready_vision = self._extracted_root()

        if job == "clean_vision":
            sid = body.get("session_id")
            skip_existing_labeled = bool(body.get("skip_existing_labeled", True))
            skip_if_extracted = bool(body.get("skip_if_extracted", sid is None))
            targets: list[Path] = []
            if sid:
                cand = (self.staging_dir / str(sid)).resolve()
                if not cand.is_relative_to(self.staging_dir) or not cand.is_dir():
                    raise FileNotFoundError(f"Staging session not found: {sid}")
                targets.append(cand)
            else:
                for sdir, meta in self._scan_staging_metas():
                    ckind = str(meta.get("capture_kind", "vision_sweep"))
                    if ckind == "vision_sweep" or (ckind == "exception_scene" and (sdir / "poses.jsonl").is_file()):
                        targets.append(sdir)
            results = [
                process_raw_vision_session(
                    t,
                    ready_root=ready_vision,
                    skip_existing_labeled=skip_existing_labeled,
                    skip_if_extracted=skip_if_extracted,
                )
                for t in targets
            ]
            skipped_cnt = sum(1 for r in results if r.get("skipped_existing"))
            extracted_cnt = len(results) - skipped_cnt
            return {
                "ok": True,
                "job": job,
                "processed_count": extracted_cnt,
                "newly_extracted_count": extracted_cnt,
                "skipped_existing_count": skipped_cnt,
                "total_inspected_count": len(results),
                "results": results,
            }

        if job == "compile_vlm":
            vlm_dir = self.ready_dir / "03_vlm_sft_and_eval"
            comp = compile_scale_lcd_and_exception_datasets(self.staging_dir, vlm_ready_dir=vlm_dir)
            # Invoke training SFT JSONL builder via subprocess to preserve [Boundary 3] zero sibling imports!
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "modules.training.vlm_lora.build_sft_jsonl",
                    "--vlm-eval-dir",
                    str(vlm_dir),
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            sft_out = json.loads(proc.stdout) if proc.returncode == 0 and proc.stdout.strip() else {"error": proc.stderr}
            return {"ok": proc.returncode == 0, "job": job, "compiled": comp, "sft": sft_out}

        if job == "export_golden_yolo":
            only_approved = bool(body.get("only_approved", False))
            balance_rare = bool(body.get("balance_rare_classes", True))
            yolo_dir = self.ready_dir / "02_golden_vision_dataset_yolo"
            res = export_balanced_golden_yolo_dataset(
                ready_vision,
                yolo_dir,
                only_approved=only_approved,
                balance_rare_classes=balance_rare,
            )
            return {"job": job, **res}

        if job == "compile_state_cls":
            cls_dir = self.ready_dir / "02b_state_classification_cls"
            res = compile_state_classification_dataset(ready_vision, cls_dir)
            return {"job": job, **res}

        if job == "rebalance_splits":
            reb = rebalance_extracted_splits_stratified(ready_vision)
            handoff = build_dataset_handoff_manifest(self.data_root)
            return {"ok": True, "job": job, "rebalance": reb, "split_totals": handoff["split_totals"]}

        if job == "compile_subskill":
            sid = str(body["session_id"])
            subskill_id = str(body["subskill_id"])
            sdir = (self.staging_dir / sid).resolve()
            if not sdir.is_relative_to(self.staging_dir):
                raise ValueError("Invalid session_id path")
            raw_jsonl = sdir / "raw_contact_50hz.jsonl"
            d405_dir = sdir / "cameras" / "d405"
            out_ds = self.ready_dir / "04_robot_micro_lerobot" / get_subskill_spec(subskill_id).stem_name
            res = compile_subskill_episode(
                subskill_id,
                raw_jsonl,
                out_dataset_dir=out_ds,
                d405_cam_dir=d405_dir if d405_dir.is_dir() else None,
            )
            return {"ok": True, "job": job, "result": res}

        if job == "extract_resistance":
            sid = str(body["session_id"])
            mech = str(body.get("mechanism_name") or sid)
            sdir = (self.staging_dir / sid).resolve()
            if not sdir.is_relative_to(self.staging_dir):
                raise ValueError("Invalid session_id path")
            out_yaml = self.data_root / "01_drive_cache" / "03_공통_물리실측_및_HandEye" / f"resistance_{mech}.yaml"
            export_physical_resistance_yaml({mech: sdir / "raw_contact_50hz.jsonl"}, out_yaml)
            return {"ok": True, "job": job, "yaml_path": str(out_yaml)}

        raise ValueError(f"Unknown processor job: {job!r}")

    def resolve_safe_png(self, rel_path: str) -> Path:
        """Resolve a PNG path strictly confined inside `self.data_root`."""
        clean_rel = rel_path.lstrip("/")
        target = (self.data_root / clean_rel).resolve()
        if not target.is_relative_to(self.data_root) or target.suffix.lower() != ".png" or not target.is_file():
            raise FileNotFoundError(f"PNG image not found or disallowed: {rel_path!r}")
        return target
