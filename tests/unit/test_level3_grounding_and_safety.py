"""Unit tests for ADR-007 Level 3 Visual Grounding, 3-Layer 3D Depth Guard, Dual-Tier Vision, and Tighten-Only Safety."""
from __future__ import annotations

import numpy as np

from modules.common.contracts.skill_specs import get_subskill_spec
from modules.common.contracts.tier1_schemas import (
    AffordanceType,
    GroundingAndTuningResponse,
    GroundingMode,
    PreSkillAssist,
    SceneSafetyStatus,
    SkillRuntimeTuning,
    VisualGrounding2D,
)
from modules.common.runtime_env.resolver import load_runtime_config
from modules.robot_runtime.micro_skills.skill_runner import MicroSkillRunner
from modules.robot_runtime.micro_skills.trt_engine_loader import TrtSubSkillLoader
from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D, PerceptionDetectorPlugin
from modules.robot_runtime.perception.dual_tier_grounder import DualTierVisualGrounder
from modules.robot_runtime.perception.geometry_3d.seam_reset_3d import project_grounded_2d_to_3d_guarded
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper


class _StubDetector(PerceptionDetectorPlugin):
    backend_id = "stub_yolo"

    def __init__(self, detections: list[DetectedPart2D]) -> None:
        self._detections = detections

    def detect(self, rgb_uint8: np.ndarray, camera_role: str = "d405_gripper") -> list[DetectedPart2D]:
        _ = (rgb_uint8, camera_role)
        return list(self._detections)


def test_tighten_only_tuning_and_human_present_veto() -> None:
    unsafe_tuning = SkillRuntimeTuning(
        speed_scale=2.5,
        force_limit_scale=1.8,
        entry_offset_mm=(25.0, -40.0, 4.5),
        pitch_bias_deg=-9.5,
        pre_skill_assist=PreSkillAssist.PAPER_EDGE_ASSIST,
    )
    clamped = unsafe_tuning.clamp_tighten_only()
    assert clamped.speed_scale == 1.00
    assert clamped.force_limit_scale == 1.00
    assert clamped.entry_offset_mm == (10.0, -10.0, 4.5)
    assert clamped.pitch_bias_deg == -3.0

    too_low = SkillRuntimeTuning(speed_scale=0.05, force_limit_scale=0.10).clamp_tighten_only()
    assert too_low.speed_scale == 0.30
    assert too_low.force_limit_scale == 0.60

    g2d = VisualGrounding2D(
        target_label="toner_handle",
        affordance_type=AffordanceType.CENTER_HANDLE,
        bbox_norm_1000=(700, 300, 300, 600),  # Inverted x1 > x2
        action_point_norm_1000=(950, 450),     # Outside bbox x2=700
        confidence=1.4,
    )
    c_g2d = g2d.normalized_clamped()
    assert c_g2d.bbox_norm_1000 == (300, 300, 700, 600)
    assert c_g2d.action_point_norm_1000 == (700, 450)
    assert c_g2d.confidence == 1.0

    resp = GroundingAndTuningResponse(
        dispatch_id="disp_01",
        subskill_id="3-D",
        status="GROUNDED_OK",
        grounding_2d=g2d,
        runtime_tuning=unsafe_tuning,
        vllm_reasoning_note="Nominal proposal",
    )
    blocked = resp.enforce_safety_bounds(SceneSafetyStatus.HUMAN_PRESENT)
    assert blocked.status == "BLOCKED_HUMAN_PRESENT"
    assert blocked.applied_frozen_rule_id == "RULE_G_01_ONE_WAY_FAILSAFE"
    assert blocked.runtime_tuning.speed_scale == 0.30
    assert blocked.runtime_tuning.force_limit_scale == 0.60


