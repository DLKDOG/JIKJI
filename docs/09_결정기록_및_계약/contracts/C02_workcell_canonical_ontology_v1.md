# [C02] JIKJI 워크셀 단일 표준 온톨로지 헌법 계약 (`workcell_canonical_ontology v1`)

* **상태**: 유효 (`Active`, `2026-12-30` 제정 — [`ADR-008`](../adr/ADR_008_20261230_단일표준온톨로지헌법_정식기기명HP179_CAG매뉴얼지식주입_및_YMCK정책_확정.md) · [`ADR-009`](../adr/ADR_009_20261230_K3부품기하헌법_단일YOLO11sPose통합_SAM3교사전환_및_로봇스윕일원화_확정.md) · [`ADR-010`](../adr/ADR_010_20261231_보조바퀴탈거형순수단일RL_5cm전접촉통일_시촉각로컬38D_및_시뮬분리_확정.md) 개정)
* **헌법적 위상**: **전 모듈(`common`, `data`, `simulation`, `training`, `robot_runtime`, `vllm_service`, `control_tower`) 분업 에이전트 최상위 어휘 헌법 (`AGENTS.md` 제1조)**
* **기계 검사 정의 위치 (SSOT)**:
  - 선언형 온톨로지 원본: `config/workcell_ontology.yaml`
  - 순수 Python 로더·검증기: `modules/common/contracts/ontology.py`
  - 헌법 위반 자동 차단 파수꾼: `tests/architecture/test_ontology_constitution.py`

---

## 1. 멀티 에이전트 분업 헌법 의무 (Mandatory Multi-Agent Governance)

1. **작업 착수 전 선(先) 확인 의무**:
   - 어느 모듈을 담당하는 에이전트이든 객체/부품 이름, `K=3` 키포인트, 기기 상태명, YOLO 학습 클래스, `vLLM` 프롬프트/Guided JSON 스키마, 관제 UI 용어를 다루기 전에 **반드시 `config/workcell_ontology.yaml`과 본 `C02` 계약서를 먼저 읽어야 한다.**
2. **모듈 내 임의 명명 절대 금지 및 변경 시 사전 논의 의무**:
   - 개별 모듈 안에서 온톨로지에 없는 로컬 라벨 문자열을 임의로 만들거나 이름을 바꾸는 행위를 절대 금지한다.
   - 신규 기능 추가나 요구사항 변경으로 부품·상태·동의어·금지 규칙의 추가/수정이 필요할 때는 **반드시 사용자와 온톨로지 변경안을 먼저 논의·합의한 뒤 `config/workcell_ontology.yaml`과 본 계약서를 함께 갱신**해야 한다.

---

## 2. 정식 대상 기기 규격 (`Target Device Identity`)

- **정식 모델명**: **`HP Color Laser MFP 179 series`** (`HP Color Laser MFP 179fnw`, `Type B` 상단 `ADF` 및 20버튼 조작부 탑재형)
- **표준 기기 식별자 (`canonical_device_id`)**: `"hp_color_laser_mfp_179"`
- **하위 호환 별칭 (`legacy_aliases`)**: `["color_laser_mfp", "hp_color_laser_mfp_178_179"]` *(기존 시뮬레이션 `.usd` 파일 경로 및 과거 로그 파싱 호환 전용 — 신규 문서·UI·매니페스트에는 정식 식별자 사용)*

---

## 3. 16대 표준 조작 대상 부품 (`Positive Canonical Target IDs`, `class_id 0..15`)

데이터 수집(`data_collection_plan.yaml`), 비전 학습(`YOLO data.yaml`), Level 3 `vLLM` `Guided JSON` `target_label` `enum`, 런타임 이중 비전(`DualTierVisualGrounder`)은 아래 **16개 `Canonical ID`** 만을 1:1로 공유한다.

