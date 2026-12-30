# [세부 실행계획 05] 7대 접촉 소형 두뇌 `Anchor Pose` 출발 `50Hz` 원격 미세 교시(`Teleop`) 및 `26~38D` 텐서 컴파일 매뉴얼 — V1.0

* **상위 마스터플랜**: [`00_데이터취득_및_프로세싱_마스터플랜_V1.0.md`](./00_데이터취득_및_프로세싱_마스터플랜_V1.0.md)
* **선행 필수 조건**: [`Plan_01_사전세팅_물리실측_HandEye_및_기준포즈_확립계획.md`](./Plan_01_사전세팅_물리실측_HandEye_및_기준포즈_확립계획.md) (툴 중량 등록 & `Anchor Pose` 확립 필수)
* **연계 소형 두뇌 명세**: [`03_모듈형_소형두뇌_학습_전략_V1.0.md`](../03_모듈형_소형두뇌_학습_전략_V1.0.md) · [`skill_specs.py`](../../../../modules/common/contracts/skill_specs.py)
* **목표 수집 규모 / 소요 시간**: **7대 소형 두뇌 합산 실기 `227 에피소드` (에피소드당 `3 ~ 6초`)** ｜ **`약 1.5 ~ 2일`**

---

## 1. 목적 및 완료 조건 (Exit Criteria)

큰 허공 이동(Macro)은 이미 사람이 짠 고정 시작동작이 담당하므로, 본 `Plan 05`에서는 **오직 접촉 직전 `5 ~ 15 cm` 구간(`Anchor Pose` 출발)의 세밀한 정렬·파지·삽입·클릭 동작만 짧고 깨끗하게 `50Hz`로 수집**하여 `LeRobot ACT` 기준 모방정책($\pi_{\text{IL}}$)과 `Isaac Lab Residual RL` 시드 데이터를 구축합니다.

- [ ] **1. 3대 시연 오염 `0%` 달성**: ① 조작 부품 위 임시 ArUco 마커 `0%`, ② `Freedrive`(사람 손 직접 접촉) `0%` (순수 원격 조종 외력만 기록), ③ 접촉 구간 등속 시간 왜곡 `0%` (원본 `50Hz` `dt=0.02s` 보존)
- [ ] **2. 초기 오프셋 복구 궤적 `30%` 포함**: 정중앙 출발 `70%` + 의도적으로 `±8~15mm, ±2~4°` 비껴간 위치에서 출발해 스스로 정렬하며 끼워 넣는 복구 시연 `30%` 확보
- [ ] **3. 7대 소형 두뇌 전종 `.npz` + `manifest.json` 컴파일 및 `train_act.py --strict-qc` 검증 통과**

---

## 2. 접촉 시연 전 필수 물리 세팅 (3분 점검)

1. **부품 위 임시 마커 완전 제거**: 토너 카트리지, 급지 카세트, 배지부, 빈 박스 위에 붙여 두었던 테스트용 ArUco 스티커가 있다면 **전부 떼어냅니다** (`D405` 화면에 마커가 찍히면 신경망이 마커만 보고 움직이는 치팅 발생).
2. **그리퍼 전류(`effort`) 수신 확인**: `rh_p12_rn_a` 드라이버가 구동되어 `/joint_states`에 `rh_r1`의 `position`과 `effort`(`mA`)가 정상 발행 중인지 확인합니다.
3. **적재별 툴 중량 확인**: 빈 손(`1-A`, `2-C`, `3-B`), 토너 파지 상태(`3-D`), 용지 적재 카세트 파지 상태(`4-B`)에 맞춰 제어기 중력보상 하중이 현저히 어긋나지 않는지 우측 `Ext Force` 게이지(정지 허공 상태 `< 1.5 N`)로 확인합니다.

---

## 3. 웹 UI `50Hz` 원격 미세 교시(`Teleop`) 표준 조작 루틴 (`http://localhost:8090`)

> [!CAUTION]
> **`Freedrive: OFF` 절대 유지!**
> 시연 녹화 중 로봇 손목을 사람 손으로 직접 잡고 밀면 내장 토크 센서에 사람 손힘이 기록됩니다. 반드시 **키보드(`Shift + W/S/A/D/R/F/방향키`)**, **USB 게임패드(`L1 홀드 + 양쪽 아날로그 스틱`)**, 또는 화면 우측 **`★ TOOL` 스텝/연속 버튼**으로만 원격 조종하세요!

### 1에피소드 촬영 5단계 SOP (에피소드당 총 ~30초 · 실제 녹화 길이 `3~6초`)

1. **[Step 1 — `Anchor Pose` 자동 배달]**:
   * 하단 `Tab 1 (Pose Bank)`에서 해당 소형 두뇌의 진입 `Anchor Pose`(예: `3-D` 토너 재장착이면 `OBS_TONER_CLOSE`) 칩의 `3D Ghost` 클릭 ➔ `HOLD TO EXECUTE GHOST`로 정확히 출발선(`5~15cm` 앞)에 갖다 놓습니다.
