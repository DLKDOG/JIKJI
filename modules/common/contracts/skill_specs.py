"""Complete tensor & safety specifications for the 7 Contact Mini-Brains (`subskill_*.onnx` -> `.trt`)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class SubSkillId(StrEnum):
    S1A_PAPER_PINCH = "1-A"
    S1C_BOX_ZSTACK = "1-C"
    S2A_ADF_INSERT = "2-A"
    S2C_COPY_CLICK = "2-C"
    S3B_TONER_EXTRACT = "3-B"
    S3D_TONER_INSERT = "3-D"
    S4B_CASSETTE_DOCK = "4-B"


class ObservationMode(StrEnum):
    VISUOMOTOR_RGBD = "visuomotor_rgbd_224x224x4"
    LOW_DIM_SEAM_3D = "low_dim_seam_3d_force"


@dataclass(frozen=True)
class SubSkillSpec:
    subskill_id: SubSkillId
    stem_name: str
    anchor_pose_id: str
    obs_mode: ObservationMode
    low_dim_obs_size: int
    action_dim: int
    act_chunk_size_k: int
    residual_alpha: float
    max_step_pos_mm: float
    max_step_rot_deg: float
    force_cutoff_n: float
    control_hz: int = 50
    visuomotor_hwc: tuple[int, int, int] | None = None
    # ADR-002 Gate 5-A: Retreat along opposite of tool approach (`TCP -Z`) instead of world `+Z` to prevent rail damage
    backoff_dir_tcp: tuple[float, float, float] = (0.0, 0.0, -1.0)
    backoff_dir_base_override: tuple[float, float, float] | None = None

    @property
    def onnx_filename(self) -> str:
        return f"{self.stem_name}.onnx"

    @property
    def trt_filename(self) -> str:
        return f"{self.stem_name}.trt"

    def to_metadata_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["onnx_filename"] = self.onnx_filename
        data["trt_filename"] = self.trt_filename
        return data


SEVEN_SUBSKILL_SPECS: dict[SubSkillId, SubSkillSpec] = {
    SubSkillId.S1A_PAPER_PINCH: SubSkillSpec(
        subskill_id=SubSkillId.S1A_PAPER_PINCH,
        stem_name="subskill_1A_paper_pinch",
        anchor_pose_id="OBS_OUTPUT_OBLIQUE",
        obs_mode=ObservationMode.VISUOMOTOR_RGBD,
        low_dim_obs_size=16,  # can_pinch(1) + q(6) + eef(7) + grip(2)
        action_dim=8,         # delta_eef(6) + grip_width_current(2)
        act_chunk_size_k=20,
        residual_alpha=0.0,
        max_step_pos_mm=2.0,
        max_step_rot_deg=0.8,
        force_cutoff_n=8.0,
        visuomotor_hwc=(224, 224, 4),
    ),
    SubSkillId.S1C_BOX_ZSTACK: SubSkillSpec(
        subskill_id=SubSkillId.S1C_BOX_ZSTACK,
        stem_name="subskill_1C_box_zstack",
        anchor_pose_id="OBS_EMPTY_BOX",
        obs_mode=ObservationMode.LOW_DIM_SEAM_3D,
        low_dim_obs_size=32,
        action_dim=8,
        act_chunk_size_k=20,
        residual_alpha=0.25,
        max_step_pos_mm=2.0,
        max_step_rot_deg=0.8,
        force_cutoff_n=10.0,
    ),
    SubSkillId.S2A_ADF_INSERT: SubSkillSpec(
        subskill_id=SubSkillId.S2A_ADF_INSERT,
        stem_name="subskill_2A_adf_insert",
        anchor_pose_id="OBS_ADF_TOP",
        obs_mode=ObservationMode.LOW_DIM_SEAM_3D,
        low_dim_obs_size=34,
        action_dim=8,
        act_chunk_size_k=20,
        residual_alpha=0.25,
        max_step_pos_mm=1.8,
        max_step_rot_deg=0.6,
        force_cutoff_n=10.0,
    ),
    SubSkillId.S2C_COPY_CLICK: SubSkillSpec(
        subskill_id=SubSkillId.S2C_COPY_CLICK,
        stem_name="subskill_2C_copy_click",
        anchor_pose_id="OBS_CONTROL_PANEL",
        obs_mode=ObservationMode.LOW_DIM_SEAM_3D,
        low_dim_obs_size=26,
        action_dim=7,
        act_chunk_size_k=15,
        residual_alpha=0.20,
        max_step_pos_mm=1.0,
        max_step_rot_deg=0.5,
        force_cutoff_n=12.0,
    ),
    SubSkillId.S3B_TONER_EXTRACT: SubSkillSpec(
        subskill_id=SubSkillId.S3B_TONER_EXTRACT,
        stem_name="subskill_3B_toner_extract",
        anchor_pose_id="OBS_TONER_CLOSE",
        obs_mode=ObservationMode.LOW_DIM_SEAM_3D,
        low_dim_obs_size=30,
        action_dim=8,
        act_chunk_size_k=25,
        residual_alpha=0.0,
        max_step_pos_mm=2.0,
        max_step_rot_deg=0.5,
        force_cutoff_n=22.0,
    ),
    SubSkillId.S3D_TONER_INSERT: SubSkillSpec(
        subskill_id=SubSkillId.S3D_TONER_INSERT,
        stem_name="subskill_3D_toner_insert",
        anchor_pose_id="OBS_TONER_CLOSE",
        obs_mode=ObservationMode.LOW_DIM_SEAM_3D,
        low_dim_obs_size=38,
        action_dim=8,
        act_chunk_size_k=15,
        residual_alpha=0.30,
        max_step_pos_mm=2.0,
        max_step_rot_deg=0.8,
        force_cutoff_n=20.0,
    ),
    SubSkillId.S4B_CASSETTE_DOCK: SubSkillSpec(
        subskill_id=SubSkillId.S4B_CASSETTE_DOCK,
        stem_name="subskill_4B_cassette_dock",
        anchor_pose_id="OBS_INPUT_SLOT",
        obs_mode=ObservationMode.LOW_DIM_SEAM_3D,
        low_dim_obs_size=36,
        action_dim=8,
        act_chunk_size_k=20,
        residual_alpha=0.30,
        max_step_pos_mm=2.5,
        max_step_rot_deg=0.7,
        force_cutoff_n=28.0,
    ),
}


def get_subskill_spec(subskill_id: str | SubSkillId) -> SubSkillSpec:
    key = SubSkillId(subskill_id)
    return SEVEN_SUBSKILL_SPECS[key]
