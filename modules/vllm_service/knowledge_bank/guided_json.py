"""100% Schema-Constrained Guided JSON Schemas & Validators locked to `C02` Canonical Ontology SSOT (`ADR-008`)."""
from __future__ import annotations

from typing import Any

from modules.common.contracts.ontology import load_workcell_ontology
from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AffordanceType,
    CommandMode,
    PreSkillAssist,
)
from modules.common.workcell.zones import CoreTaskCode

CANONICAL_TARGET_IDS: tuple[str, ...] = load_workcell_ontology().canonical_target_ids

DISPATCH_TASK_ATOMS: tuple[str, ...] = (
    "T1",
    "T2",
    "T3_Y",
    "T3_M",
    "T3_C",
    "T3_K",
    "T3_ALL_YMCK",
    "T3_UNSPEC",
    "T4",
)

DISPATCH_VLM_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["READY", "PENDING_TONER_SLOT_CONFIRM", "HOLD_AMBIGUOUS_OR_UNSUPPORTED"],
        },
        "tasks": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": list(DISPATCH_TASK_ATOMS),
            },
        },
    },
    "required": ["status", "tasks"],
    "additionalProperties": False,
}

ADVISORY_VLM_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "advisory_decision": {
            "type": "string",
            "enum": [d.value for d in AdvisoryDecision],
        },
        "vllm_observation_summary": {"type": "string"},
        "recommended_fsm_action": {"type": "string"},
        "operator_ui_message": {"type": "string"},
        "applied_frozen_rule_id": {"type": "string"},
    },
    "required": [
        "advisory_decision",
        "vllm_observation_summary",
        "recommended_fsm_action",
        "operator_ui_message",
        "applied_frozen_rule_id",
    ],
    "additionalProperties": False,
}

SCALE_FRAME_OCR_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reading_g": {
            "anyOf": [
                {"type": "number"},
                {"type": "null"},
            ]
        },
        "glare_obscured": {"type": "boolean"},
    },
    "required": ["reading_g", "glare_obscured"],
    "additionalProperties": False,
}

GROUNDING_TUNING_VLM_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "target_label": {
            "type": "string",
            "enum": list(CANONICAL_TARGET_IDS),
        },
        "affordance_type": {
            "type": "string",
            "enum": [a.value for a in AffordanceType],
        },
        "bbox_2d": {
            "type": "array",
            "items": {"type": "integer"},
            "minItems": 4,
            "maxItems": 4,
        },
        "action_point_2d": {
            "type": "array",
            "items": {"type": "integer"},
            "minItems": 2,
            "maxItems": 2,
        },
        "confidence": {"type": "number"},
        "speed_scale": {"type": "number"},
        "force_limit_scale": {"type": "number"},
        "entry_offset_mm": {
            "type": "array",
            "items": {"type": "number"},
            "minItems": 3,
            "maxItems": 3,
        },
        "pitch_bias_deg": {"type": "number"},
        "pre_skill_assist": {
            "type": "string",
            "enum": [p.value for p in PreSkillAssist],
        },
    },
    "required": [
        "target_label",
        "affordance_type",
        "bbox_2d",
        "action_point_2d",
        "confidence",
        "speed_scale",
        "force_limit_scale",
        "entry_offset_mm",
        "pitch_bias_deg",
        "pre_skill_assist",
    ],
    "additionalProperties": False,
}


def validate_dispatch_dict(payload: dict[str, Any]) -> bool:
    if payload.get("contract_version") != "JIKJI_DISPATCH_V1.0":
        return False
    try:
        CommandMode(payload["command_mode"])
        for item in payload.get("task_queue", []):
            CoreTaskCode(item["task_code"])
    except (KeyError, ValueError):
        return False
    return True


def validate_advisory_dict(payload: dict[str, Any]) -> bool:
    if payload.get("contract_version") != "JIKJI_ADVISORY_V1.0":
        return False
    try:
        AdvisoryDecision(payload["advisory_decision"])
    except (KeyError, ValueError):
        return False
    return True


def validate_grounding_tuning_dict(payload: dict[str, Any]) -> bool:
    if payload.get("contract_version") != "JIKJI_GROUNDING_TUNING_V1.0":
        return False
    try:
        t = payload["runtime_tuning"]
        sp = float(t["speed_scale"])
        fl = float(t["force_limit_scale"])
        if not (0.30 <= sp <= 1.00 and 0.60 <= fl <= 1.00):
            return False
        PreSkillAssist(t["pre_skill_assist"])
        g = payload.get("grounding_2d")
        if g is not None:
            AffordanceType(g["affordance_type"])
            if str(g["target_label"]) not in CANONICAL_TARGET_IDS:
                return False
            if len(g["bbox_norm_1000"]) != 4 or len(g["action_point_norm_1000"]) != 2:
                return False
    except (KeyError, ValueError, TypeError):
        return False
    return True
