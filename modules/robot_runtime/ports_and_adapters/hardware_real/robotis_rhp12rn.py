"""ROBOTIS RH-P12-RN(A) Adapter supporting Doosan Flange ROS 2 Bridge & 4Mbps USB U2D2."""
from __future__ import annotations

from typing import Any

DXL_ADDR = {"torque_enable": 512, "goal_position": 564, "present_current": 574, "present_position": 580}


class RobotisRhP12RnAdapter:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.g = cfg.get("gripper_hw", {})
        self.transport = str(self.g.get("transport", "flange_ros2"))
        self.max_tick = int(self.g.get("max_tick", 740))
        self.open_tick = int(self.g.get("open_tick", 0))
        self.close_tick = int(self.g.get("close_tick", 700))
        self._last_tick = self.open_tick

    def ratio_to_tick(self, ratio: float) -> int:
        r = max(0.0, min(1.0, float(ratio)))
        return round(r * self.max_tick)

    def set_close_ratio(self, ratio: float) -> int:
        self._last_tick = self.ratio_to_tick(ratio)
        return self._last_tick

    def status_snapshot(self) -> dict[str, Any]:
        return {
            "transport": self.transport,
            "tick": self._last_tick,
            "stroke_range_mm": self.g.get("stroke_range_mm", [0.0, 109.0]),
        }
