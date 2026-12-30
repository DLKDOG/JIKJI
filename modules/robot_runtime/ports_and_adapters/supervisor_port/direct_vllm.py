"""Diagnostic Direct-to-vLLM HTTP Port (`VLLM_URL/v1/*`, zero Python import from `vllm_service`)."""
from __future__ import annotations

import json
from typing import Any, Sequence
import urllib.error
import urllib.request

from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    GroundingAndTuningResponse,
    SceneSafetyStatus,
    SkillRuntimeTuning,
)
from modules.common.workcell.zones import ZoneId
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort
from modules.robot_runtime.ports_and_adapters.supervisor_port.standalone_cli import _local_vote_scale_readings


class DirectVllmHttpPort(SupervisorPort):
    port_name = "direct_vllm"

    def __init__(self, vllm_url: str = "http://127.0.0.1:8000", timeout_sec: float = 15.0) -> None:
        self.vllm_url = vllm_url.rstrip("/")
        self.timeout_sec = float(timeout_sec)

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        req = urllib.request.Request(
            f"{self.vllm_url}{path}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as res:
                return json.loads(res.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return None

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
        payload: dict[str, Any] = {
            "dispatch_id": dispatch_id,
            "active_task": active_task,
            "trigger_zone": trigger_zone.value,
            "trigger_reason": first_line_status.value,
        }
        if roi_image_path:
            payload["roi_image_path"] = roi_image_path
        if image_b64:
            payload["image_b64"] = image_b64

        data = self._post_json("/v1/advise_exception", payload)
        if data is not None:
            decision = AdvisoryDecision(data.get("advisory_decision", "WAIT"))
            summary = str(data.get("vllm_observation_summary", "Direct vLLM HTTP response"))
            rule_id = str(data.get("applied_frozen_rule_id", "RULE_VLLM_DIRECT"))
        else:
            decision = AdvisoryDecision.WAIT
            summary = "vLLM unreachable; safe WAIT fallback triggered."
            rule_id = "RULE_VLLM_OFFLINE_WAIT"

        resp = AdvisoryResponse(
            dispatch_id=dispatch_id,
            active_task=active_task,
            trigger_zone=trigger_zone,
            trigger_reason=first_line_status.value,
            camera_source="direct_vllm_http",
            vllm_observation_summary=summary,
            advisory_decision=decision,
            recommended_fsm_action="HOLD_UNTIL_CLEAR" if decision != AdvisoryDecision.PROCEED else "CONTINUE",
            operator_ui_message=summary,
            applied_frozen_rule_id=rule_id,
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
        payload: dict[str, Any] = {
            "dispatch_id": dispatch_id,
            "subskill_id": subskill_id,
            "target_hint": target_hint,
            "camera_role": camera_role,
            "retry_attempt": int(retry_attempt),
            "failure_context": failure_context,
            "first_line_status": first_line_status.value,
        }
        if roi_image_path:
            payload["roi_image_path"] = roi_image_path
        if image_b64:
            payload["image_b64"] = image_b64

        data = self._post_json("/v1/ground_and_parameterize", payload)
        if data is not None:
            return GroundingAndTuningResponse.from_dict(data, first_line_status=first_line_status)

        fallback = GroundingAndTuningResponse(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            status="FALLBACK_NOMINAL",
            grounding_2d=None,
            runtime_tuning=SkillRuntimeTuning(
                speed_scale=0.50 if retry_attempt >= 1 else 1.0,
                force_limit_scale=0.80 if retry_attempt >= 1 else 1.0,
            ),
            vllm_reasoning_note="Direct vLLM HTTP unreachable; falling back to nominal anchor.",
            applied_frozen_rule_id="RULE_VLLM_OFFLINE_NOMINAL",
        )
        return fallback.enforce_safety_bounds(first_line_status)

    def request_scale_lcd_ocr(
        self,
        *,
        dispatch_id: str,
        toner_slot: str = "K",
        image_paths: Sequence[str] | None = None,
        images_b64: Sequence[str] | None = None,
        frame_readings_g: Sequence[float] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "dispatch_id": dispatch_id,
            "toner_slot": toner_slot,
        }
        if image_paths:
            payload["image_paths"] = [str(p) for p in image_paths]
        if images_b64:
            payload["images_b64"] = list(images_b64)
        if frame_readings_g:
            payload["frame_readings_g"] = [float(x) for x in frame_readings_g]

        data = self._post_json("/v1/read_scale_lcd", payload)
        if data is not None:
            return data
        return _local_vote_scale_readings(frame_readings_g)