def test_3layer_depth_guard_edge_bleeding_white_paper_and_envelope() -> None:
    k = np.array([[600.0, 0.0, 320.0], [0.0, 600.0, 240.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    t_base_cam = np.eye(4, dtype=np.float64)

    # 1. Foreground 30% quantile prevents background depth edge bleeding (22 fg px @ 220mm vs 27 bg px @ 480mm)
    depth_edge = np.full((480, 640), 480, dtype=np.uint16)
    depth_edge[237:244, 317:320] = 220  # 7 * 3 = 21 pixels
    depth_edge[240, 320] = 220          # 22nd pixel (< 50% median of 49, > 30% quantile!)
    g_handle = VisualGrounding2D(
        target_label="toner_handle_edge",
        affordance_type=AffordanceType.CENTER_HANDLE,
        bbox_norm_1000=(450, 450, 550, 550),
        action_point_norm_1000=(500, 500),
    )
    res_fg = project_grounded_2d_to_3d_guarded(
        g_handle,
        depth_edge,
        k,
        t_base_cam,
        expected_anchor_xyz_m=(0.0, 0.0, 0.220),
        anchor_envelope_radius_m=0.030,
    )
    assert res_fg.status == "OK"
    assert res_fg.depth_source == "foreground_quantile_30"
    assert abs(float(res_fg.sampled_depth_m) - 0.220) < 1e-3

    # 2. White A4 paper IR dropout (interior depth == 0) recovers 3D point via bbox perimeter SVD plane intersection
    depth_paper = np.full((480, 640), 250, dtype=np.uint16)
    depth_paper[190:290, 250:390] = 0  # Zero depth inside white A4 sheet
    g_paper = VisualGrounding2D(
        target_label="white_a4_sheet",
        affordance_type=AffordanceType.PINCH_EDGE,
        bbox_norm_1000=(391, 396, 609, 604),  # Maps to ~[250, 190, 390, 290]
        action_point_norm_1000=(500, 500),
    )
    res_paper = project_grounded_2d_to_3d_guarded(
        g_paper,
        depth_paper,
        k,
        t_base_cam,
        expected_anchor_xyz_m=(0.0, 0.0, 0.250),
        anchor_envelope_radius_m=0.030,
    )
    assert res_paper.status == "OK"
    assert res_paper.depth_source == "white_paper_svd_plane"
    assert abs(float(res_paper.sampled_depth_m) - 0.250) < 2e-3

    # 3. Hallucinated pixel outside Anchor +-30mm sanity envelope is immediately rejected
    g_hallucinated = VisualGrounding2D(
        target_label="background_wall",
        affordance_type=AffordanceType.CENTER_HANDLE,
        bbox_norm_1000=(880, 880, 960, 960),
        action_point_norm_1000=(920, 920),
    )
    res_reject = project_grounded_2d_to_3d_guarded(
        g_hallucinated,
        np.full((480, 640), 300, dtype=np.uint16),
        k,
        t_base_cam,
        expected_anchor_xyz_m=(0.0, 0.0, 0.300),
        anchor_envelope_radius_m=0.030,
    )
    assert res_reject.status == "REJECT_OUT_OF_ENVELOPE"
    assert float(res_reject.anchor_distance_mm) > 30.0


def test_dual_tier_visual_grounder_modes_and_1st_line_safety() -> None:
    rgb = np.full((240, 320, 3), 180, dtype=np.uint8)
    depth = np.full((240, 320), 240, dtype=np.uint16)
    k = np.array([[300.0, 0.0, 160.0], [0.0, 300.0, 120.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    t_bc = np.eye(4, dtype=np.float64)

    def _fake_vllm(**kwargs: object) -> GroundingAndTuningResponse:
        retry = int(kwargs.get("retry_attempt", 0))  # type: ignore[arg-type]
        return GroundingAndTuningResponse(
            dispatch_id="disp_ut",
            subskill_id=str(kwargs.get("subskill_id", "3-D")),
            status="GROUNDED_OK",
            grounding_2d=VisualGrounding2D(
                target_label="toner_handle_vlm",
                affordance_type=AffordanceType.CENTER_HANDLE,
                bbox_norm_1000=(460, 460, 540, 540),
                action_point_norm_1000=(500, 500),
                confidence=0.93,
            ),
            runtime_tuning=SkillRuntimeTuning(speed_scale=0.45 if retry >= 1 else 0.85, force_limit_scale=0.75),
            vllm_reasoning_note="Stub VLM grounding",
        )

    # Hybrid mode: uses 1st-line YOLO when confidence >= 0.65, escalates to VLM on retry_attempt >= 1
    yolo_det = DetectedPart2D(label="toner_handle", confidence=0.88, bbox_xyxy_px=(145.0, 110.0, 175.0, 130.0))
    grounder_hybrid = DualTierVisualGrounder(_StubDetector([yolo_det]), mode=GroundingMode.HYBRID)
    out_fast = grounder_hybrid.locate_and_tune(
        rgb_uint8=rgb,
        depth_mm=depth,
        k_3x3=k,
        t_base_cam=t_bc,
        subskill_id="3-D",
        expected_anchor_xyz_m=(0.0, 0.0, 0.240),
        vllm_grounding_fn=_fake_vllm,
    )
    assert out_fast.status == "GROUNDED_OK"
    assert out_fast.source_tier == "yolo_1st_line"

    out_retry = grounder_hybrid.locate_and_tune(
        rgb_uint8=rgb,
        depth_mm=depth,
        k_3x3=k,
        t_base_cam=t_bc,
        subskill_id="3-D",
        retry_attempt=1,
        failure_context="FORCE_CUTOFF_BACKOFF_10MM",
        expected_anchor_xyz_m=(0.0, 0.0, 0.240),
        vllm_grounding_fn=_fake_vllm,
    )
    assert out_retry.status == "GROUNDED_OK"
    assert out_retry.source_tier == "vllm_level3"
    assert out_retry.runtime_tuning.speed_scale == 0.45

    # vllm_primary mode STILL vetoes immediately when 1st-line detector sees a human hand!
    hand_det = DetectedPart2D(label="human_hand", confidence=0.91, bbox_xyxy_px=(20.0, 20.0, 90.0, 90.0), is_human_or_hand=True)
    grounder_vllm_primary = DualTierVisualGrounder(_StubDetector([hand_det]), mode=GroundingMode.VLLM_PRIMARY)
    out_veto = grounder_vllm_primary.locate_and_tune(
        rgb_uint8=rgb,
        depth_mm=depth,
        k_3x3=k,
        t_base_cam=t_bc,
        subskill_id="3-D",
        vllm_grounding_fn=_fake_vllm,
    )
    assert out_veto.status == "BLOCKED_HUMAN_PRESENT"
    assert out_veto.source_tier == "first_line_safety_veto"


def test_safety_wrapper_and_micro_runner_apply_tighten_only_tuning() -> None:
    safety = HardwareSafetyWrapper()
    runner = MicroSkillRunner(safety)
    spec_1a = get_subskill_spec("1-A")
    engine_1a = TrtSubSkillLoader(load_runtime_config()).load("1-A")

    tuning = SkillRuntimeTuning(
        speed_scale=0.40,
        force_limit_scale=0.70,
        entry_offset_mm=(0.0, -3.0, 2.0),
        pitch_bias_deg=-2.0,
        pre_skill_assist=PreSkillAssist.PAPER_EDGE_ASSIST,
    )
    anchor_pose = [0.50, -0.35, 0.25, 0.0, 180.0, 0.0]
    tuned_pose = safety.apply_pre_contact_tuning_pose(anchor_pose, tuning)
    assert abs(tuned_pose[1] - (anchor_pose[1] - 0.003)) < 1e-6
    assert abs(tuned_pose[2] - (anchor_pose[2] + 0.002)) < 1e-6

    step_out = runner.step_once(
        engine_1a,
        tuned_pose,
        np.zeros(spec_1a.low_dim_obs_size, dtype=np.float32),
        external_force_n=0.0,
        can_pinch=True,  # Even when can_pinch=True, VLM pre_skill_assist=PAPER_EDGE_ASSIST triggers assist!
        runtime_tuning=tuning,
    )
    assert step_out["used_paper_edge_assist"] is True
    assert step_out["safe_command"]["applied_speed_scale"] == 0.40
    assert step_out["safe_command"]["force_limit_n"] == round(8.0 * 0.70, 3)
