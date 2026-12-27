"""Unit tests for `modules/robot_runtime` 3-Layer Safety Wrapper, FrontZoneMutex, Sub-Verifiers & Task 4 Dual Gate."""
from __future__ import annotations

import pytest

from modules.common.contracts.tier1_schemas import SceneSafetyStatus
from modules.common.workcell.zones import FrontMutexRegion
from modules.robot_runtime.fsm_verifiers.front_zone_mutex import FrontZoneMutex, FrontZoneMutexError
from modules.robot_runtime.fsm_verifiers.sub_verifiers import PhysicalSubVerifierSuite
from modules.robot_runtime.fsm_verifiers.task_fsm import Task4CollabState, Task4DualGateMachine
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper, SafetyCutoffError
from modules.robot_runtime.safety.workspace_guard import WorkspaceViolationError


def test_hardware_safety_wrapper_clamp_force_backoff_and_human_lock() -> None:
    safety = HardwareSafetyWrapper()
    cur = [0.550, -0.250, 0.250, -90.0, 110.0, 0.0]
    # Propose huge 25mm jump on Sub-Skill 3-D (max_step_pos_mm = 2.0mm)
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
    assert out["speed_mps"] <= 0.035

    # Exceed 3-D force limit (20N) -> automatic 10mm Z backoff
    overload = safety.filter_micro_step(
        subskill_id="3-D",
        current_pose_zyz=cur,
        proposed_pose_zyz=proposed,
        measured_force_n=24.5,
    )
    assert overload["status"] == "FORCE_CUTOFF_BACKOFF_10MM"
    assert abs(overload["command_pose_zyz"][2] - (cur[2] + 0.010)) < 1e-6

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
    # Click before S2 -> rejected
    assert gate.receive_operator_confirm("fake_tok", SceneSafetyStatus.CLEAR) is False

    tok1 = gate.enter_s2_waiting()
    # Valid click while CLEAR enters S3
    assert gate.receive_operator_confirm(tok1, SceneSafetyStatus.CLEAR) is True
    assert gate.state == Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER

    # Human reaches back into Zone_H at 1.0s -> invalidates tok1 and resets back to S2!
    gate.tick_safety_and_gate(dt_sec=1.0, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    gate.tick_safety_and_gate(dt_sec=0.1, zone_h_status=SceneSafetyStatus.HUMAN_PRESENT, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S2_WAIT_HUMAN_REFILL
    assert gate.s2_latch_token != tok1

    # Human leaves for 5.0s WITHOUT re-clicking -> MUST NOT transition to S4!
    gate.tick_safety_and_gate(dt_sec=5.0, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S2_WAIT_HUMAN_REFILL

    # Fresh operator click with new token + >=2.0s continuous CLEAR + paper present -> S4!
    tok2 = gate.s2_latch_token
    assert tok2 is not None
    assert gate.receive_operator_confirm(tok2, SceneSafetyStatus.CLEAR) is True
    gate.tick_safety_and_gate(dt_sec=1.2, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S3_VERIFY_CLEAR_2S_AND_PAPER
    gate.tick_safety_and_gate(dt_sec=0.9, zone_h_status=SceneSafetyStatus.CLEAR, cassette_has_paper=True)
    assert gate.state == Task4CollabState.S4_REDOCK_SUBSKILL_4B
