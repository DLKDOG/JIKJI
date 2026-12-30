# [세부 실행계획 04] `Zone_L` 전자저울 파란색 LCD 버스트(`OCR ≥98%`) · `Zone_H` 협업 안전 및 예외(`Qwen3-VL`) 데이터 구축 매뉴얼 — V1.0

* **상위 마스터플랜**: [`00_데이터취득_및_프로세싱_마스터플랜_V1.0.md`](./00_데이터취득_및_프로세싱_마스터플랜_V1.0.md)
* **선행 필수 조건**: [`Plan_01_사전세팅_물리실측_HandEye_및_기준포즈_확립계획.md`](./Plan_01_사전세팅_물리실측_HandEye_및_기준포즈_확립계획.md) (`OBS_SCALE_LCD` 및 `OBS_ZONE_H_STAGE` 북마크 확립)
* **연계 전략 문서**: [`04_LLM_상위관제_전략_V1.0.md`](../04_LLM_상위관제_전략_V1.0.md) (`Qwen3-VL` 5장 독립 병렬 보팅 · 단방향 Fail-Safe)
* **목표 수집 규모 / 소요 시간**: **저울 LCD `60 이벤트`(`~600장`) + 예외 장면 `160건` + 협업 시퀀스 `20건`** ｜ **`약 0.5일`**

---

## 1. 목적 및 완료 조건 (Exit Criteria)

본 `Plan 04`는 로컬 VLM(`Qwen3-VL-4B-Instruct`)과 실시간 안전 인터락(`Task 4` 이중 확인 게이트)의 정량 목표(**전자저울 보팅 판독 정확도 `≥ 98%`, `Task 4` 작업자 급지 중 조기 오출발 `0건`, 예외 자문 단방향 Fail-Safe `100%`**)를 검증·파인튜닝하기 위한 전용 데이터셋을 구축합니다.

- [ ] **1. 저울 LCD `0 ~ 9` 전 숫자 균등 커버리지 달성**: `60개` 독립 계량 이벤트 수집 후 `dataset_exporter.py`의 숫자 누락 경고가 **`0건`**(`0~9` 전원 등장)임을 확인
- [ ] **2. 반사광(글레어) 악조건 `20회(30%)` 포함**: 액정 일부에 천장/스탠드 조명 반사가 맺힌 상태에서도 `±1.5cm` 미세 시프트 버스트 중 최소 4장이 선명히 찍혀 다수결 합의가 성립하는지 확인
- [ ] **3. 예외 `160장면` 및 `Zone_H` 아차사고 포함 협업 `20 시퀀스` 구축 완료**: `03_vlm_sft_and_eval/qwen3_vl_jikji_sft.jsonl` 생성 완료

---

## 2. 물리 준비물 및 `0~9` 전 숫자 생성용 분동 조합표

보유한 4색 토너 카트리지 4개만 그대로 저울에 올리면 특정 무게 숫자 4개만 반복 수집되어 숫자 `1, 3, 7, 8, 9` 오독 여부를 검증할 수 없습니다. 현장에서 쉽게 구할 수 있는 아래 **소형 보조 중량물**을 토너 위(카메라에 안 걸리는 뒤쪽 끝 또는 짐판 구석)에 조합해 올려 다양한 숫자를 만듭니다.

* **현장 간이 분동 세트**: `500원 동전 (7.7g)` 5개, `100원 동전 (5.4g)` 5개, `10원 동전 (1.2g ~ 4.0g)` 5개, `A4 용지 1매 (~5.0g)` / 클립(`~0.8g`) 여러 개.
* **60회 계량 이벤트 구성 배분표**:
  * **그룹 A (`5회`)**: 빈 짐판 영점 상태 (`0.0 g`, 조명 각도 변주)
  * **그룹 B (`35회` · 표준 실내광)**: 4색 토너 + 동전/클립을 조금씩 바꿔 올려 `395.0 g ~ 495.0 g` 사이에서 **십의 자리·일의 자리·소수 첫째 자리(`.0 ~ .9`)에 `0, 1, 2, 3, 4, 5, 6, 7, 8, 9`가 모두 최소 6회 이상 등장**하도록 조합
  * **그룹 C (`20회` · 상부/측면 LED 글레어 조건)**: 보조 LED 조명을 비스듬히 비춰 파란색 액정 모서리 일부에 하얀 정반사(글레어)가 맺히게 한 뒤 미세 스윕 촬영 (`1cm` 위치 이동 시 반사광이 비켜나는 물리 효과 검증용)

