"""End-to-end unit & live HTTP tests for `JIKJI Data Collection Console (:8091)` (`ADR-006`)."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import numpy as np
import yaml

from modules.common.io_png import write_depth16_png, write_rgb8_png
from modules.common.math3d import PinholeIntrinsics, compose_camera_optical_se3_in_base, project_base_points_with_zbuffer
from modules.data.console.console_service import DataConsoleService
from modules.data.console.server import make_data_console_handler


def _make_textured_rgb(h: int, w: int, shift: int = 0) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    pat = (((xx + shift) // 8 + (yy // 8)) % 2) * 190 + 35
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    rgb[..., 0] = pat.astype(np.uint8)
    rgb[..., 1] = np.clip(pat // 2 + 50, 0, 255).astype(np.uint8)
    rgb[..., 2] = np.clip(255 - pat, 0, 255).astype(np.uint8)
    return rgb


def _http_get(base_url: str, path: str) -> tuple[int, bytes, str]:
    try:
        with urllib.request.urlopen(f"{base_url}{path}", timeout=5.0) as resp:
            return resp.status, resp.read(), resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as err:
        return err.code, err.read(), err.headers.get("Content-Type", "")


def _http_post_json(base_url: str, path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _seed_staging_fixtures(data_root: Path) -> tuple[PinholeIntrinsics, np.ndarray]:
    staging = data_root / "00_local_staging"

    # 1. Vision sweep session (toner_cartridge_C, 3 frames, kp2 occluded in frame_0002)
    vis_dir = staging / "20261228_toner_C_01"
    d405 = vis_dir / "cameras" / "d405"
    (d405 / "rgb").mkdir(parents=True)
    (d405 / "depth_mm").mkdir(parents=True)
    w, h = 160, 120
    cam_info = {
        "width": w,
        "height": h,
        "K": [140.0, 0.0, 80.0, 0.0, 140.0, 60.0, 0.0, 0.0, 1.0],
        "T_link6_cam_optical": np.eye(4).tolist(),
    }
    (d405 / "camera_info.json").write_text(json.dumps(cam_info), encoding="utf-8")
    (vis_dir / "session_meta.json").write_text(
        json.dumps(
            {
                "session_id": "20261228_toner_C_01",
                "capture_kind": "vision_sweep",
                "zone_id": "Zone_C",
                "target_name": "toner_cartridge_C",
                "target_state": "single_part",
                "active_cameras": ["d405"],
                "optical_lock_applied": True,
            }
        ),
        encoding="utf-8",
    )

    intr = PinholeIntrinsics.from_dict(cam_info)
    k3_true_base = np.array(
        [[0.0, 0.0, 0.250], [-0.030, 0.0, 0.250], [0.030, 0.0, 0.250]],
        dtype=np.float64,
    )
    pose_lines: list[str] = []
    for idx, dx in enumerate((0.0, 0.025, -0.025)):
        stem = f"frame_{idx:04d}"
        t_l6 = np.eye(4, dtype=np.float64)
        t_l6[0, 3] = dx
        pose_lines.append(json.dumps({"frame_id": stem, "T_base_link6": t_l6.tolist(), "q_rad": [0.0] * 6}))
        write_rgb8_png(d405 / "rgb" / f"{stem}.png", _make_textured_rgb(h, w, shift=idx * 6))
        depth = np.full((h, w), 250, dtype=np.uint16)
        if idx == 2:
            proj = project_base_points_with_zbuffer(k3_true_base, intr, t_l6)
            u2, v2 = int(round(proj[2][0])), int(round(proj[2][1]))
            depth[max(0, v2 - 5) : min(h, v2 + 6), max(0, u2 - 5) : min(w, u2 + 6)] = np.uint16(140)
        write_depth16_png(d405 / "depth_mm" / f"{stem}.png", depth)
    (vis_dir / "poses.jsonl").write_text("\n".join(pose_lines) + "\n", encoding="utf-8")

    # 2. Scale LCD burst session (`462.8` g)
    lcd_dir = staging / "20261228_scale_lcd_01"
    (lcd_dir / "cameras" / "d405" / "rgb").mkdir(parents=True)
    write_rgb8_png(lcd_dir / "cameras" / "d405" / "rgb" / "frame_0000.png", _make_textured_rgb(48, 64))
    (lcd_dir / "session_meta.json").write_text(
        json.dumps(
            {
                "session_id": "20261228_scale_lcd_01",
                "capture_kind": "scale_lcd_burst",
                "zone_id": "Zone_L",
                "target_name": "digital_scale_lcd",
                "gt_weight_g": 462.8,
                "optical_lock_applied": True,
            }
        ),
        encoding="utf-8",
    )

    # 3. 50Hz Contact demonstration session (`subskill_2C_copy_click`)
    cnt_dir = staging / "20261228_contact_2C_01"
    cnt_dir.mkdir(parents=True)
    (cnt_dir / "session_meta.json").write_text(
        json.dumps(
            {
                "session_id": "20261228_contact_2C_01",
                "capture_kind": "contact_50hz",
                "zone_id": "Zone_C",
                "target_name": "subskill_2C_copy_click",
                "optical_lock_applied": True,
            }
        ),
        encoding="utf-8",
    )
    rows: list[dict[str, Any]] = []
    for i in range(16):
        z = 0.210 - (0.001 * i if 3 <= i <= 12 else 0.0)
        fz = 5.4 if i == 10 else (2.2 if 5 <= i <= 12 else 0.1)
        rows.append(
            {
                "timestamp_s": round(i * 0.02, 4),
                "joint_pos_rad": [0.1, -0.2, 1.1, 0.0, 1.2, 0.0],
                "tcp_pose_m_zyz_deg": [0.580, -0.330, z, -90.0, 165.0, 0.0],
                "ext_wrench_6d_n_nm": [0.0, 0.0, fz, 0.0, 0.0, 0.05],
                "gripper_width_mm": 10.0,
                "gripper_current_ma": 480.0,
            }
        )
    (cnt_dir / "raw_contact_50hz.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return intr, k3_true_base


def test_data_console_http_end_to_end_offline_and_k3_labeling(tmp_path: Path) -> None:
    """Verify full `:8091` console workflow offline (zero `:8090` needed): QC -> clean -> 3-click K=3 -> YOLO/VLM/ACT."""
    data_root = tmp_path / "jikji_data"
    intr, k3_true_base = _seed_staging_fixtures(data_root)

    # Point pendant_url at an unused closed port to verify 100% standalone offline resilience
    service = DataConsoleService(data_root=data_root, pendant_url="http://127.0.0.1:9")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_data_console_handler(service))
    port = server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()

    try:
        # 1. Frontend & zero-motor health check
        code, html_bytes, ctype = _http_get(base_url, "/")
        assert code == 200 and "text/html" in ctype
        assert "JIKJI Data Collection Console" in html_bytes.decode("utf-8")

        code, raw_health, _ = _http_get(base_url, "/api/health")
        assert code == 200
        health_doc = json.loads(raw_health.decode("utf-8"))
        assert health_doc["motor_authority"] is False

        # 2. Bootstrap with offline pendant & live staging QC + shot quota matching
        code, raw_boot, _ = _http_get(base_url, "/api/bootstrap")
        assert code == 200
        boot = json.loads(raw_boot.decode("utf-8"))
        assert boot["pendant"]["pendant_online"] is False
        assert len(boot["staging"]) == 3
        by_id = {it["id"]: it for it in boot["plan"]["shot_items"]}
        assert by_id["P02_TONER_C"]["collected"] == 1
        assert by_id["P04_SCALE_LCD"]["collected"] == 1
        assert by_id["P05_S2C"]["collected"] == 1

        # 3. Safe PNG serving & path-traversal defense
        vis_sess = next(s for s in boot["staging"] if s["session_id"] == "20261228_toner_C_01")
        thumb_rel = vis_sess["thumbnail_rel"]
        assert thumb_rel is not None
        code, png_bytes, img_ct = _http_get(base_url, f"/api/image?rel={urllib.parse.quote(thumb_rel)}")
        assert code == 200 and img_ct == "image/png" and png_bytes.startswith(b"\x89PNG")

        outside_png = tmp_path / "secret.png"
        write_rgb8_png(outside_png, _make_textured_rgb(16, 16))
        code_trav, _, _ = _http_get(base_url, "/api/image?rel=../secret.png")
        assert code_trav == 404

        # 4. Run Tool #1 (`clean_vision`) -> list extracted clips -> 3-click `K=3` projection -> QA Approve -> Golden YOLO
        code, clean_res = _http_post_json(base_url, "/api/processors/run", {"job": "clean_vision"})
        assert code == 200 and clean_res["ok"] is True and clean_res["processed_count"] == 1

        _, clips_raw, _ = _http_get(base_url, "/api/clips")
        clips = json.loads(clips_raw.decode("utf-8"))["clips"]
        assert len(clips) == 1
        clip = clips[0]
        assert clip["suggested_class_id"] == 1  # toner_cartridge_C

        ref_proj = project_base_points_with_zbuffer(
            k3_true_base,
            intr,
            compose_camera_optical_se3_in_base(np.eye(4), np.eye(4)),
        )
        clicked_uv = [[round(p[0], 2), round(p[1], 2)] for p in ref_proj]
        code, proj_res = _http_post_json(
            base_url,
            "/api/clips/project_k3",
            {
                "split": clip["split"],
                "clip_name": clip["clip_name"],
                "class_id": 1,
                "ref_frame_stem": "frame_0000",
                "clicked_k3_uv_px": clicked_uv,
            },
        )
        assert code == 200 and proj_res["ok"] is True
        assert proj_res["labeled_frames"] == 3
        assert proj_res["occluded_keypoint_instances"] == 1
        assert len(proj_res["preview_rels"]) == 3

        code, qa_res = _http_post_json(
            base_url,
            "/api/clips/qa_verdict",
            {"split": clip["split"], "clip_name": clip["clip_name"], "verdict": "approved"},
        )
        assert code == 200 and qa_res["verdict"] == "approved"

        code, yolo_res = _http_post_json(
            base_url,
            "/api/processors/run",
            {"job": "export_golden_yolo", "only_approved": True},
        )
        assert code == 200 and yolo_res["exported_clips"] == 1 and yolo_res["exported_frames"] == 3
        yolo_yaml = yaml.safe_load(Path(yolo_res["data_yaml"]).read_text(encoding="utf-8"))
        assert yolo_yaml["fliplr"] == 0.0
        assert yolo_yaml["kpt_shape"] == [3, 3]

        # 5. Run VLM (`compile_vlm`), Contact Mini-Brain (`compile_subskill` 2-C), and Mechanism Resistance (`extract_resistance`)
        code, vlm_res = _http_post_json(base_url, "/api/processors/run", {"job": "compile_vlm"})
        assert code == 200 and vlm_res["ok"] is True

        code, sub_res = _http_post_json(
            base_url,
            "/api/processors/run",
            {"job": "compile_subskill", "session_id": "20261228_contact_2C_01", "subskill_id": "2-C"},
        )
        assert code == 200 and sub_res["ok"] is True

        code, res_job = _http_post_json(
            base_url,
            "/api/processors/run",
            {"job": "extract_resistance", "session_id": "20261228_contact_2C_01", "mechanism_name": "copy_btn"},
        )
        assert code == 200 and Path(res_job["yaml_path"]).is_file()

        _, dh_raw, _ = _http_get(base_url, "/api/dataset_health")
        dh = json.loads(dh_raw.decode("utf-8"))
        assert dh["scale_lcd"]["events"] == 1
        for d in ("4", "6", "2", "8"):
            assert dh["scale_lcd"]["digit_counts"][d] == 1
        s2c_row = next(s for s in dh["subskills"] if s["subskill_id"] == "2-C")
        assert s2c_row["compiled_episodes"] == 1
    finally:
        server.shutdown()
        server.server_close()


def test_non_motor_robopendant_session_metadata_bridge(tmp_path: Path) -> None:
    """Verify `:8091` bridges ONLY non-motor `/api/raw_session/{status,start,stop}` to `:8090`."""
    received: dict[str, Any] = {"active": False, "last_start": None}

    class _FakePendantHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/api/raw_session/status":
                body = json.dumps({"active": received["active"], "session_id": "s_01", "captured_frames": 7}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            n = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if self.path == "/api/raw_session/start":
                received["active"] = True
                received["last_start"] = payload
                out = json.dumps({"ok": True, "session_id": "s_01"}).encode()
            elif self.path == "/api/raw_session/stop":
                received["active"] = False
                out = json.dumps({"ok": True}).encode()
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, fmt: str, *args: object) -> None:
            return

    fake_pendant = ThreadingHTTPServer(("127.0.0.1", 0), _FakePendantHandler)
    p_port = fake_pendant.server_address[1]
    threading.Thread(target=fake_pendant.serve_forever, daemon=True).start()

    try:
        svc = DataConsoleService(data_root=tmp_path / "data", pendant_url=f"http://127.0.0.1:{p_port}")
        st0 = svc.query_pendant_status()
        assert st0["pendant_online"] is True and st0["raw_session"]["active"] is False

        prep = svc.prepare_pendant_session(
            {
                "capture_kind": "scale_lcd_burst",
                "camera_scope": "gripper_cam",
                "zone_id": "Zone_L",
                "target_name": "digital_scale_lcd",
                "gt_weight_g": 462.8,
            }
        )
        assert prep["ok"] is True
        assert received["last_start"]["gt_weight_g"] == 462.8
        assert svc.query_pendant_status()["raw_session"]["active"] is True

        stop = svc.stop_pendant_session()
        assert stop["ok"] is True
        assert svc.query_pendant_status()["raw_session"]["active"] is False
    finally:
        fake_pendant.shutdown()
        fake_pendant.server_close()


def test_plan06_saturday_shot_list_incremental_clean_protects_labeled_and_filters_13_d405_sweeps(tmp_path: Path) -> None:
    """Verify Plan 06 (20 sessions), 100% protection of existing labeled clips, and 13 `d405` `unlabeled_primary` filter."""
    data_root = tmp_path / "sat_data"
    staging = data_root / "00_local_staging"
    extracted_root = data_root / "02_training_ready" / "01_extracted_vision_frames"

    svc = DataConsoleService(data_root=data_root, pendant_url="http://127.0.0.1:9")
    index_html = (
        Path(__file__).resolve().parents[2] / "modules" / "data" / "console" / "frontend" / "index.html"
    ).read_text(encoding="utf-8")
    assert '<option value="Plan 06">' in index_html

    # 1. Verify Plan 06 registration: 13 items totaling 20 quota, all camera_scope == "ALL"
    plan0 = svc.get_plan_and_progress()
    p06_items = [it for it in plan0["shot_items"] if it["plan"] == "Plan 06"]
    assert len(p06_items) == 13
    assert sum(int(it["quota"]) for it in p06_items) == 20
    assert all(it["camera_scope"] == "ALL" for it in p06_items)

    def _seed_dual_cam_raw_session(
        sid: str,
        *,
        capture_kind: str,
        zone_id: str,
        target_name: str,
        target_state: str,
        gt_weight_g: float | None = None,
        with_poses: bool = True,
    ) -> Path:
        sdir = staging / sid
        cam_info = {
            "width": 64,
            "height": 48,
            "K": [60.0, 0.0, 32.0, 0.0, 60.0, 24.0, 0.0, 0.0, 1.0],
            "T_link6_cam_optical": np.eye(4).tolist(),
        }
        for cid in ("d405", "d455f"):
            cdir = sdir / "cameras" / cid
            (cdir / "rgb").mkdir(parents=True, exist_ok=True)
            (cdir / "depth_mm").mkdir(parents=True, exist_ok=True)
            (cdir / "camera_info.json").write_text(json.dumps(cam_info), encoding="utf-8")
            for k in range(2):
                stem = f"frame_{k:04d}"
                write_rgb8_png(cdir / "rgb" / f"{stem}.png", _make_textured_rgb(48, 64, shift=k * 7))
                write_depth16_png(cdir / "depth_mm" / f"{stem}.png", np.full((48, 64), 320, dtype=np.uint16))
        if with_poses:
            pose_lines = []
            for k in range(2):
                t_l6 = np.eye(4, dtype=np.float64)
                t_l6[0, 3] = 0.03 * k
                pose_lines.append(json.dumps({"frame_id": f"frame_{k:04d}", "T_base_link6": t_l6.tolist()}))
            (sdir / "poses.jsonl").write_text("\n".join(pose_lines) + "\n", encoding="utf-8")
        meta_doc: dict[str, Any] = {
            "session_id": sid,
            "capture_kind": capture_kind,
            "zone_id": zone_id,
            "target_name": target_name,
            "target_state": target_state,
            "active_cameras": ["d405", "d455f"],
            "optical_lock_applied": True,
        }
        if gt_weight_g is not None:
            meta_doc["gt_weight_g"] = gt_weight_g
        (sdir / "session_meta.json").write_text(json.dumps(meta_doc), encoding="utf-8")
        return sdir

    # 2. Seed an existing stratified (`val`) & K=3-labeled Plan 02 baseline session (`input_tray_handle`)
    base_sid = "20261229_080000_vision_sweep_input_tray_handle"
    _seed_dual_cam_raw_session(
        base_sid,
        capture_kind="vision_sweep",
        zone_id="Zone_H",
        target_name="input_tray_handle",
        target_state="empty_floor_front",
    )
    sentinel_label = "13 0.500000 0.500000 0.300000 0.250000 0.500000 0.500000 2 0.400000 0.500000 2 0.600000 0.500000 2\n"
    for cid in ("d405", "d455f"):
        ec = extracted_root / "val" / f"{base_sid}_{cid}"
        (ec / "rgb").mkdir(parents=True, exist_ok=True)
        (ec / "labels").mkdir(parents=True, exist_ok=True)
        write_rgb8_png(ec / "rgb" / "frame_0000.png", _make_textured_rgb(48, 64))
        (ec / "poses.jsonl").write_text(json.dumps({"frame_id": "frame_0000", "T_base_link6": np.eye(4).tolist()}) + "\n", encoding="utf-8")
        (ec / "camera_info.json").write_text(json.dumps({"width": 64, "height": 48, "K": [60, 0, 32, 0, 60, 24, 0, 0, 1]}), encoding="utf-8")
        (ec / "session_meta.json").write_text(
            json.dumps({"session_id": base_sid, "target_name": "input_tray_handle", "target_state": "empty_floor_front", "camera_id": cid}),
            encoding="utf-8",
        )
        (ec / "labels" / "frame_0000.txt").write_text(sentinel_label, encoding="utf-8")
        (ec / "landmarks_3d.json").write_text(json.dumps({"class_id": 13, "class_name": "input_tray_handle"}), encoding="utf-8")

    # Confirm baseline `input_tray_handle` does NOT falsely mark Plan 06 items as collected, and Tab 3 default filter is 0
    plan_before_sat = svc.get_plan_and_progress()
    assert all(it["collected"] == 0 for it in plan_before_sat["shot_items"] if it["plan"] == "Plan 06")
    assert len(svc.list_unlabeled_primary_clips()) == 0

    # 3. Simulate recording all 20 Saturday Plan 06 sessions (13 vision_sweep + 4 exception_scene + 3 scale_lcd_burst)
    burst_weights = [426.3, 461.5, 68.4]
    b_idx = 0
    for it in p06_items:
        for q_i in range(int(it["quota"])):
            ck = str(it["capture_kind"])
            tname = str(it["target_name"])
            tstate = str(it["target_state"])
            sid = f"20260103_10{b_idx:02d}{q_i:02d}_{ck}_{tname}_{it['id'].lower()}"
            b_idx += 1
            gt = burst_weights[q_i % len(burst_weights)] if ck == "scale_lcd_burst" else None
            _seed_dual_cam_raw_session(
                sid,
                capture_kind=ck,
                zone_id=str(it["zone_id"]),
                target_name=tname,
                target_state=tstate,
                gt_weight_g=gt,
                with_poses=(ck != "scale_lcd_burst"),
            )

    plan_after_sat = svc.get_plan_and_progress()
    p06_after = [it for it in plan_after_sat["shot_items"] if it["plan"] == "Plan 06"]
    assert all(it["completed"] is True and it["collected"] == it["quota"] for it in p06_after)

    # 4. Run incremental `clean_vision` (both batch and direct call on labeled baseline)
    direct_protect = svc.run_processor_job({"job": "clean_vision", "session_id": base_sid})
    assert direct_protect["skipped_existing_count"] == 1
    assert direct_protect["results"][0]["skip_reason"] == "existing_labels_protected"

    batch_clean = svc.run_processor_job({"job": "clean_vision"})
    assert batch_clean["ok"] is True
    assert batch_clean["skipped_existing_count"] == 1
    assert batch_clean["newly_extracted_count"] == 17  # 13 vision_sweep + 4 multi-angle exception_scene

    # Baseline labeled clip in `val/` MUST remain 100% intact with zero duplicate in `train/` or `test/`
    assert (extracted_root / "val" / f"{base_sid}_d405" / "labels" / "frame_0000.txt").read_text(encoding="utf-8") == sentinel_label
    assert not (extracted_root / "train" / f"{base_sid}_d405").exists()
    assert not (extracted_root / "test" / f"{base_sid}_d405").exists()

    # Explicit `_val` / `_val2` Plan 06 rare targets MUST land directly in `val/`
    val_dir_names = {p.name for p in (extracted_root / "val").iterdir() if p.is_dir()}
    assert any("p06_cover_grip_val_d405" in n for n in val_dir_names)
    assert any("p06_lower_slot_val_d405" in n for n in val_dir_names)
    assert any("p06_toner_bay_4slots_d405" in n for n in val_dir_names)

    # 5. Tab 3 default filter (`unlabeled_primary`) MUST show ONLY the 13 new `d405` `vision_sweep` clips!
    unlabeled_primary = svc.list_unlabeled_primary_clips()
    assert len(unlabeled_primary) == 13
    assert all(c["camera_id"] == "d405" and c["labeled_count"] == 0 and not c["is_exception_scene"] for c in unlabeled_primary)
