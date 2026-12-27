"""2-Tool Micro-SOLVE Harness (`query_points(source, confidence)` + clamped `1~5mm move_eef`)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import numpy as np


@dataclass(frozen=True)
class PointQueryResult:
    source: str
    confidence: float
    point_tcp_mm: tuple[float, float, float]


class MicroSolveHarness:
    """Bounds offline Teacher LLM exploration strictly to `1~5mm` / `<=2.0deg` micro adjustments."""

    MAX_MOVE_MM: float = 5.0
    MAX_ROT_DEG: float = 2.0

    def __init__(self) -> None:
        self.trajectory_steps: list[dict[str, Any]] = []

    def query_points(
        self,
        points_map_tcp_mm: dict[str, tuple[float, float, float]],
        *,
        source: str = "d405_depth_keypoints",
        confidence: float = 0.90,
    ) -> list[PointQueryResult]:
        return [
            PointQueryResult(source=source, confidence=float(confidence), point_tcp_mm=pt)
            for pt in points_map_tcp_mm.values()
        ]

    def move_eef(self, delta_xyz_mm: tuple[float, float, float], delta_rpy_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> np.ndarray:
        vec = np.asarray(delta_xyz_mm, dtype=np.float64)
        norm = float(np.linalg.norm(vec))
        if norm > self.MAX_MOVE_MM:
            vec = vec * (self.MAX_MOVE_MM / norm)
        rot = np.clip(np.asarray(delta_rpy_deg, dtype=np.float64), -self.MAX_ROT_DEG, self.MAX_ROT_DEG)
        step = np.concatenate([vec, rot])
        self.trajectory_steps.append({"delta_xyz_mm": vec.tolist(), "delta_rpy_deg": rot.tolist()})
        return step
