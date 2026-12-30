"""Task 3-C `Zone_L` Blue-Backlit Digital Scale LCD 5~7 Frame Parallel Independent Majority-Voting VLM-OCR."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import os
from pathlib import Path
import time
from typing import Any, Sequence
import urllib.error
import numpy as np

from modules.vllm_service.knowledge_bank.frozen_rules_loader import load_frozen_rules_bank
from modules.vllm_service.knowledge_bank.guided_json import SCALE_FRAME_OCR_JSON_SCHEMA
from modules.vllm_service.knowledge_bank.vllm_openai_client import (
    LocalVllmEngineClient,
    encode_image_to_data_url,
)


@dataclass(frozen=True)
class ScaleVotingOutcome:
    accepted: bool
    consensus_weight_g: float | None
    voted_frames_valid: int
    raw_frame_readings_g: list[float]
    retry_action: str  # "NONE" | "GLARE_SHIFT_1CM_RETRY" | "MANUAL_OPERATOR_CONFIRM"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def vote_scale_lcd_readings(
    frame_readings_g: Sequence[float | None],
    *,
    valid_window_g: tuple[float, float] = (330.0, 550.0),
    min_consensus_frames: int = 4,
    tolerance_g: float = 1.0,
) -> ScaleVotingOutcome:
    """Apply physical weight window `[330, 550]g` and `>=4` frame `+-1.0g` consensus median voting."""
    low_g, high_g = float(valid_window_g[0]), float(valid_window_g[1])
    valid = [float(x) for x in frame_readings_g if x is not None and (low_g <= float(x) <= high_g)]
    if len(valid) < min_consensus_frames:
        return ScaleVotingOutcome(
            accepted=False,
            consensus_weight_g=None,
            voted_frames_valid=len(valid),
            raw_frame_readings_g=valid,
            retry_action="GLARE_SHIFT_1CM_RETRY",
        )

    best_cluster: list[float] = []
    for anchor in valid:
        cluster = [v for v in valid if abs(v - anchor) <= float(tolerance_g)]
        if len(cluster) > len(best_cluster):
            best_cluster = cluster

    if len(best_cluster) < min_consensus_frames:
        return ScaleVotingOutcome(
            accepted=False,
            consensus_weight_g=None,
            voted_frames_valid=len(best_cluster),
            raw_frame_readings_g=valid,
            retry_action="GLARE_SHIFT_1CM_RETRY",
        )

    median_g = round(float(np.median(np.asarray(best_cluster, dtype=np.float64))), 1)
    return ScaleVotingOutcome(
        accepted=True,
        consensus_weight_g=median_g,
        voted_frames_valid=len(best_cluster),
        raw_frame_readings_g=valid,
        retry_action="NONE",
    )


def _ocr_single_lcd_frame(data_url: str, eng: LocalVllmEngineClient, sys_prompt: str) -> float | None:
    """Read a single scale LCD image independently (`max-num-seqs 5` batches 5 parallel requests on GPU)."""
    user_prompt = (
        "Read the exact digital scale LCD mass value in grams (format: three integer digits, decimal point, one tenths digit). "
        "Check the decimal point carefully before the last tenths digit. "
        "If strong white glare/reflection washes out or hides the central digits so they cannot be read reliably, "
        "MUST set `glare_obscured` to true and `reading_g` to null."
    )
    out = eng.chat_structured_json(
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        schema_name="jikji_scale_ocr_frame_v1",
        json_schema=SCALE_FRAME_OCR_JSON_SCHEMA,
        image_data_urls=[data_url],
        max_tokens=64,
        temperature=0.0,
    )
    if bool(out.get("glare_obscured")):
        return None
    val = out.get("reading_g")
    if val is None:
        return None
    return round(float(val), 1)


def read_and_vote_scale_lcd(
    *,
    images_b64: Sequence[str] | None = None,
    image_paths: Sequence[str | Path] | None = None,
    frame_readings_g: Sequence[float | None] | None = None,
    max_parallel_frames: int = 5,
    backend: str | None = None,
    client: LocalVllmEngineClient | None = None,
) -> dict[str, Any]:
    """Perform 5~7 frame independent parallel VLM-OCR (`ADR-002 Gate 3`) + `+-1.0g` median voting."""
    t0 = time.perf_counter()
    data_urls: list[str] = []
    if images_b64:
        data_urls.extend(encode_image_to_data_url(image_b64_or_url=b, max_side_px=640) for b in images_b64)
    if image_paths:
        data_urls.extend(encode_image_to_data_url(image_path=p, max_side_px=640) for p in image_paths)

    mode_cfg = (backend or os.environ.get("JIKJI_VLLM_BACKEND", "auto")).strip().lower()
    eng = client or LocalVllmEngineClient()

    if data_urls and mode_cfg != "mock" and (mode_cfg == "vllm" or eng.is_online()):
        rules = load_frozen_rules_bank()
        sys_prompt = (
            "You are a precision 7-segment blue-backlit digital scale LCD reader for JIKJI Task 3-C (`Zone_L`).\n"
            "Output ONLY JSON matching `{ \"reading_g\": number | null, \"glare_obscured\": boolean }`.\n"
            "Toner cartridges display three integer digits and one decimal digit in grams (`NNN.N g`).\n"
            "If bright white glare covers the LCD digits, set `glare_obscured: true` and `reading_g: null` (`RULE_T3_01_BLUE_LCD_GLARE`).\n\n"
            f"{rules.raw_markdown}"
        )
        workers = max(1, min(int(max_parallel_frames), len(data_urls)))

        def _safe_worker(url: str) -> float | None:
            try:
                return _ocr_single_lcd_frame(url, eng, sys_prompt)
            except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
                if mode_cfg == "vllm":
                    raise
                return None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            per_frame = list(pool.map(_safe_worker, data_urls))

        outcome = vote_scale_lcd_readings(per_frame)
        res = outcome.to_dict()
        res["per_frame_vlm_readings_g"] = per_frame
        res["engine_backend"] = "vllm_parallel_independent"
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
        return res

    fallback_readings = list(frame_readings_g or [])
    outcome = vote_scale_lcd_readings(fallback_readings)
    res = outcome.to_dict()
    res["per_frame_vlm_readings_g"] = fallback_readings
    res["engine_backend"] = "direct_numeric_or_mock"
    res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    return res
