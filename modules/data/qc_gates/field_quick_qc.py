"""Non-blocking field capture quick-check summary (never rejects data during early bring-up)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FieldQuickQCReport:
    num_frames_checked: int
    mean_sharpness: float
    warnings: list[str] = field(default_factory=list)
    passed_permissive: bool = True


def summarize_clip_quality(sharpness_scores: list[float], *, advisory_min_sharpness: float = 85.0) -> FieldQuickQCReport:
    """Summarize sharpness metrics with advisory warnings only (`passed_permissive=True` always)."""
    if not sharpness_scores:
        return FieldQuickQCReport(
            num_frames_checked=0,
            mean_sharpness=0.0,
            warnings=["[WARN] Clip contains 0 frames; proceeding in permissive mode."],
            passed_permissive=True,
        )
    mean_val = sum(sharpness_scores) / len(sharpness_scores)
    warns: list[str] = []
    if mean_val < advisory_min_sharpness:
        warns.append(
            f"[WARN] Mean sharpness ({mean_val:.1f}) below advisory {advisory_min_sharpness:.1f}; allowed in permissive mode."
        )
    return FieldQuickQCReport(num_frames_checked=len(sharpness_scores), mean_sharpness=mean_val, warnings=warns)
