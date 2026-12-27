"""Contract tests covering `control_tower` (vLLM OFF resilience + 3-way Toner DB), `vllm_service`, and `training` gates."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest

from jikji_isaaclab.env_assets.registry_loader import load_usd_asset_registry
from modules.common.contracts.tier1_schemas import TonerDecision
from modules.control_tower.orchestrator.dispatch_manager import DispatchManager
from modules.control_tower.orchestrator.vllm_client import VllmHttpClient
from modules.control_tower.toner_db.remaining_calc import build_toner_weight_record
from modules.control_tower.toner_db.repository import TonerWeightRepository
from modules.training.exporter.bundle_release import bundle_subskill_release
from modules.training.exporter.export_onnx import verify_numerical_parity
from modules.training.vision_distill.keypoint_merger.merge_keypoints import validate_no_horizontal_flip
from modules.vllm_service.api_server.app import handle_gateway_request


def test_control_tower_mode_a_works_100pct_when_vllm_offline() -> None:
    offline_client = VllmHttpClient(endpoint_url="http://127.0.0.1:59999", timeout_sec=0.1)
    mgr = DispatchManager(vllm_client=offline_client)

    mode_a = mgr.build_mode_a_one_click("TASK_3_TONER_WEIGH", {"toner_slot": "K"})
    assert mode_a.status == "READY"
    assert mode_a.task_queue[0].task_code.value == "TASK_3_TONER_WEIGH"

    mode_b_fallback = mgr.build_mode_b_natural_language("블랙 토너 무게 재줘")
    assert mode_b_fallback.status == "VLLM_OFFLINE_USE_MODE_A_ONE_CLICK"


def test_toner_weight_repository_triple_persistence(tmp_path: Path) -> None:
    repo = TonerWeightRepository(db_dir=tmp_path / "toner_db")
    rec_ok = build_toner_weight_record(
        dispatch_id="disp_001",
        toner_slot="K",
        vision_ocr_weight_g=456.0,  # (456-420)/(480-420)=60.0% -> REINSERT_OK
        raw_frame_readings_g=[455.9, 456.0, 456.1, 456.0, 456.0],
    )
    assert rec_ok.decision == TonerDecision.REINSERT_OK
    row_id = repo.append_record(rec_ok)
    assert row_id == 1

    rec_low = build_toner_weight_record(
        dispatch_id="disp_002",
        toner_slot="C",
        vision_ocr_weight_g=428.0,  # (428-418)/60=16.7% -> LOW_TONER_ALERT
    )
    assert rec_low.decision == TonerDecision.LOW_TONER_ALERT
    repo.append_record(rec_low)

    rec_replace = build_toner_weight_record(
        dispatch_id="disp_003",
        toner_slot="M",
        vision_ocr_weight_g=424.0,  # (424-418)/60=10.0% -> REPLACE_RECOMMENDED
    )
    assert rec_replace.decision == TonerDecision.REPLACE_RECOMMENDED
    repo.append_record(rec_replace)

    rows = repo.list_recent(limit=10)
    assert len(rows) == 3
    assert repo.sqlite_path.is_file()
    assert len(repo.jsonl_path.read_text(encoding="utf-8").strip().splitlines()) == 3
    assert len(repo.csv_path.read_text(encoding="utf-8").strip().splitlines()) == 4  # header + 3 rows


def test_vllm_gateway_routes_scale_voting_and_one_way_failsafe() -> None:
    code, health = handle_gateway_request("/health")
    assert code == 200 and health["standard_model"] == "Qwen/Qwen3-VL-4B-Instruct"

    # Korean multi-job utterance
    code, disp = handle_gateway_request("/v1/dispatch_intent", {"utterance": "복사하고 시안 토너 무게도 측정해줘"})
    assert code == 200
    assert disp["command_mode"] == "MULTI_JOB_SEQUENCE"
    assert [t["task_code"] for t in disp["task_queue"]] == ["TASK_2_ADF_COPY", "TASK_3_TONER_WEIGH"]
    assert disp["task_queue"][1]["parameters"]["toner_slot"] == "C"

    # One-Way Fail-Safe: even if vLLM proposes PROCEED, HUMAN_PRESENT overrides to WAIT!
    code, adv = handle_gateway_request(
        "/v1/advise_exception",
        {
            "dispatch_id": "d1",
            "active_task": "TASK_4_CASSETTE_COLLAB",
            "trigger_zone": "Zone_H",
            "trigger_reason": "HUMAN_PRESENT",
            "proposed_vllm_decision": "PROCEED",
        },
    )
    assert code == 200
    assert adv["advisory_decision"] == "WAIT"
    assert adv["applied_frozen_rule_id"] == "RULE_G_01_ONE_WAY_FAILSAFE"

    # Scale LCD 5-frame voting: 4 consensus frames within +-1.0g + 1 glare outlier -> accepted median
    code, vote_ok = handle_gateway_request(
        "/v1/read_scale_lcd",
        {"frame_readings_g": [451.2, 451.4, 888.8, 451.3, 451.3]},
    )
    assert code == 200 and vote_ok["accepted"] is True and vote_ok["consensus_weight_g"] == 451.3

    # Glare split -> GLARE_SHIFT_1CM_RETRY
    code, vote_glare = handle_gateway_request(
        "/v1/read_scale_lcd",
        {"frame_readings_g": [410.0, 445.0, 490.0, 12.0, None]},
    )
    assert code == 200 and vote_glare["accepted"] is False and vote_glare["retry_action"] == "GLARE_SHIFT_1CM_RETRY"


def test_training_asset_registry_no_flip_and_exporter_gate(tmp_path: Path) -> None:
    reg = load_usd_asset_registry()
    assert len(reg["resolved_usd_paths"]) >= 1

    with pytest.raises(ValueError):
        validate_no_horizontal_flip({"fliplr": 0.5})

    ref = np.array([[0.1, -0.2, 0.3]], dtype=np.float32)
    cand = ref + 2e-4
    parity = verify_numerical_parity(ref, cand, model_stem="subskill_3D_toner_insert")
    assert parity.passed is True

    bundle = bundle_subskill_release("3-D", releases_root=tmp_path / "releases")
    assert Path(bundle["skill_spec_json"]).is_file()


def test_single_process_control_tower_runtime_token_ssot_and_manifest_json_compat(tmp_path: Path) -> None:
    import json
    from modules.common.contracts.skill_specs import get_subskill_spec
    from modules.common.contracts.tier1_schemas import SceneSafetyStatus
    from modules.common.workcell.zones import CoreTaskCode
    from modules.control_tower.web_ui.backend_fastapi import MissionControlApp
    from modules.data.collectors.motion_recorder import ContactStepSample50Hz, MicroMotionRecorder
    from modules.robot_runtime.ros2.jikji_runtime_ros.jikji_runtime_ros.runtime_node import Tier2RuntimeCoordinator
    from modules.training.imitation_act.train_act import ACTTrainingJob

    # 1. Runtime SSOT issues s2_latch_token during Task 4 -> Control Tower mirrors & validates it
    coord = Tier2RuntimeCoordinator()
    app = MissionControlApp(db_dir=tmp_path / "ct_toner_db", enable_ros2=False, vllm_url="http://127.0.0.1:59999")

    # Mode A one-click dispatch via MissionControlApp REST handler works 100% with vLLM offline
    disp_out = app.handle_dispatch_request({"mode": "A", "task_code": "TASK_1_EJECT"})
    assert disp_out["dispatch"]["status"] == "READY"

    # Task 4 enters S2 waiting in Runtime SSOT
    t4_res = coord.execute_single_task_sim(CoreTaskCode.TASK_4_CASSETTE_COLLAB)
    assert t4_res["awaiting_operator_confirm"] is True
    ssot_token = t4_res["s2_latch_token"]
    assert ssot_token is not None

    # Stream snapshot from Runtime -> Control Tower
    app.ingest_runtime_status(coord.status_snapshot())
    assert app.get_dashboard_state()["active_s2_token"] == ssot_token

    # Wrong token rejected; authoritative SSOT token accepted by both Control Tower pre-filter & Runtime SSOT!
    bad = app.handle_operator_confirm_request({"s2_latch_token": "stale_wrong_token"})
    assert bad["accepted"] is False
    good = app.handle_operator_confirm_request({"s2_latch_token": ssot_token})
    assert good["accepted"] is True
    rt_ok, _ = coord.handle_operator_confirm(ssot_token, True)
    assert rt_ok is True

    # Human re-entering Zone_H invalidates old token & mints a new SSOT token
    coord.set_zone_h_status(SceneSafetyStatus.HUMAN_PRESENT)
    app.ingest_runtime_status(coord.status_snapshot())
    assert app.get_dashboard_state()["active_s2_token"] != ssot_token

    # 2. Gate 6: MicroMotionRecorder writes `manifest.json` -> ACTTrainingJob reads `manifest.json` seamlessly!
    seed_dir = tmp_path / "seed_3d"
    rec = MicroMotionRecorder("3-D")
    rec.append_sample(
        ContactStepSample50Hz(
            timestamp_s=0.0,
            joint_pos_rad=[0.0] * 6,
            joint_vel_rad_s=[0.0] * 6,
            tcp_pose_m_zyz_deg=[0.62, -0.25, 0.255, -90.0, 110.0, 0.0],
            ext_wrench_6d_n_nm=[0.0] * 6,
            gripper_width_mm=40.0,
            gripper_current_ma=450.0,
        )
    )
    rec.dump_seed_pack(seed_dir)
    assert (seed_dir / "manifest.json").is_file()
    meta = json.loads((seed_dir / "manifest.json").read_text(encoding="utf-8"))
    assert meta["subskill_id"] == "3-D"

    job = ACTTrainingJob(spec=get_subskill_spec("3-D"), dataset_dir=seed_dir, strict_qc=False)
    inspected = job.inspect_dataset()
    assert not any("No manifest" in w for w in inspected["qc_warnings"])
