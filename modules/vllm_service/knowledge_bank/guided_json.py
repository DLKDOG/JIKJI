"""100% Schema-Constrained Guided JSON Schemas & Validators linked to `modules.common.contracts.tier1_schemas`."""
from __future__ import annotations

from typing import Any

from modules.common.contracts.tier1_schemas import AdvisoryDecision, CommandMode
from modules.common.workcell.zones import CoreTaskCode, TonerSlot

DISPATCH_TASK_ATOMS: tuple[str, ...] = (
    "T1",
    "T2",
    "T3_K",
    "T3_C",
    "T3_M",
    "T3_Y",
    "T4",
)

DISPATCH_VLM_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["READY", "HOLD_AMBIGUOUS_OR_UNSUPPORTED"],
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