2. **[Step 2 — 30% 복구 에피소드일 경우 의도적 초기 오프셋 주입]**:
   * 10번 중 **7번(`70%`)은 그 자리 그대로 출발**합니다.
   * 나머지 **3번(`30%`)은 녹화를 누르기 전에** 우측 `Precision Step`(`5mm / 2°` 칩 선택, `★ TOOL` 탭)으로 좌/우/상/하 `1~2클릭 (±5~10mm)` 및 손목 `Yaw/Pitch ±2~4°`를 일부러 살짝 틀어놓습니다! *(이 복구 시연이 들어가야 실기에서 시작동작 오차가 나도 스스로 찾아 들어갑니다.)*
3. **[Step 3 — 저속 안전 기어 & 순응 제어 세팅]**:
   * 상단 기어를 **`G1 5%`** (초미세 조작) 또는 `G2 15%`로 맞춥니다.
   * 슬롯 삽입·버튼 클릭(`2-A, 2-C, 3-D, 4-B`) 시에는 우측 하단 **`Compliance: ON`**(유연 순응 제어)을 켜고 과부하 정지 `Stop@`를 **`25 N`**(`4-B` 중량 카세트는 **`40 N`**)으로 맞춥니다.
4. **[Step 4 — `Tab 6` `contact_50hz` 녹화 시작 & `3~6초` 조작]**:
   * 하단 **`6. Raw RGB-D Session`** 탭에서:
     * `capture_kind` = **`contact_50hz`** *(내부 `50Hz` 무왜곡 움직임·외력·그리퍼 전류 녹화와 `D405` 카메라 캡처가 동시에 켜짐!)*
     * `Cameras` = **`d405 (Gripper)`**, `trigger_mode` = **`periodic (0.3s Burst)`** (`1-A` Visuomotor 시에는 `D405` 근접 프레임이 함께 저장됨)
     * `target_name` = 아래 표의 소형 두뇌 이름(예: `subskill_3D_toner_insert`), `target_state` = 세부 조건(예: `slot_C_offset_left`) 기입 후 **`● Start Raw Session`** 클릭!
   * 지체 없이 원격 조종(`Shift + W` 전진 및 미세 정렬, `[ / ]` 그리퍼 개폐)으로 파지·삽입·클릭을 완수합니다 *(시작 전후 1~2초 멈칫거림은 `subskill_compiler`가 자동으로 깨끗이 잘라냅니다)*.
5. **[Step 5 — 녹화 종료 & 성공/부검 분류]**:
   * 목표 물리 상태 도달 즉시 **`■ Stop Session`** 클릭! ➔ 세션 폴더 안에 시간 왜곡이 전혀 없는 **`raw_contact_50hz.jsonl`** 과 `cameras/d405/` 영상이 자동 생성됩니다.
   * 만약 도중 레일에 심하게 걸려 실패했다면 지우지 말고 `target_state` 메모나 별도 `failure_autopsy/` 폴더로 옮겨 두어 추후 교사 코칭 부검 자료로 활용합니다.

---

## 4. 7대 접촉 소형 두뇌별 필수 조건 변주(Stratified Quota) 및 완료 확인표 (`총 227 에피소드`)

| 소형 두뇌 ID (`--subskill`) | 출발 `Anchor Pose` | 목표 수량 | 반드시 골고루 섞어야 할 물리 조건 변주 (`target_state` 기록) | 현장 성공 판정 기준 (`Sub-Verifier`) |
| :--- | :--- | :---: | :--- | :--- |
| **① `1-A`**<br>배지 용지 핀치 | `OBS_OUTPUT_OBLIQUE` | **`40회`** | • 배지 적재량 `5매 / 20매 / 40매` × 돌출 길이 변주 (`30회`)<br>• 바닥 완전 밀착 시 실리콘 패드로 살짝 눌러 당겨 들뜨게 한 뒤 집기 (`PaperEdgeAssist` 연계 `10회`) | 그리퍼 전류 `≥ ~200mA` 파지 유지 & 배지부 밖 `+12cm` 완전 인출 |
| **② `1-C`**<br>빈 박스 적층 | `OBS_EMPTY_BOX` | **`30회`** | • `Zone_R` 경사 박스 기존 적층량 **4구간 균등 분배**:<br>  `0매(빈 바닥)` / `15매` / `30매` / `45매` (각 `7~8회`, 좌우 `±10mm` 오프셋 30% 포함) | 박스 테두리 걸림(`\|Fx\| < 5N`) 없이 적층 상면 위 안착 개방 후 후퇴 |
| **③ `2-A`**<br>`ADF` 원고 투입 | `OBS_ADF_TOP` | **`30회`** | • 원고 매수 `1매(낱장) / 5매 / 15매` 각 `10회`<br>• 좌·우 가이드 중심 대비 `±8mm, Yaw ±3°` 오프셋 정렬 진입 30% 포함 | `ADF` 인입 롤러 끝단 접촉 저항(`2.5~6.5N`) 도달 & 원고 장착 유지 |
| **④ `2-C`**<br>`Copy` 버튼 클릭 | `OBS_CONTROL_PANEL`<br>*(핑거 `0mm` 닫힘)* | **`20회`** | • 버튼 정중앙 수직 타격 `12회`<br>• 중심 주변 `±4mm` 미세 오프셋 순응 클릭 `8회` | 버튼 택트 스위치 클릭 반력 피크(`3.5~8.0N`) 직후 즉시 법선 후퇴 |
| **⑤ `3-B`**<br>단일 팔 토너 인출 | `OBS_TONER_CLOSE`<br>*(커버 `90°` 개방)* | **`32회`** | • **4색 슬롯 균등 수집**: `K (8회)` / `C (8회)` / `M (8회)` / `Y (8회)`<br>• 중앙 손잡이(CoM) 수평(`Roll/Pitch 0°`) 파지 및 무비틀림 직선 후퇴 | 파지 후 중량 하중 증가 확인 & 레일 걸림 없이 베이 밖 완전 이탈 |
| **⑥ `3-D` ★**<br>`±5mm` 토너 재장착 | `OBS_TONER_CLOSE` | **`40회`** | • **4색 슬롯 각 `10회`**: 정중앙 수평 진입 `24회`<br>• **`±8~12mm, ±3~4°` 오프셋 재정렬 진입 및 입구 살짝 걸렸을 때 `TCP -Z`로 `1cm` 후퇴 후 재진입하는 복구 시연 `16회`** | 슬롯 끝단 `100%` 안착 클릭 도달 & 측면 단차 `≤ 1.5mm` |
| **⑦ `4-B` ★**<br>중량 카세트 재장착 | `OBS_INPUT_SLOT` | **`35회`** | • 카세트 용지 하중 **3구간 균등 분배**:<br>  `경량 ~20매(0.5kg)` / `중량 ~80매(0.68kg)` / `만충 ~150매(0.85kg)` (좌우 비틀림 `τ_yaw` 억제 끝단 결속) | 하부 전면 베젤 단차 `≤ 1.0mm` 완전 밀착 & 복합기 `Ready` 표시 |

