"""Default Standalone Supervisor Port (`vLLM` & `Control Tower` OFF — deterministic safe WAIT fallback)."""
from __future__ import annotations

from modules.common.contracts.tier1_schemas import AdvisoryDecision, AdvisoryResponse, SceneSafetyStatus
from modules.common.workcell.zones import ZoneId
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort


class StandaloneCliPort(SupervisorPort):
    port_name = "standalone_cli"

    def request_exception_advisory(
        self,
        *,
        dispatch_id: str,
        active_task: str,
        trigger_zone: ZoneId,
        first_line_status: SceneSafetyStatus,
    ) -> AdvisoryResponse:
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
