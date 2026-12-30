"""[Safety Layer 3 & Unified Wrapper] Tool CoM check, Per-SubSkill `TCP -Z` Force Backoff, 0ms Human Lock, Tighten-Only Tuning."""
from __future__ import annotations

from typing import Any, Sequence
import numpy as np

from modules.common.contracts.skill_specs import SubSkillSpec, get_subskill_spec
from modules.common.contracts.tier1_schemas import SceneSafetyStatus, SkillRuntimeTuning
from modules.common.math3d.transforms import pose_zyz_to_se3, rotvec_rad_to_matrix, se3_to_pose_zyz
from modules.robot_runtime.safety.kinematic_clamp import KinematicStepClamp
from modules.robot_runtime.safety.workspace_guard import WorkspaceAndSphereGuard


class SafetyCutoffError(RuntimeError):
    """Raised on `HUMAN_PRESENT` (`0ms` lock), unregistered payload CoM, or external force overload."""


class ForceAndHumanGuard:
    """Enforces `0ms` `HUMAN_PRESENT` freeze, tool payload registration, and per-subskill force cutoffs."""

    BACKOFF_DISTANCE_M: float = 0.010

    def __init__(self, force_limits_n: dict[str, float] | None = None) -> None:
        self.force_limits_n = dict(
            force_limits_n
            or {"1-A": 8.0, "1-C": 10.0, "2-A": 10.0, "2-C": 12.0, "3-B": 22.0, "3-D": 20.0, "4-B": 28.0}
        )
        self.active_payload_profile: str | None = "empty_gripper_dual_cam"
        self.scene_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR

    def set_payload_profile(self, profile_id: str | None) -> None:
        if not profile_id:
            raise SafetyCutoffError("Tool payload/CoM profile MUST be registered before contact control!")
        self.active_payload_profile = profile_id

    def update_scene_status(self, status: SceneSafetyStatus) -> None:
        self.scene_status = status

    def verify_safe_to_move(
        self,
        subskill_id: str | None = None,
        measured_force_n: float = 0.0,
        *,
        force_limit_scale: float = 1.0,
    ) -> tuple[bool, float]:
        """Return `(force_exceeded, effective_limit_n)` with tighten-only `[0.60, 1.00]` scaling or raise on `HUMAN_PRESENT`."""
        if self.scene_status == SceneSafetyStatus.HUMAN_PRESENT:
            raise SafetyCutoffError("0ms IMMEDIATE SAFETY LOCK: HUMAN_PRESENT active in workcell!")
        if not self.active_payload_profile:
            raise SafetyCutoffError("Missing registered tool payload/CoM profile!")
        if subskill_id is None:
            return False, 30.0
        base_limit_n = float(self.force_limits_n.get(subskill_id, get_subskill_spec(subskill_id).force_cutoff_n))
        safe_scale = max(0.60, min(1.00, float(force_limit_scale)))
        effective_limit_n = round(base_limit_n * safe_scale, 3)
        return float(measured_force_n) > effective_limit_n, effective_limit_n

    def compute_backoff_pose_zyz(self, current_pose_zyz: Sequence[float], spec: SubSkillSpec) -> list[float]:
        """Retreat 10mm along `TCP -Z` (opposite of approach axis) or `backoff_dir_base_override` (ADR-002 Gate 5-A)."""
        t_cur = pose_zyz_to_se3(current_pose_zyz)
        if spec.backoff_dir_base_override is not None:
            dir_base = np.asarray(spec.backoff_dir_base_override, dtype=np.float64).reshape(3)
        else:
            dir_tcp = np.asarray(spec.backoff_dir_tcp, dtype=np.float64).reshape(3)
            dir_base = t_cur[:3, :3] @ dir_tcp
        norm = float(np.linalg.norm(dir_base))
        if norm < 1e-12:
            dir_base = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        else:
            dir_base = dir_base / norm
        t_backoff = t_cur.copy()
        t_backoff[:3, 3] = t_cur[:3, 3] + self.BACKOFF_DISTANCE_M * dir_base
        return se3_to_pose_zyz(t_backoff)


