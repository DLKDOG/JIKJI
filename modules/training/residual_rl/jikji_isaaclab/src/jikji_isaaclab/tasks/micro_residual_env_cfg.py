"""Anchor Pose Instant-Reset Micro Environment Configuration & 3-Stage Sandbagging DR."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SandbagDRStageCfg:
    """3-Stage Sandbagging Domain Randomization (NEVER exposed as privileged actor observation!)."""

    stage_level: int  # 1: nominal, 2: seam jitter +-8mm/3deg, 3: rail friction + force bias + latency
    anchor_pos_jitter_mm: float
    anchor_rot_jitter_deg: float
    rail_friction_scale_range: tuple[float, float]
    wrench_bias_n: float
    obs_latency_steps: int


SANDBAG_CURRICULUM: dict[int, SandbagDRStageCfg] = {
    1: SandbagDRStageCfg(1, 2.0, 0.8, (0.95, 1.05), 0.5, 0),
    2: SandbagDRStageCfg(2, 6.0, 2.0, (0.80, 1.25), 1.2, 1),
    3: SandbagDRStageCfg(3, 10.0, 3.0, (0.65, 1.45), 2.0, 2),
}


@dataclass
class MicroResidualEnvCfg:
    task_id: str = "Jikji-E0509-MicroResidual-3D-v0"
    subskill_id: str = "3-D"
    anchor_pose_id: str = "OBS_TONER_CLOSE"
    physics_hz: int = 120
    control_hz: int = 50
    episode_length_s: float = 4.0
    residual_alpha: float = 0.30
    expose_privileged_dr_to_actor: bool = False  # Anti-cheating invariant: MUST remain False!
    curriculum_stage: int = 1
    reward_weights: dict[str, float] = field(
        default_factory=lambda: {
            "w_progress": 2.5,
            "w_align": 1.2,
            "w_gentle_force": -0.08,
            "w_unjam": 1.8,
            "w_smooth": -0.15,
            "w_latch_bonus": 15.0,
        }
    )

    def validate(self) -> None:
        if self.expose_privileged_dr_to_actor:
            raise ValueError("Anti-cheating violation: Actor policy MUST NOT observe privileged ground-truth DR values!")
