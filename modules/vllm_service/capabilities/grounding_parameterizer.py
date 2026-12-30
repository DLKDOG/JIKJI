"""Level 3 1-Pass 2D Visual Grounding (`[0, 1000]`) & 4-Axis Tighten-Only Parameterizer locked to `C02` Ontology."""
from __future__ import annotations

import os
from pathlib import Path
import urllib.error

from modules.common.contracts.ontology import (
    CanonicalPartSpec,
    build_cag_level3_visual_card,
    load_workcell_ontology,
)
from modules.common.contracts.tier1_schemas import (
    AffordanceType,
    GroundingAndTuningResponse,
    PreSkillAssist,
    SceneSafetyStatus,
    SkillRuntimeTuning,
    VisualGrounding2D,
)
from modules.vllm_service.knowledge_bank.guided_json import (
    CANONICAL_TARGET_IDS,
    GROUNDING_TUNING_VLM_JSON_SCHEMA,
)
from modules.vllm_service.knowledge_bank.vllm_openai_client import (
    LocalVllmEngineClient,
    encode_image_to_data_url,
)

STATIC_LEVEL3_SYSTEM_PROMPT = (
    "You are the Level 3 Visual Grounding & Tighten-Only Control Parameterizer for JIKJI "
    "(`HP Color Laser MFP 179 series`, single-arm Doosan E0509 + RH-P12-RN gripper).\n"
    + build_cag_level3_visual_card()
    + "\n\nInspect the settled camera image and output ONE single-line minified JSON object (no newlines) with:\n"
    "- `target_label`: MUST be one of the 16 canonical target IDs matching the requested part.\n"
    "- `affordance_type`: `pinch_edge`, `center_handle`, `press_button`, or `crop_roi`.\n"
    "- `bbox_2d`: `[x1,y1,x2,y2]` integers in `[0,1000]` tightly around ONLY the requested target (NEVER select FORBIDDEN left Toner Collection Unit 5KZ38A, lower 120A Imaging Drum, or red Cancel button).\n"
    "- `action_point_2d`: `[x,y]` integers in `[0,1000]` INSIDE `bbox_2d` on the grasp/press/LCD center.\n"
    "- `confidence`: float in `[0,1]`.\n"
    "- Tighten-Only 4-Axis Tuning (`speed_scale` in `[0.30,1.00]`, `force_limit_scale` in `[0.60,1.00]`, NEVER >1.0):\n"
    "  * Nominal (`retry_attempt=0`): `speed_scale` 0.85, `force_limit_scale` 0.90, `entry_offset_mm` `[0,0,0]`, `pitch_bias_deg` 0, `pre_skill_assist` `\"NONE\"`.\n"
    "  * Active retry (`retry_attempt>=1` or `FORCE_CUTOFF`): `speed_scale` 0.40~0.55, `force_limit_scale` 0.70~0.80, shift `entry_offset_mm` 2~5mm away from contact (`right_lip`->`+dy`, `left_lip`->`-dy`, `top_lip`->`-dz`), `pitch_bias_deg` -1.5~-2.5.\n"
    "  * Flat paper in `1-A`: `pre_skill_assist` `\"PAPER_EDGE_ASSIST\"`; bright LCD glare in `3-C`: `\"GLARE_SHIFT_1CM\"`."
)

# Backwards-compatible mapping view keyed by subskill_id -> CanonicalPartSpec
SUBSKILL_GROUNDING_PRIORS: dict[str, CanonicalPartSpec] = {
    sid: load_workcell_ontology().resolve_subskill_part(sid, "K")
    for sid in ("1-A", "1-C", "2-A", "2-C", "3-B", "3-C", "3-D", "4-A", "4-B")
}


def _infer_slot_from_hint(target_hint: str, explicit_slot: str | None) -> str:
    if explicit_slot and explicit_slot.strip().upper() in ("Y", "M", "C", "K"):
        return explicit_slot.strip().upper()
    h = (target_hint or "").upper()
    for s in ("Y", "M", "C", "K"):
        if f"_{s}" in h or f" {s} " in f" {h} ":
            return s
    if "CYAN" in h or "시안" in h or "파란" in h:
        return "C"
    if "MAGENTA" in h or "마젠타" in h or "분홍" in h:
        return "M"
    if "YELLOW" in h or "옐로" in h or "노란" in h:
        return "Y"
    return "K"


