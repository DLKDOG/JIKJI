"""Unified TensorRT FP16 / ONNX Vision Detector (`jikji_vision_pose` + `jikji_state_cls` + pure `person` guard).

Implements `ADR-009` runtime perception contract across `DGX Spark` and `Jetson AGX Orin 64GB`:
1. `jikji_vision_pose` (`YOLO26s-pose` primary, `640px`, `K=3`, `0..15` ontology classes, shared `D405 + D455f`).
2. `jikji_state_cls` (`YOLO11n-cls`, `224px`, zero-bbox device/anomaly state classifier).
3. Unmodified pretrained `yolo11n` (`person`, COCO class `0`) safety guard (`is_human_or_hand=True`).

Resolves per-host `.trt`/`.engine` cache first (`$JIKJI_ARTIFACTS_DIR/models/trt_cache/`), then promoted `.onnx`
releases (`$JIKJI_ARTIFACTS_DIR/models/releases/vision/`), and falls back cleanly to `[]` with zero network I/O
when weights have not been promoted yet.
"""
from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
from typing import Any
import numpy as np

from modules.common.contracts.ontology import load_workcell_ontology
from modules.common.runtime_env.resolver import resolve_artifacts_dir
from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin

STATE_CLS_BUCKET_TO_C02: dict[str, dict[str, str | None]] = {
    "front_cover_closed": {
        "state_field": "front_cover_state",
        "canonical_value": "CLOSED",
        "advisory_trigger_reason": None,
    },
    "front_cover_open": {
        "state_field": "front_cover_state",
        "canonical_value": "OPEN_90_DEG",
        "advisory_trigger_reason": None,
    },
    "front_cover_ajar_unlatched": {
        "state_field": "front_cover_state",
        "canonical_value": "AJAR_UNLATCHED",
        "advisory_trigger_reason": "SUBSKILL_VERIFIER_ANOMALY: front_cover_ajar_unlatched",
    },
    "input_tray_unlatched_33mm": {
        "state_field": "tray_paper_state",
        "canonical_value": "UNKNOWN",
        "advisory_trigger_reason": "SUBSKILL_VERIFIER_ANOMALY: input_tray_unlatched_33mm",
    },
    "tray_paper_empty": {
        "state_field": "tray_paper_state",
        "canonical_value": "EMPTY",
        "advisory_trigger_reason": None,
    },
    "tray_paper_loaded": {
        "state_field": "tray_paper_state",
        "canonical_value": "PAPER_LOADED",
        "advisory_trigger_reason": None,
    },
    "output_bin_empty": {
        "state_field": "output_bin_state",
        "canonical_value": "EMPTY",
        "advisory_trigger_reason": None,
    },
    "output_bin_paper_present": {
        "state_field": "output_bin_state",
        "canonical_value": "PAPER_PRESENT",
        "advisory_trigger_reason": None,
    },
}


def map_state_cls_bucket_to_c02_canonical(bucket_label: str | None) -> dict[str, str | None] | None:
    """Translate `jikji_state_cls` folder bucket name into `C02` `canonical_states` & `/v1/advise_exception` trigger."""
    if not bucket_label:
        return None
    entry = STATE_CLS_BUCKET_TO_C02.get(bucket_label.strip())
    return dict(entry) if entry is not None else None


