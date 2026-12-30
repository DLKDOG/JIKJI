"""Default Standalone Supervisor Port (`vLLM` & `Control Tower` OFF — deterministic safe local fallback)."""
from __future__ import annotations

from typing import Any, Sequence
import numpy as np

from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    GroundingAndTuningResponse,
    PreSkillAssist,
    SceneSafetyStatus,
    SkillRuntimeTuning,
)
from modules.common.workcell.zones import ZoneId
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort


def _local_vote_scale_readings(
    frame_readings_g: Sequence[float] | None,
    *,
    valid_window_g: tuple[float, float] = (330.0, 550.0),
    min_consensus: int = 4,
    tol_g: float = 1.0,
) -> dict[str, Any]:
    raw = [float(x) for x in (frame_readings_g or []) if valid_window_g[0] <= float(x) <= valid_window_g[1]]
    if len(raw) < min_consensus:
        return {
            "accepted": False,
            "consensus_weight_g": None,
            "voted_frames_valid": len(raw),
            "raw_frame_readings_g": raw,
            "retry_action": "GLARE_SHIFT_1CM_RETRY" if frame_readings_g else "MANUAL_OPERATOR_CONFIRM",
            "engine_backend": "standalone_local_fallback",
        }
    best: list[float] = []
    for a in raw:
        cluster = [v for v in raw if abs(v - a) <= tol_g]
        if len(cluster) > len(best):
            best = cluster
    if len(best) < min_consensus:
        return {
            "accepted": False,
            "consensus_weight_g": None,
            "voted_frames_valid": len(best),
            "raw_frame_readings_g": raw,
            "retry_action": "GLARE_SHIFT_1CM_RETRY",
            "engine_backend": "standalone_local_fallback",
        }
    med = round(float(np.median(np.asarray(best, dtype=np.float64))), 1)
    return {
        "accepted": True,
        "consensus_weight_g": med,
        "voted_frames_valid": len(best),
        "raw_frame_readings_g": raw,
        "retry_action": "NONE",
        "engine_backend": "standalone_local_fallback",
    }


class StandaloneCliPort(SupervisorPort):
    port_name = "standalone_cli"

    def request_exception_advisory(
        self,
        *,
        dispatch_id: str,
        active_task: str,
        trigger_zone: ZoneId,
        first_line_status: SceneSafetyStatus,
        roi_image_path: str | None = None,
        image_b64: str | None = None,
    ) -> AdvisoryResponse:
        _ = (roi_image_path, image_b64)
        decision = AdvisoryDecision.PROCEED if first_line_status == SceneSafetyStatus.CLEAR else AdvisoryDecision.WAIT
        resp = AdvisoryResponse(
            dispatch_id=dispatch_id,
            active_task=active_task,
            trigger_zone=trigger_zone,
            trigger_reason=first_line_status.value,
            camera_source="local_1st_line_only",
            vllm_observation_summary="Standalone mode (vLLM/Control Tower OFF): conservative local policy applied.",
            advisory_decision=decision,
            recommended_fsm_action="HOLD_UNTIL_CLEAR" if decision == AdvisoryDecision.WAIT else "CONTINUE",
            operator_ui_message="단독 실행 모드: 구역 상태가 CLEAR 될 때까지 대기합니다.",
            applied_frozen_rule_id="RULE_LOCAL_STANDALONE_SAFE",
        )
        return resp.enforce_one_way_failsafe(first_line_status)

    def request_grounding_and_tuning(
        self,
        *,
        dispatch_id: str,
        subskill_id: str,
        target_hint: str = "",
        camera_role: str = "d405_gripper",
        retry_attempt: int = 0,
        failure_context: str = "",
        first_line_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR,
        roi_image_path: str | None = None,
        image_b64: str | None = None,
    ) -> GroundingAndTuningResponse:
        _ = (target_hint, camera_role, roi_image_path, image_b64)
        ctx = (failure_context or "").upper()
        if retry_attempt >= 1 or "FORCE_CUTOFF" in ctx:
            tuning = SkillRuntimeTuning(
                speed_scale=0.50 if retry_attempt == 1 else 0.35,
                force_limit_scale=0.80 if retry_attempt == 1 else 0.65,
                entry_offset_mm=(0.0, 0.0, 0.0),
                pitch_bias_deg=-1.5 if subskill_id in ("3-D", "1-A") else 0.0,
                pre_skill_assist=PreSkillAssist.PAPER_EDGE_ASSIST if subskill_id == "1-A" else PreSkillAssist.NONE,
            )
        else:
            tuning = SkillRuntimeTuning()
        resp = GroundingAndTuningResponse(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            status="FALLBACK_NOMINAL",
            grounding_2d=None,
            runtime_tuning=tuning,
            vllm_reasoning_note="Standalone mode (vLLM OFF): nominal anchor + conservative tighten-only retry scaling.",
            applied_frozen_rule_id="RULE_LOCAL_STANDALONE_NOMINAL",
        )
        return resp.enforce_safety_bounds(first_line_status)

    def request_scale_lcd_ocr(
        self,
        *,
        dispatch_id: str,
        toner_slot: str = "K",
        image_paths: Sequence[str] | None = None,
        images_b64: Sequence[str] | None = None,
        frame_readings_g: Sequence[float] | None = None,
    ) -> dict[str, Any]:
        _ = (dispatch_id, toner_slot, image_paths, images_b64)
        return _local_vote_scale_readings(frame_readings_g)
