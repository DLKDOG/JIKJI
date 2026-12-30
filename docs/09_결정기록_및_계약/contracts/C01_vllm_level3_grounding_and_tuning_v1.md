# [C01] Level 3 `vLLM` 1-Pass 2D Visual Grounding & 제어·안전 Parameterizer 계약 (`v1`)

* **상태**: 유효 (`Active`, `2026-12-30` 제정 — [`ADR-007`](../adr/ADR_007_20261230_Level3_vLLM_2D시각어포던스_제어안전파라미터조율_및_이중비전_확정.md))
* **기계 검사 정의 위치**: `modules/common/contracts/tier1_schemas.py` (`VisualGrounding2D`, `SkillRuntimeTuning`, `GroundingAndTuningResponse`) 및 `modules/vllm_service/knowledge_bank/guided_json.py` (`GROUNDING_TUNING_VLM_JSON_SCHEMA`)
* **통신 엔드포인트**:
  - HTTP 게이트웨이: `POST http://<VLLM_HOST>:8000/v1/ground_and_parameterize` (기동 예열: `POST /v1/warmup`)
  - ROS 2 서비스(`control_tower_ros` 단일 창구): `/jikji/tier1/ground_and_parameterize` (`jikji_interfaces/srv/GroundingTuning`)

---

## 1. 호출 불변칙 (Invocation Invariants)
1. **정지 시점(`Look-then-Move`) 전용**: 로봇이 `OBS_*` 또는 `Anchor Pose`에 완전 정착(`t_settle`)했거나 외력 컷오프 `10mm TCP -Z` 후퇴 후 정지한 시점에만 호출하며, `50Hz` 접촉 제어 루프 진행 중에는 호출을 금지한다.
2. **단방향 안전 조임(`Tighten-Only Safety`) 및 `HUMAN_PRESENT` 불변칙**:
   - `speed_scale`은 `[0.30, 1.00]`, `force_limit_scale`은 `[0.60, 1.00]` 범위로만 하드 클램프된다 (`> 1.00` 상향 해제 절대 불가).
   - `entry_offset_mm`은 축별 `[-10.0, +10.0] mm`, `pitch_bias_deg`는 `[-3.0°, +3.0°]`로 하드 클램프된다.
   - 1선 비전이 `HUMAN_PRESENT`를 감지한 상태에서는 어떠한 반환값도 모션 진입을 허가할 수 없다.

---

## 2. 요청 / 응답 JSON 페이로드 규격 (`JIKJI_GROUNDING_TUNING_V1.0`)

### 2.1 Request Payload
```json
{
  "dispatch_id": "disp_20261230_001",
  "subskill_id": "3-D",
  "target_hint": "toner_slot_rail_or_handle",
  "camera_role": "d405_gripper",
  "retry_attempt": 1,
  "failure_context": "FORCE_CUTOFF_BACKOFF_10MM (peak_force_n=20.8, right_lip_contact)",
  "first_line_status": "CLEAR",
  "image_path": "optional/local/frame.png",
  "image_b64": "optional_base64_png"
}
```

### 2.2 Response Payload
```json
{
  "contract_version": "JIKJI_GROUNDING_TUNING_V1.0",
  "dispatch_id": "disp_20261230_001",
  "subskill_id": "3-D",
  "status": "GROUNDED_OK",
  "grounding_2d": {
    "target_label": "toner_cartridge_handle",
    "affordance_type": "center_handle",
    "bbox_norm_1000": [310, 280, 690, 710],
    "action_point_norm_1000": [500, 495],
    "confidence": 0.92
  },
  "runtime_tuning": {
    "speed_scale": 0.45,
    "force_limit_scale": 0.75,
    "entry_offset_mm": [0.0, -3.0, 0.0],
    "pitch_bias_deg": -2.0,
    "pre_skill_assist": "NONE"
  },
  "vllm_reasoning_note": "Centered toner handle located; softened speed/force and applied -2 deg pitch after rail contact.",
  "applied_frozen_rule_id": "RULE_L3_GROUNDING_TIGHTEN_ONLY"
}
```

---

## 3. 하위 3D 역투영 및 포락선 기각 규칙 (`Robot Runtime`)
- 정규화 좌표 `[x_1000, y_1000]`은 이미지 크기 `(W, H)`에 대해 `u_px = (x_1000 / 1000.0) * (W - 1)`, `v_px = (y_1000 / 1000.0) * (H - 1)`로 환산한다.
- 강체 조작점(`center_handle`, `press_button`)은 `(u_px, v_px)` 주변 `7×7` 윈도우 유효 Depth(`> 0`)의 **전경 `30%` 분위수(Quantile)** 를 채택해 배경 깊이 번짐을 차단한다.
- 백색 A4 용지(`pinch_edge`)에서 중심 패치 유효 Depth가 부족할 경우 `bbox_norm_1000` 외곽 테두리 유효 3D 점들의 SVD 평면 교차(`interpolate_white_paper_center_m`)로 3D 점을 복원한다.
- 복원된 3D 좌표가 기대 `Anchor Pose` 기준 허용 반경(`기본 ±30.0 mm`)을 초과하면 `REJECT_OUT_OF_ENVELOPE`로 즉시 기각한다.
