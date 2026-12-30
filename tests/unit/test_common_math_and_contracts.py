"""Unit tests for `modules/common` 3D geometry math, 7 Contact Mini-Brain contracts, Permissive Data QC, and `host x mode` resolver."""
from __future__ import annotations

import numpy as np
import pytest

from modules.common.contracts.data_manifest import parse_micro_seed_manifest
from modules.common.contracts.skill_specs import SEVEN_SUBSKILL_SPECS, get_subskill_spec
from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    SceneSafetyStatus,
    TonerDecision,
    classify_toner_remaining,
    estimate_toner_remaining_pct,
)
from modules.common.math3d.ortho6d import matrix_to_ortho6d, ortho6d_to_matrix
from modules.common.math3d.seam_delta import compute_seam_delta_6d, compute_z_stack_mm
from modules.common.math3d.transforms import (
    matrix_to_quat_wxyz,
    matrix_to_zyz_deg,
    pose_zyz_to_se3,
    quat_wxyz_to_matrix,
    se3_to_pose_zyz,
    zyz_deg_to_matrix,
)
from modules.common.runtime_env.resolver import load_runtime_config
from modules.common.workcell.zones import TARGET_DEVICE, ZoneId


def test_zyz_se3_quat_and_ortho6d_roundtrips() -> None:
    pose = [0.620, -0.250, 0.255, -75.0, 118.0, 22.0]
    se3 = pose_zyz_to_se3(pose)
    recovered = se3_to_pose_zyz(se3)
    assert np.allclose(pose, recovered, atol=1e-6)

    rot = zyz_deg_to_matrix(-75.0, 118.0, 22.0)
    assert np.allclose(matrix_to_zyz_deg(rot), (-75.0, 118.0, 22.0), atol=1e-6)

    q = matrix_to_quat_wxyz(rot)
    assert np.allclose(quat_wxyz_to_matrix(q), rot, atol=1e-7)

    o6 = matrix_to_ortho6d(rot)
    assert o6.shape == (6,)
    assert np.allclose(ortho6d_to_matrix(o6), rot, atol=1e-7)


def test_anchor_seam_delta_zero_reset_and_inclined_z_stack() -> None:
    anchor = pose_zyz_to_se3([0.600, -0.250, 0.250, -90.0, 110.0, 0.0])
    assert np.allclose(compute_seam_delta_6d(anchor, anchor), np.zeros(6), atol=1e-9)

    # Inclined floor plane n = [0, 0, 1], d = -0.100 -> points at z = 0.112m should give 12.0mm stack
    pts = np.array([[0.2, -0.4, 0.112], [0.22, -0.42, 0.112], [0.25, -0.41, 0.112]])
    assert abs(compute_z_stack_mm(pts, [0.0, 0.0, 1.0], -0.100) - 12.0) < 1e-6


def test_seven_subskill_specs_and_permissive_first_manifest() -> None:
    assert len(SEVEN_SUBSKILL_SPECS) == 7
    s3d = get_subskill_spec("3-D")
    assert s3d.stem_name == "subskill_3D_toner_insert"
    assert s3d.onnx_filename == "subskill_3D_toner_insert.onnx"
    assert s3d.trt_filename == "subskill_3D_toner_insert.trt"

    # Permissive-first default (strict=False) MUST NOT raise on incomplete early raw episode metadata!
    raw_incomplete = {
        "subskill_id": "3-D",
        "sampling_hz": 30,
        "contamination_guards": {"motion_active_trimmed": False, "part_aruco_markers_visible_in_d405": True},
    }
    manifest, warnings = parse_micro_seed_manifest(raw_incomplete)  # default strict=False
    assert manifest.target_device == TARGET_DEVICE
    assert len(warnings) >= 3

    with pytest.raises(ValueError):
        parse_micro_seed_manifest(raw_incomplete, strict=True)


def test_tier1_toner_thresholds_and_one_way_failsafe() -> None:
    assert estimate_toner_remaining_pct(450.0, 420.0, 480.0) == 50.0
    assert classify_toner_remaining(20.0) == TonerDecision.REINSERT_OK
    assert classify_toner_remaining(19.9) == TonerDecision.LOW_TONER_ALERT
    assert classify_toner_remaining(15.0) == TonerDecision.LOW_TONER_ALERT
    assert classify_toner_remaining(14.9) == TonerDecision.REPLACE_RECOMMENDED

    unsafe = AdvisoryResponse(
        dispatch_id="d1",
        active_task="TASK_4_CASSETTE_COLLAB",
        trigger_zone=ZoneId.ZONE_H,
        trigger_reason="HUMAN_PRESENT",
        camera_source="D555",
        vllm_observation_summary="Looks fine",
        advisory_decision=AdvisoryDecision.PROCEED,
        recommended_fsm_action="CONTINUE",
        operator_ui_message="Proceed",
        applied_frozen_rule_id="NONE",
    )
    safe = unsafe.enforce_one_way_failsafe(SceneSafetyStatus.HUMAN_PRESENT)
    assert safe.advisory_decision == AdvisoryDecision.WAIT


@pytest.mark.parametrize("host", ["dgx_spark", "jetson_orin"])
@pytest.mark.parametrize("mode", ["sim", "real"])
def test_orthogonal_host_x_mode_runtime_config_matrix(host: str, mode: str) -> None:
    ctx = load_runtime_config(host=host, mode=mode)
    assert ctx.host == host
    assert ctx.mode == mode
    assert ctx.config["project"]["target_device"] == TARGET_DEVICE
    assert TARGET_DEVICE == "hp_color_laser_mfp_179"
    assert ctx.config["vllm_service"]["model_id"] == "Qwen/Qwen3-VL-4B-Instruct"
    expected_util = 0.21 if host == "dgx_spark" else 0.40
    assert float(ctx.config["vllm_service"]["gpu_memory_utilization"]) == expected_util
    assert float(ctx.config["vllm_service"]["effective_memory_cap_gb"]) <= 25.6
    assert int(ctx.config["vllm_service"]["max_num_seqs"]) == 5
    assert ctx.trt_cache_dir.name == host
    if mode == "real":
        assert int(ctx.config["cameras"]["d455f_wrist"]["emitter_enabled"]) == 1
