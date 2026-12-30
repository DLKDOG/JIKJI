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


class GroundingMode(StrEnum):
    HYBRID = "hybrid"                 # YOLO 1st-line (10ms) + Qwen3-VL 2nd-line fallback/retry
    VLLM_PRIMARY = "vllm_primary"     # Early hardware bootstrap (W1~W3) before custom YOLO is trained
    YOLO_ONLY = "yolo_only"           # Offline / benchmark mode without vLLM


class AffordanceType(StrEnum):
    PINCH_EDGE = "pinch_edge"
    CENTER_HANDLE = "center_handle"
    PRESS_BUTTON = "press_button"
    CROP_ROI = "crop_roi"


class PreSkillAssist(StrEnum):
    NONE = "NONE"
    PAPER_EDGE_ASSIST = "PAPER_EDGE_ASSIST"
    GLARE_SHIFT_1CM = "GLARE_SHIFT_1CM"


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


@dataclass(frozen=True)
class VisualGrounding2D:
    """Qwen3-VL `[0, 1000]` normalized 2D bounding box + manipulation action point (`ADR-007 Gate 2`)."""

    target_label: str
    affordance_type: AffordanceType
    bbox_norm_1000: tuple[int, int, int, int]
    action_point_norm_1000: tuple[int, int]
    confidence: float = 0.90

    def normalized_clamped(self) -> "VisualGrounding2D":
        x1, y1, x2, y2 = (max(0, min(1000, int(v))) for v in self.bbox_norm_1000)
        if x1 > x2:
            x1, x2 = x2, x1
        if y1 > y2:
            y1, y2 = y2, y1
        px = max(0, min(1000, int(self.action_point_norm_1000[0])))
        py = max(0, min(1000, int(self.action_point_norm_1000[1])))
        if x1 < x2 and y1 < y2:
            px = max(x1, min(x2, px))
            py = max(y1, min(y2, py))
        conf = round(max(0.0, min(1.0, float(self.confidence))), 3)
        return VisualGrounding2D(
            target_label=str(self.target_label),
            affordance_type=AffordanceType(self.affordance_type),
            bbox_norm_1000=(x1, y1, x2, y2),
            action_point_norm_1000=(px, py),
            confidence=conf,
        )

    def to_pixel_coords(self, width: int, height: int) -> tuple[tuple[int, int, int, int], tuple[float, float]]:
        """Convert `[0, 1000]` normalized coordinates into `(bbox_xyxy_px, (u_px, v_px))`."""
        c = self.normalized_clamped()
        w_span = max(int(width) - 1, 1)
        h_span = max(int(height) - 1, 1)
        bx1 = int(round((c.bbox_norm_1000[0] / 1000.0) * w_span))
        by1 = int(round((c.bbox_norm_1000[1] / 1000.0) * h_span))
        bx2 = int(round((c.bbox_norm_1000[2] / 1000.0) * w_span))
        by2 = int(round((c.bbox_norm_1000[3] / 1000.0) * h_span))
        u_px = (c.action_point_norm_1000[0] / 1000.0) * w_span
        v_px = (c.action_point_norm_1000[1] / 1000.0) * h_span
        return (bx1, by1, bx2, by2), (float(u_px), float(v_px))


@dataclass(frozen=True)
class SkillRuntimeTuning:
    """4-axis Level 3 control & safety parameterizer with strictly conservative `Tighten-Only` bounds (`ADR-007 Gate 3`)."""

    speed_scale: float = 1.0
    force_limit_scale: float = 1.0
    entry_offset_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    pitch_bias_deg: float = 0.0
    pre_skill_assist: PreSkillAssist = PreSkillAssist.NONE

    def clamp_tighten_only(self) -> "SkillRuntimeTuning":
        """Enforce `[0.30, 1.00]` speed, `[0.60, 1.00]` force (never loosen >1.0!), `+-10mm` offset, `+-3deg` pitch."""
        sp = round(max(0.30, min(1.00, float(self.speed_scale))), 3)
        fl = round(max(0.60, min(1.00, float(self.force_limit_scale))), 3)
        off = tuple(round(max(-10.0, min(10.0, float(v))), 2) for v in self.entry_offset_mm[:3])
        if len(off) < 3:
            off = (off + (0.0, 0.0, 0.0))[:3]
        pb = round(max(-3.0, min(3.0, float(self.pitch_bias_deg))), 2)
        return SkillRuntimeTuning(
            speed_scale=sp,
            force_limit_scale=fl,
            entry_offset_mm=(off[0], off[1], off[2]),
            pitch_bias_deg=pb,
            pre_skill_assist=PreSkillAssist(self.pre_skill_assist),
        )


