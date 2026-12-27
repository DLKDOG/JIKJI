"""Standard `OBS_*` / `Anchor Pose` teaching & physical mass/resistance sheet recorder (`Strategy 05` Axis 3)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence
import yaml

from modules.common.workcell import TARGET_DEVICE, ZoneId


@dataclass
class TaughtPoseEntry:
    pose_id: str
    zone_id: ZoneId
    is_anchor_pose: bool
    active_camera: str
    j1_j6_deg: list[float]
    tcp_gripper_base_m_zyz_deg: list[float]
    finger_width_mm: float | str = 0.0
    handoff_subskill_id: str | None = None
    delivery_tol_mm: float = 10.0
    delivery_tol_deg: float = 3.0


class PoseTeacherBook:
    """Collects and exports candidate `OBS_*` and `Anchor Pose` specifications to YAML."""

    def __init__(self) -> None:
        self._entries: dict[str, TaughtPoseEntry] = {}

    def record_pose(
        self,
        pose_id: str,
        zone_id: ZoneId,
        j1_j6_deg: Sequence[float],
        tcp_pose_m_zyz_deg: Sequence[float],
        *,
        is_anchor_pose: bool = False,
        active_camera: str = "d405",
        finger_width_mm: float | str = 0.0,
        handoff_subskill_id: str | None = None,
    ) -> TaughtPoseEntry:
        entry = TaughtPoseEntry(
            pose_id=pose_id,
            zone_id=zone_id,
            is_anchor_pose=is_anchor_pose,
            active_camera=active_camera,
            j1_j6_deg=[float(v) for v in j1_j6_deg],
            tcp_gripper_base_m_zyz_deg=[float(v) for v in tcp_pose_m_zyz_deg],
            finger_width_mm=finger_width_mm,
            handoff_subskill_id=handoff_subskill_id,
        )
        self._entries[pose_id] = entry
        return entry

    def save_yaml(self, out_path: Path) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "1.0",
            "target_device": TARGET_DEVICE,
            "poses": {k: asdict(v) for k, v in self._entries.items()},
        }
        out_path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return out_path
