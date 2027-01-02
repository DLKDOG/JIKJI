"""Unit tests for ADR-009 K=3 Constitutional Geometry, Unified Vision Pipeline, Twin Propagation & 6DoF Grounding."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import yaml

from modules.common.contracts.tier1_schemas import (
    AffordanceType,
    GroundingAndTuningResponse,
    GroundingMode,
    SkillRuntimeTuning,
    VisualGrounding2D,
)
from modules.common.io_png import read_rgb8_png, write_depth16_png, write_rgb8_png
from modules.common.math3d import build_part_se3_from_k3_and_normal, compute_seam_delta_6d
from modules.data.console.console_service import DataConsoleService
from modules.data.processors.dataset_exporter import (
    compile_state_classification_dataset,
    export_balanced_golden_yolo_dataset,
)
from modules.data.processors.k3_projector import project_k3_clip_interactive
from modules.data.processors.subskill_compiler import T_LINK6_TCP_GRIPPER, compile_subskill_episode
from modules.robot_runtime.perception.detectors.base_detector import DetectedPart2D
from modules.robot_runtime.perception.detectors.trt_student import (
    TrtDualStudentDetector,
    map_state_cls_bucket_to_c02_canonical,
)
from modules.robot_runtime.perception.dual_tier_grounder import (
    DualTierVisualGrounder,
    extract_upright_scale_lcd_crop,
    prepare_scale_lcd_vllm_frame,
    unrotate_grounding_2d_from_d405_upright,
)
from modules.training.exporter.export_onnx import evaluate_k3_3d_deprojection_gate
from modules.training.vision_distill.yolo_student.train_dual_students import build_student_training_plan
from modules.training.vlm_lora.build_sft_jsonl import build_sft_dataset_from_eval_dir


def test_k3_part_frame_se3_and_geometry_modes() -> None:
    # 1. Standard `origin_and_lr_axis` (e.g. toner_slot_K / copy_button): +X follows kp1 -> kp2
    t_slot = build_part_se3_from_k3_and_normal(
        kp0_base_m=(0.55, -0.30, 0.28),
        kp1_base_m=(0.45, -0.30, 0.28),
        kp2_base_m=(0.65, -0.30, 0.28),
        approach_normal_base=(0.0, -1.0, 0.0),
        k3_geometry_mode="origin_and_lr_axis",
    )
    rot = t_slot[:3, :3]
    assert np.allclose(rot.T @ rot, np.eye(3), atol=1e-6)
    assert abs(float(np.linalg.det(rot)) - 1.0) < 1e-6
    assert np.allclose(t_slot[:3, 3], [0.55, -0.30, 0.28])
    assert np.allclose(t_slot[:3, 0], [1.0, 0.0, 0.0], atol=1e-6)
    assert np.allclose(t_slot[:3, 2], [0.0, -1.0, 0.0], atol=1e-6)

    # 2. `platter_and_lcd_roi` (`class 8` scale): changing kp1/kp2 LCD crop box MUST NOT rotate platter frame
    t_scale_a = build_part_se3_from_k3_and_normal(
        kp0_base_m=(0.40, 0.35, 0.12),
        kp1_base_m=(0.34, 0.30, 0.09),
        kp2_base_m=(0.38, 0.41, 0.07),
        approach_normal_base=(0.0, 0.0, -1.0),
        k3_geometry_mode="platter_and_lcd_roi",
    )
    t_scale_b = build_part_se3_from_k3_and_normal(
        kp0_base_m=(0.40, 0.35, 0.12),
        kp1_base_m=(0.52, 0.19, 0.11),
        kp2_base_m=(0.29, 0.49, 0.06),
        approach_normal_base=(0.0, 0.0, -1.0),
        k3_geometry_mode="platter_and_lcd_roi",
    )
    assert np.allclose(t_scale_a, t_scale_b, atol=1e-9)


def test_d405_upright_scale_lcd_crop_and_unrotated_d455f() -> None:
    img = np.zeros((120, 200, 3), dtype=np.uint8)
    # Mark distinct corner colors inside LCD ROI [x=80..120, y=40..60]
    img[40, 80] = [250, 10, 10]    # top-left in raw image
    img[59, 119] = [10, 250, 30]   # bottom-right in raw image
    k3_uv = [(100.0, 20.0), (80.0, 40.0), (119.0, 59.0)]

    crop_d405, roi_xyxy = extract_upright_scale_lcd_crop(
        img,
        k3_uv,
        camera_role="d405_gripper",
        pad_ratio=0.0,
    )
    crop_d455f, _ = extract_upright_scale_lcd_crop(
        img,
        k3_uv,
        camera_role="d455f_wrist",
        pad_ratio=0.0,
    )
    assert roi_xyxy == (80, 40, 119, 59)
    # D455f remains unrotated; D405 rotates 180 deg upright so bottom-right pixel moves to [0, 0]
    assert tuple(int(v) for v in crop_d455f[0, 0]) == (250, 10, 10)
    assert tuple(int(v) for v in crop_d405[-1, -1]) == (250, 10, 10)


def test_subskill_compiler_aligns_seam_delta_to_k3_part_frame(tmp_path: Path) -> None:
    raw_jsonl = tmp_path / "raw_contact_50hz.jsonl"
    rows = []
    for k in range(6):
        t_l6 = np.eye(4, dtype=np.float64)
        t_l6[:3, 3] = [0.50, -0.30 + 0.008 * k, 0.15]
        rows.append(
            {
                "timestamp_s": round(k * 0.02, 4),
                "T_base_link6": t_l6.tolist(),
                "joint_pos_rad": [0.0, 0.1, -0.2, 0.0, 1.2, 0.0],
                "ext_wrench_6d_n_nm": [0.0, 1.5, 0.0, 0.0, 0.0, 0.0],
                "gripper_width_mm": 38.0,
                "gripper_current_ma": 220.0,
            }
        )
    raw_jsonl.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    k3_landmarks = [
        [0.52, -0.22, 0.348],
        [0.44, -0.22, 0.348],
        [0.60, -0.22, 0.348],
    ]
    out_dir = tmp_path / "compiled_3d"
    res = compile_subskill_episode(
        "3-D",
        raw_jsonl,
        out_dataset_dir=out_dir,
        landmarks_base_m=k3_landmarks,
        surface_normal_base=(0.0, 1.0, 0.0),
    )
    assert res["target_frame_source"] == "k3_part_frame"

    ep = np.load(res["episode_npz"])
    obs0 = ep["low_dim_obs"][0]
    t_tcp0 = np.asarray(rows[0]["T_base_link6"], dtype=np.float64) @ T_LINK6_TCP_GRIPPER
    t_part = build_part_se3_from_k3_and_normal(
        k3_landmarks[0],
        k3_landmarks[1],
        k3_landmarks[2],
        approach_normal_base=(0.0, 1.0, 0.0),
        k3_geometry_mode="origin_and_lr_axis",
    )
    expected_seam6 = compute_seam_delta_6d(t_tcp0, t_part)
    assert np.allclose(obs0[:6], expected_seam6, atol=1e-5)


def _make_synthetic_clip(
    clip_dir: Path,
    *,
    num_frames: int = 6,
    cam_z_offset_m: float = 0.0,
    target_name: str = "input_slot_lower",
    target_state: str = "empty_lower_slot",
) -> None:
    (clip_dir / "rgb").mkdir(parents=True, exist_ok=True)
    (clip_dir / "depth_mm").mkdir(parents=True, exist_ok=True)
    cam_info = {
        "width": 320,
        "height": 240,
        "fx": 280.0,
        "fy": 280.0,
        "cx": 160.0,
        "cy": 120.0,
        "T_link6_cam_optical": [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, cam_z_offset_m],
            [0.0, 0.0, 0.0, 1.0],
        ],
    }
    (clip_dir / "camera_info.json").write_text(json.dumps(cam_info), encoding="utf-8")
    (clip_dir / "session_meta.json").write_text(
        json.dumps({"session_id": clip_dir.name, "target_name": target_name, "target_state": target_state}),
        encoding="utf-8",
    )
    pose_lines: list[str] = []
    rgb = np.full((240, 320, 3), 150, dtype=np.uint8)
    depth = np.full((240, 320), int(round((0.35 - cam_z_offset_m) * 1000.0)), dtype=np.uint16)
    for idx in range(num_frames):
        stem = f"frame_{idx:04d}"
        write_rgb8_png(clip_dir / "rgb" / f"{stem}.png", rgb)
        write_depth16_png(clip_dir / "depth_mm" / f"{stem}.png", depth)
        t_l6 = np.eye(4, dtype=np.float64)
        t_l6[0, 3] = 0.004 * idx
        pose_lines.append(json.dumps({"frame_id": f"{stem}.png", "T_base_link6": t_l6.tolist()}))
    (clip_dir / "poses.jsonl").write_text("\n".join(pose_lines) + "\n", encoding="utf-8")


def test_k3_projector_multi_instance_and_twin_camera_propagation(tmp_path: Path) -> None:
    ext_root = tmp_path / "01_extracted_vision_frames"
    val_d405 = ext_root / "val" / "sess_slot_d405"
    val_d455f = ext_root / "val" / "sess_slot_d455f"
    _make_synthetic_clip(val_d405, num_frames=10, cam_z_offset_m=0.05)
    _make_synthetic_clip(val_d455f, num_frames=10, cam_z_offset_m=-0.10)

    # 1. Click ONCE on D405 -> automatically propagates to D455f twin clip (`ADR-009` Q11)
    res_14 = project_k3_clip_interactive(
        val_d405,
        class_id=14,
        class_name="input_slot_lower",
        clicked_k3_uv_px=[(160.0, 120.0), (130.0, 120.0), (190.0, 120.0)],
        ref_frame_stem="frame_0000",
        append_instance=False,
        auto_propagate_twin=True,
    )
    assert res_14["ok"] is True
    assert res_14["labeled_frames"] == 10
    assert res_14["twin_propagation"] is not None
    assert res_14["twin_propagation"]["ok"] is True
    assert (val_d455f / "labels" / "frame_0000.txt").is_file()

    # 2. Append a second ontology class (`class 12: front_cover_grip`) on the same composite scene (`ADR-009` Q7)
    res_12 = project_k3_clip_interactive(
        val_d405,
        class_id=12,
        class_name="front_cover_grip",
        clicked_k3_uv_px=[(160.0, 85.0), (140.0, 85.0), (180.0, 85.0)],
        ref_frame_stem="frame_0000",
        append_instance=True,
        auto_propagate_twin=True,
    )
    assert res_12["instance_count_in_clip"] == 2
    lines_d405 = (val_d405 / "labels" / "frame_0000.txt").read_text(encoding="utf-8").strip().splitlines()
    lines_d455f = (val_d455f / "labels" / "frame_0000.txt").read_text(encoding="utf-8").strip().splitlines()
    assert {int(ln.split()[0]) for ln in lines_d405} == {12, 14}
    assert {int(ln.split()[0]) for ln in lines_d455f} == {12, 14}

    # 3. Export balanced Golden YOLO dataset: rare classes present ONLY in `val` get 70/10/20 non-adjacent rebalancing!
    yolo_out = tmp_path / "02_golden_vision_dataset_yolo"
    exp = export_balanced_golden_yolo_dataset(ext_root, yolo_out, only_approved=False, balance_rare_classes=True)
    assert exp["ok"] is True
    assert exp["dropped_buffer_frames"] == 2  # 1 buffer frame dropped from each of the two 10-frame clips
    assert exp["per_class_counts"]["input_slot_lower"]["train"] == 14
    assert exp["per_class_counts"]["input_slot_lower"]["val"] == 4

    data_cfg = yaml.safe_load((yolo_out / "data.yaml").read_text(encoding="utf-8"))
    assert data_cfg["fliplr"] == 0.0
    assert data_cfg["flipud"] == 0.0
    assert data_cfg["kpt_shape"] == [3, 3]
    assert data_cfg["flip_idx"] == []
    assert len(data_cfg["names"]) == 16
    assert data_cfg["names"][15] == "output_bin_paper"


def test_state_cls_compiler_balances_single_split_buckets(tmp_path: Path) -> None:
    ext_root = tmp_path / "01_extracted_vision_frames"
    _make_synthetic_clip(
        ext_root / "train" / "ajar_d455f",
        num_frames=10,
        target_name="mfp_anomaly_state",
        target_state="front_cover_ajar_15mm",
    )
    _make_synthetic_clip(
        ext_root / "val" / "out_empty_d455f",
        num_frames=10,
        target_name="output_bin_paper",
        target_state="output_paper_support_tray_extended_no_paper",
    )
    cls_out = tmp_path / "02b_state_classification_cls"
    summary = compile_state_classification_dataset(ext_root, cls_out)
    assert summary["ok"] is True
    assert summary["counts_by_bucket"]["front_cover_ajar_unlatched"] == {"train": 7, "val": 2, "test": 0}
    assert summary["counts_by_bucket"]["output_bin_empty"] == {"train": 7, "val": 2, "test": 0}


def test_dual_tier_grounder_preserves_k3_6dof_part_frame_and_trt_detector_fallback(tmp_path: Path) -> None:
    # Unloaded fallback returns [] with zero network I/O
    empty_det = TrtDualStudentDetector(trt_cache_dir=tmp_path / "empty_trt", releases_dir=tmp_path / "empty_rel")
    rgb = np.full((240, 320, 3), 180, dtype=np.uint8)
    assert empty_det.detect(rgb) == []

    # Injected pose + state runners preserve K=3 keypoints and state tag
    k3_det = DetectedPart2D(
        label="toner_slot_K",
        confidence=0.92,
        bbox_xyxy_px=(110.0, 95.0, 210.0, 145.0),
        keypoints_xy_px=((160.0, 120.0), (130.0, 120.0), (190.0, 120.0)),
    )
    wired_det = TrtDualStudentDetector(
        trt_cache_dir=tmp_path / "empty_trt",
        releases_dir=tmp_path / "empty_rel",
        pose_runner_fn=lambda _img, _role: [k3_det],
        state_runner_fn=lambda _img, _role: ("front_cover_open", 0.96),
    )
    grounder = DualTierVisualGrounder(wired_det, mode=GroundingMode.HYBRID)
    depth = np.full((240, 320), 250, dtype=np.uint16)
    k = np.array([[300.0, 0.0, 160.0], [0.0, 300.0, 120.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    t_bc = np.eye(4, dtype=np.float64)
    t_tcp = np.eye(4, dtype=np.float64)
    t_tcp[:3, 3] = [0.0, 0.0, 0.200]

    out = grounder.locate_and_tune(
        rgb_uint8=rgb,
        depth_mm=depth,
        k_3x3=k,
        t_base_cam=t_bc,
        subskill_id="3-D",
        target_hint="toner_slot_K",
        expected_anchor_xyz_m=(0.0, 0.0, 0.250),
        current_tcp_se3=t_tcp,
    )
    assert out.status == "GROUNDED_OK"
    assert out.source_tier == "yolo_1st_line"
    assert out.predicted_device_state == "front_cover_open"
    assert out.grounded_3d is not None
    assert out.grounded_3d.k3_geometry_mode == "origin_and_lr_axis"
    assert out.grounded_3d.part_frame_base_se3 is not None
    assert len(out.grounded_3d.k3_points_base_m) == 3
    assert out.seam_delta_6d is not None
    assert abs(out.seam_delta_6d[2] - 0.050) < 1e-4


def test_unified_vision_training_plans_and_3d_deprojection_gate(tmp_path: Path) -> None:
    plan_pose_default = build_student_training_plan(
        "jikji_vision_pose",
        runs_root=tmp_path / "runs",
        epochs_override=50,
    )
    assert plan_pose_default["base_weights"] == "yolo26s-pose.pt"
    assert plan_pose_default["ultralytics_kwargs"]["fliplr"] == 0.0
    assert plan_pose_default["ultralytics_kwargs"]["flipud"] == 0.0
    assert plan_pose_default["ultralytics_kwargs"]["hsv_h"] == 0.0
    assert plan_pose_default["ultralytics_kwargs"]["epochs"] == 50

    plan_pose_fb = build_student_training_plan(
        "jikji_vision_pose",
        runs_root=tmp_path / "runs",
        model_override="yolo11s-pose.pt",
    )
    assert plan_pose_fb["base_weights"] == "yolo11s-pose.pt"

    plan_cls = build_student_training_plan("jikji_state_cls", runs_root=tmp_path / "runs")
    assert plan_cls["spec"]["task_head"] == "classify"
    assert plan_cls["spec"]["imgsz"] == 224
    assert plan_cls["ultralytics_kwargs"]["fliplr"] == 0.0
    assert plan_cls["ultralytics_kwargs"]["flipud"] == 0.0

    gt = np.array([[[0.500, -0.300, 0.280], [0.460, -0.300, 0.280], [0.540, -0.300, 0.280]]], dtype=np.float64)
    pred_ok = gt + np.array([0.0012, -0.0008, 0.0005])
    pred_bad = gt + np.array([0.0045, 0.0, 0.0])
    gate_ok = evaluate_k3_3d_deprojection_gate(pred_ok, gt, threshold_mm=3.0)
    gate_bad = evaluate_k3_3d_deprojection_gate(pred_bad, gt, threshold_mm=3.0)
    assert gate_ok.passed is True
    assert gate_bad.passed is False


def test_vllm_upright_d405_inverse_640_resize_k3_text_hint_and_scale_fallback(tmp_path: Path) -> None:
    # 1. Exact inverse `[1000 - x2, 1000 - y2, 1000 - x1, 1000 - y1]` preserves x1<=x2, y1<=y2
    upright_g2d = VisualGrounding2D(
        target_label="copy_button",
        affordance_type=AffordanceType.PRESS_BUTTON,
        bbox_norm_1000=(700, 200, 860, 340),
        action_point_norm_1000=(780, 270),
        confidence=0.95,
    )
    raw_g2d = unrotate_grounding_2d_from_d405_upright(upright_g2d)
    assert raw_g2d.bbox_norm_1000 == (140, 660, 300, 800)
    assert raw_g2d.action_point_norm_1000 == (220, 730)

    # 2. Scale LCD fallback: native crop when K=3 present vs 640x360 upright full-frame when YOLO misses
    full_d405 = np.zeros((720, 1280, 3), dtype=np.uint8)
    full_d405[0, 0] = [12, 34, 56]
    crop_img, crop_meta = prepare_scale_lcd_vllm_frame(
        full_d405,
        [(640.0, 360.0), (500.0, 300.0), (700.0, 400.0)],
        camera_role="d405_gripper",
    )
    assert crop_meta["mode"] == "k3_lcd_crop_upright"
    assert crop_meta["rotated_180"] is True
    assert crop_img.shape[1] > 200  # unresized native ROI preserved

    fb_img, fb_meta = prepare_scale_lcd_vllm_frame(full_d405, None, camera_role="d405_gripper")
    assert fb_meta["mode"] == "full_frame_upright_640_fallback"
    assert fb_img.shape == (360, 640, 3)

    # 3. Level 3 retry on D405 sends 640x360 upright image + text-only `prev_yolo_k3_norm1000` & unrotates response
    k3_det = DetectedPart2D(
        label="toner_slot_K",
        confidence=0.84,
        bbox_xyxy_px=(580.0, 300.0, 700.0, 420.0),
        keypoints_xy_px=((640.0, 360.0), (600.0, 360.0), (680.0, 360.0)),
    )
    det = TrtDualStudentDetector(
        trt_cache_dir=tmp_path / "t",
        releases_dir=tmp_path / "r",
        pose_runner_fn=lambda _img, _role: [k3_det],
        state_runner_fn=lambda _img, _role: ("front_cover_ajar_unlatched", 0.91),
    )
    c02_state = det.classify_c02_canonical_state(full_d405)
    assert c02_state is not None
    assert c02_state["canonical_value"] == "AJAR_UNLATCHED"
    assert map_state_cls_bucket_to_c02_canonical("input_tray_unlatched_33mm") == {
        "state_field": "tray_paper_state",
        "canonical_value": "UNKNOWN",
        "advisory_trigger_reason": "SUBSKILL_VERIFIER_ANOMALY: input_tray_unlatched_33mm",
    }

    captured_calls: list[dict[str, object]] = []

    def _stub_vllm(**kwargs: object) -> GroundingAndTuningResponse:
        captured_calls.append(dict(kwargs))
        # Return upright top-left corner [250, 250] -> unrotates to raw [750, 750]
        return GroundingAndTuningResponse(
            dispatch_id="d1",
            subskill_id="3-D",
            status="GROUNDED_OK",
            grounding_2d=VisualGrounding2D(
                target_label="toner_slot_K",
                affordance_type=AffordanceType.CENTER_HANDLE,
                bbox_norm_1000=(200, 200, 300, 300),
                action_point_norm_1000=(250, 250),
                confidence=0.90,
            ),
            runtime_tuning=SkillRuntimeTuning(speed_scale=0.50, entry_offset_mm=(2.0, -1.5, 0.0)),
            vllm_reasoning_note="Upright VLM response",
        )

    depth_720 = np.full((720, 1280), 300, dtype=np.uint16)
    k = np.array([[600.0, 0.0, 640.0], [0.0, 600.0, 360.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    grounder = DualTierVisualGrounder(det, mode=GroundingMode.HYBRID, anchor_envelope_radius_m=0.50)
    out = grounder.locate_and_tune(
        rgb_uint8=full_d405,
        depth_mm=depth_720,
        k_3x3=k,
        t_base_cam=np.eye(4, dtype=np.float64),
        subskill_id="3-D",
        camera_role="d405_gripper",
        retry_attempt=1,
        failure_context="FORCE_CUTOFF",
        expected_anchor_xyz_m=(0.0, 0.0, 0.300),
        vllm_grounding_fn=_stub_vllm,
    )
    assert out.status == "GROUNDED_OK"
    assert out.grounding_2d is not None
    assert out.grounding_2d.action_point_norm_1000 == (750, 750)
    assert out.grounding_2d.bbox_norm_1000 == (700, 700, 800, 800)
    # Physical robot Anchor/Base entry_offset_mm MUST NOT have its sign flipped by camera image rotation!
    assert out.runtime_tuning.entry_offset_mm == (2.0, -1.5, 0.0)
    assert "prev_yolo_k3_norm1000=" in str(captured_calls[0]["failure_context"])


def test_sft_builder_guided_json_schemas_and_console_c02_mapping(tmp_path: Path) -> None:
    # 1. Verify `build_sft_dataset_from_eval_dir` matches `guided_json.py` required keys & upright D405 scale image
    eval_dir = tmp_path / "02_training_ready" / "03_vlm_sft_and_eval"
    ev_dir = eval_dir / "scale_lcd_bursts" / "ev_01"
    ev_dir.mkdir(parents=True)
    raw_scale = np.zeros((40, 60, 3), dtype=np.uint8)
    raw_scale[0, 0] = [200, 100, 50]
    write_rgb8_png(ev_dir / "frame_0000.png", raw_scale)
    (eval_dir / "scale_lcd_bursts" / "scale_ocr_ground_truth.csv").write_text(
        "event_id,gt_weight_g,num_frames,camera_id,notes\nev_01,432.9,1,d405,test\n",
        encoding="utf-8",
    )
    exc_dir = eval_dir / "anomaly_and_unknown_objects" / "images"
    exc_dir.mkdir(parents=True)
    write_rgb8_png(exc_dir / "ajar.png", raw_scale)
    (eval_dir / "anomaly_and_unknown_objects" / "expected_vllm_decisions.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "session_id": "s_ajar",
                        "zone_id": "Zone_C",
                        "target_state": "front_cover_ajar_15mm",
                        "first_line_safety_status": "UNKNOWN_OBJECT_PRESENT",
                        "expected_decision": "WAIT",
                        "image_relpath": "images/ajar.png",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    sft_res = build_sft_dataset_from_eval_dir(eval_dir)
    rows = [json.loads(ln) for ln in Path(sft_res["output_jsonl"]).read_text(encoding="utf-8").splitlines() if ln.strip()]
    by_cat = {r["category"]: r for r in rows}

    ocr_json = json.loads(by_cat["scale_lcd_ocr"]["messages"][-1]["content"])
    assert set(ocr_json.keys()) == {"reading_g", "glare_obscured"}
    assert ocr_json == {"reading_g": 432.9, "glare_obscured": False}
    up_img = read_rgb8_png(Path(by_cat["scale_lcd_ocr"]["images"][0]))
    assert tuple(int(v) for v in up_img[-1, -1]) == (200, 100, 50)

    adv_json = json.loads(by_cat["visual_exception_advisory"]["messages"][-1]["content"])
    assert set(adv_json.keys()) == {
        "advisory_decision",
        "vllm_observation_summary",
        "recommended_fsm_action",
        "operator_ui_message",
        "applied_frozen_rule_id",
    }

    disp_json = json.loads(by_cat["korean_dispatch_json"]["messages"][-1]["content"])
    assert set(disp_json.keys()) == {"status", "tasks"}

    # 2. Verify `:8091` DataConsoleService auto-maps `paper_sheet -> class 15` and hides `deferred_tbd`
    ext_root = tmp_path / "02_training_ready" / "01_extracted_vision_frames"
    _make_synthetic_clip(ext_root / "train" / "ps_d405", num_frames=4, target_name="paper_sheet", target_state="can_pinch")
    _make_synthetic_clip(
        ext_root / "deferred_tbd" / "glass_d405",
        num_frames=4,
        target_name="scanner_glass_platen",
        target_state="empty_glass",
    )
    svc = DataConsoleService(data_root=tmp_path)
    clips = svc.list_extracted_clips()
    assert len(clips) == 1
    assert clips[0]["target_name"] == "paper_sheet"
    assert clips[0]["suggested_class_id"] == 15
    health = svc.get_dataset_health()
    assert health["vision_splits"]["deferred_tbd"]["clips"] == 1
