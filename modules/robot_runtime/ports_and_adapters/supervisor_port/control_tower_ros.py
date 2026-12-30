"""Official Single-Window ROS 2 Supervisor Port talking to `Control Tower` (`/jikji/tier1/*`)."""
from __future__ import annotations

import json
import threading
from typing import Any, Sequence

from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    AffordanceType,
    GroundingAndTuningResponse,
    PreSkillAssist,
    SceneSafetyStatus,
    SkillRuntimeTuning,
    VisualGrounding2D,
)
from modules.common.workcell.zones import ZoneId
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort
from modules.robot_runtime.ports_and_adapters.supervisor_port.standalone_cli import _local_vote_scale_readings


class ControlTowerRosPort(SupervisorPort):
    port_name = "control_tower_ros"
    ADVISORY_SRV_TOPIC = "/jikji/tier1/exception_advisory"
    GROUNDING_TUNING_SRV_TOPIC = "/jikji/tier1/ground_and_parameterize"
    READ_SCALE_LCD_SRV_TOPIC = "/jikji/tier1/read_scale_lcd"

    def __init__(
        self,
        *,
        ros_node: Any = None,
        callback_group: Any = None,
        timeout_sec: float = 15.0,
    ) -> None:
        self.ros_node = ros_node
        self.callback_group = callback_group
        self.timeout_sec = float(timeout_sec)
        self._adv_cli: Any = None
        self._l3_cli: Any = None
        self._scale_cli: Any = None

    def bind_ros_node(self, ros_node: Any, callback_group: Any = None) -> None:
        self.ros_node = ros_node
        self.callback_group = callback_group
        self._adv_cli = None
        self._l3_cli = None
        self._scale_cli = None

    def _call_service_sync(self, client: Any, req: Any, wait_srv_sec: float = 0.8) -> Any | None:
        if client is None or not client.wait_for_service(timeout_sec=wait_srv_sec):
            return None
        done_evt = threading.Event()
        holder: dict[str, Any] = {}

        def _done_cb(fut: Any) -> None:
            try:
                holder["res"] = fut.result()
            except Exception as exc:  # noqa: BLE001
                holder["err"] = str(exc)
            finally:
                done_evt.set()

        fut = client.call_async(req)
        fut.add_done_callback(_done_cb)
        if not done_evt.wait(timeout=self.timeout_sec) or "err" in holder:
            return None
        return holder.get("res")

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
        _ = image_b64
        if self.ros_node is not None:
            try:
                from jikji_interfaces.srv import ExceptionAdvisory

                if self._adv_cli is None:
                    self._adv_cli = self.ros_node.create_client(
                        ExceptionAdvisory,
                        self.ADVISORY_SRV_TOPIC,
                        callback_group=self.callback_group,
                    )
                req = ExceptionAdvisory.Request()
                req.dispatch_id = dispatch_id
                req.active_task = active_task
                req.trigger_zone = trigger_zone.value
                req.trigger_reason = first_line_status.value
                req.camera_source = "runtime_ros2"
                req.roi_image_path = roi_image_path or ""
                srv_res = self._call_service_sync(self._adv_cli, req)
                if srv_res is not None:
                    resp = AdvisoryResponse(
                        dispatch_id=dispatch_id,
                        active_task=active_task,
                        trigger_zone=trigger_zone,
                        trigger_reason=first_line_status.value,
                        camera_source="control_tower_ros_bridge",
                        vllm_observation_summary=str(srv_res.operator_ui_message),
                        advisory_decision=AdvisoryDecision(srv_res.advisory_decision or "WAIT"),
                        recommended_fsm_action=str(srv_res.recommended_fsm_action),
                        operator_ui_message=str(srv_res.operator_ui_message),
                        applied_frozen_rule_id=str(srv_res.applied_frozen_rule_id or "RULE_CT_SINGLE_WINDOW"),
                    )
                    return resp.enforce_one_way_failsafe(first_line_status)
            except ImportError:
                pass

        resp = AdvisoryResponse(
            dispatch_id=dispatch_id,
            active_task=active_task,
            trigger_zone=trigger_zone,
            trigger_reason=first_line_status.value,
            camera_source="control_tower_ros_bridge",
            vllm_observation_summary="Routed via Control Tower ROS 2 single-window bridge (offline WAIT fallback).",
            advisory_decision=AdvisoryDecision.WAIT,
            recommended_fsm_action="WAIT_FOR_CONTROL_TOWER",
            operator_ui_message="관제탑(Control Tower) 단일 창구를 통해 예외 자문 중입니다.",
            applied_frozen_rule_id="RULE_CT_SINGLE_WINDOW",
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
        if self.ros_node is not None:
            try:
                from jikji_interfaces.srv import GroundingTuning

                if self._l3_cli is None:
                    self._l3_cli = self.ros_node.create_client(
                        GroundingTuning,
                        self.GROUNDING_TUNING_SRV_TOPIC,
                        callback_group=self.callback_group,
                    )
                req = GroundingTuning.Request()
                req.dispatch_id = dispatch_id
                req.subskill_id = subskill_id
                req.target_hint = target_hint
                req.camera_role = camera_role
                req.retry_attempt = int(retry_attempt)
                req.failure_context = failure_context
                req.first_line_status = first_line_status.value
                req.roi_image_path = roi_image_path or ""
                req.image_b64 = image_b64 or ""
                srv_res = self._call_service_sync(self._l3_cli, req)
                if srv_res is not None:
                    if srv_res.response_json:
                        parsed = json.loads(srv_res.response_json)
                        return GroundingAndTuningResponse.from_dict(parsed, first_line_status=first_line_status)
                    g2d = None
                    if srv_res.target_label:
                        b = list(srv_res.bbox_norm_1000)
                        pt = list(srv_res.action_point_norm_1000)
                        g2d = VisualGrounding2D(
                            target_label=str(srv_res.target_label),
                            affordance_type=AffordanceType(srv_res.affordance_type or "center_handle"),
                            bbox_norm_1000=(int(b[0]), int(b[1]), int(b[2]), int(b[3])),
                            action_point_norm_1000=(int(pt[0]), int(pt[1])),
                            confidence=float(srv_res.confidence),
                        )
                    off = list(srv_res.entry_offset_mm)
                    tuning = SkillRuntimeTuning(
                        speed_scale=float(srv_res.speed_scale),
                        force_limit_scale=float(srv_res.force_limit_scale),
                        entry_offset_mm=(float(off[0]), float(off[1]), float(off[2])),
                        pitch_bias_deg=float(srv_res.pitch_bias_deg),
                        pre_skill_assist=PreSkillAssist(srv_res.pre_skill_assist or "NONE"),
                    )
                    out = GroundingAndTuningResponse(
                        dispatch_id=dispatch_id,
                        subskill_id=subskill_id,
                        status=str(srv_res.status or "GROUNDED_OK"),
                        grounding_2d=g2d,
                        runtime_tuning=tuning,
                        vllm_reasoning_note=str(srv_res.vllm_reasoning_note),
                        applied_frozen_rule_id=str(srv_res.applied_frozen_rule_id or "RULE_CT_SINGLE_WINDOW"),
                    )
                    return out.enforce_safety_bounds(first_line_status)
            except (ImportError, ValueError, json.JSONDecodeError):
                pass

        fallback = GroundingAndTuningResponse(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            status="FALLBACK_NOMINAL",
            grounding_2d=None,
            runtime_tuning=SkillRuntimeTuning(
                speed_scale=0.50 if retry_attempt >= 1 else 1.0,
                force_limit_scale=0.80 if retry_attempt >= 1 else 1.0,
            ),
            vllm_reasoning_note="Control Tower ROS 2 service unreachable; falling back to nominal anchor.",
            applied_frozen_rule_id="RULE_CT_OFFLINE_NOMINAL",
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
        if self.ros_node is not None:
            try:
                from jikji_interfaces.srv import ReadScaleLcd

                if self._scale_cli is None:
                    self._scale_cli = self.ros_node.create_client(
                        ReadScaleLcd,
                        self.READ_SCALE_LCD_SRV_TOPIC,
                        callback_group=self.callback_group,
                    )
                req = ReadScaleLcd.Request()
                req.dispatch_id = dispatch_id
                req.toner_slot = toner_slot
                req.image_paths = [str(p) for p in (image_paths or [])]
                req.images_b64 = list(images_b64 or [])
                req.frame_readings_g = [float(x) for x in (frame_readings_g or [])]
                srv_res = self._call_service_sync(self._scale_cli, req)
                if srv_res is not None:
                    return {
                        "accepted": bool(srv_res.accepted),
                        "consensus_weight_g": round(float(srv_res.consensus_weight_g), 1) if srv_res.accepted else None,
                        "voted_frames_valid": int(srv_res.voted_frames_valid),
                        "raw_frame_readings_g": [round(float(x), 1) for x in srv_res.raw_frame_readings_g],
                        "retry_action": str(srv_res.retry_action or "NONE"),
                        "engine_backend": str(srv_res.engine_backend or "control_tower_ros"),
                    }
            except ImportError:
                pass
        return _local_vote_scale_readings(frame_readings_g)
