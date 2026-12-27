"""Deterministic Macro Motion Executor delivering TCP to approved Anchor Poses (`<= +-10mm`)."""
from __future__ import annotations

from pathlib import Path
import time
from typing import Any
import yaml

from modules.common.workcell.zones import FrontMutexRegion
from modules.robot_runtime.fsm_verifiers.front_zone_mutex import FrontZoneMutex
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper

DEFAULT_POSES_YAML = Path(__file__).resolve().parent / "approved_motions" / "obs_anchor_poses_v1.yaml"


class MacroMotionExecutor:
    """Executes pre-verified macro waypoints while honoring `FrontZoneMutex` and `HardwareSafetyWrapper`."""

    def __init__(
        self,
        safety_wrapper: HardwareSafetyWrapper,
        front_mutex: FrontZoneMutex,
        poses_yaml: Path = DEFAULT_POSES_YAML,
        sleep_on_settle: bool = False,
    ) -> None:
        self.safety = safety_wrapper
        self.front_mutex = front_mutex
        self.sleep_on_settle = sleep_on_settle
        raw = yaml.safe_load(Path(poses_yaml).read_text(encoding="utf-8")) or {}
        self.poses: dict[str, dict[str, Any]] = dict(raw.get("poses") or {})

    def get_anchor_entry(self, pose_id: str) -> dict[str, Any]:
        if pose_id not in self.poses:
            raise KeyError(f"Unknown approved OBS/Anchor pose '{pose_id}'.")
        return self.poses[pose_id]

    def move_to_anchor(self, pose_id: str, current_pose_zyz: list[float], task_owner: str) -> dict[str, Any]:
        entry = self.get_anchor_entry(pose_id)
        region_name = entry.get("mutex_region")
        if region_name:
            region = FrontMutexRegion(region_name)
            self.front_mutex.ensure_compatible_or_acquire(region, owner=task_owner)

        target_pose = [float(v) for v in entry["pose_m_zyz_deg"]]
        safe_pose = self.safety.validate_macro_waypoint(current_pose_zyz, target_pose)
        t_settle = float(entry.get("t_settle_sec", 0.40))
        if self.sleep_on_settle and t_settle > 0.0:
            time.sleep(t_settle)
        return {
            "pose_id": pose_id,
            "delivered_pose": safe_pose,
            "t_settle_sec": t_settle,
        }
