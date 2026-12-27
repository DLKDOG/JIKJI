"""Mode B Korean Natural-Language Utterance -> `JIKJI_DISPATCH_V1.0` Structured Queue Converter."""
from __future__ import annotations

import uuid

from modules.common.contracts.tier1_schemas import CommandMode, DispatchPayload, TaskQueueItem
from modules.common.workcell.zones import CoreTaskCode, TonerSlot


def parse_korean_intent_to_dispatch(utterance: str, dispatch_id: str | None = None) -> DispatchPayload:
    """Deterministic prototype + Guided-JSON contract parser for Korean workcell instructions."""
    did = dispatch_id or f"disp_{uuid.uuid4().hex[:8]}"
    text = utterance.strip()
    upper = text.upper()
    queue: list[TaskQueueItem] = []

    if any(k in text for k in ("배지", "출력물", "인쇄물", "용지 수거")):
        queue.append(TaskQueueItem(task_code=CoreTaskCode.TASK_1_EJECT))
    if any(k in text for k in ("복사", "ADF", "스캔")):
        queue.append(TaskQueueItem(task_code=CoreTaskCode.TASK_2_ADF_COPY))
    if any(k in text for k in ("토너", "저울", "무게", "잔량")):
        slot = TonerSlot.K
        if "시안" in text or "CYAN" in upper or " C " in f" {upper} ":
            slot = TonerSlot.C
        elif "마젠타" in text or "MAGENTA" in upper or " M " in f" {upper} ":
            slot = TonerSlot.M
        elif "옐로" in text or "YELLOW" in upper or " Y " in f" {upper} ":
            slot = TonerSlot.Y
        queue.append(TaskQueueItem(task_code=CoreTaskCode.TASK_3_TONER_WEIGH, parameters={"toner_slot": slot.value}))
    if any(k in text for k in ("카세트", "급지", "용지 보충", "보충")):
        queue.append(TaskQueueItem(task_code=CoreTaskCode.TASK_4_CASSETTE_COLLAB))

    if not queue:
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
            task_queue=[],
            source_utterance=text,
            status="HOLD_AMBIGUOUS_OR_UNSUPPORTED",
        )

    mode = CommandMode.MULTI_JOB_SEQUENCE if len(queue) > 1 else CommandMode.NATURAL_LANGUAGE_ROUTED
    return DispatchPayload(
        dispatch_id=did,
        command_mode=mode,
        task_queue=queue,
        source_utterance=text,
        status="READY",
    )
