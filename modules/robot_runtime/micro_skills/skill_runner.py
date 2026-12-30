"""50Hz Micro-Skill Runner bridging TensorRT inference through `SE(3)` composition and `HardwareSafetyWrapper`."""
from __future__ import annotations

from typing import Any
import numpy as np

from modules.common.contracts.skill_specs import SubSkillId
from modules.common.contracts.tier1_schemas import PreSkillAssist, SkillRuntimeTuning
from modules.common.math3d.transforms import pose_zyz_to_se3, rotvec_rad_to_matrix, se3_to_pose_zyz
from modules.robot_runtime.micro_skills.paper_edge_assist import generate_paper_edge_assist_steps
from modules.robot_runtime.micro_skills.trt_engine_loader import LoadedSubSkillEngine
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper


class MicroSkillRunner:
    """Executes `50Hz` micro contact control steps strictly gated by `SE(3)` composition and `HardwareSafetyWrapper`."""

    def __init__(self, safety_wrapper: HardwareSafetyWrapper) -> None:
        self.safety = safety_wrapper
        self._assist_steps: list[dict[str, Any]] = generate_paper_edge_assist_steps()
        self._assist_cursor: int = 0

    def reset_assist_cursor(self) -> None:
        self._assist_cursor = 0

    def step_once(
        self,
        engine: LoadedSubSkillEngine,
        current_pose_zyz: list[float],
        low_dim_obs: np.ndarray,
        external_force_n: float,
        *,
        can_pinch: bool = True,
        rgbd_crop: np.ndarray | None = None,
        runtime_tuning: SkillRuntimeTuning | None = None,
    ) -> dict[str, Any]:
        safe_tuning = runtime_tuning.clamp_tighten_only() if runtime_tuning is not None else None
        assist_requested = safe_tuning is not None and safe_tuning.pre_skill_assist == PreSkillAssist.PAPER_EDGE_ASSIST
        used_assist = engine.spec.subskill_id == SubSkillId.S1A_PAPER_PINCH and ((not can_pinch) or assist_requested)
        assist_phase: str | None = None
        if used_assist:
            step_item = self._assist_steps[self._assist_cursor % len(self._assist_steps)]
            delta = step_item["delta_eef_m"]
            assist_phase = str(step_item["phase"])
            self._assist_cursor += 1
        else:
            if self._assist_cursor != 0:
                self._assist_cursor = 0
            raw_act = engine.infer_action(low_dim_obs, rgbd_crop=rgbd_crop)
            delta = raw_act[:6].tolist()

        # ADR-002 Gate 5-A: Compose translation in Base R^3 and small rotation increment in SO(3) (zero ZYZ gimbal lock)
        t_cur = pose_zyz_to_se3(current_pose_zyz)
        t_prop = np.eye(4, dtype=np.float64)
        t_prop[:3, 3] = t_cur[:3, 3] + np.asarray(delta[:3], dtype=np.float64)
        t_prop[:3, :3] = t_cur[:3, :3] @ rotvec_rad_to_matrix(delta[3:6])
        proposed_pose = se3_to_pose_zyz(t_prop)

        safe_cmd = self.safety.filter_micro_step(
            subskill_id=engine.spec.subskill_id.value,
            current_pose_zyz=current_pose_zyz,
            proposed_pose_zyz=proposed_pose,
            measured_force_n=external_force_n,
            runtime_tuning=safe_tuning,
        )
        return {
            "subskill_id": engine.spec.subskill_id.value,
            "used_paper_edge_assist": used_assist,
            "assist_phase": assist_phase,
            "safe_command": safe_cmd,
        }