class HardwareSafetyWrapper:
    """Mandatory 3-Layer Final Gate (`Layer 1 Clamp` + `Layer 2 Workspace/Spheres` + `Layer 3 Force/Human`)."""

    def __init__(
        self,
        layer1: KinematicStepClamp | None = None,
        layer2: WorkspaceAndSphereGuard | None = None,
        layer3: ForceAndHumanGuard | None = None,
    ) -> None:
        self.layer1 = layer1 or KinematicStepClamp()
        self.layer2 = layer2 or WorkspaceAndSphereGuard()
        self.layer3 = layer3 or ForceAndHumanGuard()

    def validate_macro_waypoint(
        self,
        current_pose_zyz: Sequence[float],
        target_pose_zyz: Sequence[float],
        keepout_planes: Sequence[tuple[Sequence[float], float]] = (),
    ) -> list[float]:
        self.layer3.verify_safe_to_move()
        self.layer2.check_segment_1mm(current_pose_zyz, target_pose_zyz, keepout_planes=keepout_planes)
        return [float(v) for v in target_pose_zyz]

    def apply_pre_contact_tuning_pose(
        self,
        anchor_pose_zyz: Sequence[float],
        runtime_tuning: SkillRuntimeTuning | None,
        *,
        keepout_planes: Sequence[tuple[Sequence[float], float]] = (),
    ) -> list[float]:
        """Apply tighten-only `entry_offset_mm` (`+-10mm`) & `pitch_bias_deg` (`+-3deg`) with `1mm` sphere collision check."""
        self.layer3.verify_safe_to_move()
        if runtime_tuning is None:
            return [float(v) for v in anchor_pose_zyz]
        safe_t = runtime_tuning.clamp_tighten_only()
        t_anc = pose_zyz_to_se3(anchor_pose_zyz)
        t_tuned = np.eye(4, dtype=np.float64)
        offset_m = np.asarray(safe_t.entry_offset_mm, dtype=np.float64) / 1000.0
        t_tuned[:3, 3] = t_anc[:3, 3] + offset_m
        pitch_rad = np.deg2rad(float(safe_t.pitch_bias_deg))
        t_tuned[:3, :3] = t_anc[:3, :3] @ rotvec_rad_to_matrix([0.0, pitch_rad, 0.0])
        tuned_pose = se3_to_pose_zyz(t_tuned)
        self.layer2.check_segment_1mm(anchor_pose_zyz, tuned_pose, keepout_planes=keepout_planes)
        return tuned_pose

    def filter_micro_step(
        self,
        *,
        subskill_id: str,
        current_pose_zyz: Sequence[float],
        proposed_pose_zyz: Sequence[float],
        measured_force_n: float,
        within_contact_3cm: bool = True,
        keepout_planes: Sequence[tuple[Sequence[float], float]] = (),
        runtime_tuning: SkillRuntimeTuning | None = None,
    ) -> dict[str, Any]:
        spec = get_subskill_spec(subskill_id)
        safe_t = runtime_tuning.clamp_tighten_only() if runtime_tuning is not None else None
        sp_scale = safe_t.speed_scale if safe_t is not None else 1.0
        fl_scale = safe_t.force_limit_scale if safe_t is not None else 1.0

        force_exceeded, limit_n = self.layer3.verify_safe_to_move(
            subskill_id,
            measured_force_n,
            force_limit_scale=fl_scale,
        )
        if force_exceeded:
            backoff_pose = self.layer3.compute_backoff_pose_zyz(current_pose_zyz, spec)
            self.layer2.check_segment_1mm(current_pose_zyz, backoff_pose, keepout_planes=keepout_planes)
            return {
                "status": "FORCE_CUTOFF_BACKOFF_10MM",
                "command_pose_zyz": backoff_pose,
                "speed_mps": self.layer1.max_contact_speed_mps,
                "clamped": True,
                "force_limit_n": limit_n,
                "applied_speed_scale": sp_scale,
                "applied_force_limit_scale": fl_scale,
            }

        clamped_pose, was_clamped = self.layer1.clamp_step(
            current_pose_zyz,
            proposed_pose_zyz,
            step_pos_override_m=(spec.max_step_pos_mm / 1000.0) * sp_scale,
            step_rot_override_deg=spec.max_step_rot_deg,
        )
        self.layer2.check_segment_1mm(current_pose_zyz, clamped_pose, keepout_planes=keepout_planes)
        nominal_cap = self.layer1.max_contact_speed_mps if within_contact_3cm else self.layer1.max_free_speed_mps
        return {
            "status": "OK",
            "command_pose_zyz": clamped_pose,
            "speed_mps": round(self.layer1.cap_speed_mps(nominal_cap * sp_scale, within_contact_3cm=within_contact_3cm), 5),
            "clamped": was_clamped,
            "force_limit_n": limit_n,
            "applied_speed_scale": sp_scale,
            "applied_force_limit_scale": fl_scale,
        }
