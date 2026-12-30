"""Static-Scene Visual Exception Advisor with `HP Color Laser MFP 179` LED/LCD CAG Card & One-Way Fail-Safe."""
from __future__ import annotations

import os
from pathlib import Path
import urllib.error

from modules.common.contracts.ontology import build_cag_static_ontology_card, build_manual_led_lcd_card
from modules.common.contracts.tier1_schemas import AdvisoryDecision, AdvisoryResponse, SceneSafetyStatus
from modules.common.workcell.zones import ZoneId
from modules.vllm_service.knowledge_bank.frozen_rules_loader import load_frozen_rules_bank
from modules.vllm_service.knowledge_bank.guided_json import ADVISORY_VLM_JSON_SCHEMA
from modules.vllm_service.knowledge_bank.vllm_openai_client import (
    LocalVllmEngineClient,
    encode_image_to_data_url,
)

STATIC_ADVISORY_SYSTEM_PROMPT = (
    "You are the Tier-1 Static-Scene Safety & MFP Troubleshooting Advisor for JIKJI (`HP Color Laser MFP 179 series`).\n"
    + build_cag_static_ontology_card()
    + "\n\n[HP Color Laser MFP 179 Status LED & 2-Line LCD Reference]\n"
    + build_manual_led_lcd_card()
    + "\n\nInspect the workcell camera frame and return a strict JSON advisory (`PROCEED`, `WAIT`, or `STOP`).\n"
    "- If a foreign object (cup, tool, wrapper, box) blocks or sits on the tray/zone, return `STOP` (`RULE_T4_03_FOREIGN_OBJECT_ON_TRAY`).\n"
    "- If Status LED is Orange or front cover is `AJAR_UNLATCHED` or paper jam is visible, return `STOP` or `WAIT` with the manual diagnosis.\n"
    "- If a human hand/person is visible or 1st-line status is `HUMAN_PRESENT`, return `WAIT` (`RULE_G_01_ONE_WAY_FAILSAFE`).\n"
    "- Return `PROCEED` ONLY when the target zone is clearly free of hazards and 1st-line status is NOT `HUMAN_PRESENT`."
)


def advise_visual_exception(
    *,
    dispatch_id: str,
    active_task: str,
    trigger_zone: str | ZoneId,
    first_line_status: str | SceneSafetyStatus,
    proposed_vllm_decision: str | AdvisoryDecision = AdvisoryDecision.WAIT,
    observation_note: str = "Static scene evaluated under frozen rules and HP 179 ontology.",
    image_b64: str | None = None,
    image_path: str | Path | None = None,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> AdvisoryResponse:
    zone = ZoneId(trigger_zone)
    status = SceneSafetyStatus(first_line_status)
    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()

    has_image = bool(image_b64) or (image_path is not None and Path(image_path).is_file())
    eng = client or LocalVllmEngineClient()

    if mode_cfg != "mock" and has_image and (mode_cfg == "vllm" or eng.is_online()):
        data_url = encode_image_to_data_url(image_b64_or_url=image_b64, image_path=image_path, max_side_px=512)
        rules = load_frozen_rules_bank()
        user_prompt = (
            f"active_task={active_task}, trigger_zone={zone.value}, "
            f"first_line_scene_status={status.value}, failsafe_loaded={rules.has_one_way_failsafe_rule}. "
            "Analyze the scene image and advise."
        )
        try:
            vlm_out = eng.chat_structured_json(
                system_prompt=STATIC_ADVISORY_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                schema_name="jikji_advisory_v1",
                json_schema=ADVISORY_VLM_JSON_SCHEMA,
                image_data_urls=[data_url],
                max_tokens=180,
                temperature=0.0,
            )
            resp = AdvisoryResponse(
                dispatch_id=dispatch_id,
                active_task=active_task,
                trigger_zone=zone,
                trigger_reason=status.value,
                camera_source="vllm_multimodal_static",
                vllm_observation_summary=str(vlm_out.get("vllm_observation_summary", observation_note)),
                advisory_decision=AdvisoryDecision(vlm_out.get("advisory_decision", "WAIT")),
                recommended_fsm_action=str(vlm_out.get("recommended_fsm_action", "HOLD_AND_ALERT")),
                operator_ui_message=str(vlm_out.get("operator_ui_message", observation_note)),
                applied_frozen_rule_id=str(vlm_out.get("applied_frozen_rule_id", "RULE_EXC_ADVISORY_V1")),
            )
            return resp.enforce_one_way_failsafe(status)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
            if mode_cfg == "vllm":
                raise

    raw_decision = AdvisoryDecision(proposed_vllm_decision)
    resp = AdvisoryResponse(
        dispatch_id=dispatch_id,
        active_task=active_task,
        trigger_zone=zone,
        trigger_reason=status.value,
        camera_source="D555_or_D455f_static",
        vllm_observation_summary=observation_note,
        advisory_decision=raw_decision,
        recommended_fsm_action="CONTINUE" if raw_decision == AdvisoryDecision.PROCEED else "HOLD_AND_ALERT",
        operator_ui_message=observation_note,
        applied_frozen_rule_id="RULE_EXC_ADVISORY_V1",
    )
    return resp.enforce_one_way_failsafe(status)
