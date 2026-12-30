"""Integration tests for ADR-007 Level 3 vLLM Gateway, Active Backoff Retry, Task 3-C Glare Retry, and Control Tower UI."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence
import numpy as np

from modules.common.contracts.tier1_schemas import (
    AdvisoryDecision,
    AdvisoryResponse,
    AffordanceType,
    GroundingAndTuningResponse,
    PreSkillAssist,
    SceneSafetyStatus,
    SkillRuntimeTuning,
    VisualGrounding2D,
)
from modules.common.io_png import write_rgb8_png
from modules.common.workcell.zones import CoreTaskCode, ZoneId
from modules.control_tower.web_ui.backend_fastapi import MissionControlApp
from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort
from modules.robot_runtime.ros2.jikji_runtime_ros.jikji_runtime_ros.runtime_node import Tier2RuntimeCoordinator
from modules.vllm_service.api_server.app import handle_gateway_request
from modules.vllm_service.knowledge_bank.guided_json import validate_grounding_tuning_dict
from modules.vllm_service.knowledge_bank.vllm_openai_client import encode_image_to_data_url


class _MockLevel3SupervisorPort(SupervisorPort):
    port_name = "mock_level3_supervisor"

    def __init__(self) -> None:
        self.grounding_calls: list[dict[str, Any]] = []
        self.scale_calls: int = 0

    def request_exception_advisory(
        self,
        *,
        dispatch_id: str,
        active_task: str,
        trigger_zone: ZoneId,
        first_line_status: SceneSafetyStatus,
        roi_image_path: str | None = None,
        image_b64: str | None = None,
    ) -> AdvisoryResponse:
        _ = (roi_image_path, image_b64)
        return AdvisoryResponse(
            dispatch_id=dispatch_id,
            active_task=active_task,
            trigger_zone=trigger_zone,
            trigger_reason=first_line_status.value,
            camera_source="mock",
            vllm_observation_summary="ok",
            advisory_decision=AdvisoryDecision.WAIT,
            recommended_fsm_action="HOLD",
            operator_ui_message="ok",
            applied_frozen_rule_id="RULE_TEST",
        ).enforce_one_way_failsafe(first_line_status)

    def request_grounding_and_tuning(
        self,
        *,
        dispatch_id: str,
        subskill_id: str,
        target_hint: str = "",
        camera_role: str = "d405_gripper",
        retry_attempt: int = 0,
        failure_context: str = "",
        first_line_status: SceneSafetyStatus = SceneSafetyStatus.CLEAR,
        roi_image_path: str | None = None,
        image_b64: str | None = None,
    ) -> GroundingAndTuningResponse:
        _ = (target_hint, camera_role, roi_image_path, image_b64)
        self.grounding_calls.append(
            {"subskill_id": subskill_id, "retry_attempt": retry_attempt, "failure_context": failure_context}
        )
        tuning = (
            SkillRuntimeTuning(
                speed_scale=0.45,
                force_limit_scale=0.75,
                entry_offset_mm=(0.0, 3.0, 0.0),
                pitch_bias_deg=-1.5,
                pre_skill_assist=PreSkillAssist.NONE,
            )
            if retry_attempt >= 1
            else SkillRuntimeTuning(speed_scale=0.90, force_limit_scale=1.00)
        )
        return GroundingAndTuningResponse(
            dispatch_id=dispatch_id,
            subskill_id=subskill_id,
            status="GROUNDED_OK",
            grounding_2d=VisualGrounding2D(
                target_label=f"target_{subskill_id}",
                affordance_type=AffordanceType.CENTER_HANDLE,
                bbox_norm_1000=(350, 350, 650, 650),
                action_point_norm_1000=(500, 500),
            ),
            runtime_tuning=tuning,
            vllm_reasoning_note=f"retry={retry_attempt}",
        ).enforce_safety_bounds(first_line_status)

    def request_scale_lcd_ocr(
        self,
        *,
        dispatch_id: str,
        toner_slot: str = "K",
        image_paths: Sequence[str] | None = None,
        images_b64: Sequence[str] | None = None,
        frame_readings_g: Sequence[float] | None = None,
    ) -> dict[str, Any]:
        _ = (dispatch_id, toner_slot, image_paths, images_b64, frame_readings_g)
        self.scale_calls += 1
        if self.scale_calls == 1:
            return {
                "accepted": False,
                "consensus_weight_g": None,
                "voted_frames_valid": 1,
                "raw_frame_readings_g": [442.9],
                "retry_action": "GLARE_SHIFT_1CM_RETRY",
                "engine_backend": "mock_glare_first",
            }
        return {
            "accepted": True,
            "consensus_weight_g": 442.9,
            "voted_frames_valid": 5,
            "raw_frame_readings_g": [442.8, 442.9, 443.0, 442.9, 442.9],
            "retry_action": "NONE",
            "engine_backend": "mock_glare_recovered",
        }


def test_vllm_gateway_warmup_grounding_and_png_clamping(tmp_path: Path) -> None:
    big_png = write_rgb8_png(tmp_path / "oversized_1200x900.png", np.full((900, 1200, 3), 128, dtype=np.uint8))
    data_url = encode_image_to_data_url(image_path=big_png, max_side_px=768)
    assert data_url.startswith("data:image/png;base64,")
    assert len(data_url) < big_png.stat().st_size * 2

    w_code, w_out = handle_gateway_request("/v1/warmup", {}, backend="mock")
    assert w_code == 200
    assert w_out["status"] == "warmed_up"
    assert "jikji_grounding_tuning_v1" in w_out["warmed_schemas"]

    code, out = handle_gateway_request(
        "/v1/ground_and_parameterize",
        {
            "dispatch_id": "disp_it_01",
            "subskill_id": "3-D",
            "retry_attempt": 1,
            "failure_context": "FORCE_CUTOFF_BACKOFF_10MM (right_lip_contact)",
            "first_line_status": "CLEAR",
            "image_path": str(big_png),
        },
        backend="mock",
    )
    assert code == 200
    assert validate_grounding_tuning_dict(out)
    assert out["runtime_tuning"]["speed_scale"] <= 0.65
    assert out["runtime_tuning"]["entry_offset_mm"][1] > 0.0

    _, blocked = handle_gateway_request(
        "/v1/ground_and_parameterize",
        {"dispatch_id": "disp_it_02", "subskill_id": "1-A", "first_line_status": "HUMAN_PRESENT"},
        backend="mock",
    )
    assert blocked["status"] == "BLOCKED_HUMAN_PRESENT"
    assert blocked["applied_frozen_rule_id"] == "RULE_G_01_ONE_WAY_FAILSAFE"


def test_runtime_active_backoff_retry_and_scale_glare_shift(tmp_path: Path) -> None:
    sup = _MockLevel3SupervisorPort()
    coord = Tier2RuntimeCoordinator(supervisor_port=sup)

    # 3-D force limit is 20.0 N: attempt 0 sees 21.5 N -> FORCE_CUTOFF_BACKOFF_10MM -> retry 1 tightens & succeeds!
    res = coord.execute_single_task_sim(
        CoreTaskCode.TASK_3_TONER_WEIGH,
        {
            "toner_slot": "K",
            "simulated_force_attempts_n": {"3-D": [21.5, 0.0]},
            "scale_image_paths": ["dummy_glare_f0.png"],
        },
        dispatch_id="disp_retry_e2e",
    )
    assert res["success"] is True
    assert sup.scale_calls == 2
    assert res["scale_reading"]["vision_ocr_weight_g"] == 442.9
    assert res["scale_reading"]["glare_retries_used"] == 1

    s3d_attempts = [t for t in res["subskill_telemetry"] if t["subskill_id"] == "3-D"]
    assert len(s3d_attempts) == 2
    assert s3d_attempts[0]["status"] == "FORCE_CUTOFF_BACKOFF_10MM"
    assert s3d_attempts[1]["status"] == "OK"
    assert s3d_attempts[1]["applied_speed_scale"] == 0.45

    # Exceeding max_active_retries=2 cleanly transitions to HOLD_RETRY_EXHAUSTED
    res_fail = coord.execute_single_task_sim(
        CoreTaskCode.TASK_1_EJECT,
        {"simulated_force_attempts_n": {"1-A": [25.0, 25.0, 25.0]}},
        dispatch_id="disp_exhaust",
    )
    assert res_fail["success"] is False
    assert "HOLD_RETRY_EXHAUSTED" in res_fail["summary"]

    # Control Tower dashboard state exposes last_grounding_tuning
    app = MissionControlApp(db_dir=tmp_path / "ct_db", enable_ros2=False)
    try:
        app.ingest_grounding_tuning(coord.status_snapshot()["last_grounding_tuning"])
        st = app.get_dashboard_state()
        assert st["last_grounding_tuning"] is not None
        assert "runtime_tuning" in st["last_grounding_tuning"]
    finally:
        app.close()
