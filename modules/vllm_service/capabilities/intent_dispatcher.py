"""Mode B Korean Natural-Language Utterance -> `JIKJI_DISPATCH_V1.0` Converter locked to `C02` Ontology (`ADR-008`)."""
from __future__ import annotations

import os
import urllib.error
import uuid

from modules.common.contracts.ontology import build_cag_static_ontology_card, load_workcell_ontology
from modules.common.contracts.tier1_schemas import CommandMode, DispatchPayload, TaskQueueItem
from modules.common.workcell.zones import CoreTaskCode, TonerSlot
from modules.vllm_service.knowledge_bank.guided_json import DISPATCH_VLM_JSON_SCHEMA
from modules.vllm_service.knowledge_bank.vllm_openai_client import LocalVllmEngineClient

STATIC_DISPATCH_SYSTEM_PROMPT = (
    "You are the Tier-1 Cognitive Dispatcher for JIKJI (`HP Color Laser MFP 179 series`, single-arm Doosan E0509).\n"
    + build_cag_static_ontology_card()
    + "\n\nConvert the operator's Korean instruction into compact JSON `{\"status\": ..., \"tasks\": [...]}`.\n"
    "Task Atom Codes:\n"
    "- `T1`: 배지함/출력 트레이에 나온 인쇄물·출력물·종이 수거 (`TASK_1_EJECT`).\n"
    "- `T2`: 상단 문서 공급 장치(ADF) 원고 투입 및 복사/시작 버튼 실행 (`TASK_2_ADF_COPY`).\n"
    "- `T3_Y`: 옐로(노랑/W2092A) 토너(잉크) 카트리지 무게·잔량 측정 (`TASK_3_TONER_WEIGH`, slot `Y`).\n"
    "- `T3_M`: 마젠타(자홍/분홍/빨강/W2093A) 토너(잉크) 카트리지 무게·잔량 측정 (`TASK_3_TONER_WEIGH`, slot `M`).\n"
    "- `T3_C`: 시안(청록/파랑/W2091A) 토너(잉크) 카트리지 무게·잔량 측정 (`TASK_3_TONER_WEIGH`, slot `C`).\n"
    "- `T3_K`: 블랙(검정/W2090A) 토너(잉크) 카트리지 무게·잔량 측정 (`TASK_3_TONER_WEIGH`, slot `K`).\n"
    "- `T3_ALL_YMCK`: 사용자가 명시적으로 '전체/전부/4색/모두' 토너(잉크) 측정을 지시한 경우 -> `status: \"READY\"`, `tasks: [\"T3_ALL_YMCK\"]`.\n"
    "- `T3_UNSPEC`: 사용자가 색상을 지정하지 않고 '토너 무게 재줘' / '잉크 잔량 확인해'처럼 말한 경우 -> `status: \"PENDING_TONER_SLOT_CONFIRM\"`, `tasks: [\"T3_UNSPEC\"]`.\n"
    "- `T4`: 하단 급지함(용지함 1/카세트/밑에 종이통·서랍) 인출 후 작업자 용지 보충 협업 (`TASK_4_CASSETTE_COLLAB`).\n"
    "If any FORBIDDEN part (`폐토너통/5KZ38A`, `이미징 드럼/120A/W1120A`, `취소/전원 버튼`) or DEFERRED/TBD feature (`평판 유리 스캐너`, `로봇 직접 낱장 급지`, `네트워크 SANE 스캔`) is requested, MUST set `status: \"HOLD_AMBIGUOUS_OR_UNSUPPORTED\"` and `tasks: []`."
)


def _detect_explicit_toner_slots(text: str, upper: str) -> list[tuple[int, TonerSlot]]:
    """Return ordered `(first_char_index, TonerSlot)` for all explicitly mentioned toner colors/part-numbers."""
    ont = load_workcell_ontology()
    found: list[tuple[int, TonerSlot]] = []
    padded_upper = f" {upper} "
    for slot_key in ("Y", "M", "C", "K"):
        hits: list[int] = []
        for syn in ont.slot_synonyms.get(slot_key, ()):
            idx = text.find(syn)
            if idx != -1:
                hits.append(idx)
            else:
                u_idx = upper.find(syn.upper())
                if u_idx != -1:
                    hits.append(u_idx)
        token_idx = padded_upper.find(f" {slot_key} ")
        if token_idx != -1:
            hits.append(max(0, token_idx - 1))
        if hits:
            found.append((min(hits), TonerSlot(slot_key)))
    found.sort(key=lambda pair: pair[0])
    return found