@dataclass
class GroundingAndTuningResponse:
    """1-Pass Level 3 VLM response combining 2D visual grounding and tighten-only skill tuning (`C01 v1`)."""

    dispatch_id: str
    subskill_id: str
    status: str  # GROUNDED_OK | BLOCKED_HUMAN_PRESENT | FALLBACK_NOMINAL
    grounding_2d: VisualGrounding2D | None
    runtime_tuning: SkillRuntimeTuning
    vllm_reasoning_note: str
    applied_frozen_rule_id: str = "RULE_L3_GROUNDING_TIGHTEN_ONLY"
    contract_version: str = "JIKJI_GROUNDING_TUNING_V1.0"

    def enforce_safety_bounds(self, first_line_scene_status: SceneSafetyStatus) -> "GroundingAndTuningResponse":
        safe_tuning = self.runtime_tuning.clamp_tighten_only()
        safe_grounding = self.grounding_2d.normalized_clamped() if self.grounding_2d is not None else None
        if first_line_scene_status == SceneSafetyStatus.HUMAN_PRESENT:
            return GroundingAndTuningResponse(
                dispatch_id=self.dispatch_id,
                subskill_id=self.subskill_id,
                status="BLOCKED_HUMAN_PRESENT",
                grounding_2d=safe_grounding,
                runtime_tuning=SkillRuntimeTuning(
                    speed_scale=0.30,
                    force_limit_scale=0.60,
                    entry_offset_mm=(0.0, 0.0, 0.0),
                    pitch_bias_deg=0.0,
                    pre_skill_assist=PreSkillAssist.NONE,
                ),
                vllm_reasoning_note=self.vllm_reasoning_note,
                applied_frozen_rule_id="RULE_G_01_ONE_WAY_FAILSAFE",
                contract_version=self.contract_version,
            )
        return GroundingAndTuningResponse(
            dispatch_id=self.dispatch_id,
            subskill_id=self.subskill_id,
            status=self.status,
            grounding_2d=safe_grounding,
            runtime_tuning=safe_tuning,
            vllm_reasoning_note=self.vllm_reasoning_note,
            applied_frozen_rule_id=self.applied_frozen_rule_id,
            contract_version=self.contract_version,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        first_line_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR,
    ) -> "GroundingAndTuningResponse":
        g_raw = data.get("grounding_2d")
        g_obj = None
        if isinstance(g_raw, dict):
            b = g_raw.get("bbox_norm_1000") or g_raw.get("bbox_2d") or [400, 400, 600, 600]
            pt = g_raw.get("action_point_norm_1000") or g_raw.get("action_point_2d") or [500, 500]
            g_obj = VisualGrounding2D(
                target_label=str(g_raw.get("target_label", "unknown_target")),
                affordance_type=AffordanceType(g_raw.get("affordance_type", AffordanceType.CENTER_HANDLE.value)),
                bbox_norm_1000=(int(b[0]), int(b[1]), int(b[2]), int(b[3])),
                action_point_norm_1000=(int(pt[0]), int(pt[1])),
                confidence=float(g_raw.get("confidence", 0.85)),
            )
        t_raw = data.get("runtime_tuning") or {}
        off = t_raw.get("entry_offset_mm") or [0.0, 0.0, 0.0]
        t_obj = SkillRuntimeTuning(
            speed_scale=float(t_raw.get("speed_scale", 1.0)),
            force_limit_scale=float(t_raw.get("force_limit_scale", 1.0)),
            entry_offset_mm=(float(off[0]), float(off[1]), float(off[2])),
            pitch_bias_deg=float(t_raw.get("pitch_bias_deg", 0.0)),
            pre_skill_assist=PreSkillAssist(t_raw.get("pre_skill_assist", PreSkillAssist.NONE.value)),
        )
        obj = cls(
            dispatch_id=str(data.get("dispatch_id", "disp_l3")),
            subskill_id=str(data.get("subskill_id", "3-D")),
            status=str(data.get("status", "GROUNDED_OK")),
            grounding_2d=g_obj,
            runtime_tuning=t_obj,
            vllm_reasoning_note=str(data.get("vllm_reasoning_note", "")),
            applied_frozen_rule_id=str(data.get("applied_frozen_rule_id", "RULE_L3_GROUNDING_TIGHTEN_ONLY")),
            contract_version=str(data.get("contract_version", "JIKJI_GROUNDING_TUNING_V1.0")),
        )
        return obj.enforce_safety_bounds(first_line_status)
