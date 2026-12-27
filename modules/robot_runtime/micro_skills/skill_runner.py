"""50Hz Micro-Skill Runner bridging TensorRT inference through `HardwareSafetyWrapper`."""
from __future__ import annotations

from typing import Any
import numpy as np

from modules.common.contracts.skill_specs import SubSkillId
from modules.robot_runtime.micro_skills.paper_edge_assist import generate_paper_edge_assist_steps
from modules.robot_runtime.micro_skills.trt_engine_loader import LoadedSubSkillEngine
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper


class MicroSkillRunner:
    """Executes `50Hz` micro contact control steps strictly gated by `HardwareSafetyWrapper`."""

    def __init__(self, safety_wrapper: HardwareSafetyWrapper) -> None:
        self.safety = safety_wrapper

    def step_once(
        self,
        engine: LoadedSubSkillEngine,
        current_pose_zyz: list[float],
        low_dim_obs: np.ndarray,
        external_force_n: float,
        *,
        can_pinch: bool = True,
        rgbd_crop: np.ndarray | None = None,
    ) -> dict[str, Any]:
        if engine.spec.subskill_id == SubSkillId.S1A_PAPER_PINCH and not can_pinch:
            assist = generate_paper_edge_assist_steps()
            delta = assist[0]["delta_eef_m"]
        else:
            raw_act = engine.infer_action(low_dim_obs, rgbd_crop=rgbd_crop)
            delta = raw_act[:6].tolist()

        proposed_pose = [
            current_pose_zyz[0] + float(delta[0]),
            current_pose_zyz[1] + float(delta[1]),
            current_pose_zyz[2] + float(delta[2]),
            current_pose_zyz[3] + float(np.rad2deg(delta[3])),
            current_pose_zyz[4] + float(np.rad2deg(delta[4])),
            current_pose_zyz[5] + float(np.rad2deg(delta[5])),
        ]
        safe_cmd = self.safety.filter_micro_step(
            subskill_id=engine.spec.subskill_id.value,
            current_pose_zyz=current_pose_zyz,
            proposed_pose_zyz=proposed_pose,
            measured_force_n=external_force_n,
        )
        return {
            "subskill_id": engine.spec.subskill_id.value,
            "used_paper_edge_assist": (engine.spec.subskill_id == SubSkillId.S1A_PAPER_PINCH and not can_pinch),
            "safe_command": safe_cmd,
        }
