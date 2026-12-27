"""Virtual Hardware Adapter talking to `isaacsim_twin` ROS 2 bridge or offline dry-run state (ADR-002 Gate 5-B)."""
from __future__ import annotations

from typing import Any, Sequence


class IsaacSimTwinAdapter:
    """Mirrors `DoosanE0509Adapter` (`move_macro_sync` + `stream_micro_step`) in `mode=sim` without importing `modules.simulation`."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self._pose = list(cfg.get("home_pose", [0.220, 0.000, 0.360, 0.0, 180.0, 0.0]))
        self._gripper_ratio = 0.0
        self.macro_steps_executed = 0
        self.micro_steps_executed = 0

    def get_pose(self) -> list[float]:
        return list(self._pose)

    def move_macro_sync(self, pose_m_zyz_deg: Sequence[float], speed_mps: float = 0.10) -> bool:
        _ = speed_mps
        self._pose = [float(v) for v in pose_m_zyz_deg]
        self.macro_steps_executed += 1
        return True

    def stream_micro_step(
        self,
        pose_m_zyz_deg: Sequence[float],
        speed_mps: float = 0.035,
        dt_sec: float = 0.02,
    ) -> bool:
        _ = (speed_mps, dt_sec)
        self._pose = [float(v) for v in pose_m_zyz_deg]
        self.micro_steps_executed += 1
        return True

    def move_to(self, pose_m_zyz_deg: Sequence[float], speed_mps: float = 0.10) -> bool:
        return self.move_macro_sync(pose_m_zyz_deg, speed_mps=speed_mps)

    def set_gripper_ratio(self, ratio: float) -> float:
        self._gripper_ratio = max(0.0, min(1.0, float(ratio)))
        return self._gripper_ratio
