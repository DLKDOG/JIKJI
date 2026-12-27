"""`VLLM_URL`-driven HTTP Client with zero Python coupling to `modules.vllm_service` and safe offline fallback."""
from __future__ import annotations

import json
from typing import Any
import urllib.error
import urllib.request

from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    CommandMode,
    DispatchPayload,
    SceneSafetyStatus,
)
from modules.common.runtime_env.resolver import resolve_vllm_url
from modules.common.workcell.zones import ZoneId


class VllmHttpClient:
    """Communicates with `vllm_service` purely over HTTP JSON (`VLLM_URL`) and degrades gracefully when offline."""

    def __init__(self, endpoint_url: str | None = None, timeout_sec: float = 90.0) -> None:
        self.endpoint_url = (endpoint_url or resolve_vllm_url()).rstrip("/")
        self.timeout_sec = float(timeout_sec)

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

    def is_healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.endpoint_url}/health", timeout=1.0) as res:
                return res.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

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
    ) -> AdvisoryResponse:
        payload: dict[str, Any] = {
            "dispatch_id": dispatch_id,
            "active_task": active_task,
            "trigger_zone": trigger_zone.value,
            "trigger_reason": first_line_status.value,
        }
        if roi_image_path:
            payload["roi_image_path"] = roi_image_path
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