class TrtDualStudentDetector(PerceptionDetectorPlugin):
    """Loads per-host FP16 `.trt`/`.onnx` unified vision engines and preserves unedited `person` safety detection."""

    backend_id = "trt_student"

    def __init__(
        self,
        trt_cache_dir: Path | None = None,
        *,
        releases_dir: Path | None = None,
        pose_model_path: Path | None = None,
        state_cls_model_path: Path | None = None,
        safety_person_model_path: Path | None = None,
        min_conf: float = 0.35,
        pose_runner_fn: Callable[[np.ndarray, str], list[DetectedPart2D]] | None = None,
        state_runner_fn: Callable[[np.ndarray, str], tuple[str | None, float]] | None = None,
    ) -> None:
        artifacts_root = resolve_artifacts_dir()
        self.trt_cache_dir = Path(trt_cache_dir) if trt_cache_dir is not None else (artifacts_root / "models" / "trt_cache")
        self.releases_dir = Path(releases_dir) if releases_dir is not None else (artifacts_root / "models" / "releases" / "vision")
        self.min_conf = float(min_conf)
        self._ontology = load_workcell_ontology()
        self._class_map = self._ontology.yolo_class_map

        self._pose_model_path = self._resolve_artifact_path("jikji_vision_pose", explicit=pose_model_path)
        self._state_cls_model_path = self._resolve_artifact_path("jikji_state_cls", explicit=state_cls_model_path)
        self._safety_model_path = self._resolve_artifact_path("yolo11n", explicit=safety_person_model_path, check_releases=False)

        self._pose_runner_fn = pose_runner_fn
        self._state_runner_fn = state_runner_fn
        self._pose_engine: Any | None = None
        self._state_engine: Any | None = None
        self._safety_engine: Any | None = None
        self._engines_initialized: bool = False

    def _resolve_artifact_path(
        self,
        stem: str,
        *,
        explicit: Path | None,
        check_releases: bool = True,
    ) -> Path | None:
        if explicit is not None and Path(explicit).is_file():
            return Path(explicit)
        for ext in (".trt", ".engine", ".onnx", ".pt"):
            cand = self.trt_cache_dir / f"{stem}{ext}"
            if cand.is_file():
                return cand
        if check_releases:
            rel_onnx = self.releases_dir / stem / f"{stem}.onnx"
            if rel_onnx.is_file():
                return rel_onnx
            rel_pt = self.releases_dir / stem / f"{stem}_best.pt"
            if rel_pt.is_file():
                return rel_pt
        return None

    def _lazy_init_engines(self) -> None:
        if self._engines_initialized:
            return
        self._engines_initialized = True
        if self._pose_model_path is None and self._state_cls_model_path is None and self._safety_model_path is None:
            return
        try:
            os.environ.setdefault("YOLO_AUTOINSTALL", "False")
            from ultralytics import YOLO  # type: ignore[import-not-found]

            if self._pose_model_path is not None:
                self._pose_engine = YOLO(str(self._pose_model_path), task="pose")
            if self._state_cls_model_path is not None:
                self._state_engine = YOLO(str(self._state_cls_model_path), task="classify")
            if self._safety_model_path is not None:
                self._safety_engine = YOLO(str(self._safety_model_path), task="detect")
        except Exception:
            self._pose_engine = None
            self._state_engine = None
            self._safety_engine = None

    def classify_device_state(
        self,
        rgb_uint8: np.ndarray,
        camera_role: str = "d455f_wrist",
    ) -> tuple[str | None, float]:
        """Run `jikji_state_cls` (`YOLO11n-cls` `224px`) when available; returns `(state_label, confidence)`."""
        if self._state_runner_fn is not None:
            return self._state_runner_fn(rgb_uint8, camera_role)
        self._lazy_init_engines()
        if self._state_engine is None:
            return None, 0.0
        try:
            # Ultralytics `predict(np.ndarray)` expects OpenCV BGR channel ordering (`[..., ::-1]`)
            bgr_in = np.ascontiguousarray(rgb_uint8[..., ::-1])
            res_list = self._state_engine.predict(bgr_in, imgsz=224, verbose=False)
            if not res_list or getattr(res_list[0], "probs", None) is None:
                return None, 0.0
            probs = res_list[0].probs
            top1_idx = int(probs.top1)
            top1_conf = float(probs.top1conf)
            names = getattr(res_list[0], "names", {}) or {}
            return str(names.get(top1_idx, f"state_{top1_idx}")), top1_conf
        except Exception:
            return None, 0.0

    def classify_c02_canonical_state(
        self,
        rgb_uint8: np.ndarray,
        camera_role: str = "d455f_wrist",
    ) -> dict[str, Any] | None:
        """Run `jikji_state_cls` and return `C02` `canonical_states` mapping (`AJAR_UNLATCHED`, `EMPTY`, etc.)."""
        bucket, conf = self.classify_device_state(rgb_uint8, camera_role=camera_role)
        mapped = map_state_cls_bucket_to_c02_canonical(bucket)
        if mapped is None:
            return None
        return {
            "raw_bucket": bucket,
            "confidence": round(float(conf), 4),
            **mapped,
        }

    def detect(self, rgb_uint8: np.ndarray, camera_role: str = "d405_gripper") -> list[DetectedPart2D]:
        state_lbl, _ = self.classify_device_state(rgb_uint8, camera_role=camera_role)
        out: list[DetectedPart2D] = []

        if self._pose_runner_fn is not None:
            for d in self._pose_runner_fn(rgb_uint8, camera_role):
                if state_lbl and d.predicted_device_state is None and not d.is_human_or_hand:
                    out.append(
                        DetectedPart2D(
                            label=d.label,
                            confidence=d.confidence,
                            bbox_xyxy_px=d.bbox_xyxy_px,
                            keypoints_xy_px=d.keypoints_xy_px,
                            is_human_or_hand=d.is_human_or_hand,
                            keypoints_vis_conf=d.keypoints_vis_conf,
                            predicted_device_state=state_lbl,
                        )
                    )
                else:
                    out.append(d)
            return out

        self._lazy_init_engines()
        bgr_in = np.ascontiguousarray(rgb_uint8[..., ::-1]) if (self._safety_engine is not None or self._pose_engine is not None) else rgb_uint8
        if self._safety_engine is not None:
            try:
                s_res = self._safety_engine.predict(bgr_in, imgsz=640, conf=self.min_conf, classes=[0], verbose=False)
                if s_res and getattr(s_res[0], "boxes", None) is not None:
                    boxes = s_res[0].boxes
                    xyxy_arr = boxes.xyxy.detach().cpu().numpy()
                    conf_arr = boxes.conf.detach().cpu().numpy()
                    for idx in range(len(xyxy_arr)):
                        b = xyxy_arr[idx]
                        out.append(
                            DetectedPart2D(
                                label="person",
                                confidence=float(conf_arr[idx]),
                                bbox_xyxy_px=(float(b[0]), float(b[1]), float(b[2]), float(b[3])),
                                is_human_or_hand=True,
                            )
                        )
            except Exception:
                pass

        if self._pose_engine is None:
            return out

        try:
            p_res = self._pose_engine.predict(bgr_in, imgsz=640, conf=self.min_conf, verbose=False)
            if not p_res or getattr(p_res[0], "boxes", None) is None:
                return out
            r0 = p_res[0]
            boxes = r0.boxes
            xyxy_arr = boxes.xyxy.detach().cpu().numpy()
            conf_arr = boxes.conf.detach().cpu().numpy()
            cls_arr = boxes.cls.detach().cpu().numpy().astype(int)
            kpts_xy_arr = (
                r0.keypoints.xy.detach().cpu().numpy()
                if getattr(r0, "keypoints", None) is not None and getattr(r0.keypoints, "xy", None) is not None
                else None
            )
            kpts_conf_arr = (
                r0.keypoints.conf.detach().cpu().numpy()
                if getattr(r0, "keypoints", None) is not None and getattr(r0.keypoints, "conf", None) is not None
                else None
            )

            for idx in range(len(xyxy_arr)):
                cid = int(cls_arr[idx])
                lbl = self._class_map.get(cid, str((getattr(r0, "names", {}) or {}).get(cid, f"class_{cid}")))
                b = xyxy_arr[idx]
                kps_xy: tuple[tuple[float, float], ...] = ()
                kps_cf: tuple[float, ...] = ()
                if kpts_xy_arr is not None and idx < len(kpts_xy_arr):
                    kps_xy = tuple((float(pt[0]), float(pt[1])) for pt in kpts_xy_arr[idx][:3])
                if kpts_conf_arr is not None and idx < len(kpts_conf_arr):
                    kps_cf = tuple(float(c) for c in kpts_conf_arr[idx][:3])
                out.append(
                    DetectedPart2D(
                        label=lbl,
                        confidence=float(conf_arr[idx]),
                        bbox_xyxy_px=(float(b[0]), float(b[1]), float(b[2]), float(b[3])),
                        keypoints_xy_px=kps_xy,
                        is_human_or_hand=False,
                        keypoints_vis_conf=kps_cf,
                        predicted_device_state=state_lbl,
                    )
                )
        except Exception:
            return out

        return out


# Canonical ADR-009 alias
TrtUnifiedVisionDetector = TrtDualStudentDetector
