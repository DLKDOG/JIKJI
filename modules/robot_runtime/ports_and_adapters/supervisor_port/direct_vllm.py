"""Diagnostic Direct-to-vLLM HTTP Port (`VLLM_URL/v1/advise_exception`, zero Python import from `vllm_service`)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from modules.common.contracts.tier1_schemas import AdvisoryDecision, AdvisoryResponse, SceneSafetyStatus
from modules.common.workcell.zones import ZoneId
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort


class DirectVllmHttpPort(SupervisorPort):
    port_name = "direct_vllm"

    def __init__(self, vllm_url: str = "http://127.0.0.1:8000", timeout_sec: float = 3.0) -> None:
        self.vllm_url = vllm_url.rstrip("/")
        self.timeout_sec = float(timeout_sec)

    def request_exception_advisory(
        self,
        *,
        dispatch_id: str,
        active_task: str,
        trigger_zone: ZoneId,
        first_line_status: SceneSafetyStatus,
    ) -> AdvisoryResponse:
        body = json.dumps(
            {
                "dispatch_id": dispatch_id,
                "active_task": active_task,
                "trigger_zone": trigger_zone.value,
                "trigger_reason": first_line_status.value,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.vllm_url}/v1/advise_exception",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as res:
                data = json.loads(res.read().decode("utf-8"))
                decision = AdvisoryDecision(data.get("advisory_decision", "WAIT"))
                summary = str(data.get("vllm_observation_summary", "Direct vLLM HTTP response"))
                rule_id = str(data.get("applied_frozen_rule_id", "RULE_VLLM_DIRECT"))
        except (urllib.error.URLError, TimeoutError, ValueError):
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