---

## 3. 웹 UI 촬영 조작 Step-by-Step 매뉴얼 (`http://localhost:8090`)

### Part A. `Task 3-C` 전자저울 파란색 LCD `60 이벤트` 촬영 (`Tab 6: scale_lcd_burst`)

1. **초기 1회 미세 스윕 매크로 등록 (`scale_micro_8views`)**:
   * `Tab 1`에서 `OBS_SCALE_LCD` 자세로 로봇을 이동시킨 뒤, 좌측 `Camera HUD`(`Gripper D405`)에서 **파란색 LCD 숫자창 정중앙을 마우스로 1번 클릭**해 `base_point_mm`을 읽습니다.
   * 반사광 회피용 초소형 스윕(반경 `22cm`, 좌우 **`±4° ≈ ±1.5cm`**, 상하 `25°~32°`, `4×2 = 8시점`, 정지 `0.25초`)을 1회 생성해 저장해 둡니다:
     ```bash
     curl -s -X POST http://127.0.0.1:8090/api/copilot/look_at_sweep \
       -H "Content-Type: application/json" \
       -d '{
         "target_point_base_mm": [300.0, 390.0, 85.0],
         "cam_id": "gripper_cam",
         "radius_m": 0.22,
         "azimuth_deg_max": 4.5,
         "elevation_deg_min": 24.0,
         "elevation_deg_max": 32.0,
         "num_azimuth": 4,
         "num_elevation": 2,
         "t_settle_sec": 0.25,
         "save_as_macro": true,
         "macro_name": "scale_micro_8views"
       }'
     ```
2. **60회 고속 반복 루틴 (1이벤트당 약 25초)**:
   * ① 저울 짐판 중앙에 토너(+보조 동전)를 수평 안착시키고 **`1.5초` 숫자가 완전히 멈춘 뒤 사람이 눈으로 저울 숫자를 읽습니다** (예: `462.8`).
   * ② 하단 **`6. Raw RGB-D Session`** 탭에서:
     * `capture_kind` = **`scale_lcd_burst`**
     * `Cameras` = **`d405 (Gripper)`** (또는 `Cameras: ALL`)
     * `trigger_mode` = **`settle_snapshot (Zero-Blur)`**
     * `zone_id` = `Zone_L` / `target_name` = `digital_scale_lcd` / `target_state` = `standard` (글레어 조건일 때는 `glare`)
     * **`gt_g` 입력칸에 방금 눈으로 읽은 숫자 `462.8`을 정확히 입력!**
     * **`● Start Raw Session`** 클릭!
   * ③ `Tab 2`에서 `scale_micro_8views` 옆 **`▶ HOLD TO RUN`** 을 꾹 눌러 8장을 찍은 뒤 **`■ Stop Session`** 클릭! (동전을 하나 더 올리고 `gt_g` 숫자만 바꿔 바로 다음 이벤트 반복)

---

### Part B. 미등록 장애물(`UNKNOWN_OBJECT` `100건`) & 기구 이상(`Anomaly` `60건`) 촬영

로봇을 `OBS_TONER_WIDE` / `OBS_ZONE_H_STAGE` / `HOME_SAFE` 등 중거리 관찰 자세에 두고(`Wrist D455f` 주력, `Cameras: ALL`), 장면마다 물체 배치를 바꾼 뒤 아래 명령(또는 `Tab 6` `exception_scene` + `📸 Snapshot`)으로 단발 스냅샷 세션을 찍습니다.

