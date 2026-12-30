"""Dual-Tier 3-Mode (`hybrid | vllm_primary | yolo_only`) Visual Affordance Grounder (`ADR-007 Gate 1`)."""
from __future__ import annotations

import base64
from dataclasses import dataclass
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
from modules.common.io_png import write_rgb8_png
from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin
from modules.robot_runtime.perception.geometry_3d.seam_reset_3d import (
    Guarded3DGroundingResult,
    project_grounded_2d_to_3d_guarded,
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
    """Unified output of 1st-line YOLO (`10ms`) + 2nd-line `Qwen3-VL` (`~0.9s`) + 3-Layer 3D Depth Guard."""

    status: str  # "GROUNDED_OK" | "BLOCKED_HUMAN_PRESENT" | "REJECT_OUT_OF_ENVELOPE" | "REJECT_NO_VALID_DEPTH" | "FALLBACK_NOMINAL"
    source_tier: str  # "yolo_1st_line" | "vllm_level3" | "first_line_safety_veto" | "yolo_only_miss" | "vllm_level3_rejected_by_3d_guard"
    grounding_2d: VisualGrounding2D | None
    grounded_3d: Guarded3DGroundingResult | None
    runtime_tuning: SkillRuntimeTuning
    reasoning_note: str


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
    ) -> None:
        self.first_line_detector = first_line_detector
        self.mode = GroundingMode(mode)
        self.yolo_min_confidence = float(yolo_min_confidence)
        self.anchor_envelope_radius_m = float(anchor_envelope_radius_m)
        self.patch_radius_px = int(patch_radius_px)
        self.foreground_quantile = float(foreground_quantile)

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

        # 2. Fast 1st-line YOLO path (`10ms`) when nominal (`retry_attempt == 0` and no failure recovery)
        if self.mode in (GroundingMode.HYBRID, GroundingMode.YOLO_ONLY) and retry_attempt == 0 and not failure_context:
            candidates = [
                d for d in detections if (not d.is_human_or_hand) and float(d.confidence) >= self.yolo_min_confidence
            ]
            if target_hint:
                hint_lower = target_hint.lower()
                hint_matches = [d for d in candidates if hint_lower in d.label.lower() or d.label.lower() in hint_lower]
                if hint_matches:
                    candidates = hint_matches
            if candidates:
                best = max(candidates, key=lambda d: float(d.confidence))
                g2d = _detected_part_to_grounding_2d(best, width=w, height=h, subskill_id=subskill_id)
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
                    return DualTierGroundingOutcome(
                        status="GROUNDED_OK",
                        source_tier="yolo_1st_line",
                        grounding_2d=g2d,
                        grounded_3d=res_3d,
                        runtime_tuning=SkillRuntimeTuning(),
                        reasoning_note=f"1st-line YOLO located `{best.label}` (conf={best.confidence:.2f}).",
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

        # 3. 2nd-line Level 3 `Qwen3-VL` Grounding & Parameterizer (`vllm_primary` or `hybrid` fallback / active retry)
        vllm_resp: GroundingAndTuningResponse | None = None
        image_b64 = _encode_rgb_array_to_b64(rgb_uint8)
        if vllm_grounding_fn is not None:
            vllm_resp = vllm_grounding_fn(
                dispatch_id=dispatch_id,
                subskill_id=subskill_id,
                target_hint=target_hint,
                camera_role=camera_role,
                retry_attempt=retry_attempt,
                failure_context=failure_context,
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
                failure_context=failure_context,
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

        res_3d = project_grounded_2d_to_3d_guarded(
            safe_resp.grounding_2d,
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
                grounding_2d=safe_resp.grounding_2d,
                grounded_3d=res_3d,
                runtime_tuning=safe_resp.runtime_tuning,
                reasoning_note=f"{safe_resp.vllm_reasoning_note} [3D Guard veto: {res_3d.status}]",
            )

        return DualTierGroundingOutcome(
            status=safe_resp.status,
            source_tier="vllm_level3",
            grounding_2d=safe_resp.grounding_2d,
            grounded_3d=res_3d,
            runtime_tuning=safe_resp.runtime_tuning,
            reasoning_note=safe_resp.vllm_reasoning_note,
        )