---

## 5. 데이터 프로세싱 · `26~38D` 전용 텐서 컴파일 및 `ACT` 학습 연동 검증

세션이 모이면 `subskill_compiler.py`를 실행해 앞뒤 대기시간을 자르고 각 소형 두뇌 규격([`skill_specs.py`](../../../../modules/common/contracts/skill_specs.py))에 정확히 일치하는 `.npz` 텐서(`seam_delta_6d`, `Z_stack`, `D455f` 충돌구체 여유거리 `d_clear`, `jam_flag`, `224×224×4` RGB-D 포함)로 컴파일합니다.

```bash
cd ~/ros2_ws/projects/team6_JIKJI

# [예시 1] 소형 두뇌 3-D (38차원 Low-Dim 접촉 관측 + 8차원 행동) 에피소드 컴파일
/usr/bin/python3 -m modules.data.processors.subskill_compiler \
  --subskill 3-D \
  --raw-jsonl ~/datasets/team6_JIKJI/00_local_staging/<3D_세션폴더>/raw_contact_50hz.jsonl

# [예시 2] 소형 두뇌 1-A (16차원 고유감각 + 224x224x4 D405 RGB-D Visuomotor) 에피소드 컴파일
/usr/bin/python3 -m modules.data.processors.subskill_compiler \
  --subskill 1-A \
  --raw-jsonl ~/datasets/team6_JIKJI/00_local_staging/<1A_세션폴더>/raw_contact_50hz.jsonl \
  --d405-dir ~/datasets/team6_JIKJI/00_local_staging/<1A_세션폴더>/cameras/d405

# [검증] ACT 학습기가 컴파일된 데이터셋과 매니페스트를 경고 0건(--strict-qc)으로 즉시 읽는지 확인!
/usr/bin/python3 -m modules.training.imitation_act.train_act --subskill 3-D --strict-qc
/usr/bin/python3 -m modules.training.imitation_act.train_act --subskill 1-A --strict-qc
```

---

## 6. 자주 발생하는 현장 실수 & 즉시 대처법

1. **`3-D` 토너 삽입 시 레일 입구에 걸려 `Stop@ 25N`이 작동했을 때**: 억지로 밀지 말고 상단 `Reset Fault` 클릭 후 `★ TOOL` **`-Z (Back)`으로 `10mm` 후퇴**해 각도를 `1~2°` 고쳐 다시 넣으세요 *(월드 `+Z` 위로 들어 올리면 상단 레일이 파손될 수 있으므로 반드시 `TOOL -Z` 후진 사용!)*.
2. **에피소드 녹화 시간이 `15초` 이상 너무 길어질 때**: 조종이 익숙해지도록 녹화 전 1~2회 빈 연습을 해본 뒤 `3~6초` 내에 끊어 찍으면 `ACT` Action Chunk(`K=15~25`) 학습 수렴 속도가 훨씬 빨라집니다.

---

## 7. 완료 산출물 체크리스트

- [ ] `~/datasets/team6_JIKJI/02_training_ready/04_robot_micro_lerobot/subskill_*/` 7개 폴더 전체에 `episode_*.npz` 및 `manifest.json` 생성 완료
- [ ] 7개 소형 두뇌 모두 `train_act.py --subskill <ID>` 데이터셋 로드 점검 통과
