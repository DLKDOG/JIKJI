"""Candidate macro starting motion generators (`3-A/3-E` 90-deg front cover arc, `4-A` +Y cassette pull)."""
from __future__ import annotations

import math
from typing import Sequence


def plan_front_cover_90deg_arc(
    hinge_origin_xyz_m: Sequence[float],
    handle_radius_m: float,
    base_zyz_deg: Sequence[float],
    *,
    opening: bool = True,
    segments: int = 9,
) -> list[list[float]]:
    """Plan smooth circular arc waypoints in Zone_C (`+Y` inward facing `color_laser_mfp`) for 90-deg cover."""
    hx, hy, hz = [float(v) for v in hinge_origin_xyz_m]
    a, b, c = [float(v) for v in base_zyz_deg]
    angles_deg = [90.0 * (i / segments) for i in range(segments + 1)]
    if not opening:
        angles_deg = list(reversed(angles_deg))
    arc: list[list[float]] = []
    for deg in angles_deg:
        rad = math.radians(deg)
        # Cover opens toward +Y main aluminum deck
        y = hy + handle_radius_m * math.sin(rad)
        z = hz + handle_radius_m * math.cos(rad)
        arc.append([hx, y, z, a, b, c])
    return arc