def _has_explicit_all_toner_keyword(text: str) -> bool:
    ont = load_workcell_ontology()
    return any(kw in text for kw in ont.explicit_all_toner_keywords_ko)


def _build_ymck_queue_items() -> list[TaskQueueItem]:
    ont = load_workcell_ontology()
    return [
        TaskQueueItem(task_code=CoreTaskCode.TASK_3_TONER_WEIGH, parameters={"toner_slot": slot_s})
        for slot_s in ont.canonical_full_toner_order
    ]


def parse_korean_intent_to_dispatch(utterance: str, dispatch_id: str | None = None) -> DispatchPayload:
    """Ontology-driven deterministic parser accepting consumer casual words, part numbers, and Y->M->C->K policy."""
    ont = load_workcell_ontology()
    did = dispatch_id or f"disp_{uuid.uuid4().hex[:8]}"
    text = (utterance or "").strip()
    upper = text.upper()

    if not text or ont.match_forbidden_or_deferred(text) is not None:
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
            task_queue=[],
            source_utterance=text,
            status="HOLD_AMBIGUOUS_OR_UNSUPPORTED",
        )

    matched: list[tuple[int, TaskQueueItem]] = []
    pending_unspec_toner = False

    t1_syns = ont.task_intent_synonyms["TASK_1_EJECT"]
    t1_hits = [text.find(k) for k in t1_syns if k in text]
    if t1_hits:
        matched.append((min(t1_hits), TaskQueueItem(task_code=CoreTaskCode.TASK_1_EJECT)))

    t2_syns = ont.task_intent_synonyms["TASK_2_ADF_COPY"]
    t2_hits = [text.find(k) for k in t2_syns if k in text]
    if not t2_hits and "ADF" in upper:
        t2_hits = [upper.find("ADF")]
    if t2_hits:
        matched.append((min(t2_hits), TaskQueueItem(task_code=CoreTaskCode.TASK_2_ADF_COPY)))

    explicit_slots = _detect_explicit_toner_slots(text, upper)
    t3_syns = ont.task_intent_synonyms["TASK_3_TONER_WEIGH"]
    t3_hits = [text.find(k) for k in t3_syns if k in text] + [upper.find(k) for k in t3_syns if k.isascii() and k in upper]
    t3_hits = [h for h in t3_hits if h >= 0]

    # Consumer omitted-noun support: e.g. "마젠타 빼줘", "분홍색 좀 꺼내봐" -> color synonym + action intent triggers Task 3!
    if t3_hits or explicit_slots:
        anchor_pos = min(t3_hits) if t3_hits else explicit_slots[0][0]
        if _has_explicit_all_toner_keyword(text) and not explicit_slots:
            for offset_i, item in enumerate(_build_ymck_queue_items()):
                matched.append((anchor_pos + offset_i, item))
        elif explicit_slots:
            for pos_i, slot_enum in explicit_slots:
                matched.append(
                    (
                        min(anchor_pos, pos_i),
                        TaskQueueItem(
                            task_code=CoreTaskCode.TASK_3_TONER_WEIGH,
                            parameters={"toner_slot": slot_enum.value},
                        ),
                    )
                )
        else:
            pending_unspec_toner = True
            for offset_i, item in enumerate(_build_ymck_queue_items()):
                matched.append((anchor_pos + offset_i, item))

    t4_syns = ont.task_intent_synonyms["TASK_4_CASSETTE_COLLAB"]
    t4_hits = [text.find(k) for k in t4_syns if k in text]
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
    status_str = "PENDING_TONER_SLOT_CONFIRM" if pending_unspec_toner else "READY"
    return DispatchPayload(
        dispatch_id=did,
        command_mode=mode,
        task_queue=queue,
        source_utterance=text,
        status=status_str,
    )


