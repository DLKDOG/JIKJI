"""50Hz Joint / EEF / 6-Axis External Wrench / Gripper Current + D405 Micro-Seed Recorder (`Strategy 05` Axis 4)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

from modules.common.contracts import SubSkillId, get_subskill_spec
from modules.common.workcell import TARGET_DEVICE


@dataclass
class ContactStepSample50Hz:
    timestamp_s: float
    joint_pos_rad: list[float]
    joint_vel_rad_s: list[float]
    tcp_pose_m_zyz_deg: list[float]
    ext_wrench_6d_n_nm: list[float]
    gripper_width_mm: float
    gripper_current_ma: float
    seam_delta_6d: list[float] = field(default_factory=lambda: [0.0] * 6)


class MicroMotionRecorder:
    """Buffers uncompressed 50Hz contact trajectories starting from `Anchor Pose`."""

    def __init__(self, subskill_id: str | SubSkillId, *, part_aruco_removed: bool = True) -> None:
        self.spec = get_subskill_spec(subskill_id)
        self.part_aruco_removed = part_aruco_removed
        self.samples: list[ContactStepSample50Hz] = []

    def append_sample(self, sample: ContactStepSample50Hz) -> None:
        self.samples.append(sample)

    def dump_seed_pack(self, out_dir: Path, extra_meta: dict[str, Any] | None = None) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "keyframes_d405").mkdir(exist_ok=True)
        traj_file = out_dir / "raw_contact_50hz.jsonl"
        with traj_file.open("w", encoding="utf-8") as f:
            for s in self.samples:
                f.write(json.dumps(asdict(s)) + "\n")

        manifest = {
            "dataset_schema": "jikji_micro_seed_v1.0",
            "target_device": TARGET_DEVICE,
            "subskill_id": self.spec.subskill_id.value,
            "artifact_target": self.spec.onnx_filename,
            "anchor_pose_id": self.spec.anchor_pose_id,
            "sampling_hz": 50,
            "num_samples": len(self.samples),
            "contamination_guards": {
                "approach_keypose_rdp_mm": 3.0,
                "contact_raw_uncompressed_hz": 50,
                "motion_active_trimmed": False,
                "part_aruco_markers_visible_in_d405": not self.part_aruco_removed,
                "pose_grounding_source": "REF_ARUCO_BASE_plus_fixed_jig_offset",
            },
            "files": {
                "raw_contact_trajectory": traj_file.name,
                "d405_closeup_keyframes": "keyframes_d405/",
            },
            **(extra_meta or {}),
        }
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        return out_dir
