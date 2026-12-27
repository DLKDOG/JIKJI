"""4-Color (`K/C/M/Y`) Toner Remaining `%` & 3-Stage Decision (`REINSERT_OK / LOW_TONER_ALERT / REPLACE_RECOMMENDED`)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence

from modules.common.contracts.tier1_schemas import (
    TonerWeightRecord,
    classify_toner_remaining,
    estimate_toner_remaining_pct,
)
from modules.common.workcell.zones import TonerSlot

DEFAULT_TONER_REFS_G: dict[TonerSlot, tuple[float, float]] = {
    TonerSlot.K: (420.0, 480.0),
    TonerSlot.C: (418.0, 478.0),
    TonerSlot.M: (418.0, 478.0),
    TonerSlot.Y: (418.0, 478.0),
}


def build_toner_weight_record(
    *,
    dispatch_id: str,
    toner_slot: str | TonerSlot,
    vision_ocr_weight_g: float,
    raw_frame_readings_g: Sequence[float] = (),
    voted_frames_valid: int = 5,
    reference_override_g: tuple[float, float] | None = None,
    timestamp_iso: str | None = None,
) -> TonerWeightRecord:
    slot = TonerSlot(toner_slot)
    empty_g, full_g = reference_override_g or DEFAULT_TONER_REFS_G[slot]
    pct = estimate_toner_remaining_pct(vision_ocr_weight_g, empty_g, full_g)
    decision = classify_toner_remaining(pct)
    ts = timestamp_iso or datetime.now(timezone.utc).isoformat(timespec="seconds")
    return TonerWeightRecord(
        timestamp=ts,
        dispatch_id=dispatch_id,
        toner_slot=slot,
        vision_ocr_weight_g=round(float(vision_ocr_weight_g), 1),
        reference_empty_g=float(empty_g),
        reference_full_g=float(full_g),
        estimated_remaining_pct=pct,
        decision=decision,
        voted_frames_valid=int(voted_frames_valid),
        raw_frame_readings_g=[round(float(v), 1) for v in raw_frame_readings_g],
    )
