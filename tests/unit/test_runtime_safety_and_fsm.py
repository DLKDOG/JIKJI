"""Unit tests for `modules/robot_runtime` 3-Layer SE(3) Safety Wrapper, FrontZoneMutex, Sub-Verifiers & Task 4 Dual Gate."""
from __future__ import annotations

import numpy as np
import pytest

from modules.common.contracts.tier1_schemas import SceneSafetyStatus
from modules.common.math3d.transforms import pose_zyz_to_se3, rotation_angle_deg_between
from modules.common.workcell.zones import FrontMutexRegion
from modules.robot_runtime.fsm_verifiers.front_zone_mutex import FrontZoneMutex, FrontZoneMutexError
from modules.robot_runtime.fsm_verifiers.sub_verifiers import PhysicalSubVerifierSuite
from modules.robot_runtime.fsm_verifiers.task_fsm import Task4CollabState, Task4DualGateMachine
from modules.robot_runtime.micro_skills.skill_runner import MicroSkillRunner
from modules.robot_runtime.micro_skills.trt_engine_loader import TrtSubSkillLoader
from modules.common.runtime_env.resolver import load_runtime_config
from modules.robot_runtime.ports_and_adapters.hardware_sim.isaacsim_adapter import IsaacSimTwinAdapter
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper, SafetyCutoffError
from modules.robot_runtime.safety.workspace_guard import WorkspaceViolationError


def test_hardware_safety_wrapper_clamp_force_backoff_and_human_lock() -> None:
    safety = HardwareSafetyWrapper()
    cur = [0.550, -0.250, 0.250, -90.0, 110.0, 0.0]  # OBS_TONER_CLOSE orientation (horizontal -Y rail approach)
    # Propose huge 25mm jump and 5-deg rotation on Sub-Skill 3-D (max_step_pos_mm = 2.0mm, max_step_rot_deg = 0.8deg)
    proposed = [0.575, -0.250, 0.250, -90.0, 115.0, 0.0]
    out = safety.filter_micro_step(
        subskill_id="3-D",
        current_pose_zyz=cur,
        proposed_pose_zyz=proposed,
        measured_force_n=5.0,
    )
    assert out["status"] == "OK"
    assert out["clamped"] is True
    assert abs(out["command_pose_zyz"][0] - cur[0] - 0.002) < 1e-6
    rot_step_deg = rotation_angle_deg_between(
        pose_zyz_to_se3(cur)[:3, :3],
        pose_zyz_to_se3(out["command_pose_zyz"])[:3, :3],
    )
    assert abs(rot_step_deg - 0.8) < 1e-4
    assert out["speed_mps"] <= 0.035

    # Exceed 3-D force limit (20N) -> ADR-002 Gate 5-A: 10mm retreat along `TCP -Z` (+Y pull-out of toner rail, NOT world +Z lift!)
    overload = safety.filter_micro_step(
        subskill_id="3-D",
        current_pose_zyz=cur,
        proposed_pose_zyz=proposed,
        measured_force_n=24.5,
    )
    assert overload["status"] == "FORCE_CUTOFF_BACKOFF_10MM"
    delta_backoff = np.asarray(overload["command_pose_zyz"][:3]) - np.asarray(cur[:3])
    assert abs(float(np.linalg.norm(delta_backoff)) - 0.010) < 1e-6
    assert delta_backoff[1] > 0.009  # Pulls horizontally +Y out of Zone_C toner slot!

    # Vertical top-down skill (`2-C`, B=180 deg) -> `TCP -Z` naturally retreats +10mm straight up in world +Z
    cur_vert = [0.520, -0.330, 0.360, 0.0, 180.0, 0.0]
    overload_vert = safety.filter_micro_step(
        subskill_id="2-C",
        current_pose_zyz=cur_vert,
        proposed_pose_zyz=cur_vert,
        measured_force_n=18.0,
    )
    assert abs(overload_vert["command_pose_zyz"][2] - (cur_vert[2] + 0.010)) < 1e-6

    # Out-of-bounds macro waypoint -> WorkspaceViolationError
    with pytest.raises(WorkspaceViolationError):
        safety.validate_macro_waypoint(cur, [1.350, 0.0, 0.300, 0.0, 180.0, 0.0])

    # 1st-line HUMAN_PRESENT -> immediate 0ms SafetyCutoffError
    safety.layer3.update_scene_status(SceneSafetyStatus.HUMAN_PRESENT)
    with pytest.raises(SafetyCutoffError):
        safety.filter_micro_step(
            subskill_id="3-D",
            current_pose_zyz=cur,
            proposed_pose_zyz=cur,
            measured_force_n=0.0,
        )


