"""Task 1-A Non-Prehensile Silicone-Pad Friction Edge-Lift (`PaperEdgeAssist`) when `can_pinch == False`.

Zone_C MFP faces `+Y` inward toward the main deck; friction slide moves along `-Y` (inward buckling)
followed by `+Z` lift to present a pinchable gap (unified with `data/motion_lab` per ADR-002 Gate 5-A).
"""
from __future__ import annotations

from typing import Any


def generate_paper_edge_assist_steps(
    normal_preload_mm: float = -1.5,
    slide_inward_y_mm: float = 12.0,
    steps: int = 6,
) -> list[dict[str, Any]]:
    """Return bounded micro trajectory steps (`<= 2.0mm/step`) along Zone_C `Y` axis to buckle flat A4 sheet."""
    dy = float(slide_inward_y_mm) / max(int(steps), 1)
    seq: list[dict[str, Any]] = [
        {"phase": "preload_touch", "delta_eef_m": [0.0, 0.0, normal_preload_mm / 1000.0, 0.0, 0.0, 0.0]}
    ]
    for _ in range(int(steps)):
        seq.append({"phase": "friction_buckle_y", "delta_eef_m": [0.0, -dy / 1000.0, 0.0, 0.0, 0.0, 0.0]})
    seq.append({"phase": "present_pinch_gap", "delta_eef_m": [0.0, 0.0, 0.002, 0.0, 0.0, 0.0]})
    return seq