| `class_id` | `Canonical ID` | `AffordanceType` | 직결 서브-스킬 | 표준 역할 및 `K=3` 중심(`kp0`) 정의 |
| :---: | :--- | :--- | :---: | :--- |
| `0` | `toner_cartridge_K` | `center_handle` | `3-B1` · `3-B2` | 블랙(`K`, `119A/117A` `W2090A/W2070A`) 토너 돌출 탭(`kp1, kp2`) 및 중앙(`kp0`) 파지점 |
| `1` | `toner_cartridge_C` | `center_handle` | `3-B1` · `3-B2` | 시안(`C`, `W2091A/W2071A`) 토너 돌출 탭(`kp1, kp2`) 및 중앙(`kp0`) 파지점 |
| `2` | `toner_cartridge_M` | `center_handle` | `3-B1` · `3-B2` | 마젠타(`M`, `W2093A/W2073A`) 토너 돌출 탭(`kp1, kp2`) 및 중앙(`kp0`) 파지점 |
| `3` | `toner_cartridge_Y` | `center_handle` | `3-B1` · `3-B2` | 옐로(`Y`, `W2092A/W2072A`) 토너 돌출 탭(`kp1, kp2`) 및 중앙(`kp0`) 파지점 |
| `4` | `toner_slot_K` | `center_handle` | `3-D1` · `3-D2` | 블랙(`K`, 수평 레일) 빈 슬롯 입구 하단 립 정중앙 |
| `5` | `toner_slot_C` | `center_handle` | `3-D1` · `3-D2` | 시안(`C`, 상향 사선 레일) 빈 슬롯 입구 하단 립 정중앙 |
| `6` | `toner_slot_M` | `center_handle` | `3-D1` · `3-D2` | 마젠타(`M`, 상향 사선 레일) 빈 슬롯 입구 하단 립 정중앙 |
| `7` | `toner_slot_Y` | `center_handle` | `3-D1` · `3-D2` | 옐로(`Y`, 상향 사선 레일) 빈 슬롯 입구 하단 립 정중앙 |
| `8` | `digital_scale_platter_lcd` | `crop_roi` | `3-C1` · `3-C2` | `Zone_L` 전자저울 짐판 중앙(`kp0`, 착지/재파지) 및 파란 LCD 창(`kp1~kp2`) |
| `9` | `collection_box_opening` | `pinch_edge` | `1-C` | `Zone_R` 경사형 A4 수거 박스 개구부 중심 |
| `10` | `adf_slot` | `pinch_edge` | `2-A` | 상단 `ADF`(`Document feeder input tray`) 원고 투입구 정중앙 |
| `11` | `copy_button` | `press_button` | `2-C` | 전면 조작부 우측 `#20` 흑백 `Start` 다이아몬드(`kp0=kp1`) 및 컬러 `Start`(`kp2`) |
| `12` | `front_cover_grip` | `center_handle` | `3-A` · `3-E` | 전면 도어 상단 개폐 손잡이 홈(`Front handle`) 정중앙(래치 개방·폐쇄 푸시) |
| `13` | `input_tray_handle` | `center_handle` | `4-A` | 하단 급지함(`Tray` / `용지함 1`) 전면 인출 손잡이 정중앙 |
| `14` | `input_slot_lower` | `center_handle` | `4-B` | 본체 하부 빈 카세트 슬롯 입구 정중앙 |
| `15` | `output_bin_paper` | `pinch_edge` | `1-A` | 중앙 배지함(`Output tray`) 돌출 A4 출력 용지 선단 핀치 중앙 |

---

## 4. 5대 표준 기기 상태 어휘 (`Canonical Device States`)

- `front_cover_state`: `CLOSED` ｜ `OPEN` ｜ `AJAR_UNLATCHED`
- `input_tray_state`: `DOCKED` ｜ `PULLED_STAGE` ｜ `REMOVED`
- `tray_paper_state`: `PAPER_LOADED` ｜ `PAPER_EMPTY`
- `output_bin_state`: `PAPER_PRESENT` ｜ `EMPTY`
- `panel_led_state`: `GREEN_READY` ｜ `GREEN_BLINK_BUSY` ｜ `ORANGE_ATTENTION` ｜ `OFF_SLEEP`

---

## 5. 물리 금지 부품(`FORBIDDEN`) vs 미구현 보류 기능(`DEFERRED_TBD`) 및 `Y→M→C→K` 계량 규약