def test_se3_gimbal_lock_b180_and_link6_198mm_sphere_offset_and_paper_assist() -> None:
    safety = HardwareSafetyWrapper()
    # B = 180.0 deg (`HOME_SAFE` gimbal-lock singularity) + wraparound across +-179 deg
    p_a = [0.350, 0.0, 0.300, -179.0, 180.0, 0.0]
    p_b = [0.350, 0.0, 0.300, 179.0, 180.0, 0.0]  # Only 2 deg apart in SO(3), NOT 358 deg!
    clamped_pose, was_clamped = safety.layer1.clamp_step(p_a, p_b, step_rot_override_deg=1.0)
    assert was_clamped is True
    step_deg = rotation_angle_deg_between(pose_zyz_to_se3(p_a)[:3, :3], pose_zyz_to_se3(clamped_pose)[:3, :3])
    assert abs(step_deg - 1.0) < 1e-4

    # Link-6 19.8cm inverse transform: at B=180 deg, TCP is at z=0.200m -> actual Link-6 flange is at z=0.398m!
    t_tcp = pose_zyz_to_se3([0.400, 0.0, 0.200, 0.0, 180.0, 0.0])
    t_link6 = safety.layer2.tcp_se3_to_link6_se3(t_tcp)
    assert abs(float(t_link6[2, 3]) - 0.398) < 1e-6

    # PaperEdgeAssist stateful cursor advances phases instead of repeating assist[0] forever
    ctx = load_runtime_config(host="dgx_spark", mode="sim")
    eng_1a = TrtSubSkillLoader(ctx).load("1-A")
    runner = MicroSkillRunner(HardwareSafetyWrapper())
    obs_1a = np.zeros(eng_1a.spec.low_dim_obs_size, dtype=np.float32)
    s0 = runner.step_once(eng_1a, [0.580, -0.320, 0.310, -65.0, 155.0, 0.0], obs_1a, 0.0, can_pinch=False)
    s1 = runner.step_once(eng_1a, [0.580, -0.320, 0.3085, -65.0, 155.0, 0.0], obs_1a, 0.0, can_pinch=False)
    assert s0["assist_phase"] == "preload_touch"
    assert s1["assist_phase"] == "friction_buckle_y"

    # Sim/Real dual-method adapter contract (`move_macro_sync` + `stream_micro_step`)
    sim_arm = IsaacSimTwinAdapter(ctx.config)
    assert sim_arm.move_macro_sync([0.300, 0.0, 0.350, 0.0, 180.0, 0.0]) is True
    assert sim_arm.stream_micro_step([0.301, 0.0, 0.350, 0.0, 180.0, 0.0]) is True
    assert sim_arm.macro_steps_executed == 1 and sim_arm.micro_steps_executed == 1


def test_front_zone_mutex_blocks_cross_region_collision() -> None:
    mutex = FrontZoneMutex()
    mutex.ensure_compatible_or_acquire(FrontMutexRegion.FRONT_TONER_BAY, owner="TASK_3_TONER_WEIGH")
    with pytest.raises(FrontZoneMutexError):
        mutex.ensure_compatible_or_acquire(FrontMutexRegion.LOWER_CASSETTE, owner="TASK_4_CASSETTE_COLLAB")
    with pytest.raises(FrontZoneMutexError):
        mutex.release(FrontMutexRegion.FRONT_TONER_BAY, physical_restored_verified=False)
    mutex.release(FrontMutexRegion.FRONT_TONER_BAY, physical_restored_verified=True)
    assert mutex.is_unlocked is True


def test_sub_verifier_hysteresis_and_bounded_retries() -> None:
    suite = PhysicalSubVerifierSuite(latch_ticks=3)
    good_3d = {"insertion_travel_mm": 120.0, "latch_click_drop": True}
    assert suite.step_verify("3-D", good_3d).latched_success is False
    assert suite.step_verify("3-D", good_3d).latched_success is False
    assert suite.step_verify("3-D", good_3d).latched_success is True

    bad_1a = {"gripper_current_ma": 20.0, "finger_gap_mm": 0.0}
    r1 = suite.step_verify("1-A", bad_1a, timed_out=True)
    assert r1.should_backoff_retry is True and r1.retry_count == 1
    r2 = suite.step_verify("1-A", bad_1a, timed_out=True)
    assert r2.should_backoff_retry is True and r2.retry_count == 2
    r3 = suite.step_verify("1-A", bad_1a, timed_out=True)
    assert r3.should_backoff_retry is False and r3.escalate_to_supervisor is True


def test_task4_dual_confirmation_gate_prevents_premature_restart() -> None:
    gate = Task4DualGateMachine(clear_debounce_sec=2.0)
    assert gate.receive_operator_confirm("fake_tok", SceneSafetyStatus.CLEAR) is False

    tok1 = gate.enter_s2_waiting()
    assert gate.receive_operator_confirm(tok1, SceneSafetyStatus.CLEAR) is True
    assert gate.state == Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER

    gate.tick_safety_and_gate(dt_sec=1.0, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    gate.tick_safety_and_gate(dt_sec=0.1, zone_h_status=SceneSafetyStatus.HUMAN_PRESENT, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S2_WAIT_HUMAN_REFILL
    assert gate.s2_latch_token != tok1

    gate.tick_safety_and_gate(dt_sec=5.0, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S2_WAIT_HUMAN_REFILL

    tok2 = gate.s2_latch_token
    assert tok2 is not None
    assert gate.receive_operator_confirm(tok2, SceneSafetyStatus.CLEAR) is True
    gate.tick_safety_and_gate(dt_sec=1.2, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER
    gate.tick_safety_and_gate(dt_sec=0.9, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S4_REDOCK_SUBSKILL_4B
