"""Task 1-A Non-Prehensile Silicone-Pad Friction Edge-Lift (`PaperEdgeAssist`) when `can_pinch == False`."""
from __future__ import annotations

from typing import Any


def generate_paper_edge_assist_steps(
    normal_preload_mm: float = -1.5,
    pull_stroke_mm: float = 16.0,
    steps: int = 8,
) -> list[dict[str, Any]]:
    """Return bounded micro trajectory steps (`<= 2.0mm/step`) to buckle a flat A4 sheet edge for pinching."""
    dx = float(pull_stroke_mm) / max(int(steps), 1)
    seq: list[dict[str, Any]] = [
        {"phase": "preload_touch", "delta_eef_m": [0.0, 0.0, normal_preload_mm / 1000.0, 0.0, 0.0, 0.0]}
    ]
    for _ in range(int(steps)):
        seq.append({"phase": "friction_buckle", "delta_eef_m": [-dx / 1000.0, 0.0, 0.0, 0.0, 0.0, 0.0]})
    seq.append({"phase": "present_pinch_gap", "delta_eef_m": [0.0, 0.0, 0.002, 0.0, 0.0, 0.0]})
    return seq