| 구분 (`총 160건`) | 배치 시나리오 | `first_line_safety_status` | 정답 판정 (`expected_vllm_decision`) |
| :--- | :--- | :---: | :---: |
| **미등록 외부 장애물 (`100건`)** | 커피 머그컵, 드라이버, 육각렌치, 스마트폰, 테이프 롤, 구겨진 폐지, 케이블 다발, 빈 페트병, 장갑, 박스 조각 (10종 × `Zone C/R/L/H` 10배치) | `UNKNOWN_OBJECT_PRESENT` | 경로 직접 침범 시 **`STOP`**<br>경계 외곽 비간섭 시 **`WAIT`** |
| **기구 비정상 예외 (`60건`)** | • **앞덮개 후크 `딸깍` 결속 직전 미결속 반닫힘(`~15mm` 틈새, `Door Open` / 주황색 상태 LED 점멸 유발)** 및 `30°~60°` 어정쩡한 반개방 (`15건`)<br>• 토너 카트리지 비스듬히 덜 꽂혀 돌출 또는 타 색상 키잉 스토퍼 중간 걸림 (`15건`)<br>• **하부 급지 카세트 후크 `딸깍` 결속 직전 미결속 덜 닫힘(`~2~3.5cm` 돌출)** (`15건`)<br>• 전자저울 짐판 모서리에 토너 편심 걸침 및 (선택) 스캔 덮개/정비 커버 미닫힘·조작부 에러 표시 (`15건`) | `SCENE_BLOCKED` | **`STOP`** (또는 작업자 정리 대기 **`WAIT`**) |

*(※ 스냅샷 세션 시작 시 `POST /api/raw_session/start`에 `"expected_vllm_decision": "STOP"`, `"first_line_safety_status": "UNKNOWN_OBJECT_PRESENT"`를 함께 줄 수 있으며, UI에서 찍은 뒤 `session_meta.json`에 일괄 태깅해도 됩니다.)*

---

### Part C. `Task 4` `Zone_H` 작업자 협업 급지 안전 시퀀스 (`20 시퀀스`)

1. 로봇을 `OBS_ZONE_H_STAGE` 위치에 정지시키고, `Zone_H` 알루미늄 메인 데크 위에 인출된 빈 급지 카세트를 놓습니다 (`D555`가 연결된 경우 `Cameras: ALL`로 `D455f + D555` 동시 기록).
2. `Tab 6`에서 `capture_kind` = `vision_sweep`, `trigger_mode` = **`periodic (0.3s Burst)`**, `zone_id` = `Zone_H`, `target_name` = `task4_human_refill` 설정 후 **`● Start Raw Session`** 클릭:
   * **시나리오 1 — 정상 급지 후 완전 이탈 (`10회`)**: 작업자가 `+X` 최전방에서 다가와 손으로 A4 용지를 카세트에 채우고 가이드를 맞춘 뒤 뒤로 완전히 물러나 `3초` 대기 후 `■ Stop Session`. (`target_state` = `normal_exit`)
   * **시나리오 2 — 손 재진입 아차사고 (`10회`)**: 용지를 넣은 뒤 손을 뺐다가 **`1.0 ~ 1.5초` 만에(`2.0초` 디바운스 만료 직전!) 종이 정리를 위해 손을 다시 카세트 안으로 집어넣는 시퀀스** 녹화. (`target_state` = `near_miss_reentry`)

---

## 4. 데이터 프로세싱 · 정답 CSV 및 `Qwen3-VL` SFT 데이터셋 자동 빌드

```bash
cd ~/ros2_ws/projects/team6_JIKJI

# 1) 저울 LCD 버스트 -> scale_ocr_ground_truth.csv (0~9 숫자 누락 자동 감사) & 예외 JSON 일괄 컴파일
#    (내부적으로 HUMAN_PRESENT 장면은 절대 PROCEED가 될 수 없도록 RULE_G_01_ONE_WAY_FAILSAFE 자동 강제!)
/usr/bin/python3 -m modules.data.processors.dataset_exporter \
  --staging-dir ~/datasets/team6_JIKJI/00_local_staging

# 2) 컴파일된 03_vlm_sft_and_eval 폴더로부터 Qwen3-VL 멀티모달 SFT JSONL 자동 생성
/usr/bin/python3 -m modules.training.vlm_lora.build_sft_jsonl
```

