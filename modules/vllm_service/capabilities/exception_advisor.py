"""Static-Scene Visual Exception Advisor enforcing One-Way Fail-Safe (`HUMAN_PRESENT` never unlocked)."""
from __future__ import annotations

from modules.common.contracts.tier1_schemas import AdvisoryDecision, AdvisoryResponse, SceneSafetyStatus
from modules.common.workcell.zones import ZoneId


def advise_visual_exception(
    *,
    dispatch_id: str,
    active_task: str,
    trigger_zone: str | ZoneId,
    first_line_status: str | SceneSafetyStatus,
    proposed_vllm_decision: str | AdvisoryDecision = AdvisoryDecision.WAIT,
    observation_note: str = "Static scene evaluated under frozen rules.",
) -> AdvisoryResponse:
    zone = ZoneId(trigger_zone)
    status = SceneSafetyStatus(first_line_status)
    raw_decision = AdvisoryDecision(proposed_vllm_decision)

    resp = AdvisoryResponse(
        dispatch_id=dispatch_id,
        active_task=active_task,
        trigger_zone=zone,
        trigger_reason=status.value,
        camera_source="D555_or_D455f_static",
        vllm_observation_summary=observation_note,
        advisory_decision=raw_decision,
        recommended_fsm_action="CONTINUE" if raw_decision == AdvisoryDecision.PROCEED else "HOLD_AND_ALERT",
        operator_ui_message=observation_note,
        applied_frozen_rule_id="RULE_EXC_ADVISORY_V1",
    )
    return resp.enforce_one_way_failsafe(status)
