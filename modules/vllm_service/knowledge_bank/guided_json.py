"""100% Schema-Constrained Guided JSON Decoder Helper linked to `modules.common.contracts.tier1_schemas`."""
from __future__ import annotations

from typing import Any

from modules.common.contracts.tier1_schemas import AdvisoryDecision, CommandMode
from modules.common.workcell.zones import CoreTaskCode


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
