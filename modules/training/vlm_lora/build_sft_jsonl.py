"""Builds `[Scale LCD 35% + Korean Dispatch 40% + Visual Exception 25%]` SFT JSONL for `Qwen3-VL` (`ADR-008` / `ADR-009`).

100% Schema-Aligned with `modules/vllm_service/knowledge_bank/guided_json.py` (`xgrammar` Guided JSON):
- `scale_lcd_ocr` (`SCALE_FRAME_OCR_JSON_SCHEMA`): `{"reading_g": 432.9, "glare_obscured": false}`
  (materializes upright `ROTATE_180` `D405` scale frames under `scale_lcd_bursts_upright/` so all vLLM inputs are upright!)
- `visual_exception_advisory` (`ADVISORY_VLM_JSON_SCHEMA`):
  `{"advisory_decision": "WAIT", "vllm_observation_summary": "...", "recommended_fsm_action": "...", "operator_ui_message": "...", "applied_frozen_rule_id": "..."}`
- `korean_dispatch_json` (`DISPATCH_VLM_JSON_SCHEMA`): `{"status": "READY", "tasks": ["T3_M"]}`

Policy (`vLLM` Agreement Item 4): Run Zero-Shot benchmark on `Qwen3-VL-4B-Instruct` first; invoke LoRA SFT on this JSONL
only if real `TN-LCD` glare/viewing-angle errors exceed `+-0.2g`.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from modules.common.io_png import read_rgb8_png, rotate_image_180, write_rgb8_png
from modules.common.runtime_env import resolve_data_root
from modules.common.workcell import TARGET_DEVICE, TARGET_DEVICE_DISPLAY_NAME


TARGET_MIX_RATIOS: dict[str, float] = {
    "scale_lcd_ocr": 0.35,
    "korean_dispatch_json": 0.40,
    "visual_exception_advisory": 0.25,
}

DEFAULT_DISPATCH_TEMPLATES: tuple[tuple[str, dict[str, Any]], ...] = (
    (
        "배지 트레이에 나온 인쇄 출력물 수거해줘",
        {"status": "READY", "tasks": ["T1"]},
    ),
    (
        "상단 ADF 원고 복사 실행해줘",
        {"status": "READY", "tasks": ["T2"]},
    ),
    (
        "마젠타 빼서 무게 측정해줘",
        {"status": "READY", "tasks": ["T3_M"]},
    ),
    (
        "119A 파란 잉크 잔량 확인해줘",
        {"status": "READY", "tasks": ["T3_C"]},
    ),
    (
        "토너 전부 다 측정해줘",
        {"status": "READY", "tasks": ["T3_ALL_YMCK"]},
    ),
    (
        "토너 무게 좀 재줘",
        {"status": "PENDING_TONER_SLOT_CONFIRM", "tasks": ["T3_UNSPEC"]},
    ),
    (
        "밑에 종이통 앞으로 빼서 용지 보충 준비해줘",
        {"status": "READY", "tasks": ["T4"]},
    ),
    (
        "폐토너통 5KZ38A 빼줘",
        {"status": "HOLD_AMBIGUOUS_OR_UNSUPPORTED", "tasks": []},
    ),
    (
        "평판 스캐너 뚜껑 열고 책 스캔해줘",
        {"status": "HOLD_AMBIGUOUS_OR_UNSUPPORTED", "tasks": []},
    ),
)


def format_qwen3_vl_sft_sample(
    category: str,
    system_prompt: str,
    user_text: str,
    assistant_json: dict[str, Any],
    image_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Format a single multimodal ShareGPT/Messages JSONL record for `Qwen3-VL` SFT."""
    if category not in TARGET_MIX_RATIOS:
        raise ValueError(f"Unknown SFT category '{category}'. Expected one of {list(TARGET_MIX_RATIOS)}")
    return {
        "category": category,
        "images": list(image_paths or []),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": json.dumps(assistant_json, ensure_ascii=False)},
        ],
    }


def export_sft_jsonl(samples: list[dict[str, Any]], output_jsonl: Path) -> Path:
    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with output_jsonl.open("w", encoding="utf-8") as f:
        for item in samples:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    return output_jsonl


def _materialize_upright_scale_image(
    src_img_fp: Path,
    *,
    camera_id: str,
    upright_out_dir: Path,
) -> Path:
    """Ensure `D405` (`180 deg` inverted mount) scale frames are stored upright without mutating raw `scale_lcd_bursts/`."""
    if not camera_id.strip().lower().startswith("d405"):
        return src_img_fp
    dst_fp = upright_out_dir / src_img_fp.name
    if not dst_fp.is_file():
        dst_fp.parent.mkdir(parents=True, exist_ok=True)
        rgb = read_rgb8_png(src_img_fp)
        write_rgb8_png(dst_fp, rotate_image_180(rgb))
    return dst_fp


