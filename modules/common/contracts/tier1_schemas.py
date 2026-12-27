"""Tier-1 Control Tower <-> vLLM Service <-> Tier-2 FSM Unified Schemas (`V1.0` SSOT)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from modules.common.workcell.zones import TARGET_DEVICE, CoreTaskCode, TonerSlot, ZoneId


class CommandMode(StrEnum):
    SINGLE_TASK_STANDALONE = "SINGLE_TASK_STANDALONE"
    NATURAL_LANGUAGE_ROUTED = "NATURAL_LANGUAGE_ROUTED"
    MULTI_JOB_SEQUENCE = "MULTI_JOB_SEQUENCE"


class SceneSafetyStatus(StrEnum):
    CLEAR = "CLEAR"
    HUMAN_PRESENT = "HUMAN_PRESENT"
    SCENE_BLOCKED = "SCENE_BLOCKED"
    UNKNOWN_OBJECT_PRESENT = "UNKNOWN_OBJECT_PRESENT"


class AdvisoryDecision(StrEnum):
    PROCEED = "PROCEED"
    WAIT = "WAIT"
    STOP = "STOP"


class TonerDecision(StrEnum):
    REINSERT_OK = "REINSERT_OK"                 # >= 20.0%
    LOW_TONER_ALERT = "LOW_TONER_ALERT"         # 15.0% <= pct < 20.0%
    REPLACE_RECOMMENDED = "REPLACE_RECOMMENDED"  # < 15.0%


def estimate_toner_remaining_pct(measured_g: float, empty_g: float, full_g: float) -> float:
    span = max(float(full_g) - float(empty_g), 1e-6)
    raw_pct = ((float(measured_g) - float(empty_g)) / span) * 100.0
    return round(min(100.0, max(0.0, raw_pct)), 1)


def classify_toner_remaining(
    remaining_pct: float,
    *,
    reinsert_ok_min_pct: float = 20.0,
    low_alert_min_pct: float = 15.0,
) -> TonerDecision:
    pct = float(remaining_pct)
    if pct >= reinsert_ok_min_pct:
        return TonerDecision.REINSERT_OK
    if pct >= low_alert_min_pct:
        return TonerDecision.LOW_TONER_ALERT
    return TonerDecision.REPLACE_RECOMMENDED


@dataclass
class TaskQueueItem:
    task_code: CoreTaskCode
    parameters: dict[str, Any] = field(default_factory=dict)
    pre_check_requirements: list[str] = field(
        default_factory=lambda: ["workcell_safety_state == CLEAR", "front_3zone_mutex == UNLOCKED"]
    )
    post_task_verifier: list[str] = field(default_factory=list)


@dataclass
class DispatchPayload:
    dispatch_id: str
    command_mode: CommandMode
    task_queue: list[TaskQueueItem]
    source_utterance: str = ""
    status: str = "READY"
    contract_version: str = "JIKJI_DISPATCH_V1.0"
    target_device: str = TARGET_DEVICE
    subskill_intervention_policy: str = "STRICT_LOCAL_FSM_ONLY"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AdvisoryResponse:
    dispatch_id: str
    active_task: str
    trigger_zone: ZoneId
    trigger_reason: str
    camera_source: str
    vllm_observation_summary: str
    advisory_decision: AdvisoryDecision
    recommended_fsm_action: str
    operator_ui_message: str
    applied_frozen_rule_id: str
    contract_version: str = "JIKJI_ADVISORY_V1.0"

    def enforce_one_way_failsafe(self, first_line_scene_status: SceneSafetyStatus) -> "AdvisoryResponse":
        """Invariant: vLLM can NEVER unlock 1st-line pure vision `HUMAN_PRESENT`."""
        if first_line_scene_status == SceneSafetyStatus.HUMAN_PRESENT and (
            self.advisory_decision == AdvisoryDecision.PROCEED
        ):
            return AdvisoryResponse(
                dispatch_id=self.dispatch_id,
                active_task=self.active_task,
                trigger_zone=self.trigger_zone,
                trigger_reason=self.trigger_reason,
                camera_source=self.camera_source,
                vllm_observation_summary=self.vllm_observation_summary,
                advisory_decision=AdvisoryDecision.WAIT,
                recommended_fsm_action="HOLD_ON_1ST_LINE_HUMAN_PRESENT",
                operator_ui_message="[1선 안전 잠금 유지] 사람 감지(HUMAN_PRESENT) 상태에서는 자동 재개가 금지됩니다.",
                applied_frozen_rule_id="RULE_G_01_ONE_WAY_FAILSAFE",
            )
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TonerWeightRecord:
    timestamp: str
    dispatch_id: str
    toner_slot: TonerSlot
    vision_ocr_weight_g: float
    reference_empty_g: float
    reference_full_g: float
    estimated_remaining_pct: float
    decision: TonerDecision
    voted_frames_valid: int = 5
    raw_frame_readings_g: list[float] = field(default_factory=list)
    single_arm_level_ok: bool = True
    gripper_released_settle_s: float = 1.5
    printer_type: str = TARGET_DEVICE
    workcell_zone: str = ZoneId.ZONE_L.value
    record_id: str | int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