def dispatch_korean_intent(
    utterance: str,
    dispatch_id: str | None = None,
    *,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> DispatchPayload:
    """Route Korean utterance via live `Qwen3-VL` Guided JSON (`:8001`) + `C02` Ontology guardrails."""
    ont = load_workcell_ontology()
    did = dispatch_id or f"disp_{uuid.uuid4().hex[:8]}"
    text = (utterance or "").strip()
    upper = text.upper()

    # Deterministic 0ms guardrail for FORBIDDEN parts (5KZ38A, 120A drum, Cancel/Power) & DEFERRED_TBD features
    if not text or ont.match_forbidden_or_deferred(text) is not None:
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
            task_queue=[],
            source_utterance=text,
            status="HOLD_AMBIGUOUS_OR_UNSUPPORTED",
        )

    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()
    if mode_cfg == "mock":
        return parse_korean_intent_to_dispatch(text, dispatch_id=did)

    eng = client or LocalVllmEngineClient()
    if mode_cfg == "auto" and not eng.is_online():
        return parse_korean_intent_to_dispatch(text, dispatch_id=did)

    try:
        parsed = eng.chat_structured_json(
            system_prompt=STATIC_DISPATCH_SYSTEM_PROMPT,
            user_prompt=f"Operator instruction: {text}",
            schema_name="jikji_dispatch_v1",
            json_schema=DISPATCH_VLM_JSON_SCHEMA,
            max_tokens=96,
            temperature=0.0,
        )
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
        if mode_cfg == "vllm":
            raise
        return parse_korean_intent_to_dispatch(text, dispatch_id=did)

    status = str(parsed.get("status", "HOLD_AMBIGUOUS_OR_UNSUPPORTED"))
    raw_tasks = [str(a) for a in (parsed.get("tasks") or [])]
    if status == "HOLD_AMBIGUOUS_OR_UNSUPPORTED" or not raw_tasks:
        return DispatchPayload(
            dispatch_id=did,
            command_mode=CommandMode.NATURAL_LANGUAGE_ROUTED,
            task_queue=[],
            source_utterance=text,
            status="HOLD_AMBIGUOUS_OR_UNSUPPORTED",
        )

    explicit_slots = _detect_explicit_toner_slots(text, upper)
    explicit_all = _has_explicit_all_toner_keyword(text)

    queue: list[TaskQueueItem] = []
    pending_confirm = (status == "PENDING_TONER_SLOT_CONFIRM") and not explicit_slots and not explicit_all
    single_atom_map: dict[str, tuple[CoreTaskCode, dict[str, str]]] = {
        "T1": (CoreTaskCode.TASK_1_EJECT, {}),
        "T2": (CoreTaskCode.TASK_2_ADF_COPY, {}),
        "T3_Y": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.Y.value}),
        "T3_M": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.M.value}),
        "T3_C": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.C.value}),
        "T3_K": (CoreTaskCode.TASK_3_TONER_WEIGH, {"toner_slot": TonerSlot.K.value}),
        "T4": (CoreTaskCode.TASK_4_CASSETTE_COLLAB, {}),
    }

    for atom in raw_tasks:
        if atom == "T3_ALL_YMCK":
            queue.extend(_build_ymck_queue_items())
        elif atom == "T3_UNSPEC":
            if explicit_slots:
                for _, slot_enum in explicit_slots:
                    queue.append(
                        TaskQueueItem(
                            task_code=CoreTaskCode.TASK_3_TONER_WEIGH,
                            parameters={"toner_slot": slot_enum.value},
                        )
                    )
            elif explicit_all:
                queue.extend(_build_ymck_queue_items())
            else:
                pending_confirm = True
                queue.extend(_build_ymck_queue_items())
        elif atom.startswith("T3_") and not explicit_slots and not explicit_all:
            # Enforce Gate 7 invariant: if operator gave NO color and NO "all" keyword, ask first then auto Y->M->C->K!
            if not any(q.task_code == CoreTaskCode.TASK_3_TONER_WEIGH for q in queue):
                pending_confirm = True
                queue.extend(_build_ymck_queue_items())
        elif atom in single_atom_map:
            code, params = single_atom_map[atom]
            queue.append(TaskQueueItem(task_code=code, parameters=dict(params)))

    cmd_mode = CommandMode.MULTI_JOB_SEQUENCE if len(queue) > 1 else CommandMode.NATURAL_LANGUAGE_ROUTED
    final_status = "PENDING_TONER_SLOT_CONFIRM" if pending_confirm else "READY"
    return DispatchPayload(
        dispatch_id=did,
        command_mode=cmd_mode,
        task_queue=queue,
        source_utterance=text,
        status=final_status,
    )