def _compute_deterministic_retry_tuning(
    subskill_id: str,
    retry_attempt: int,
    failure_context: str,
) -> SkillRuntimeTuning:
    ctx = (failure_context or "").upper()
    if "GLARE" in ctx or (subskill_id == "3-C" and retry_attempt >= 1):
        return SkillRuntimeTuning(
            speed_scale=0.60,
            force_limit_scale=0.85,
            entry_offset_mm=(0.0, 10.0, 0.0),
            pitch_bias_deg=0.0,
            pre_skill_assist=PreSkillAssist.GLARE_SHIFT_1CM,
        )
    if "FLAT" in ctx or "FLUSH" in ctx or "SLIP" in ctx or (subskill_id == "1-A" and retry_attempt >= 1):
        return SkillRuntimeTuning(
            speed_scale=0.45,
            force_limit_scale=0.75,
            entry_offset_mm=(0.0, 0.0, -2.0),
            pitch_bias_deg=-1.5,
            pre_skill_assist=PreSkillAssist.PAPER_EDGE_ASSIST,
        )
    if retry_attempt >= 1 or "FORCE_CUTOFF" in ctx or "BACKOFF" in ctx or "CONTACT" in ctx:
        dy = 0.0
        dz = 0.0
        pitch = -1.5
        if "RIGHT" in ctx:
            dy = 3.0
        elif "LEFT" in ctx:
            dy = -3.0
        if "TOP" in ctx or "UPPER" in ctx:
            dz = -2.5
        elif "BOTTOM" in ctx or "LOWER" in ctx:
            dz = 2.5
            pitch = 1.5
        sp = 0.45 if retry_attempt == 1 else 0.35
        fl = 0.75 if retry_attempt == 1 else 0.65
        return SkillRuntimeTuning(
            speed_scale=sp,
            force_limit_scale=fl,
            entry_offset_mm=(0.0, dy, dz),
            pitch_bias_deg=pitch,
            pre_skill_assist=PreSkillAssist.NONE,
        )
    return SkillRuntimeTuning()


