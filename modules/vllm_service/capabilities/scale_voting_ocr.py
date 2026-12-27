"""Task 3-C `Zone_L` Blue-Backlit Digital Scale LCD 5~7 Frame Majority Voting VLM-OCR."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Sequence
import numpy as np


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
    valid_window_g: tuple[float, float] = (350.0, 550.0),
    min_consensus_frames: int = 4,
    tolerance_g: float = 1.0,
) -> ScaleVotingOutcome:
    """Apply physical weight window `[350, 550]g` and `>=4` frame `+-1.0g` consensus median voting."""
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
