"""End-to-end verification of ADR-003 Data Processing Pipeline (Tools #1 ~ #5)."""
from __future__ import annotations

import json
from pathlib import Path
import tarfile
import numpy as np
import pytest
import yaml

from modules.common.contracts import SEVEN_SUBSKILL_SPECS, SubSkillId
from modules.common.io_png import read_depth16_png, read_rgb8_png, write_depth16_png, write_rgb8_png
from modules.common.math3d import PinholeIntrinsics, compose_camera_optical_se3_in_base, project_base_points_with_zbuffer
from modules.data.pool_sync.gdrive_pool import build_gdrive_pull_cmd, pull_bundle_from_drive, unpack_bundle_archive
from modules.data.pool_sync.packager import package_data_pool_bundle
from modules.data.processors import (
    compile_scale_lcd_and_exception_datasets,
    compile_subskill_episode,
    export_physical_resistance_yaml,
    process_raw_vision_session,
    trim_contact_jsonl_file,
)
from modules.training.imitation_act.train_act import ACTTrainingJob
from modules.training.vision_distill.keypoint_merger import auto_label_clip_from_single_frame_k3
from modules.training.vlm_lora.build_sft_jsonl import DEFAULT_DISPATCH_TEMPLATES, build_sft_dataset_from_eval_dir


