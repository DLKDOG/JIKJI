"""Dual-Tier 3-Mode (`hybrid | vllm_primary | yolo_only`) Visual Affordance Grounder (`ADR-007` & `ADR-009`).

Implements the finalized `Vision <-> vLLM` Interface Contract:
1. 1st-line `YOLO11s-pose` runs on raw unrotated `1280x720` frames (`fliplr=0.0, flipud=0.0`) and deprojects
   full `K=3` `(kp0, kp1, kp2)` into 6DoF `T_base_part` + `seam_delta_6d`.
2. Every image sent to `vLLM (:8000)` is normalized to **Upright (`ROTATE_180` on `D405`, `0 deg` on `D455f`)**:
   - `/v1/read_scale_lcd` (`Task 3-C`): crops `kp1~kp2` from full `1280x720` FIRST with `18%` padding (`15~20%`),
     rotates `180 deg` upright on `D405`, and sends unresized (`~320x160 px`); falls back to `ROTATE_180` + `640px`
     full frame when `class 8` is missed.
   - `/v1/ground_and_parameterize` & `/v1/advise_exception`: sends clean upright `max_side_px=640` (`640x360`) image
     with ZERO visual overlay markers, attaching prior YOLO `K=3` coordinates strictly as text in `failure_context`
     (`prev_yolo_k3_norm1000={...}`), and inverts `D405` `[0, 1000]` responses back to raw pixels via
     `point_raw=[1000-px, 1000-py]` and `bbox_raw=[1000-x2, 1000-y2, 1000-x1, 1000-y1]`.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, replace
from pathlib import Path
import tempfile
from typing import Any, Callable, Sequence
import numpy as np

from modules.common.contracts.tier1_schemas import (
    AffordanceType,
    GroundingAndTuningResponse,
    GroundingMode,
    PreSkillAssist,
    SceneSafetyStatus,
    SkillRuntimeTuning,
    VisualGrounding2D,
)
from modules.common.io_png import crop_padded_roi, resize_max_side_rgb8, rotate_image_180, write_rgb8_png
from modules.common.math3d.seam_delta import compute_seam_delta_6d
from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin
from modules.robot_runtime.perception.geometry_3d.seam_reset_3d import (
    Guarded3DGroundingResult,
    project_grounded_2d_to_3d_guarded,
    project_k3_keypoints_to_part_frame_guarded,
)

SUBSKILL_DEFAULT_AFFORDANCE: dict[str, AffordanceType] = {
    "1-A": AffordanceType.PINCH_EDGE,
    "1-C": AffordanceType.PINCH_EDGE,
    "2-A": AffordanceType.PINCH_EDGE,
    "2-C": AffordanceType.PRESS_BUTTON,
    "3-B": AffordanceType.CENTER_HANDLE,
    "3-C": AffordanceType.CROP_ROI,
    "3-D": AffordanceType.CENTER_HANDLE,
    "4-A": AffordanceType.CENTER_HANDLE,
    "4-B": AffordanceType.CENTER_HANDLE,
}


@dataclass(frozen=True)
class DualTierGroundingOutcome:
    """Unified output of 1st-line YOLO (`<=10ms`, `K=3` 6DoF) + 2nd-line `Qwen3-VL` (`~0.9s`) + 3-Layer 3D Depth Guard."""

    status: str  # "GROUNDED_OK" | "BLOCKED_HUMAN_PRESENT" | "REJECT_OUT_OF_ENVELOPE" | "REJECT_NO_VALID_DEPTH" | "FALLBACK_NOMINAL"
    source_tier: str  # "yolo_1st_line" | "vllm_level3" | "first_line_safety_veto" | "yolo_only_miss" | "vllm_level3_rejected_by_3d_guard"
    grounding_2d: VisualGrounding2D | None
    grounded_3d: Guarded3DGroundingResult | None
    runtime_tuning: SkillRuntimeTuning
    reasoning_note: str
    seam_delta_6d: tuple[float, float, float, float, float, float] | None = None
    detected_keypoints_uv_px: tuple[tuple[float, float], ...] = ()
    predicted_device_state: str | None = None


def is_d405_inverted_camera(camera_role: str) -> bool:
    return camera_role.strip().lower().startswith("d405")


def extract_upright_scale_lcd_crop(
    rgb_uint8: np.ndarray,
    keypoints_xy_px: Sequence[Sequence[float]],
    *,
    camera_role: str = "d405_gripper",
    pad_ratio: float = 0.18,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Crop `class 8` digital scale blue LCD from full `1280x720` (`15~20%` pad), rotating `180 deg` upright on `D405` without downscaling."""
    if len(keypoints_xy_px) < 3:
        raise ValueError(f"Scale LCD crop requires K=3 keypoints (kp0, kp1, kp2); got {len(keypoints_xy_px)}")
    kp1 = (float(keypoints_xy_px[1][0]), float(keypoints_xy_px[1][1]))
    kp2 = (float(keypoints_xy_px[2][0]), float(keypoints_xy_px[2][1]))
    return crop_padded_roi(
        rgb_uint8,
        kp1,
        kp2,
        pad_ratio=pad_ratio,
        rotate_180=is_d405_inverted_camera(camera_role),
    )


