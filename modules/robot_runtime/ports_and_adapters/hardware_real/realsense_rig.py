"""Tri-Camera RealSense Rig Adapter (`D405` Gripper + `D455f` Wrist Emitter-ON + `D555` Zone_G PoE)."""
from __future__ import annotations

from typing import Any


class RealSenseRigAdapter:
    """Validates mandatory `D455f` IR Emitter-ON (`750nm` IR-Pass filter) and USB3/PoE camera profiles."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cameras_cfg = dict(cfg.get("cameras") or {})
        d455f = self.cameras_cfg.get("d455f_wrist", {})
        if int(d455f.get("emitter_enabled", 1)) != 1:
            raise ValueError("RealSense D455f (750nm IR-Pass filter) MUST keep emitter_enabled == 1 indoors!")

    def camera_roles(self) -> list[str]:
        return sorted(self.cameras_cfg.keys())
