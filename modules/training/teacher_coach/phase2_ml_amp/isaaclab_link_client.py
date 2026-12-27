"""Anchor-Reset LinkClient for Teacher-Guided Non-Prehensile Trick Discovery & Failure Autopsy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from modules.training.teacher_coach.phase2_ml_amp.embodiment_e0509 import E0509EmbodimentSpec


@dataclass
class FailureAutopsySummary:
    episode_id: str
    subskill_id: str
    peak_force_n: float
    seam_delta_mm: tuple[float, float, float]
    root_cause_hypothesis: str
    suggested_dagger_offset_mm: tuple[float, float, float]


class IsaacLabAnchorLinkClient:
    """Offline bridge connecting Teacher LLM analysis to Isaac Lab Anchor-Pose micro rollouts."""

    def __init__(self, embodiment: E0509EmbodimentSpec | None = None) -> None:
        self.embodiment = embodiment or E0509EmbodimentSpec()

    def build_autopsy_prompt_context(self, failure_event: dict[str, Any]) -> dict[str, Any]:
        return {
            "embodiment": self.embodiment.robot_id,
            "target_device": self.embodiment.target_device,
            "subskill_id": failure_event.get("subskill_id", "UNKNOWN"),
            "peak_force_n": float(failure_event.get("peak_force_n", 0.0)),
            "seam_delta_mm": list(failure_event.get("seam_delta_mm", [0.0, 0.0, 0.0])),
        }
