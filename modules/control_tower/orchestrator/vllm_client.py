"""`VLLM_URL`-driven HTTP Client with zero Python coupling to `modules.vllm_service` and safe offline fallback."""
from __future__ import annotations

import json
import time
from typing import Any, Sequence
import urllib.error
import urllib.request

from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    CommandMode,
    DispatchPayload,
    GroundingAndTuningResponse,
    SceneSafetyStatus,
    SkillRuntimeTuning,
)
from modules.common.runtime_env.resolver import resolve_vllm_url
from modules.common.workcell.zones import ZoneId


class VllmHttpClient:
    """Communicates with `vllm_service` purely over HTTP JSON (`VLLM_URL`) and degrades gracefully when offline."""

    def __init__(self, endpoint_url: str | None = None, timeout_sec: float = 90.0) -> None:
        self.endpoint_url = (endpoint_url or resolve_vllm_url()).rstrip("/")
        self.timeout_sec = float(timeout_sec)
        self._health_cached_at: float = 0.0
        self._health_cached_ok: bool = False

    def _post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
        req = urllib.request.Request(
            f"{self.endpoint_url}{path}",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as res:
                return json.loads(res.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return None

    def is_healthy(self, *, cache_ttl_sec: float = 3.0) -> bool:
        now = time.monotonic()
        if (now - self._health_cached_at) < cache_ttl_sec:
            return self._health_cached_ok
        ok = False
        try:
            with urllib.request.urlopen(f"{self.endpoint_url}/health", timeout=1.0) as res:
                ok = res.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            ok = False
        self._health_cached_at = now
        self._health_cached_ok = ok
        return ok

    def dispatch_natural_language(self, utterance: str, dispatch_id: str) -> DispatchPayload:
        resp = self._post_json("/v1/dispatch_intent", {"utterance": utterance, "dispatch_id": dispatch_id})
        if resp is None:
            return DispatchPayload(
                dispatch_id=dispatch_id,
                command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
                task_queue=[],
                source_utterance=utterance,
                status="VLLM_OFFLINE_USE_MODE_A_ONE_CLICK",
            )
        from modules.common.contracts.tier1_schemas import TaskQueueItem
        from modules.common.workcell.zones import CoreTaskCode

        items = [
            TaskQueueItem(
                task_code=CoreTaskCode(t["task_code"]),
                parameters=dict(t.get("parameters") or {}),
            )
            for t in resp.get("task_queue", [])
        ]
        return DispatchPayload(
            dispatch_id=str(resp.get("dispatch_id", dispatch_id)),
            command_mode=CommandMode(resp.get("command_mode", CommandMode.NATURAL_LANGUAGE_ROUTED.value)),
            task_queue=items,
            source_utterance=utterance,
            status=str(resp.get("status", "READY")),
        )

    def request_advisory(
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
        resp = self._post_json("/v1/advise_exception", payload)
        if resp is None:
            fallback = AdvisoryResponse(
                dispatch_id=dispatch_id,
                active_task=active_task,
                trigger_zone=trigger_zone,
                trigger_reason=first_line_status.value,
                camera_source="vllm_offline_fallback",
                vllm_observation_summary="vLLM Service is offline; holding safely until operator or 1st-line CLEAR.",
                advisory_decision=AdvisoryDecision.WAIT,
                recommended_fsm_action="HOLD_UNTIL_CLEAR",
                operator_ui_message="vLLM 오프라인 상태: 1선 비전 안전 기준으로 대기합니다.",
                applied_frozen_rule_id="RULE_CT_VLLM_OFFLINE_WAIT",
            )
            return fallback.enforce_one_way_failsafe(first_line_status)

        adv = AdvisoryResponse(
            dispatch_id=dispatch_id,
            active_task=active_task,
            trigger_zone=trigger_zone,
            trigger_reason=first_line_status.value,
            camera_source=str(resp.get("camera_source", "vllm_http")),
            vllm_observation_summary=str(resp.get("vllm_observation_summary", "")),
            advisory_decision=AdvisoryDecision(resp.get("advisory_decision", "WAIT")),
            recommended_fsm_action=str(resp.get("recommended_fsm_action", "HOLD_AND_ALERT")),
            operator_ui_message=str(resp.get("operator_ui_message", "")),
            applied_frozen_rule_id=str(resp.get("applied_frozen_rule_id", "RULE_VLLM_ADVISORY")),
        )
        return adv.enforce_one_way_failsafe(first_line_status)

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

        resp = self._post_json("/v1/ground_and_parameterize", payload)
        if resp is not None:
            return GroundingAndTuningResponse.from_dict(resp, first_line_status=first_line_status)

        fallback = GroundingAndTuningResponse(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            status="FALLBACK_NOMINAL",
            grounding_2d=None,
            runtime_tuning=SkillRuntimeTuning(
                speed_scale=0.50 if retry_attempt >= 1 else 1.0,
                force_limit_scale=0.80 if retry_attempt >= 1 else 1.0,
            ),
            vllm_reasoning_note="vLLM Service offline; Control Tower returned nominal anchor + conservative retry bounds.",
            applied_frozen_rule_id="RULE_CT_VLLM_OFFLINE_NOMINAL",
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

        resp = self._post_json("/v1/read_scale_lcd", payload)
        if resp is not None:
            return resp
        return {
            "accepted": False,
            "consensus_weight_g": None,
            "voted_frames_valid": 0,
            "raw_frame_readings_g": [],
            "retry_action": "MANUAL_OPERATOR_CONFIRM",
            "engine_backend": "vllm_offline_fallback",
        }
