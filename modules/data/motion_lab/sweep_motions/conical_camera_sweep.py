"""Automated low-speed conical camera sweep waypoint generator around nominal `OBS_*` / `Anchor Pose`."""
from __future__ import annotations

import math
from typing import Sequence


def generate_conical_sweep_waypoints(
    center_pose_m_zyz_deg: Sequence[float],
    *,
    radius_m: float = 0.025,
    tilt_deg: float = 8.0,
    num_points: int = 8,
) -> list[list[float]]:
    """Generate low-blur circular waypoints (`<= 3 cm/s`) around a nominal observation pose."""
    cx, cy, cz, a, b, c = [float(v) for v in center_pose_m_zyz_deg]
    waypoints: list[list[float]] = [[cx, cy, cz, a, b, c]]
    for i in range(max(num_points, 1)):
        theta = (2.0 * math.pi * i) / max(num_points, 1)
        dx = radius_m * math.cos(theta)
        dy = radius_m * math.sin(theta)
        db = tilt_deg * math.sin(theta)
        waypoints.append([cx + dx, cy + dy, cz, a, b + db, c])
    waypoints.append([cx, cy, cz, a, b, c])
    return waypoints
