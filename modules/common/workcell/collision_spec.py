"""Link-6 outer protective collision spheres (`D455f + L-bracket + D405 + RH-P12-RN`) and payload specs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
import numpy as np


@dataclass(frozen=True)
class CollisionSphere:
    name: str
    center_link6_m: tuple[float, float, float]
    radius_m: float


@dataclass(frozen=True)
class ToolPayloadProfile:
    profile_id: str
    mass_kg: float
    com_flange_m: tuple[float, float, float]


DEFAULT_LINK6_SPHERES: tuple[CollisionSphere, ...] = (
    CollisionSphere("d455f_center", (-0.045, 0.000, 0.048), 0.038),
    CollisionSphere("d455f_left", (-0.045, 0.045, 0.048), 0.032),
    CollisionSphere("d455f_right", (-0.045, -0.045, 0.048), 0.032),
    CollisionSphere("d405_housing", (0.052, 0.000, 0.105), 0.034),
    CollisionSphere("rh_p12_body", (0.000, 0.000, 0.110), 0.052),
)


def transform_spheres_to_base(
    t_base_link6: np.ndarray,
    spheres: Sequence[CollisionSphere] = DEFAULT_LINK6_SPHERES,
) -> list[tuple[str, np.ndarray, float]]:
    """Return `(name, center_base_m, radius_m)` for every link-6 protective sphere."""
    t = np.asarray(t_base_link6, dtype=np.float64)
    out: list[tuple[str, np.ndarray, float]] = []
    for sp in spheres:
        p_link6 = np.array([sp.center_link6_m[0], sp.center_link6_m[1], sp.center_link6_m[2], 1.0], dtype=np.float64)
        p_base = (t @ p_link6)[:3]
        out.append((sp.name, p_base, sp.radius_m))
    return out


def min_sphere_plane_clearance_m(
    t_base_link6: np.ndarray,
    plane_normal_unit: Sequence[float],
    plane_offset_d_m: float,
    spheres: Sequence[CollisionSphere] = DEFAULT_LINK6_SPHERES,
) -> float:
    """Minimum signed surface clearance [m] between protective spheres and a keep-out half-space."""
    n = np.asarray(plane_normal_unit, dtype=np.float64).reshape(3)
    n /= np.linalg.norm(n)
    clearances = [
        float(np.dot(n, c_base) + float(plane_offset_d_m) - r)
        for _, c_base, r in transform_spheres_to_base(t_base_link6, spheres)
    ]
    return min(clearances)
