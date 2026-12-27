"""Non-prehensile `PaperEdgeAssist` friction-buckling seed generator (`Task 1-A` when `can_pinch == False`)."""
from __future__ import annotations

from typing import Sequence


def generate_paper_edge_assist_trajectory(
    sheet_surface_pose_m_zyz_deg: Sequence[float],
    *,
    press_depth_m: float = 0.002,
    slide_inward_m: float = 0.010,
) -> list[dict[str, object]]:
    """Lightly press top paper with high-friction silicone pad (2~3.5N) and slide 10mm inward to induce buckling."""
    x, y, z, a, b, c = [float(v) for v in sheet_surface_pose_m_zyz_deg]
    return [
        {"phase": "approach_above", "pose": [x, y, z + 0.015, a, b, c], "target_force_n": 0.0},
        {"phase": "light_press", "pose": [x, y, z - press_depth_m, a, b, c], "target_force_n": 2.8},
        {"phase": "friction_slide_buckling", "pose": [x, y - slide_inward_m, z - press_depth_m, a, b, c], "target_force_n": 2.8},
        {"phase": "retract_remeasure", "pose": [x, y, z + 0.030, a, b, c], "target_force_n": 0.0},
    ]