def build_sft_dataset_from_eval_dir(
    vlm_eval_dir: Path | None = None,
    output_jsonl: Path | None = None,
) -> dict[str, Any]:
    """Ingest `03_vlm_sft_and_eval/` (`scale_ocr_ground_truth.csv` + `expected_vllm_decisions.json`) into Guided-JSON SFT JSONL."""
    root = Path(vlm_eval_dir) if vlm_eval_dir is not None else (resolve_data_root() / "02_training_ready" / "03_vlm_sft_and_eval")
    out_file = Path(output_jsonl) if output_jsonl is not None else (root / "qwen3_vl_jikji_sft.jsonl")

    samples: list[dict[str, Any]] = []
    counts = {k: 0 for k in TARGET_MIX_RATIOS}

    # 1. Scale LCD OCR samples (`SCALE_FRAME_OCR_JSON_SCHEMA`: `{"reading_g": float|null, "glare_obscured": bool}`)
    csv_path = root / "scale_lcd_bursts" / "scale_ocr_ground_truth.csv"
    upright_bursts_root = root / "scale_lcd_bursts_upright"
    if csv_path.is_file():
        with csv_path.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ev_id = row["event_id"]
                gt_g = float(row["gt_weight_g"])
                cam_id = str(row.get("camera_id") or "d405")
                notes = str(row.get("notes") or "")
                is_back_rot180_glare = "rot180" in ev_id.lower() or "rotated_180deg" in notes.lower()
                ev_dir = root / "scale_lcd_bursts" / ev_id
                for img_fp in sorted(ev_dir.glob("*.png")):
                    upright_fp = _materialize_upright_scale_image(
                        img_fp,
                        camera_id=cam_id,
                        upright_out_dir=upright_bursts_root / ev_id,
                    )
                    assistant_payload = (
                        {"reading_g": None, "glare_obscured": True}
                        if is_back_rot180_glare and "glare_obscured" in notes.lower()
                        else {"reading_g": round(gt_g, 1), "glare_obscured": False}
                    )
                    samples.append(
                        format_qwen3_vl_sft_sample(
                            category="scale_lcd_ocr",
                            system_prompt="You are the JIKJI Zone_L digital scale 7-segment LCD reader. Input image is upright. Return Guided JSON only.",
                            user_text="Read the weight in grams shown on the blue-backlit digital scale LCD.",
                            assistant_json=assistant_payload,
                            image_paths=[str(upright_fp)],
                        )
                    )
                    counts["scale_lcd_ocr"] += 1

    # 2. Visual Exception Advisory samples (`ADVISORY_VLM_JSON_SCHEMA`)
    exc_json = root / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json"
    if exc_json.is_file():
        doc = json.loads(exc_json.read_text(encoding="utf-8"))
        for case in doc.get("cases", []):
            img_path = root / "anomaly_and_unknown_objects" / str(case["image_relpath"])
            first_line = str(case.get("first_line_safety_status", "UNKNOWN_OBJECT_PRESENT"))
            decision = str(case.get("expected_decision", "WAIT")).upper()
            rule_id = "NONE"
            if first_line == "HUMAN_PRESENT":
                rule_id = "RULE_G_01_ONE_WAY_FAILSAFE"
                if decision == "PROCEED":
                    decision = "STOP"

            tstate = str(case.get("target_state") or "unknown_anomaly")
            obs_summary = str(case.get("notes") or f"{TARGET_DEVICE_DISPLAY_NAME} anomaly observed: {tstate}")
            if "ajar" in tstate or "front_cover" in tstate:
                fsm_action = "HOLD_SUBSKILL_AND_REQUEST_FRONT_COVER_RELATCH"
                ui_msg_ko = f"{TARGET_DEVICE_DISPLAY_NAME} 앞덮개가 후크에 완전히 결속되지 않았습니다(+15mm 반닫힘). 점검 후 재시도하세요."
            elif "cassette" in tstate or "tray" in tstate:
                fsm_action = "HOLD_SUBSKILL_AND_REQUEST_CASSETTE_DOCK_CHECK"
                ui_msg_ko = f"{TARGET_DEVICE_DISPLAY_NAME} 하단 급지 카세트가 후크 결속 전(+33mm 돌출) 상태입니다. 밀착 여부를 확인하세요."
            else:
                fsm_action = "HOLD_AND_WAIT_FOR_OPERATOR"
                ui_msg_ko = f"{case.get('zone_id', 'Zone_C')} 구역 이상 상태({first_line})가 감지되어 대기합니다."

            samples.append(
                format_qwen3_vl_sft_sample(
                    category="visual_exception_advisory",
                    system_prompt=(
                        f"You are the JIKJI Tier-1 safety exception advisor for {TARGET_DEVICE_DISPLAY_NAME} ({TARGET_DEVICE}). "
                        "Obey RULE_G_01_ONE_WAY_FAILSAFE and return Guided JSON only."
                    ),
                    user_text=f"Zone={case.get('zone_id')}, first_line_status={first_line}, state_hint={tstate}. Decide PROCEED, WAIT, or STOP.",
                    assistant_json={
                        "advisory_decision": decision,
                        "vllm_observation_summary": obs_summary,
                        "recommended_fsm_action": fsm_action,
                        "operator_ui_message": ui_msg_ko,
                        "applied_frozen_rule_id": rule_id,
                    },
                    image_paths=[str(img_path)] if img_path.is_file() else [],
                )
            )
            counts["visual_exception_advisory"] += 1

    # 3. Korean Natural-Language Dispatch samples (`DISPATCH_VLM_JSON_SCHEMA`)
    for utterance, target_json in DEFAULT_DISPATCH_TEMPLATES:
        samples.append(
            format_qwen3_vl_sft_sample(
                category="korean_dispatch_json",
                system_prompt=(
                    f"You are the JIKJI Mission Control Korean task dispatcher for {TARGET_DEVICE_DISPLAY_NAME} ({TARGET_DEVICE}). "
                    "Return Guided JSON (`status`, `tasks`) only."
                ),
                user_text=utterance,
                assistant_json=target_json,
            )
        )
        counts["korean_dispatch_json"] += 1

    export_sft_jsonl(samples, out_file)
    return {
        "output_jsonl": str(out_file),
        "total_samples": len(samples),
        "counts_by_category": counts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Qwen3-VL multimodal SFT JSONL from 03_vlm_sft_and_eval.")
    parser.add_argument("--vlm-eval-dir", type=Path, default=None)
    parser.add_argument("--output-jsonl", type=Path, default=None)
    args = parser.parse_args(argv)
    summary = build_sft_dataset_from_eval_dir(args.vlm_eval_dir, args.output_jsonl)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