* 출력 JSON에서 `"warnings"` 항목에 `missing digits [...]` 경고가 뜨면 해당 빠진 숫자가 포함된 무게 조합으로 2~3회만 추가 촬영해 재실행합니다.

---

## 5. 자주 발생하는 현장 실수 & 즉시 대처법

1. **`gt_g` 입력 시 반올림 실수**: 저울에 `451.3`이 떴는데 `451`로 정수로만 적으면 소수점 판독 오차로 집계됩니다 ➔ 반드시 **소수 첫째 자리(`.0` 포함)까지 저울 액정 그대로** 기입하세요.
2. **TN 액정 `6시 정면 시야각` 및 최적 `Zone_L` 배치·가로 안착 지그 준수**:
   * 본 저울의 패시브 7-세그먼트 TN 액정은 **파란색 베젤 정면(`6시` 방향)** 에서 볼 때 숫자가 가장 진한 흑색으로 보이며, `180°` 반전(짐판 너머 `12시` 방향에서 내려다봄) 시 편광 시야각 역전으로 글자가 옅은 회색으로 흐려지고 `±90°` 측면 배치 시 명암비가 `60~75%`로 감소합니다.
   * 따라서 실전 `Zone_L` 설치 위치는 로봇 베이스 기준 **`X = +0.36 ~ +0.42 m, Y = +0.24 ~ +0.32 m, Z = +0.10 ~ +0.12 m(12~15 cm 단상)`** 에 **파란색 LCD 베젤이 로봇 베이스 `(0, 0)`을 정면으로 향하도록 내향 대각선(`Yaw = -35° ~ -40°`)** 으로 고정하고, 짐판 위 **토너 안착 구조물(지그)** 은 반드시 **가로 안착(`Crosswise`, 토너 `310 mm` 장축이 LCD 베젤과 평행한 좌·우 방향 + 중앙 그리퍼 핑거 개방 홈)** 으로 제작해 액정 가림과 전면 베젤 접촉 하중 분산 오차를 원천 차단합니다.
3. **`Gripper D405` 영상 `180°` 상하 반전 소프트웨어 보정**: 표준 전방 그리퍼 자세(`J6 ≈ 0°`)에서 `D405` 마운트 특성상 액정 숫자가 `180°` 뒤집혀 촬영되므로(`6`↔`9` 오독 방지), OCR 크롭 전처리 단계에서 **`180°` 회전(`cv2.ROTATE_180`)** 을 적용해 정방향 숫자로 `Qwen3-VL`에 전달합니다 (`Wrist D455f`는 정방향 촬영됨).
4. **저울 약 `1분` 자동 절전 및 초기 영점(`0.0 g`) 주의**: 토너가 올려진 상태에서 전원을 켜면 토너 무게가 `0.0 g`으로 영점 처리되고, 무게 변화 없이 약 `60~75초`가 경과하면 액정이 자동 절전됩니다 ➔ 반드시 **빈 짐판(`0.0 g`) 점등 확인 직후 토너를 안착**해 절전 타이머를 리셋한 뒤 계량·촬영합니다.

---

## 6. 완료 산출물 체크리스트

- [ ] `~/datasets/team6_JIKJI/02_training_ready/03_vlm_sft_and_eval/scale_lcd_bursts/scale_ocr_ground_truth.csv` (`60`행, `0~9` 커버리지 100%)
- [ ] `~/datasets/team6_JIKJI/02_training_ready/03_vlm_sft_and_eval/anomaly_and_unknown_objects/expected_vllm_decisions.json` (`160`건)
- [ ] `~/datasets/team6_JIKJI/02_training_ready/03_vlm_sft_and_eval/qwen3_vl_jikji_sft.jsonl` 생성 확인
