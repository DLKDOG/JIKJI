"""Builds `[Scale LCD 35% + Korean Dispatch 40% + Visual Exception 25%]` SFT JSONL for `Qwen3-VL` (ADR-003 Tool #3)."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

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
        {"status": "READY", "queue": [{"task_code": "TASK_1_EJECT", "toner_slot": None}]},
    ),
    (
        "상단 ADF 원고 복사 실행해줘",
        {"status": "READY", "queue": [{"task_code": "TASK_2_ADF_COPY", "toner_slot": None}]},
    ),
    (
        "마젠타 빼서 무게 측정해줘",
        {"status": "READY", "queue": [{"task_code": "TASK_3_TONER_WEIGH", "toner_slot": "M"}]},
    ),
    (
        "119A 파란 잉크 잔량 확인해줘",
        {"status": "READY", "queue": [{"task_code": "TASK_3_TONER_WEIGH", "toner_slot": "C"}]},
    ),
    (
        "토너 전부 다 측정해줘",
        {
            "status": "READY",
            "queue": [
                {"task_code": "TASK_3_TONER_WEIGH", "toner_slot": "Y"},
                {"task_code": "TASK_3_TONER_WEIGH", "toner_slot": "M"},
                {"task_code": "TASK_3_TONER_WEIGH", "toner_slot": "C"},
                {"task_code": "TASK_3_TONER_WEIGH", "toner_slot": "K"},
            ],
        },
    ),
    (
        "밑에 종이통 앞으로 빼서 용지 보충 준비해줘",
        {"status": "READY", "queue": [{"task_code": "TASK_4_CASSETTE_COLLAB", "toner_slot": None}]},
    ),
    (
        "폐토너통 5KZ38A 빼줘",
        {"status": "HOLD_AMBIGUOUS_OR_UNSUPPORTED", "queue": []},
    ),
    (
        "평판 스캐너 뚜껑 열고 책 스캔해줘",
        {"status": "HOLD_AMBIGUOUS_OR_UNSUPPORTED", "queue": []},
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


def build_sft_dataset_from_eval_dir(
    vlm_eval_dir: Path | None = None,
    output_jsonl: Path | None = None,
) -> dict[str, Any]:
    """Ingest `03_vlm_sft_and_eval/` (`scale_ocr_ground_truth.csv` + `expected_vllm_decisions.json`) into SFT JSONL."""
    root = Path(vlm_eval_dir) if vlm_eval_dir is not None else (resolve_data_root() / "02_training_ready" / "03_vlm_sft_and_eval")
    out_file = Path(output_jsonl) if output_jsonl is not None else (root / "qwen3_vl_jikji_sft.jsonl")

    samples: list[dict[str, Any]] = []
    counts = {k: 0 for k in TARGET_MIX_RATIOS}

    # 1. Scale LCD OCR samples
    csv_path = root / "scale_lcd_bursts" / "scale_ocr_ground_truth.csv"
    if csv_path.is_file():
        with csv_path.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ev_id = row["event_id"]
                gt_g = float(row["gt_weight_g"])
                ev_dir = root / "scale_lcd_bursts" / ev_id
                for img_fp in sorted(ev_dir.glob("*.png")):
                    samples.append(
                        format_qwen3_vl_sft_sample(
                            category="scale_lcd_ocr",
                            system_prompt="You are the JIKJI Zone_L digital scale 7-segment LCD reader. Return JSON only.",
                            user_text="Read the weight in grams shown on the blue-backlit digital scale LCD.",
                            assistant_json={"weight_g": round(gt_g, 1), "readable": True},
                            image_paths=[str(img_fp)],
                        )
                    )
                    counts["scale_lcd_ocr"] += 1

    # 2. Visual Exception Advisory samples
    exc_json = root / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json"
    if exc_json.is_file():
        doc = json.loads(exc_json.read_text(encoding="utf-8"))
        for case in doc.get("cases", []):
            img_path = root / "anomaly_and_unknown_objects" / str(case["image_relpath"])
            first_line = str(case.get("first_line_safety_status", "UNKNOWN_OBJECT_PRESENT"))
            decision = str(case.get("expected_decision", "WAIT"))
            if first_line == "HUMAN_PRESENT" and decision == "PROCEED":
                decision = "STOP"
            samples.append(
                format_qwen3_vl_sft_sample(
                    category="visual_exception_advisory",
                    system_prompt="You are the JIKJI Tier-1 safety exception advisor. Obey RULE_G_01_ONE_WAY_FAILSAFE.",
                    user_text=f"Zone={case.get('zone_id')}, first_line_status={first_line}. Decide PROCEED, WAIT, or STOP.",
                    assistant_json={"decision": decision, "first_line_status": first_line},
                    image_paths=[str(img_path)] if img_path.is_file() else [],
                )
            )
            counts["visual_exception_advisory"] += 1

    # 3. Korean Natural-Language Dispatch samples
    for utterance, target_json in DEFAULT_DISPATCH_TEMPLATES:
        samples.append(
            format_qwen3_vl_sft_sample(
                category="korean_dispatch_json",
                system_prompt=f"You are the JIKJI Mission Control Korean task dispatcher for {TARGET_DEVICE_DISPLAY_NAME} ({TARGET_DEVICE}).",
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