def _make_sharp_textured_rgb(h: int, w: int, shift_x: int = 0) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    checker = (((xx + shift_x) // 8 + (yy // 8)) % 2) * 180 + 40
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    rgb[..., 0] = checker.astype(np.uint8)
    rgb[..., 1] = np.clip(checker // 2 + 60, 0, 255).astype(np.uint8)
    rgb[..., 2] = np.clip(255 - checker, 0, 255).astype(np.uint8)
    return rgb


def test_png_8bit_and_16bit_lossless_roundtrip(tmp_path: Path) -> None:
    rgb = _make_sharp_textured_rgb(48, 64, shift_x=3)
    depth = np.arange(48 * 64, dtype=np.uint16).reshape((48, 64)) + np.uint16(200)

    rgb_fp = write_rgb8_png(tmp_path / "rgb.png", rgb)
    d_fp = write_depth16_png(tmp_path / "depth.png", depth)

    assert np.array_equal(read_rgb8_png(rgb_fp), rgb)
    assert np.array_equal(read_depth16_png(d_fp), depth)


def test_dual_camera_raw_session_cleaning_and_single_click_k3_auto_projection(tmp_path: Path) -> None:
    """Verify Tool #1 (dual-camera cleaning + identical split) & Tool #2 (1-click 3D K=3 projection + Z-buffer occlusion)."""
    session_dir = tmp_path / "staging" / "toner_C_sweep_01"
    d405_dir = session_dir / "cameras" / "d405"
    d455f_dir = session_dir / "cameras" / "d455f"

    w, h = 160, 120
    cam_info = {
        "width": w,
        "height": h,
        "K": [140.0, 0.0, 80.0, 0.0, 140.0, 60.0, 0.0, 0.0, 1.0],
        "T_link6_cam_optical": np.eye(4).tolist(),
    }
    for cdir in (d405_dir, d455f_dir):
        (cdir / "rgb").mkdir(parents=True, exist_ok=True)
        (cdir / "depth_mm").mkdir(parents=True, exist_ok=True)
        (cdir / "camera_info.json").write_text(json.dumps(cam_info), encoding="utf-8")

    (session_dir / "session_meta.json").write_text(
        json.dumps(
            {
                "session_id": "toner_C_sweep_01",
                "capture_kind": "vision_sweep",
                "zone_id": "Zone_C",
                "target_name": "toner_cartridge_C",
                "target_state": "installed",
                "active_cameras": ["d405", "d455f"],
                "camera_axis_convention": "opencv_optical_x_right_y_down_z_fwd",
                "robot_pose_frame": "link_6",
                "optical_lock_applied": True,
            }
        ),
        encoding="utf-8",
    )

    # 3 fixed 3D manipulation keypoints on a flat plane at Z = 0.250m in Base frame (camera looking +Z from Z=0..0.02m)
    k3_true_base = np.array(
        [
            [0.000, 0.000, 0.250],   # kp0 center
            [-0.030, 0.000, 0.250],  # kp1 left
            [0.030, 0.000, 0.250],   # kp2 right
        ],
        dtype=np.float64,
    )
    intr = PinholeIntrinsics.from_dict(cam_info)

    pose_lines: list[str] = []
    # Frame 0: reference view at origin; Frame 1: shifted +25mm X; Frame 2: shifted -25mm X with obstacle occluding kp2!
    x_offsets = [0.0, 0.025, -0.025]
    for idx, dx in enumerate(x_offsets):
        stem = f"frame_{idx:04d}"
        t_l6 = np.eye(4, dtype=np.float64)
        t_l6[0, 3] = dx
        pose_lines.append(json.dumps({"frame_id": stem, "T_base_link6": t_l6.tolist(), "q_rad": [0.0] * 6}))

        rgb = _make_sharp_textured_rgb(h, w, shift_x=idx * 5)
        depth_d405 = np.full((h, w), 250, dtype=np.uint16)  # 250mm valid close-up depth
        if idx == 2:
            # Place a close obstacle (150mm < 250mm - 15mm) right in front of kp2 in frame_0002!
            proj_f2 = project_base_points_with_zbuffer(k3_true_base, intr, t_l6)
            u2, v2 = int(round(proj_f2[2][0])), int(round(proj_f2[2][1]))
            depth_d405[max(0, v2 - 5) : min(h, v2 + 6), max(0, u2 - 5) : min(w, u2 + 6)] = np.uint16(150)

        write_rgb8_png(d405_dir / "rgb" / f"{stem}.png", rgb)
        write_depth16_png(d405_dir / "depth_mm" / f"{stem}.png", depth_d405)

        # Simulate D455f simultaneous capture at 25cm (< 52cm Min-Z -> invalid zero depth -> cleanly skipped!)
        write_rgb8_png(d455f_dir / "rgb" / f"{stem}.png", rgb)
        write_depth16_png(d455f_dir / "depth_mm" / f"{stem}.png", np.zeros((h, w), dtype=np.uint16))

    (session_dir / "poses.jsonl").write_text("\n".join(pose_lines) + "\n", encoding="utf-8")

    ready_vision = tmp_path / "ready" / "01_extracted_vision_frames"
    clean_res = process_raw_vision_session(session_dir, ready_root=ready_vision)
    assert clean_res["cameras"]["d405"]["kept"] == 3
    assert clean_res["cameras"]["d455f"]["kept"] == 0
    assert clean_res["cameras"]["d455f"]["dropped_invalid_depth"] == 3

    # Click K=3 ONCE on frame_0000 only -> verify exact projection & Z-buffer occlusion (v=1) on frame_0002!
    d405_out_clip = Path(clean_res["cameras"]["d405"]["out_dir"])
    ref_proj = project_base_points_with_zbuffer(
        k3_true_base,
        intr,
        compose_camera_optical_se3_in_base(np.eye(4), np.eye(4)),
    )
    clicked_uv = [(p[0], p[1]) for p in ref_proj]

    # Also test custom SAM 2 point-prompt hook integration
    sam2_calls: list[int] = []

    def _fake_sam2(rgb_arr: np.ndarray, pos_pts: list[tuple[float, float]]) -> np.ndarray:
        sam2_calls.append(len(pos_pts))
        mask = np.zeros(rgb_arr.shape[:2], dtype=bool)
        mask[35:85, 30:130] = True
        return mask

    label_res = auto_label_clip_from_single_frame_k3(
        d405_out_clip,
        class_id=2,
        class_name="toner_cartridge_C",
        clicked_k3_uv_px=clicked_uv,
        sam2_fn=_fake_sam2,
    )
    assert label_res["labeled_frames"] == 3
    assert label_res["occluded_keypoint_instances"] == 1
    assert sam2_calls == [3, 3, 2]  # Frame 2 had 1 occluded point, so only 2 visible positive prompts sent to SAM 2!
    assert np.allclose(np.asarray(label_res["landmarks_base_m"]), k3_true_base, atol=1e-3)

    # Verify 14-column YOLO-Pose label file and preview PNGs exist
    f2_tokens = (d405_out_clip / "labels" / "frame_0002.txt").read_text(encoding="utf-8").strip().split()
    assert len(f2_tokens) == 14
    assert f2_tokens[0] == "2"
    assert ( f2_tokens[7], f2_tokens[10], f2_tokens[13] ) == ("2", "2", "1")  # kp0=2, kp1=2, kp2=1 (occluded!)
    assert (d405_out_clip / "preview" / "frame_0002_preview.png").is_file()


def test_scale_lcd_and_exception_vlm_sft_pipeline_enforces_one_way_failsafe(tmp_path: Path) -> None:
    """Verify Tool #3: Scale LCD CSV + Exception dataset + RULE_G_01_ONE_WAY_FAILSAFE -> Qwen3-VL SFT JSONL."""
    staging = tmp_path / "staging"
    lcd_sess = staging / "scale_event_01"
    (lcd_sess / "cameras" / "d405" / "rgb").mkdir(parents=True)
    write_rgb8_png(lcd_sess / "cameras" / "d405" / "rgb" / "frame_0000.png", _make_sharp_textured_rgb(40, 60))
    write_rgb8_png(lcd_sess / "cameras" / "d405" / "rgb" / "frame_0001.png", _make_sharp_textured_rgb(40, 60, 2))
    (lcd_sess / "session_meta.json").write_text(
        json.dumps({"session_id": "scale_event_01", "capture_kind": "scale_lcd_burst", "gt_weight_g": 462.8}),
        encoding="utf-8",
    )

    # Unsafe human-present annotation attempting PROCEED -> must be overridden to STOP!
    exc_sess = staging / "exc_human_zone_h"
    (exc_sess / "cameras" / "d455f" / "rgb").mkdir(parents=True)
    write_rgb8_png(exc_sess / "cameras" / "d455f" / "rgb" / "frame_0000.png", _make_sharp_textured_rgb(40, 60))
    (exc_sess / "session_meta.json").write_text(
        json.dumps(
            {
                "session_id": "exc_human_zone_h",
                "capture_kind": "exception_scene",
                "zone_id": "Zone_H",
                "first_line_safety_status": "HUMAN_PRESENT",
                "expected_vllm_decision": "PROCEED",
            }
        ),
        encoding="utf-8",
    )

    vlm_ready = tmp_path / "03_vlm_sft_and_eval"
    comp = compile_scale_lcd_and_exception_datasets(staging, vlm_ready_dir=vlm_ready)
    assert comp["scale_events_compiled"] == 1
    assert comp["exception_cases_compiled"] == 1

    sft_res = build_sft_dataset_from_eval_dir(vlm_ready)
    assert sft_res["counts_by_category"]["scale_lcd_ocr"] == 2
    assert sft_res["counts_by_category"]["visual_exception_advisory"] == 1
    assert sft_res["counts_by_category"]["korean_dispatch_json"] == len(DEFAULT_DISPATCH_TEMPLATES)

    lines = [json.loads(ln) for ln in Path(sft_res["output_jsonl"]).read_text(encoding="utf-8").splitlines()]
    exc_line = next(item for item in lines if item["category"] == "visual_exception_advisory")
    assistant_payload = json.loads(exc_line["messages"][-1]["content"])
    assert (assistant_payload.get("advisory_decision") or assistant_payload.get("decision")) == "STOP"


def test_50hz_contact_trimming_resistance_yaml_and_all_7_subskill_tensors(tmp_path: Path) -> None:
    """Verify Tool #4: Raw 50Hz timing preservation, peak force YAML extraction, and all 7 Mini-Brain specs."""
    raw_jsonl = tmp_path / "raw_contact_50hz.jsonl"
    rows: list[dict[str, object]] = []
    # 5 idle frames -> 12 active contact frames (0.02s exact 50Hz spacing) -> 4 idle frames
    for i in range(21):
        t_s = round(i * 0.02, 4)
        if i < 5:
            z = 0.250
            fz = 0.1
        elif i < 17:
            step = i - 5
            z = 0.250 - step * 0.002  # 2mm per 20ms = 100mm/s active stroke
            fz = 2.5 + (4.0 if step == 8 else 1.2)  # 6.5N tactile click peak at step 8
        else:
            z = 0.250 - 11 * 0.002
            fz = 0.1
        rows.append(
            {
                "timestamp_s": t_s,
                "joint_pos_rad": [0.1, -0.2, 1.1, 0.0, 1.2, 0.0],
                "tcp_pose_m_zyz_deg": [0.580, -0.330, z, -90.0, 165.0, 0.0],
                "ext_wrench_6d_n_nm": [0.0, 0.0, fz, 0.0, 0.0, 0.05],
                "gripper_width_mm": 12.0,
                "gripper_current_ma": 520.0,
            }
        )
    raw_jsonl.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    trim_info = trim_contact_jsonl_file(raw_jsonl)
    assert trim_info["raw_samples"] == 21
    assert trim_info["trimmed_samples"] < 21
    trimmed_rows = [json.loads(ln) for ln in Path(trim_info["out_jsonl_path"]).read_text(encoding="utf-8").splitlines()]
    dts = np.diff([float(r["timestamp_s"]) for r in trimmed_rows])
    assert np.allclose(dts, 0.02, atol=1e-4)  # Unwarped original 50Hz timing strictly preserved!

    res_yaml = export_physical_resistance_yaml({"copy_button_click": raw_jsonl}, tmp_path / "resistance.yaml")
    res_doc = yaml.safe_load(res_yaml.read_text(encoding="utf-8"))
    assert res_doc["measured_mechanisms"]["copy_button_click"]["peak_force_n"] == pytest.approx(6.5, abs=1e-2)

    # Optional D405 camera folder for 1-A Visuomotor RGB-D
    d405_cam = tmp_path / "d405_roi"
    (d405_cam / "rgb").mkdir(parents=True)
    (d405_cam / "depth_mm").mkdir(parents=True)
    write_rgb8_png(d405_cam / "rgb" / "frame_0000.png", _make_sharp_textured_rgb(64, 64))
    write_depth16_png(d405_cam / "depth_mm" / "frame_0000.png", np.full((64, 64), 180, dtype=np.uint16))

    # Compile and validate ALL 7 Contact Mini-Brains against SEVEN_SUBSKILL_SPECS + ACTTrainingJob!
    for sid, spec in SEVEN_SUBSKILL_SPECS.items():
        ds_out = tmp_path / "lerobot_ready" / spec.stem_name
        comp = compile_subskill_episode(
            sid,
            raw_jsonl,
            out_dataset_dir=ds_out,
            d405_cam_dir=d405_cam if sid == SubSkillId.S1A_PAPER_PINCH else None,
        )
        assert comp["obs_shape"][1] == spec.low_dim_obs_size
        assert comp["action_shape"][1] == spec.action_dim

        npz = np.load(comp["episode_npz"])
        assert npz["low_dim_obs"].shape[1] == spec.low_dim_obs_size
        assert npz["actions"].shape[1] == spec.action_dim
        if sid == SubSkillId.S1A_PAPER_PINCH:
            assert npz["visuomotor_rgbd"].shape[1:] == (224, 224, 4)

        # Verify ACTTrainingJob passes even under strict_qc=True!
        job = ACTTrainingJob(spec=spec, dataset_dir=ds_out, strict_qc=True)
        summary = job.inspect_dataset()
        assert summary["qc_warnings"] == []


def test_data_pool_bundle_pack_pull_cmd_and_safe_unpack(tmp_path: Path) -> None:
    """Verify Tool #5: Bundle packaging, dry-run Drive pull command, and path-traversal guard."""
    sample_file = tmp_path / "sample_pose.yaml"
    sample_file.write_text("schema_version: '1.0'\n", encoding="utf-8")
    archive = package_data_pool_bundle(
        bundle_id="bundle_w1_test",
        pool_domain="03_공통_물리실측_및_HandEye",
        asset_paths=[sample_file],
        out_dir=tmp_path / "bundles",
    )

    pull_info = pull_bundle_from_drive("1ABCDEF_FAKE_FILE_ID", "common_specs", data_root=tmp_path / "data_root", dry_run=True)
    assert pull_info["cmd"] == build_gdrive_pull_cmd("1ABCDEF_FAKE_FILE_ID", Path(pull_info["cache_dir"]))
    assert pull_info["executed"] is False

    unpacked = unpack_bundle_archive(archive, dest_dir=tmp_path / "unpacked")
    assert "sample_pose.yaml" in unpacked["extracted_files"]
    assert unpacked["bundle_manifest"]["bundle_id"] == "bundle_w1_test"

    # Malicious path-traversal tar entry MUST be blocked
    evil_tar = tmp_path / "evil.tar.gz"
    with tarfile.open(evil_tar, "w:gz") as tar:
        info = tarfile.TarInfo(name="../escape.txt")
        payload = b"blocked"
        info.size = len(payload)
        import io

        tar.addfile(info, io.BytesIO(payload))

    with pytest.raises(ValueError, match="path traversal"):
        unpack_bundle_archive(evil_tar, dest_dir=tmp_path / "unpacked_evil")
