"""Builds `[Scale LCD 35% + Korean Dispatch 40% + Visual Exception 25%]` SFT JSONL for `Qwen3-VL`."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


TARGET_MIX_RATIOS: dict[str, float] = {
    "scale_lcd_ocr": 0.35,
    "korean_dispatch_json": 0.40,
    "visual_exception_advisory": 0.25,
}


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
