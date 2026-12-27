"""Official Single-Window ROS 2 Supervisor Port talking to `Control Tower` (`/jikji/tier1/exception_advisory`)."""
from __future__ import annotations

from modules.common.contracts.tier1_schemas import AdvisoryDecision, AdvisoryResponse, SceneSafetyStatus
from modules.common.workcell.zones import ZoneId
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort


class ControlTowerRosPort(SupervisorPort):
    port_name = "control_tower_ros"
    ADVISORY_SRV_TOPIC = "/jikji/tier1/exception_advisory"

    def request_exception_advisory(
        self,
        *,
        dispatch_id: str,
        active_task: str,
        trigger_zone: ZoneId,
        first_line_status: SceneSafetyStatus,
    ) -> AdvisoryResponse:
        resp = AdvisoryResponse(
            dispatch_id=dispatch_id,
            active_task=active_task,
            trigger_zone=trigger_zone,
            trigger_reason=first_line_status.value,
            camera_source="control_tower_ros_bridge",
            vllm_observation_summary="Routed via Control Tower ROS 2 single-window bridge.",
            advisory_decision=AdvisoryDecision.WAIT,
            recommended_fsm_action="WAIT_FOR_CONTROL_TOWER",
            operator_ui_message="관제탑(Control Tower) 단일 창구를 통해 예외 자문 중입니다.",
            applied_frozen_rule_id="RULE_CT_SINGLE_WINDOW",
        )
        return resp.enforce_one_way_failsafe(first_line_status)