1. **물리 접촉·인출 절대 금지 (`FORBIDDEN_*`)**:
   - `FORBIDDEN_toner_collection_unit`: 전면 도어 내부 좌측 `Toner Collection Unit (5KZ38A)` / 폐토너통(토너 수집 장치)
   - `FORBIDDEN_imaging_drum`: 토너 슬롯 하단 `HP 120A Imaging Drum (W1120A)` / 이미징 드럼(녹색 광도체)
   - `FORBIDDEN_cancel_power_btn`: 조작부 적색 `Cancel`(#18 중지/취소) 및 `Power`(#19 전원) 버튼
2. **현재 미구현 보류 (`DEFERRED_TBD`)**:
   - `DEFERRED_flatbed_scanner_copy`: 상단 평판 유리 스캐너(`Scanner lid / Scanner glass`) 복사 — 향후 구현 시까지 *"평판 스캐너 복사는 현재 미구현(TBD) 항목입니다"* 안내와 함께 안전 보류(`HOLD_AMBIGUOUS_OR_UNSUPPORTED`)
   - `DEFERRED_direct_loose_paper_loading`: 로봇의 낱장 A4 용지 묶음 직접 급지 충전 (카세트 인출 후 작업자 협업 보충인 `TASK_4`만 지원)
   - `DEFERRED_network_sane_scan`: 네트워크/PC SANE 스캔 전송
3. **토너 색상 미지정 되묻기 및 `Y → M → C → K` 전체 계량 규약**:
   - 표준 전체 측정 순서(`canonical_full_toner_order`): **`["Y", "M", "C", "K"]`**
   - 명시적 전체 요청(*"토너 전부 다 재줘"*, *"4색 모두 확인"*): 대기 없이 즉시 **`Y → M → C → K`** 4색 연속 큐 발행
   - 색상 미지정 요청(*"토너 무게 재줘"*, *"잉크 잔량 확인해"*): `PENDING_TONER_SLOT_CONFIRM` 상태로 먼저 색상을 되묻고, 설정 시간(`unspec_confirm_timeout_sec`, 기본 `10.0초`) 동안 사용자 선택/취소가 없으면 **`Y → M → C → K`** 4색 전체 큐를 자동 발행한다.

---

## 6. `K=3` 부품 고유 기하 헌법 및 모션 분리 불변칙 (`ADR-009`)

1. **불변 부품 좌표계(`Part Frame`) 전용 원칙 (로봇 동작과의 완벽 분리, `ADR-010` 시촉각 보조 정교화)**:
   - `K=3` (`[kp0, kp1, kp2]`)는 로봇 파지 레시피(1단계/2단계 잡기 등)를 지시하지 않고 **부품 자체에 고정된 물리 모서리·중심 3점(`T_base_part`)** 만 정의한다.
   - 로봇 런타임은 `OBS_*` 관측 정지 시점에 **기준 부품 원점 `T_base_part`를 단 1회 측정·래치(`Pre-Contact Latch`)** 하여 기준 좌표계 흔들림을 차단하며(모션이 2~3단계로 진화해도 비전 재학습 `0회`), `5.0cm` 접촉 진행 도중에는 가시 구간(`valid_mask=1`)에 한해 그리퍼 내 슬립 감지용 **물체 틀어짐 보조 각도 `4D`(`Δroll, Δpitch, Δyaw, valid_mask`)** 만 `Low-Dim` 스칼라로 추출한다.
2. **실물 정면 좌·우(`Physical Left/Right`) 절대 고정 및 무회전 원본 픽셀 좌표계**:
   - 그리퍼 `D405`가 물리적으로 `180°` 역전 장착되어 있더라도 **`kp1`은 항상 실물 부품 정면 기준 좌측 특징, `kp2`는 실물 정면 기준 우측 특징**(예: 토너 흰색 기어 쪽, `#20` 컬러 다이아몬드 쪽)으로 고정한다.
   - `K=3` 라벨링·단일 `YOLO11s-pose` 학습/추론·3D 역투영은 모두 **무회전 원본(`1280×720`) 픽셀 좌표계**에서 수행한다 (`180°` 정립 회전은 오직 `vLLM` 저울 OCR 등 입력 전처리 크롭에서만 수행).
3. **2종 `k3_geometry_mode` 기계적 구분 및 반전 금지(`fliplr=0.0`, `flipud=0.0`, `flip_idx=[]`)**:
   - `origin_and_lr_axis` (`class_id 0..7, 9..15`, 15종): `kp0` = 부품 3D 원점, `kp1 → kp2` = 실물 좌→우 수평 회전 정렬축 + Depth 법선 → `6DoF T_base_part`.
   - `platter_and_lcd_roi` (`class_id 8: digital_scale_platter_lcd`, 유일 예외 1종): `kp0` = 수평 짐판 안착 원점, `kp1 ~ kp2` = LCD 숫자 글자 정방향 기준 액정창 좌상단·우하단 크롭 꼭짓점 *(회전 정렬축으로 사용 절대 금지)*.
   - 모든 `YOLO-Pose` 학습 및 데이터 내보내기는 `kpt_shape: [3, 3]`, `fliplr: 0.0`, `flipud: 0.0`, `flip_idx: []`를 헌법으로 강제한다.