def prepare_scale_lcd_vllm_frame(
    rgb_uint8: np.ndarray,
    keypoints_xy_px: Sequence[Sequence[float]] | None = None,
    *,
    camera_role: str = "d405_gripper",
    pad_ratio: float = 0.18,
    fallback_max_side_px: int = 640,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Prepare upright scale LCD image for `/v1/read_scale_lcd` (unresized native ROI crop, or `ROTATE_180 + 640px` fallback)."""
    d405 = is_d405_inverted_camera(camera_role)
    if keypoints_xy_px is not None and len(keypoints_xy_px) >= 3:
        crop_u8, roi_xyxy = extract_upright_scale_lcd_crop(
            rgb_uint8,
            keypoints_xy_px,
            camera_role=camera_role,
            pad_ratio=pad_ratio,
        )
        return crop_u8, {
            "mode": "k3_lcd_crop_upright",
            "roi_xyxy_raw": roi_xyxy,
            "rotated_180": d405,
            "image_wh": (int(crop_u8.shape[1]), int(crop_u8.shape[0])),
        }

    upright = rotate_image_180(rgb_uint8) if d405 else np.ascontiguousarray(rgb_uint8)
    resized = resize_max_side_rgb8(upright, max_side_px=fallback_max_side_px)
    return resized, {
        "mode": "full_frame_upright_640_fallback",
        "roi_xyxy_raw": None,
        "rotated_180": d405,
        "image_wh": (int(resized.shape[1]), int(resized.shape[0])),
    }


def encode_upright_scale_lcd_crop_b64(
    rgb_uint8: np.ndarray,
    keypoints_xy_px: Sequence[Sequence[float]] | None = None,
    *,
    camera_role: str = "d405_gripper",
    pad_ratio: float = 0.18,
    fallback_max_side_px: int = 640,
) -> tuple[str, dict[str, Any]]:
    """Encode upright scale LCD crop (or `640px` upright fallback) to PNG Base64 for `/v1/read_scale_lcd`."""
    img_u8, meta = prepare_scale_lcd_vllm_frame(
        rgb_uint8,
        keypoints_xy_px,
        camera_role=camera_role,
        pad_ratio=pad_ratio,
        fallback_max_side_px=fallback_max_side_px,
    )
    return _encode_rgb_array_to_b64(img_u8), meta


def prepare_upright_vllm_scene_image(
    rgb_uint8: np.ndarray,
    *,
    camera_role: str = "d405_gripper",
    max_side_px: int = 640,
) -> tuple[np.ndarray, bool]:
    """Prepare clean upright `max_side_px=640` (`640x360`) scene image for `/v1/ground_and_parameterize` & `/v1/advise_exception`."""
    d405 = is_d405_inverted_camera(camera_role)
    upright = rotate_image_180(rgb_uint8) if d405 else np.ascontiguousarray(rgb_uint8)
    resized = resize_max_side_rgb8(upright, max_side_px=max_side_px)
    return resized, d405


def unrotate_grounding_2d_from_d405_upright(grounding_2d: VisualGrounding2D) -> VisualGrounding2D:
    """Invert upright `D405` `[0, 1000]` `vLLM` coordinates back into raw `180 deg` `D405` pixel/Depth space (`vLLM` Agreement 2-A).

    - `action_point_raw = (1000 - px, 1000 - py)`
    - `bbox_raw = (1000 - x2, 1000 - y2, 1000 - x1, 1000 - y1)` (swaps `x1<->x2` & `y1<->y2` to preserve ordering!)
    """
    normed = grounding_2d.normalized_clamped()
    x1, y1, x2, y2 = normed.bbox_norm_1000
    px, py = normed.action_point_norm_1000
    return replace(
        normed,
        bbox_norm_1000=(1000 - x2, 1000 - y2, 1000 - x1, 1000 - y1),
        action_point_norm_1000=(1000 - px, 1000 - py),
    ).normalized_clamped()


def format_prev_yolo_k3_hint_for_vllm(
    det: DetectedPart2D,
    *,
    width: int,
    height: int,
    rotated_180_for_vllm: bool,
) -> str:
    """Format clean text-only `prev_yolo_k3_norm1000={...}` hint in the upright coordinate space seen by `vLLM` (`Agreement 2-B`)."""
    if len(det.keypoints_xy_px) < 3:
        return ""
    w_span = max(int(width) - 1, 1)
    h_span = max(int(height) - 1, 1)
    pts_norm: list[tuple[int, int]] = []
    for u_px, v_px in det.keypoints_xy_px[:3]:
        nx = int(round(np.clip((float(u_px) / w_span) * 1000.0, 0.0, 1000.0)))
        ny = int(round(np.clip((float(v_px) / h_span) * 1000.0, 0.0, 1000.0)))
        if rotated_180_for_vllm:
            nx, ny = 1000 - nx, 1000 - ny
        pts_norm.append((nx, ny))
    return (
        f"prev_yolo_k3_norm1000={{kp0:[{pts_norm[0][0]},{pts_norm[0][1]}], "
        f"kp1:[{pts_norm[1][0]},{pts_norm[1][1]}], "
        f"kp2:[{pts_norm[2][0]},{pts_norm[2][1]}], conf:{float(det.confidence):.2f}}}"
    )


def _detected_part_to_grounding_2d(
    det: DetectedPart2D,
    width: int,
    height: int,
    subskill_id: str,
) -> VisualGrounding2D:
    w_span = max(int(width) - 1, 1)
    h_span = max(int(height) - 1, 1)
    x1_px, y1_px, x2_px, y2_px = det.bbox_xyxy_px
    if det.keypoints_xy_px:
        u_px, v_px = det.keypoints_xy_px[0]
    else:
        u_px = 0.5 * (float(x1_px) + float(x2_px))
        v_px = 0.5 * (float(y1_px) + float(y2_px))

    bx1 = int(round((float(x1_px) / w_span) * 1000.0))
    by1 = int(round((float(y1_px) / h_span) * 1000.0))
    bx2 = int(round((float(x2_px) / w_span) * 1000.0))
    by2 = int(round((float(y2_px) / h_span) * 1000.0))
    px = int(round((float(u_px) / w_span) * 1000.0))
    py = int(round((float(v_px) / h_span) * 1000.0))
    affordance = SUBSKILL_DEFAULT_AFFORDANCE.get(subskill_id, AffordanceType.CENTER_HANDLE)
    return VisualGrounding2D(
        target_label=det.label,
        affordance_type=affordance,
        bbox_norm_1000=(bx1, by1, bx2, by2),
        action_point_norm_1000=(px, py),
        confidence=float(det.confidence),
    ).normalized_clamped()


def _encode_rgb_array_to_b64(rgb_uint8: np.ndarray) -> str:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "frame.png"
        write_rgb8_png(p, rgb_uint8)
        return base64.b64encode(p.read_bytes()).decode("ascii")


def _select_best_yolo_candidate(
    detections: Sequence[DetectedPart2D],
    *,
    min_conf: float,
    target_hint: str,
) -> DetectedPart2D | None:
    candidates = [d for d in detections if (not d.is_human_or_hand) and float(d.confidence) >= min_conf]
    if not candidates:
        return None
    if target_hint:
        hint_lower = target_hint.lower()
        hint_matches = [d for d in candidates if hint_lower in d.label.lower() or d.label.lower() in hint_lower]
        if hint_matches:
            candidates = hint_matches
    return max(candidates, key=lambda d: float(d.confidence))


class DualTierVisualGrounder:
    """Orchestrates `hybrid`, `vllm_primary`, and `yolo_only` grounding while preserving `0ms` 1st-line safety veto."""

    def __init__(
        self,
        first_line_detector: PerceptionDetectorPlugin,
        *,
        mode: str | GroundingMode = GroundingMode.HYBRID,
        yolo_min_confidence: float = 0.65,
        anchor_envelope_radius_m: float = 0.030,
        patch_radius_px: int = 3,
        foreground_quantile: float = 0.30,
        vllm_max_side_px: int = 640,
    ) -> None:
        self.first_line_detector = first_line_detector
        self.mode = GroundingMode(mode)
        self.yolo_min_confidence = float(yolo_min_confidence)
        self.anchor_envelope_radius_m = float(anchor_envelope_radius_m)
        self.patch_radius_px = int(patch_radius_px)
        self.foreground_quantile = float(foreground_quantile)
        self.vllm_max_side_px = int(vllm_max_side_px)

    def locate_and_tune(
        self,
        *,
        rgb_uint8: np.ndarray,
        depth_mm: np.ndarray,
        k_3x3: np.ndarray,
        t_base_cam: np.ndarray,
        subskill_id: str,
        dispatch_id: str = "disp_rt",
        target_hint: str = "",
        camera_role: str = "d405_gripper",
        expected_anchor_xyz_m: Sequence[float] | None = None,
        current_tcp_se3: np.ndarray | None = None,
        approach_normal_base: Sequence[float] | None = None,
        retry_attempt: int = 0,
        failure_context: str = "",
        first_line_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR,
        supervisor_port: Any | None = None,
        vllm_grounding_fn: Callable[..., GroundingAndTuningResponse] | None = None,
    ) -> DualTierGroundingOutcome:
        # 1. Mandatory 1st-line pure vision safety inspection across ALL 3 modes (`ADR-007 Gate 1`)
        detections = self.first_line_detector.detect(rgb_uint8, camera_role=camera_role)
        human_detected = (first_line_status == SceneSafetyStatus.HUMAN_PRESENT) or any(
            d.is_human_or_hand for d in detections
        )
        if human_detected:
            return DualTierGroundingOutcome(
                status="BLOCKED_HUMAN_PRESENT",
                source_tier="first_line_safety_veto",
                grounding_2d=None,
                grounded_3d=None,
                runtime_tuning=SkillRuntimeTuning(
                    speed_scale=0.30,
                    force_limit_scale=0.60,
                    entry_offset_mm=(0.0, 0.0, 0.0),
                    pitch_bias_deg=0.0,
                    pre_skill_assist=PreSkillAssist.NONE,
                ),
                reasoning_note="1st-line pure vision detected HUMAN_PRESENT; Level 3 motion blocked immediately.",
            )

        h, w = rgb_uint8.shape[:2]
        best_yolo = _select_best_yolo_candidate(
            detections,
            min_conf=self.yolo_min_confidence,
            target_hint=target_hint,
        )

        # 2. Fast 1st-line YOLO path (`<=10ms`, preserving full `K=3` 6DoF `T_base_part`) when nominal
        if self.mode in (GroundingMode.HYBRID, GroundingMode.YOLO_ONLY) and retry_attempt == 0 and not failure_context:
            if best_yolo is not None:
                g2d = _detected_part_to_grounding_2d(best_yolo, width=w, height=h, subskill_id=subskill_id)
                if len(best_yolo.keypoints_xy_px) >= 3:
                    res_3d = project_k3_keypoints_to_part_frame_guarded(
                        g2d,
                        best_yolo.keypoints_xy_px,
                        depth_mm,
                        k_3x3,
                        t_base_cam,
                        target_label=best_yolo.label,
                        approach_normal_base=approach_normal_base,
                        expected_anchor_xyz_m=expected_anchor_xyz_m,
                        anchor_envelope_radius_m=self.anchor_envelope_radius_m,
                        patch_radius_px=self.patch_radius_px,
                        foreground_quantile=self.foreground_quantile,
                    )
                else:
                    res_3d = project_grounded_2d_to_3d_guarded(
                        g2d,
                        depth_mm,
                        k_3x3,
                        t_base_cam,
                        expected_anchor_xyz_m=expected_anchor_xyz_m,
                        anchor_envelope_radius_m=self.anchor_envelope_radius_m,
                        patch_radius_px=self.patch_radius_px,
                        foreground_quantile=self.foreground_quantile,
                    )

                if res_3d.status == "OK":
                    delta_6d_tuple: tuple[float, float, float, float, float, float] | None = None
                    if current_tcp_se3 is not None and res_3d.part_frame_base_se3 is not None:
                        d6 = compute_seam_delta_6d(current_tcp_se3, res_3d.part_frame_base_se3)
                        delta_6d_tuple = tuple(round(float(v), 6) for v in d6)  # type: ignore[assignment]
                    return DualTierGroundingOutcome(
                        status="GROUNDED_OK",
                        source_tier="yolo_1st_line",
                        grounding_2d=g2d,
                        grounded_3d=res_3d,
                        runtime_tuning=SkillRuntimeTuning(),
                        reasoning_note=f"1st-line YOLO located `{best_yolo.label}` (conf={best_yolo.confidence:.2f}, mode={res_3d.k3_geometry_mode}).",
                        seam_delta_6d=delta_6d_tuple,
                        detected_keypoints_uv_px=tuple(best_yolo.keypoints_xy_px),
                        predicted_device_state=best_yolo.predicted_device_state,
                    )

        if self.mode == GroundingMode.YOLO_ONLY:
            return DualTierGroundingOutcome(
                status="FALLBACK_NOMINAL",
                source_tier="yolo_only_miss",
                grounding_2d=None,
                grounded_3d=None,
                runtime_tuning=SkillRuntimeTuning(),
                reasoning_note="YOLO_ONLY mode: no valid 1st-line target passed confidence and 3D envelope checks.",
            )

        # 3. 2nd-line Level 3 `Qwen3-VL` Grounding & Parameterizer (`ROTATE_180` upright + `640px` clean image + text K=3 hint)
        upright_scene_u8, rotated_180 = prepare_upright_vllm_scene_image(
            rgb_uint8,
            camera_role=camera_role,
            max_side_px=self.vllm_max_side_px,
        )
        image_b64 = _encode_rgb_array_to_b64(upright_scene_u8)

        # Attach prior YOLO K=3 numeric hint strictly as text (ZERO visual overlay drawn on image!)
        hint_det = best_yolo or _select_best_yolo_candidate(detections, min_conf=0.25, target_hint=target_hint)
        enriched_failure_context = failure_context
        if hint_det is not None and len(hint_det.keypoints_xy_px) >= 3 and (retry_attempt >= 1 or failure_context):
            k3_hint_txt = format_prev_yolo_k3_hint_for_vllm(
                hint_det,
                width=w,
                height=h,
                rotated_180_for_vllm=rotated_180,
            )
            if k3_hint_txt:
                enriched_failure_context = f"{failure_context} | {k3_hint_txt}" if failure_context else k3_hint_txt

        vllm_resp: GroundingAndTuningResponse | None = None
        if vllm_grounding_fn is not None:
            vllm_resp = vllm_grounding_fn(
                dispatch_id=dispatch_id,
                subskill_id=subskill_id,
                target_hint=target_hint,
                camera_role=camera_role,
                retry_attempt=retry_attempt,
                failure_context=enriched_failure_context,
                first_line_status=first_line_status,
                image_b64=image_b64,
            )
        elif supervisor_port is not None and hasattr(supervisor_port, "request_grounding_and_tuning"):
            vllm_resp = supervisor_port.request_grounding_and_tuning(
                dispatch_id=dispatch_id,
                subskill_id=subskill_id,
                target_hint=target_hint,
                camera_role=camera_role,
                retry_attempt=retry_attempt,
                failure_context=enriched_failure_context,
                first_line_status=first_line_status,
                image_b64=image_b64,
            )

        if vllm_resp is None:
            return DualTierGroundingOutcome(
                status="FALLBACK_NOMINAL",
                source_tier="no_supervisor_port",
                grounding_2d=None,
                grounded_3d=None,
                runtime_tuning=SkillRuntimeTuning(),
                reasoning_note="No Level 3 supervisor port attached; falling back to nominal anchor.",
            )

        safe_resp = vllm_resp.enforce_safety_bounds(first_line_status)
        if safe_resp.grounding_2d is None or safe_resp.status == "BLOCKED_HUMAN_PRESENT":
            return DualTierGroundingOutcome(
                status=safe_resp.status,
                source_tier="vllm_level3",
                grounding_2d=safe_resp.grounding_2d,
                grounded_3d=None,
                runtime_tuning=safe_resp.runtime_tuning,
                reasoning_note=safe_resp.vllm_reasoning_note,
            )

        # Invert upright `D405` `[0, 1000]` response back into raw `180 deg` `D405` pixel/Depth space before 3D guard
        raw_grounding_2d = (
            unrotate_grounding_2d_from_d405_upright(safe_resp.grounding_2d)
            if rotated_180
            else safe_resp.grounding_2d
        )

        res_3d = project_grounded_2d_to_3d_guarded(
            raw_grounding_2d,
            depth_mm,
            k_3x3,
            t_base_cam,
            expected_anchor_xyz_m=expected_anchor_xyz_m,
            anchor_envelope_radius_m=self.anchor_envelope_radius_m,
            patch_radius_px=self.patch_radius_px,
            foreground_quantile=self.foreground_quantile,
        )
        if res_3d.status != "OK":
            return DualTierGroundingOutcome(
                status=res_3d.status,
                source_tier="vllm_level3_rejected_by_3d_guard",
                grounding_2d=raw_grounding_2d,
                grounded_3d=res_3d,
                runtime_tuning=safe_resp.runtime_tuning,
                reasoning_note=f"{safe_resp.vllm_reasoning_note} [3D Guard veto: {res_3d.status}]",
            )

        return DualTierGroundingOutcome(
            status=safe_resp.status,
            source_tier="vllm_level3",
            grounding_2d=raw_grounding_2d,
            grounded_3d=res_3d,
            runtime_tuning=safe_resp.runtime_tuning,
            reasoning_note=safe_resp.vllm_reasoning_note,
        )
