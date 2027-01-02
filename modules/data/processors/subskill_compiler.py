"""7 Contact Mini-Brains (`26D~38D` Low-Dim & `224x224x4` Visuomotor) Tensor Compiler (ADR-003 Tool #4).

Converts raw uncompressed `50Hz` teleop contact demonstrations (`raw_contact_50hz.jsonl` + optional
`D405` RGB-D keyframes) into exact `SEVEN_SUBSKILL_SPECS` observation & action tensors under
`$JIKJI_DATA_ROOT/02_training_ready/04_robot_micro_lerobot/<stem_name>/` for `train_act.py`.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence
import numpy as np

from modules.common.contracts import (
    ObservationMode,
    SubSkillId,
    SubSkillSpec,
    get_subskill_spec,
    load_workcell_ontology,
)
from modules.common.io_png import read_depth16_png, read_rgb8_png
from modules.common.math3d import (
    build_part_se3_from_k3_and_normal,
    compute_seam_delta_6d,
    compute_z_stack_mm,
    matrix_to_ortho6d,
    matrix_to_quat_wxyz,
    matrix_to_rpy_rad,
    pose_zyz_to_se3,
    quat_wxyz_to_matrix,
    se3_inverse,
)
from modules.common.runtime_env import resolve_data_root
from modules.common.workcell import TARGET_DEVICE, min_sphere_plane_clearance_m
from modules.data.processors.contact_trimmer import trim_contact_jsonl_rows

# Standard tcp_gripper offset from link_6 flange (`config/workcell_common.yaml`: +0.198m Z)
T_LINK6_TCP_GRIPPER = np.array(
    [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.198],
        [0.0, 0.0, 0.0, 1.0],
    ],
    dtype=np.float64,
)


def _row_to_link6_and_tcp_se3(row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    if "T_base_link6" in row:
        t_l6 = np.asarray(row["T_base_link6"], dtype=np.float64).reshape(4, 4)
        return t_l6, t_l6 @ T_LINK6_TCP_GRIPPER
    if "link6_pos_m" in row and "link6_quat_wxyz" in row:
        t_l6 = np.eye(4, dtype=np.float64)
        t_l6[:3, :3] = quat_wxyz_to_matrix(row["link6_quat_wxyz"])
        t_l6[:3, 3] = [float(v) for v in row["link6_pos_m"][:3]]
        return t_l6, t_l6 @ T_LINK6_TCP_GRIPPER
    if "tcp_pose_m_zyz_deg" in row:
        t_tcp = pose_zyz_to_se3(row["tcp_pose_m_zyz_deg"])
        return t_tcp @ se3_inverse(T_LINK6_TCP_GRIPPER), t_tcp
    if "tcp_pos_m" in row and "tcp_quat_wxyz" in row:
        t_tcp = np.eye(4, dtype=np.float64)
        t_tcp[:3, :3] = quat_wxyz_to_matrix(row["tcp_quat_wxyz"])
        t_tcp[:3, 3] = [float(v) for v in row["tcp_pos_m"][:3]]
        return t_tcp @ se3_inverse(T_LINK6_TCP_GRIPPER), t_tcp
    return np.eye(4, dtype=np.float64), T_LINK6_TCP_GRIPPER.copy()


def _resize_nearest_2d_or_3d(arr: np.ndarray, out_h: int = 224, out_w: int = 224) -> np.ndarray:
    in_h, in_w = arr.shape[:2]
    ys = np.linspace(0, in_h - 1, out_h).astype(np.int64)
    xs = np.linspace(0, in_w - 1, out_w).astype(np.int64)
    return arr[np.ix_(ys, xs)]


def _build_subskill_obs_vector(
    spec: SubSkillSpec,
    *,
    q_rad: np.ndarray,
    t_base_link6: np.ndarray,
    t_base_tcp: np.ndarray,
    t_target_se3: np.ndarray,
    eef_vel_6d: np.ndarray,
    wrench_6d: np.ndarray,
    grip_2d: np.ndarray,
    prev_action: np.ndarray,
    surface_normal_3d: np.ndarray,
    z_stack_m: float,
    d_progress_m: float,
    estimated_mass_kg: float,
    can_pinch: bool,
) -> np.ndarray:
    """Assemble exact-dimension observation vector matching `SEVEN_SUBSKILL_SPECS[spec.subskill_id]`."""
    pos_3d = t_base_tcp[:3, 3]
    quat_4d = matrix_to_quat_wxyz(t_base_tcp[:3, :3])
    ortho_6d = matrix_to_ortho6d(t_base_tcp[:3, :3])
    eef_7d = np.concatenate([pos_3d, quat_4d])
    eef_9d = np.concatenate([pos_3d, ortho_6d])
    rpy_3d = np.asarray(matrix_to_rpy_rad(t_base_tcp[:3, :3]), dtype=np.float64)
    seam_6d = compute_seam_delta_6d(t_base_tcp, t_target_se3)
    sid = spec.subskill_id

    if sid == SubSkillId.S1A_PAPER_PINCH:
        # 16D = can_pinch(1) + q(6) + eef_quat(7) + grip(2)
        vec = np.concatenate([[1.0 if can_pinch else 0.0], q_rad, eef_7d, grip_2d])
    elif sid == SubSkillId.S1C_BOX_ZSTACK:
        # 32D = seam_delta(6) + z_stack(1) + normal(3) + eef_vel(6) + wrench(6) + grip(2) + a_prev(8)
        vec = np.concatenate([seam_6d, [z_stack_m], surface_normal_3d, eef_vel_6d, wrench_6d, grip_2d, prev_action])
    elif sid == SubSkillId.S2A_ADF_INSERT:
        # 34D = seam_delta(6) + rem_depth(1) + normal(3) + wrench(6) + q(6) + grip(2) + pitch_roll(2) + a_prev(8)
        rem_d = max(0.0, float(np.linalg.norm(t_target_se3[:3, 3] - pos_3d)))
        vec = np.concatenate(
            [seam_6d, [rem_d], surface_normal_3d, wrench_6d, q_rad, grip_2d, rpy_3d[:2], prev_action]
        )
    elif sid == SubSkillId.S2C_COPY_CLICK:
        # 26D = seam_pos(3) + normal(3) + f_normal(1) + f_shear_xy(2) + d_press(1) + eef_ortho(9) + a_prev(7)
        f_n = float(np.dot(wrench_6d[:3], -surface_normal_3d))
        f_xy = wrench_6d[:2]
        vec = np.concatenate([seam_6d[:3], surface_normal_3d, [f_n], f_xy, [d_progress_m], eef_9d, prev_action])
    elif sid == SubSkillId.S3B_TONER_EXTRACT:
        # 30D = seam_delta(6) + roll_pitch(2) + eccentric_torque_xy(2) + wrench(6) + grip(2) + eef_9d(9) + vel_xyz(3)
        vec = np.concatenate([seam_6d, rpy_3d[:2], wrench_6d[3:5], wrench_6d, grip_2d, eef_9d, eef_vel_6d[:3]])
    elif sid == SubSkillId.S3D_TONER_INSERT:
        # 38D = seam_delta(6) + d_ins(1) + wrench(6) + jam_flag(1) + d_clear(1) + eef_9d(9) + q(6) + a_prev(8)
        f_norm = float(np.linalg.norm(wrench_6d[:3]))
        jam_flag = 1.0 if (f_norm >= 14.0 and float(np.linalg.norm(eef_vel_6d[:3])) < 0.003) else 0.0
        # Open 90-deg front cover clearance plane in Zone_C (+Y inward normal)
        d_clear = min_sphere_plane_clearance_m(t_base_link6, (0.0, 1.0, 0.0), 0.35)
        vec = np.concatenate([seam_6d, [d_progress_m], wrench_6d, [jam_flag], [d_clear], eef_9d, q_rad, prev_action])
    elif sid == SubSkillId.S4B_CASSETTE_DOCK:
        # 36D = seam_delta(6) + m_est(1) + tau_yaw(1) + wrench(6) + p_ins(1) + eef_9d(9) + grip(2) + vel_xy(2) + a_prev(8)
        p_ins = float(np.clip(d_progress_m / 0.12, 0.0, 1.0))
        vec = np.concatenate(
            [
                seam_6d,
                [float(estimated_mass_kg)],
                [float(wrench_6d[5])],
                wrench_6d,
                [p_ins],
                eef_9d,
                grip_2d,
                eef_vel_6d[:2],
                prev_action,
            ]
        )
    else:
        raise KeyError(f"Unsupported SubSkillId: {sid}")

    if vec.shape[0] != spec.low_dim_obs_size:
        raise AssertionError(f"Expected {spec.low_dim_obs_size}D obs for {sid}, built {vec.shape[0]}D")
    return vec.astype(np.float32)


def compile_subskill_episode(
    subskill_id: str | SubSkillId,
    raw_contact_jsonl: Path,
    *,
    out_dataset_dir: Path | None = None,
    target_pose_m_zyz_deg: Sequence[float] | None = None,
    landmarks_base_m: Sequence[Sequence[float]] | None = None,
    landmarks_3d_json: Path | None = None,
    surface_normal_base: Sequence[float] = (0.0, 1.0, 0.0),
    zone_r_stack_points_base_m: np.ndarray | None = None,
    estimated_mass_kg: float = 0.65,
    can_pinch: bool = True,
    d405_cam_dir: Path | None = None,
    part_aruco_removed: bool = True,
) -> dict[str, Any]:
    """Compile one trimmed 50Hz teleop contact episode into training-ready `.npz` + `manifest.json`."""
    spec = get_subskill_spec(subskill_id)
    raw_rows = [
        json.loads(line)
        for line in Path(raw_contact_jsonl).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rows = trim_contact_jsonl_rows(raw_rows)
    if len(rows) < 2:
        raise ValueError(f"Need at least 2 active 50Hz samples after trimming (got {len(rows)})")

    ds_dir = (
        Path(out_dataset_dir).resolve()
        if out_dataset_dir is not None
        else (resolve_data_root() / "02_training_ready" / "04_robot_micro_lerobot" / spec.stem_name)
    )
    ds_dir.mkdir(parents=True, exist_ok=True)

    link6_se3s: list[np.ndarray] = []
    tcp_se3s: list[np.ndarray] = []
    for r in rows:
        tl6, ttcp = _row_to_link6_and_tcp_se3(r)
        link6_se3s.append(tl6)
        tcp_se3s.append(ttcp)

    n_vec = np.asarray(surface_normal_base, dtype=np.float64).reshape(3)
    n_vec = n_vec / max(float(np.linalg.norm(n_vec)), 1e-9)

    resolved_k3: np.ndarray | None = None
    k3_gmode = load_workcell_ontology().resolve_subskill_part(spec.subskill_id.value).k3_geometry_mode
    lm_fp = Path(landmarks_3d_json) if landmarks_3d_json is not None else (
        (Path(d405_cam_dir) / "landmarks_3d.json") if d405_cam_dir is not None else None
    )
    if landmarks_base_m is not None:
        resolved_k3 = np.asarray(landmarks_base_m, dtype=np.float64).reshape(3, 3)
    elif lm_fp is not None and lm_fp.is_file():
        lm_doc = json.loads(lm_fp.read_text(encoding="utf-8"))
        if "landmarks_base_m" in lm_doc:
            resolved_k3 = np.asarray(lm_doc["landmarks_base_m"], dtype=np.float64).reshape(3, 3)
            cid = lm_doc.get("class_id")
            ont = load_workcell_ontology()
            if cid is not None and int(cid) in ont.parts_by_class_id:
                k3_gmode = ont.parts_by_class_id[int(cid)].k3_geometry_mode

    if target_pose_m_zyz_deg is not None:
        t_target = pose_zyz_to_se3(target_pose_m_zyz_deg)
        target_frame_source = "explicit_target_pose_zyz"
    elif resolved_k3 is not None:
        # ADR-009 Constitutional Alignment: compile seam_delta_6d against K=3 Part Frame `T_base_part`!
        t_target = build_part_se3_from_k3_and_normal(
            resolved_k3[0],
            resolved_k3[1],
            resolved_k3[2],
            approach_normal_base=n_vec,
            k3_geometry_mode=k3_gmode,
        )
        target_frame_source = "k3_part_frame"
    else:
        t_target = tcp_se3s[-1]
        target_frame_source = "legacy_episode_end_tcp_fallback"

    z_stack_m = 0.0
    if zone_r_stack_points_base_m is not None:
        # Zone_R backward-tilted floor normal from `workcell_common.yaml`
        z_stack_m = compute_z_stack_mm(zone_r_stack_points_base_m, (-0.2079, 0.0, 0.9781), -0.045) / 1000.0

    num_steps = len(rows)
    obs_list: list[np.ndarray] = []
    act_list: list[np.ndarray] = []
    prev_act = np.zeros(spec.action_dim, dtype=np.float64)
    start_pos = tcp_se3s[0][:3, 3]

    for k in range(num_steps):
        r_curr = rows[k]
        nxt = min(num_steps - 1, k + 1)
        dt = max(
            float(rows[nxt].get("timestamp_s", (nxt) * 0.02)) - float(r_curr.get("timestamp_s", k * 0.02)),
            0.02,
        )
        t_curr = tcp_se3s[k]
        t_next = tcp_se3s[nxt]
        t_delta = se3_inverse(t_curr) @ t_next
        d_pos = t_delta[:3, 3]
        d_rpy = np.asarray(matrix_to_rpy_rad(t_delta[:3, :3]), dtype=np.float64)

        vel_lin = (t_next[:3, 3] - t_curr[:3, 3]) / dt
        vel_ang = d_rpy / dt
        eef_vel_6d = np.concatenate([vel_lin, vel_ang])

        q_rad = np.asarray(r_curr.get("joint_pos_rad") or r_curr.get("q_rad") or [0.0] * 6, dtype=np.float64)[:6]
        wrench = np.asarray(
            r_curr.get("ext_wrench_6d_n_nm") or r_curr.get("wrench_n_nm") or [0.0] * 6,
            dtype=np.float64,
        )[:6]
        g_width = float(r_curr.get("gripper_width_mm", float(r_curr.get("gripper_ratio", 1.0)) * 109.0))
        g_curr = float(r_curr.get("gripper_current_ma", r_curr.get("gripper_effort_ma", 0.0)))
        grip_2d = np.array([g_width / 109.0, g_curr / 1000.0], dtype=np.float64)

        g_next_width = float(rows[nxt].get("gripper_width_mm", float(rows[nxt].get("gripper_ratio", 1.0)) * 109.0))
        g_next_curr = float(rows[nxt].get("gripper_current_ma", rows[nxt].get("gripper_effort_ma", g_curr)))

        if spec.action_dim == 7:
            action_k = np.concatenate([d_pos, d_rpy, [g_next_width / 109.0]])
        else:
            action_k = np.concatenate([d_pos, d_rpy, [g_next_width / 109.0, g_next_curr / 1000.0]])

        d_prog = float(np.linalg.norm(t_curr[:3, 3] - start_pos))
        obs_k = _build_subskill_obs_vector(
            spec,
            q_rad=q_rad,
            t_base_link6=link6_se3s[k],
            t_base_tcp=t_curr,
            t_target_se3=t_target,
            eef_vel_6d=eef_vel_6d,
            wrench_6d=wrench,
            grip_2d=grip_2d,
            prev_action=prev_act,
            surface_normal_3d=n_vec,
            z_stack_m=z_stack_m,
            d_progress_m=d_prog,
            estimated_mass_kg=estimated_mass_kg,
            can_pinch=can_pinch,
        )
        obs_list.append(obs_k)
        act_list.append(action_k.astype(np.float32))
        prev_act = action_k

    obs_mat = np.stack(obs_list, axis=0)
    act_mat = np.stack(act_list, axis=0)

    existing_eps = sorted(ds_dir.glob("episode_*.npz"))
    ep_idx = len(existing_eps)
    ep_path = ds_dir / f"episode_{ep_idx:04d}.npz"
    arrays_to_save: dict[str, np.ndarray] = {"low_dim_obs": obs_mat, "actions": act_mat}

    if spec.obs_mode == ObservationMode.VISUOMOTOR_RGBD and d405_cam_dir is not None:
        rgb_files = sorted((Path(d405_cam_dir) / "rgb").glob("*.png"))
        depth_dir = Path(d405_cam_dir) / "depth_mm"
        if rgb_files:
            rgbd_frames: list[np.ndarray] = []
            for k in range(num_steps):
                src_fp = rgb_files[min(len(rgb_files) - 1, int(round(k * len(rgb_files) / max(num_steps, 1))))]
                rgb_small = _resize_nearest_2d_or_3d(read_rgb8_png(src_fp), 224, 224).astype(np.float32) / 255.0
                d_fp = depth_dir / src_fp.name
                if d_fp.is_file():
                    d_small = (
                        _resize_nearest_2d_or_3d(read_depth16_png(d_fp), 224, 224).astype(np.float32)[..., None]
                        / 1000.0
                    )
                else:
                    d_small = np.zeros((224, 224, 1), dtype=np.float32)
                rgbd_frames.append(np.concatenate([rgb_small, d_small], axis=-1))
            arrays_to_save["visuomotor_rgbd"] = np.stack(rgbd_frames, axis=0)

    np.savez_compressed(ep_path, **arrays_to_save)

    manifest = {
        "dataset_schema": "jikji_micro_seed_v1.0",
        "target_device": TARGET_DEVICE,
        "subskill_id": spec.subskill_id.value,
        "stem_name": spec.stem_name,
        "anchor_pose_id": spec.anchor_pose_id,
        "sampling_hz": 50,
        "total_episodes": ep_idx + 1,
        "low_dim_obs_size": spec.low_dim_obs_size,
        "action_dim": spec.action_dim,
        "target_frame_source": target_frame_source,
        "contamination_guards": {
            "approach_keypose_rdp_mm": 3.0,
            "contact_raw_uncompressed_hz": 50,
            "motion_active_trimmed": True,
            "part_aruco_markers_visible_in_d405": not part_aruco_removed,
        },
        "files": {"latest_episode_npz": ep_path.name},
    }
    (ds_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "subskill_id": spec.subskill_id.value,
        "episode_npz": str(ep_path),
        "num_steps_50hz": num_steps,
        "obs_shape": list(obs_mat.shape),
        "action_shape": list(act_mat.shape),
        "target_frame_source": target_frame_source,
        "total_episodes": ep_idx + 1,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile 50Hz teleop JSONL into 7 Contact Mini-Brain ACT tensors.")
    parser.add_argument("--subskill", required=True, help="1-A | 1-C | 2-A | 2-C | 3-B | 3-D | 4-B")
    parser.add_argument("--raw-jsonl", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--d405-dir", type=Path, default=None)
    parser.add_argument("--landmarks-json", type=Path, default=None, help="K=3 landmarks_3d.json for T_base_part alignment")
    parser.add_argument("--mass-kg", type=float, default=0.65)
    args = parser.parse_args(argv)

    summary = compile_subskill_episode(
        args.subskill,
        args.raw_jsonl,
        out_dataset_dir=args.out_dir,
        d405_cam_dir=args.d405_dir,
        landmarks_3d_json=args.landmarks_json,
        estimated_mass_kg=args.mass_kg,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