def ground_and_parameterize_subskill(
    *,
    dispatch_id: str = "disp_l3",
    subskill_id: str = "3-D",
    target_hint: str = "",
    toner_slot: str | None = None,
    camera_role: str = "d405_gripper",
    retry_attempt: int = 0,
    failure_context: str = "",
    first_line_status: str | SceneSafetyStatus = SceneSafetyStatus.CLEAR,
    image_b64: str | None = None,
    image_path: str | Path | None = None,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> GroundingAndTuningResponse:
    """Execute 1-Pass Level 3 `Qwen3-VL-4B` `[0, 1000]` grounding locked to `C02` Canonical Target IDs (`0..15`)."""
    ont = load_workcell_ontology()
    status = SceneSafetyStatus(first_line_status)
    slot = _infer_slot_from_hint(target_hint, toner_slot)
    if target_hint in ont.parts_by_id:
        part = ont.parts_by_id[target_hint]
    else:
        part = ont.resolve_subskill_part(subskill_id, slot)

    if status == SceneSafetyStatus.HUMAN_PRESENT:
        blocked = GroundingAndTuningResponse(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            status="BLOCKED_HUMAN_PRESENT",
            grounding_2d=None,
            runtime_tuning=SkillRuntimeTuning(),
            vllm_reasoning_note="1st-line pure vision reported HUMAN_PRESENT; Level 3 motion entry vetoed immediately.",
        )
        return blocked.enforce_safety_bounds(status)

    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()
    has_image = bool(image_b64) or (image_path is not None and Path(image_path).is_file())
    eng = client or LocalVllmEngineClient()

    if mode_cfg != "mock" and has_image and (mode_cfg == "vllm" or eng.is_online()):
        data_url = encode_image_to_data_url(image_b64_or_url=image_b64, image_path=image_path, max_side_px=480)
        hint_extra = f" (visual hint: {target_hint})" if target_hint else ""
        user_prompt = (
            f"subskill_id={subskill_id}, required_target_label={part.canonical_id}, "
            f"default_affordance={part.affordance_type}, camera={camera_role}\n"
            f"locate_visual_target={part.visual_grounding_cue_en}{hint_extra}\n"
            f"retry_attempt={int(retry_attempt)}, failure_context={failure_context or 'NONE'}\n"
            "Return single-line JSON."
        )
        try:
            vlm_out = eng.chat_structured_json(
                system_prompt=STATIC_LEVEL3_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                schema_name="jikji_grounding_tuning_v1",
                json_schema=GROUNDING_TUNING_VLM_JSON_SCHEMA,
                image_data_urls=[data_url],
                max_tokens=140,
                temperature=0.0,
            )
            b_raw = vlm_out.get("bbox_2d") or list(part.nominal_bbox_1000)
            p_raw = vlm_out.get("action_point_2d") or list(part.nominal_point_1000)
            raw_label = str(vlm_out.get("target_label") or part.canonical_id)
            canonical_label = raw_label if raw_label in CANONICAL_TARGET_IDS else part.canonical_id
            grounding = VisualGrounding2D(
                target_label=canonical_label,
                affordance_type=AffordanceType(vlm_out.get("affordance_type") or part.affordance_type),
                bbox_norm_1000=(int(b_raw[0]), int(b_raw[1]), int(b_raw[2]), int(b_raw[3])),
                action_point_norm_1000=(int(p_raw[0]), int(p_raw[1])),
                confidence=float(vlm_out.get("confidence", 0.90)),
            )

            sp = float(vlm_out.get("speed_scale", 1.0))
            fl = float(vlm_out.get("force_limit_scale", 1.0))
            if retry_attempt >= 1 or "FORCE_CUTOFF" in (failure_context or "").upper():
                sp = min(sp, 0.65)
                fl = min(fl, 0.85)
            off_raw = vlm_out.get("entry_offset_mm") or [0.0, 0.0, 0.0]
            assist_val = PreSkillAssist(vlm_out.get("pre_skill_assist") or PreSkillAssist.NONE.value)
            if "GLARE" in (failure_context or "").upper() and subskill_id == "3-C":
                assist_val = PreSkillAssist.GLARE_SHIFT_1CM

            tuning = SkillRuntimeTuning(
                speed_scale=sp,
                force_limit_scale=fl,
                entry_offset_mm=(float(off_raw[0]), float(off_raw[1]), float(off_raw[2])),
                pitch_bias_deg=float(vlm_out.get("pitch_bias_deg", 0.0)),
                pre_skill_assist=assist_val,
            )
            note = (
                f"Qwen3-VL grounded `{grounding.target_label}` ({grounding.affordance_type.value}) at "
                f"pt={grounding.action_point_norm_1000}, bbox={grounding.bbox_norm_1000}; "
                f"retry={retry_attempt}, assist={tuning.pre_skill_assist.value}."
            )
            resp = GroundingAndTuningResponse(
                dispatch_id=dispatch_id,
                subskill_id=subskill_id,
                status="GROUNDED_OK",
                grounding_2d=grounding,
                runtime_tuning=tuning,
                vllm_reasoning_note=note,
            )
            return resp.enforce_safety_bounds(status)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
            if mode_cfg == "vllm":
                raise

    fallback_tuning = _compute_deterministic_retry_tuning(subskill_id, int(retry_attempt), failure_context)
    fallback_grounding = VisualGrounding2D(
        target_label=part.canonical_id,
        affordance_type=AffordanceType(part.affordance_type),
        bbox_norm_1000=part.nominal_bbox_1000,
        action_point_norm_1000=part.nominal_point_1000,
        confidence=0.85 if mode_cfg == "mock" else 0.70,
    )
    fallback_status = "GROUNDED_OK" if mode_cfg == "mock" else "FALLBACK_NOMINAL"
    resp = GroundingAndTuningResponse(
        dispatch_id=dispatch_id,
        subskill_id=subskill_id,
        status=fallback_status,
        grounding_2d=fallback_grounding,
        runtime_tuning=fallback_tuning,
        vllm_reasoning_note=(
            f"Deterministic {fallback_status} ontology prior `{part.canonical_id}` for subskill `{subskill_id}` "
            f"(retry={retry_attempt}, ctx={failure_context or 'nominal'})."
        ),
    )
    return resp.enforce_safety_bounds(status)
