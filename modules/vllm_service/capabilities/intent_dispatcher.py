"""Mode B Korean Natural-Language Utterance -> `JIKJI_DISPATCH_V1.0` Structured Queue Converter."""
from __future__ import annotations

import os
import urllib.error
import uuid

from modules.common.contracts.tier1_schemas import CommandMode, DispatchPayload, TaskQueueItem
from modules.common.workcell.zones import CoreTaskCode, TonerSlot
from modules.vllm_service.knowledge_bank.frozen_rules_loader import load_frozen_rules_bank
from modules.vllm_service.knowledge_bank.guided_json import DISPATCH_VLM_JSON_SCHEMA
from modules.vllm_service.knowledge_bank.vllm_openai_client import LocalVllmEngineClient

UNSUPPORTED_KEYWORDS: tuple[str, ...] = (
    "평판",
    "플랫베드",
    "FLATBED",
    "SANE",
    "네트워크 스캔",
    "로봇이 직접",
    "직접 종이를 넣",
    "직접 용지를 넣",
    "채워 넣어",
    "로봇이 종이 충전",
    "로봇이 직접 급지",
    "양팔",
    "쏘암",
)


def _detect_toner_slot(text: str, upper: str) -> TonerSlot:
    if "시안" in text or "청록" in text or "CYAN" in upper or " C " in f" {upper} ":
        return TonerSlot.C
    if "마젠타" in text or "자홍" in text or "MAGENTA" in upper or " M " in f" {upper} ":
        return TonerSlot.M
    if "옐로" in text or "노랑" in text or "노란" in text or "YELLOW" in upper or " Y " in f" {upper} ":
        return TonerSlot.Y
    return TonerSlot.K


def parse_korean_intent_to_dispatch(utterance: str, dispatch_id: str | None = None) -> DispatchPayload:
    """Deterministic fallback parser for Korean workcell instructions (used in `mock` mode or offline fallback)."""
    did = dispatch_id or f"disp_{uuid.uuid4().hex[:8]}"
    text = utterance.strip()
    upper = text.upper()

    if not text or any(k in text or k in upper for k in UNSUPPORTED_KEYWORDS):
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
            task_queue=[],
            source_utterance=text,
            status="HOLD_AMBIGUOUS_OR_UNSUPPORTED",
        )

    matched: list[tuple[int, TaskQueueItem]] = []

    t1_hits = [text.find(k) for k in ("배지", "출력물", "인쇄물", "용지 수거") if k in text]
    if t1_hits:
        matched.append((min(t1_hits), TaskQueueItem(task_code=CoreTaskCode.TASK_1_EJECT)))

    t2_hits = [text.find(k) for k in ("복사", "ADF", "원고") if k in text]
    if not t2_hits and "스캔" in text:
        t2_hits = [text.find("스캔")]
    if t2_hits:
        matched.append((min(t2_hits), TaskQueueItem(task_code=CoreTaskCode.TASK_2_ADF_COPY)))

    t3_hits = [text.find(k) for k in ("토너", "저울", "무게", "잔량", "계량") if k in text]
    if t3_hits:
        slot = _detect_toner_slot(text, upper)
        matched.append(
            (min(t3_hits), TaskQueueItem(task_code=CoreTaskCode.TASK_3_TONER_WEIGH, parameters={"toner_slot": slot.value}))
        )

    t4_hits = [text.find(k) for k in ("카세트", "급지함", "급지", "용지 보충", "보충") if k in text]
    if t4_hits:
        matched.append((min(t4_hits), TaskQueueItem(task_code=CoreTaskCode.TASK_4_CASSETTE_COLLAB)))

    matched.sort(key=lambda pair: pair[0])
    queue = [item for _, item in matched]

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


