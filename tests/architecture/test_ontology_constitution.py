"""Constitutional Ontology Sentinel (`ADR-008` / `C02 v1` / `AGENTS.md` Rule 1).

Mechanically blocks any module agent (`data`, `training`, `robot_runtime`, `vllm_service`, `control_tower`)
from introducing ad-hoc class/part names or drifting out of sync with `config/workcell_ontology.yaml`.
"""
from __future__ import annotations

from pathlib import Path
import time
import yaml

from modules.common.contracts.ontology import load_workcell_ontology
from modules.common.runtime_env.resolver import CONFIG_DIR, PROJECT_ROOT
from modules.common.workcell.zones import CANONICAL_FULL_TONER_ORDER, TARGET_DEVICE
from modules.control_tower.web_ui.backend_fastapi import MissionControlApp
from modules.data.processors.dataset_exporter import export_yolo_data_yaml
from modules.vllm_service.capabilities.intent_dispatcher import parse_korean_intent_to_dispatch
from modules.vllm_service.knowledge_bank.guided_json import (
    CANONICAL_TARGET_IDS,
    GROUNDING_TUNING_VLM_JSON_SCHEMA,
)


def test_constitutional_ontology_ssot_and_agents_law() -> None:
    agents_md = (PROJECT_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "workcell_ontology.yaml" in agents_md
    assert "C02_workcell_canonical_ontology_v1.md" in agents_md

    ont = load_workcell_ontology()
    assert ont.contract_id == "C02_workcell_canonical_ontology_v1"
    assert ont.canonical_device_id == "hp_color_laser_mfp_179"
    assert TARGET_DEVICE == ont.canonical_device_id
    assert "HP Color Laser MFP 179" in ont.device_display_name
    assert ont.is_accepted_device_id("hp_color_laser_mfp_179")
    assert ont.is_accepted_device_id("color_laser_mfp")
    assert len(ont.canonical_target_ids) == 16
    assert ont.canonical_full_toner_order == ("Y", "M", "C", "K")
    assert tuple(s.value for s in CANONICAL_FULL_TONER_ORDER) == ("Y", "M", "C", "K")
    assert set(ont.canonical_states) == {
        "front_cover_state",
        "input_tray_state",
        "tray_paper_state",
        "output_bin_state",
        "panel_led_state",
    }
    # ADR-009 K=3 Part-Intrinsic Geometric Constitution Invariants
    assert ont.k3_constitution.kpt_shape == (3, 3)
    assert ont.k3_constitution.fliplr == 0.0
    assert ont.k3_constitution.flipud == 0.0
    assert ont.k3_constitution.flip_idx == ()
    assert ont.k3_constitution.coord_space == "raw_unrotated_1280x720"
    assert ont.parts_by_id["digital_scale_platter_lcd"].k3_geometry_mode == "platter_and_lcd_roi"
    for cid, part in ont.parts_by_class_id.items():
        if cid != 8:
            assert part.k3_geometry_mode == "origin_and_lr_axis"


def test_data_collection_plan_and_yolo_exporter_strictly_match_ontology(tmp_path: Path) -> None:
    ont = load_workcell_ontology()
    plan_raw = yaml.safe_load((CONFIG_DIR / "data_collection_plan.yaml").read_text(encoding="utf-8"))

    assert plan_raw["target_device"] == ont.canonical_device_id
    k3_map = plan_raw["k3_classes"]
    assert sorted(int(k) for k in k3_map) == list(range(16)), (
        "[Constitutional Ontology Violation] config/data_collection_plan.yaml k3_classes MUST match 0..15 in workcell_ontology.yaml!"
    )

    for cid, part in ont.parts_by_class_id.items():
        entry = k3_map[cid]
        assert entry["name"] == part.canonical_id, f"Class {cid} name drift: {entry['name']} != {part.canonical_id}"
        assert entry["k3_geometry_mode"] == part.k3_geometry_mode
        assert entry["kp0"] == part.kp0
        assert entry["kp1"] == part.kp1
        assert entry["kp2"] == part.kp2

    for shot in plan_raw.get("shot_items", []):
        if "class_id" in shot:
            cid = int(shot["class_id"])
            assert shot["target_name"] == ont.parts_by_class_id[cid].canonical_id, (
                f"Shot {shot['id']} target_name={shot['target_name']!r} violates ontology class {cid}!"
            )

    yolo_yaml = export_yolo_data_yaml(tmp_path / "yolo_ds", kpt_shape=(3, 3))
    exported = yaml.safe_load(yolo_yaml.read_text(encoding="utf-8"))
    assert exported["names"] == ont.yolo_class_map
    assert exported["fliplr"] == 0.0


def test_vllm_enum_lock_and_permissive_consumer_dispatch_and_ymck_policy() -> None:
    ont = load_workcell_ontology()
    schema_enum = GROUNDING_TUNING_VLM_JSON_SCHEMA["properties"]["target_label"]["enum"]
    assert schema_enum == list(ont.canonical_target_ids)
    assert list(CANONICAL_TARGET_IDS) == list(ont.canonical_target_ids)

    # 1. Permissive casual consumer & ordering part-number utterances
    d_m1 = parse_korean_intent_to_dispatch("마젠타 빼서 무게를 측정해줘")
    assert d_m1.status == "READY"
    assert [q.parameters.get("toner_slot") for q in d_m1.task_queue] == ["M"]

    d_m2 = parse_korean_intent_to_dispatch("분홍 잉크 좀 빼봐")
    assert d_m2.status == "READY"
    assert [q.parameters.get("toner_slot") for q in d_m2.task_queue] == ["M"]

    d_c_part = parse_korean_intent_to_dispatch("119A W2091A 파란 잉크 잔량 확인해줘")
    assert d_c_part.status == "READY"
    assert [q.parameters.get("toner_slot") for q in d_c_part.task_queue] == ["C"]

    d_tray_casual = parse_korean_intent_to_dispatch("밑에 종이통 앞으로 빼줘")
    assert d_tray_casual.status == "READY"
    assert [q.task_code.value for q in d_tray_casual.task_queue] == ["TASK_4_CASSETTE_COLLAB"]

    d_tray_manual = parse_korean_intent_to_dispatch("용지함 1 열어줘")
    assert d_tray_manual.status == "READY"
    assert [q.task_code.value for q in d_tray_manual.task_queue] == ["TASK_4_CASSETTE_COLLAB"]

    d_adf_manual = parse_korean_intent_to_dispatch("문서 공급 장치에 원고 넣고 시작 버튼 눌러줘")
    assert d_adf_manual.status == "READY"
    assert [q.task_code.value for q in d_adf_manual.task_queue] == ["TASK_2_ADF_COPY"]

    # 2. FORBIDDEN physical parts & DEFERRED_TBD features -> safe HOLD
    for bad_cmd in ("폐토너통 5KZ38A 빼줘", "120A 이미징 드럼 꺼내줘", "평판 유리 스캐너로 책 복사해줘"):
        d_bad = parse_korean_intent_to_dispatch(bad_cmd)
        assert d_bad.status == "HOLD_AMBIGUOUS_OR_UNSUPPORTED", f"Expected HOLD for {bad_cmd!r}"
        assert d_bad.task_queue == []

    # 3. Explicit all-toner vs unspecified-color Y->M->C->K policy (Gate 7)
    d_all = parse_korean_intent_to_dispatch("토너 4색 전부 다 측정해줘")
    assert d_all.status == "READY"
    assert [q.parameters.get("toner_slot") for q in d_all.task_queue] == ["Y", "M", "C", "K"]

    d_unspec = parse_korean_intent_to_dispatch("토너 무게 좀 측정해줘")
    assert d_unspec.status == "PENDING_TONER_SLOT_CONFIRM"
    assert [q.parameters.get("toner_slot") for q in d_unspec.task_queue] == ["Y", "M", "C", "K"]


def test_control_tower_unspec_toner_ask_then_auto_ymck_timeout(tmp_path: Path) -> None:
    # A) Operator chooses single color before timeout
    app = MissionControlApp(db_dir=tmp_path / "db_a", enable_ros2=False, unspec_toner_timeout_sec=2.0)
    try:
        # Force deterministic offline/mock fallback by pointing to closed port
        app.dispatcher.vllm_client.endpoint_url = "http://127.0.0.1:59999"
        # Exercise direct pending flow via mock parser payload
        pending_payload = parse_korean_intent_to_dispatch("잉크 잔량 확인해줘", dispatch_id="disp_unspec_a")
        app.dispatcher.build_mode_b_natural_language = lambda _u: pending_payload  # type: ignore[method-assign]

        out = app.handle_dispatch_request({"mode": "B", "utterance": "잉크 잔량 확인해줘"})
        assert out["awaiting_toner_slot_confirm"] is True
        assert out["auto_order"] == ["Y", "M", "C", "K"]
        assert app.get_dashboard_state()["pending_toner_confirm"] is not None

        chosen = app.handle_toner_slot_confirm_request({"choice": "M"})
        assert chosen["accepted"] is True
        assert chosen["selected_slots"] == ["M"]
        assert app.get_dashboard_state()["pending_toner_confirm"] is None
    finally:
        app.close()

    # B) Operator gives no reply -> automatically triggers Y -> M -> C -> K after timeout!
    app2 = MissionControlApp(db_dir=tmp_path / "db_b", enable_ros2=False, unspec_toner_timeout_sec=0.15)
    try:
        pending_payload2 = parse_korean_intent_to_dispatch("토너 무게 재줘", dispatch_id="disp_unspec_b")
        app2.dispatcher.build_mode_b_natural_language = lambda _u: pending_payload2  # type: ignore[method-assign]

        app2.handle_dispatch_request({"mode": "B", "utterance": "토너 무게 재줘"})
        time.sleep(0.30)
        st = app2.get_dashboard_state()
        assert st["pending_toner_confirm"] is None
        last = st["last_dispatch"]
        assert last["auto_triggered_ymck_after_timeout"] is True
        slots_fired = [q["parameters"]["toner_slot"] for q in last["dispatch"]["task_queue"]]
        assert slots_fired == ["Y", "M", "C", "K"]
    finally:
        app2.close()