def dispatch_korean_intent(
    utterance: str,
    dispatch_id: str | None = None,
    *,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> DispatchPayload:
    """Route Korean utterance via live `Qwen3-VL` Guided JSON (`:8001`) or deterministic `mock` fallback."""
    did = dispatch_id or f"disp_{uuid.uuid4().hex[:8]}"
    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()
    if mode_cfg == "mock":
        return parse_korean_intent_to_dispatch(utterance, dispatch_id=did)

    eng = client or LocalVllmEngineClient()
    if mode_cfg == "auto" and not eng.is_online():
        return parse_korean_intent_to_dispatch(utterance, dispatch_id=did)

    rules = load_frozen_rules_bank()
    sys_prompt = (
        "You are the Tier-1 Cognitive Dispatcher for JIKJI (`color_laser_mfp`, single-arm Doosan E0509).\n"
        "Convert the operator's Korean instruction into a compact JSON dispatch plan `{\"status\": ..., \"tasks\": [...]}`.\n"
        "Supported Task Codes (`status: \"READY\"`):\n"
        "- `T1`: 배지 트레이 인쇄물/출력물/용지 수거 (`TASK_1_EJECT`).\n"
        "- `T2`: 상단 ADF 원고 삽입 및 복사 실행 (`TASK_2_ADF_COPY`).\n"
        "- `T3_K`: 블랙(검정/기본) 토너 카트리지 분리 후 Zone_L 전자저울 무게/잔량 측정 및 재장착.\n"
        "- `T3_C`: 시안(청록) 토너 카트리지 전자저울 무게/잔량 측정 및 재장착.\n"
        "- `T3_M`: 마젠타(자홍) 토너 카트리지 전자저울 무게/잔량 측정 및 재장착.\n"
        "- `T3_Y`: 옐로(노랑) 토너 카트리지 전자저울 무게/잔량 측정 및 재장착.\n"
        "- `T4`: 하단 급지 카세트(급지함)를 앞으로 빼서(인출) 작업자 용지 보충 협업을 준비하고 완료 후 재장착 (`TASK_4_CASSETTE_COLLAB`).\n\n"
        "UNSUPPORTED / OUT-OF-SCOPE (`RULE_G_02_UNSUPPORTED_SCOPE` -> MUST set `status: \"HOLD_AMBIGUOUS_OR_UNSUPPORTED\"` and `tasks: []`):\n"
        "- 평판 유리 스캐너(플랫베드) 뚜껑 열기 또는 책 스캔\n"
        "- 네트워크 SANE 스캔 서버 PDF 전송\n"
        "- 로봇이 직접 A4 낱장 용지 묶음을 집어서 카세트 내부에 채워 넣는 행위 (단, 카세트를 앞으로 빼서 용지 보충 준비/진행하는 협업은 `T4`로 정상 지원!)\n"
        "- 양팔/SO-101 제어 또는 복합기 4대 과업과 무관한 모호한 지시\n\n"
        "If multiple supported tasks are requested in one sentence, set `status: \"READY\"` and list their codes in `tasks` in exact chronological order.\n\n"
        f"{rules.raw_markdown}"
    )

    try:
        parsed = eng.chat_structured_json(
            system_prompt=sys_prompt,
            user_prompt=f"Operator instruction: {utterance.strip()}",
            schema_name="jikji_dispatch_v1",
            json_schema=DISPATCH_VLM_JSON_SCHEMA,
            max_tokens=96,
            temperature=0.0,
        )
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
        if mode_cfg == "vllm":
            raise
        return parse_korean_intent_to_dispatch(utterance, dispatch_id=did)

    status = str(parsed.get("status", "HOLD_AMBIGUOUS_OR_UNSUPPORTED"))
    raw_tasks = parsed.get("tasks") or []
    if status != "READY" or not raw_tasks:
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
            task_queue=[],
            source_utterance=utterance.strip(),
            status="HOLD_AMBIGUOUS_OR_UNSUPPORTED",
        )

    atom_map: dict[str, tuple[CoreTaskCode, dict[str, str]]] = {
        "T1": (CoreTaskCode.TASK_1_EJECT, {}),
        "T2": (CoreTaskCode.TASK_2_ADF_COPY, {}),
        "T3_K": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.K.value}),
        "T3_C": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.C.value}),
        "T3_M": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.M.value}),
        "T3_Y": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.Y.value}),
        "T4": (CoreTaskCode.TASK_4_CASSETTE_COLLAB, {}),
    }
    queue: list[TaskQueueItem] = []
    for atom in raw_tasks:
        code, params = atom_map[str(atom)]
        queue.append(TaskQueueItem(task_code=code, parameters=dict(params)))

    cmd_mode = CommandMode.MULTI_JOB_SEQUENCE if len(queue) > 1 else CommandMode.NATURAL_LANGUAGE_ROUTED
    return DispatchPayload(
        dispatch_id=did,
        command_mode=cmd_mode,
        task_queue=queue,
        source_utterance=utterance.strip(),
        status="READY",
    )
