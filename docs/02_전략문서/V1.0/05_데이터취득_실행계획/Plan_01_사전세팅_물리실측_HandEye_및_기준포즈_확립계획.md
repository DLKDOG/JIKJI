# [세부 실행계획 01] 사전 하드웨어 구동 · 물리 실측 · 다중 포즈(`AX=XB`) `Hand-Eye` 및 12대 기준 포즈 확립 매뉴얼 — V1.0

* **상위 마스터플랜**: [`00_데이터취득_및_프로세싱_마스터플랜_V1.0.md`](./00_데이터취득_및_프로세싱_마스터플랜_V1.0.md)
* **연계 기준 문서**: [`05_워크셀_하드웨어_네트워크_및_카메라연결_규약_V1.0.md`](../../../00_폴더구조_및_코드아키텍처/V1.0/05_워크셀_하드웨어_네트워크_및_카메라연결_규약_V1.0.md) · [`02_로봇동작_연계비전_전략_V1.0.md`](../02_로봇동작_연계비전_전략_V1.0.md)
* **예상 소요 시간**: **`0.5 ~ 1일` (모든 촬영 및 접촉 시연 진입 전 최우선 필수 완료 관문)**

---

## 1. 목적 및 완료 조건 (Exit Criteria)

본 `Plan 01`을 건너뛰고 촬영을 시작하면 ① 다각도 3D 키포인트 자동 투영 좌표가 `5~15mm` 어긋나고, ② `E0509` 외력 센서(`F_ext`)에 그리퍼 자체 무게 오차가 섞여 `50Hz` 접촉 데이터가 오염됩니다. 아래 5개 체크박스가 모두 완료되어야 `Plan 02 ~ 05`로 넘어갑니다.

- [ ] **1. 통신·버스 정상화**: 유선 제어망(`110.120.1.52`, `ttl=64`, `< 1ms`) 및 `D405`/`D455f` 독립 USB 3.2 버스(`5000M+`) 확인 완료
- [ ] **2. 부품 중량·툴 하중 등록**: 빈 그리퍼+듀얼카메라 실측 총중량(`kg`), 4색 토너 완충/현재 무게(`g`), 급지 카세트 적재별 무게(`g`) 기록 및 로봇 제어기 적용 완료
- [ ] **3. 듀얼 카메라 `AX=XB Hand-Eye` 보정**: `D405`(근접 12~24 Pose) 및 `D455f`(중거리 12~24 Pose) 다중 자세 보정 잔류 오차 **`≤ 2.0 mm / ≤ 0.8°`** 달성 (`config/calib_real.yaml` 반영)
- [ ] **4. 12대 기준 포즈(`OBS_*` / `Anchor`) 확정**: `RoboPendant V1.4` 북마크 저장 후 `obs_anchor_poses_v1.yaml` 익스포트 완료
- [ ] **5. 복합기 4대 기구 저항력(`N`) 실측**: 전면 커버 래치·토너 슬롯 마찰·하부 카세트 클릭·`Copy` 버튼 작동력 `50Hz` 추출 완료

---

## 2. 물리 준비물 및 워크셀 배치 규격

1. **측정 도구**: `Zone_L` 디지털 전자저울(`0.1g` 단위, 영점 확인), 버니어 캘리퍼스(`0.1mm`), 수평계.
2. **캘리브레이션 마커**: 평평한 경질 아크릴/알루미늄 판에 인쇄·부착한 **`ArUco DICT_4X4_50 ID=7` 정사각형 마커** (한 변 실측 길이 `50.0 mm` 캘리퍼스 검수본 — 구겨진 종이 금지).
3. **워크셀 5대 Zone 물리 고정 확인**:
   * `Zone_C` (`컬러 레이저 복합기` 우측 전방 상향 단상 `+10~15cm`, 전면이 `+Y` 메인 데크를 향하도록 `90°` 내향 고정)
   * `Zone_R` (우측 근접 보조 테이블 후방 `~12°` 경사 `A4 빈 박스`), `Zone_L` (좌측 라이저 단상 수평 전자저울, 로봇 베이스 내향 파란색 LCD), `Zone_H` (전방 중앙 알루미늄 메인 데크 카세트 거치 구역)
   * **`Zone_L` 디지털 전자저울 실측 최적 설치 위치 및 토너 안착 구조물(지그) 설계 규격 (9세션 다방위 실증 확정)**:
     * **최적 설치 좌표 (두산 E0509 베이스 원점 `(0, 0, 0)` 기준)**: 수평 **`X = +0.36 ~ +0.42 m`, `Y = +0.24 ~ +0.32 m`** (좌측 전방 `35°~40°`, 베이스 직선거리 `45 ~ 48 cm` — `Zone_C`·`Zone_H` 간섭 `0%` 및 `D455f` 최소 깊이 `38 cm` 이상 확보), 짐판 상면 높이 **`Z = +0.10 ~ +0.12 m`** (작업대 상판 `-0.025 m` 위 `12 ~ 15 cm` 단상), 회전각 **`Yaw = -35° ~ -40°`** (파란색 LCD 베젤이 로봇 베이스 `(0, 0)`을 정면으로 바라보도록 내향 배치 ➔ 로봇 `J1`만 `+35°~+40°` 회전 시 패시브 TN 액정의 **`6시 정면 시야각`** 에 정확히 일치해 최고 명암비 흑색 숫자가 확보되며 천장 조명 정반사도 회피됨; `180°` 역방향 배치는 액정 편광 흐려짐으로 금지).
     * **토너 안착 구조물(지그/크래들) 3대 설계 기준**: ① **가로 안착(`Crosswise`, 토너 `310 mm` 장축이 LCD 베젤과 평행한 좌·우 방향)** 으로 지지해 양 끝 손잡이가 좌·우 허공으로 빠져나가게 설계(세로 안착 시 전면 베젤 접촉 하중 분산 오차 및 액정 그림자 원천 차단), ② 중앙 몸통(`kp0`) 파지·해제를 위해 **중앙 앞·뒤 벽을 낮게 비운 U자형 그리퍼 핑거 개방 홈** + 좌·우 몸통 V-가이드 적용, ③ **유색 현상 롤러·금속판 상향(`+Z`) 정방향** 안착 유도.
   * 바닥 기준 위치(`x≈0.36m, y≈-0.06m`)에 움직이지 않도록 `REF_ARUCO_BASE` 마커 영구 부착.

---

## 3. 사전 구동 체크 (터미널 실행 명령어 Step-by-Step)

### 3.1 네트워크 · USB 3.2 버스 · 카메라 시리얼 점검
```bash
# 1) 유선 제어 전용망(enP7s7) -> 두산 E0509(110.120.1.52) 직결 응답 및 Wi-Fi 동시 유지 확인
ping -c 2 -I enP7s7 110.120.1.52   # 반드시 ttl=64 및 time < 1.0 ms 확인!
ping -c 2 8.8.8.8

# 2) D405와 D455f가 서로 다른 USB 3.2 루트 Bus에 5000M(SuperSpeed) 이상으로 잡혔는지 확인 (480M 금지!)
lsusb -t
rs-enumerate-devices -s            # D405 / D455f 시리얼 번호 메모
```

### 3.2 두산 E0509 제어기 드라이버 기동 — `RViz` GUI 실행 OFF (`터미널 1`)
* 데이터 수집 및 `Hand-Eye` 보정 시에는 `RoboPendant (:8090)` 웹 3D 뷰어를 사용하므로 불필요한 **`RViz2` 창이 뜨지 않도록 반드시 `gui:=false` 옵션을 지정**합니다.
* **주의 (카메라 USB 점유 충돌 방지)**: `RoboPendant AI V1.4 (:8090)`는 `1280×720 @ 30fps` 무손실 캡처 및 하드웨어 노출·화이트밸런스 광학 잠금(`optical_lock`)을 위해 `pyrealsense2` USB 3.2로 `D405`·`D455f`를 직접 구동합니다. 따라서 **데이터 수집 중에는 `realsense2_camera` ROS 2 노드를 별도로 실행하지 않습니다.**

```bash
# [터미널 1] 두산 E0509 제어기 드라이버 단독 기동 (단 1대의 PC에서만 실행 · RViz GUI OFF!)
export ROS_DOMAIN_ID=66
source /opt/ros/jazzy/setup.bash
source ~/ros2_ws/install/setup.bash

ros2 launch dsr_bringup2 dsr_bringup2_rviz.launch.py \
  mode:=real host:=110.120.1.52 port:=12345 model:=e0509 name:=dsr01 gui:=false
```

### 3.3 `RoboPendant AI V1.4 (:8090)` & `JIKJI 데이터 획득 콘솔 (:8091)` 기동 (`터미널 2 ~ 3`)
```bash
# [터미널 2] RoboPendant (:8090) — 로봇 제어 + D405/D455f USB 3.2 직결 (터미널 1과 동일한 ROS_DOMAIN_ID=66 필수!)
export ROS_DOMAIN_ID=66
source /opt/ros/jazzy/setup.bash
source ~/ros2_ws/install/setup.bash
export JIKJI_DATA_ROOT="$HOME/datasets/team6_JIKJI"

bash ~/ros2_ws/projects/robo_pendant/scripts/run_pendant.sh --robot doosan_e0509 --port 8090
```
```bash
# [터미널 3] JIKJI Data Collection Console (:8091) — 샷 리스트 · clean_vision 정제 · K=3 3D 자동 라벨링 (모터 권한 0%)
cd ~/ros2_ws/projects/team6_JIKJI
export JIKJI_DATA_ROOT="$HOME/datasets/team6_JIKJI"

bash scripts/run_data_console.sh
```
* 브라우저 탭 1에서 **`http://localhost:8090`** 접속 ➔ 상단 로봇 상태 `STANDBY` 및 좌측 `Camera HUD` 상단에 초록 글씨 **`[LIVE USB 3.2 RGB-D | 1280x720]`** 가 `Gripper D405`와 `Wrist D455f` 모두 정상 표시되는지 확인합니다.
* 브라우저 탭 2에서 **`http://localhost:8091`** 접속 ➔ 우측 상단 배지가 **`RoboPendant(:8090): 온라인`** 으로 연결되는지 확인합니다.

> [!NOTE]
> **참고 — 추후 본 과제 ROS 2 자율 런타임 단독 구동 시 (`RoboPendant :8090` 미사용 시에만 실행)**
> `:8090`을 종료하고 ROS 2 토픽(`/camera/d405/...`, `/camera/d455f/...`)으로 카메라를 공급할 때만 아래 `realsense2_camera` 노드를 기동합니다 (`1280x720x30` 해상도 통일, 시리얼 번호 앞 `_` 부착):
> ```bash
> export ROS_DOMAIN_ID=66
> source /opt/ros/jazzy/setup.bash
> source ~/ros2_ws/install/setup.bash
>
> # 그리퍼 D405 (정렬 Depth ON)
> ros2 launch realsense2_camera rs_launch.py \
>   camera_namespace:=camera camera_name:=d405 serial_no:=_<D405_시리얼> \
>   rgb_camera.color_profile:=1280x720x30 depth_module.depth_profile:=1280x720x30 \
>   align_depth.enable:=true
>
> # 손목 D455f (실내 750nm 필터 대응 Emitter 상시 ON)
> ros2 launch realsense2_camera rs_launch.py \
>   camera_namespace:=camera camera_name:=d455f serial_no:=_<D455F_시리얼> \
>   rgb_camera.color_profile:=1280x720x30 depth_module.depth_profile:=848x480x30 \
>   align_depth.enable:=true depth_module.emitter_enabled:=1
> ```

---

## 4. 웹 UI 조작 Step-by-Step 매뉴얼

### Step 4.1 부품 실측 중량 계측 & 4-Point TCP / Payload 등록
1. **전자저울 실측 기록**:
   * `K / C / M / Y` 4색 토너 카트리지를 `Zone_L` 전자저울에 하나씩 올려 실측 무게(`g`)를 측정합니다.
   * 하단 급지 카세트를 빼서 **빈 상태(`0매`) / `50매` / `100매` / `150매`** 총중량(`g`)을 측정합니다.
   * 측정값을 `config/workcell_common.yaml`의 `tool_payload_profiles` 및 `toner_inventory_policy.reference_weights_g`에 기록합니다.
2. **4-Point TCP 및 빈 툴 하중(`~0.86kg`) 적용 (`Tab 5: Calibration`)**:
   * 테이블 위에 뾰족한 기준 핀(볼펜 끝 등 고정점)을 세우고 `G1 5%` 기어로 그리퍼 실리콘 패드 끝단 정중앙을 기준 핀 끝에 맞춥니다.
   * 하단 **`5. Calibration (AX=XB & 4-Pt TCP)`** 탭에서 손목 기울기를 `20°` 이상씩 서로 다른 4가지 방향(전·후·좌·우 기울임)으로 바꿔가며 같은 핀 끝을 찌를 때마다 **`4-Pt TCP: +Sample`** 클릭 (`4/4` 이상 수집).
   * `Payload(kg)` 칸에 실측 빈 그리퍼+브래킷+카메라2대 총중량(예: `0.86`)을 입력하고 **`Solve & Apply TCP`** 클릭 ➔ `RMS Residual <= 1.5 mm` 확인!

---

### Step 4.2 듀얼 카메라 다중 포즈(`AX=XB`) `Hand-Eye` 정밀 보정 (`Tab 5`)
> [!IMPORTANT]
> **주의 — 단순 평행이동만 하면 `AX=XB` 회전축 해가 풀리지 않습니다!**
> 샘플을 찍을 때마다 반드시 그리퍼의 **Roll / Pitch / Yaw 손목 각도를 `±15° ~ 30°`씩 다양하게 비틀어** 마커가 화면 중앙·좌·우·상·하에 골고루 들어오게 찍어야 합니다.

1. **`Gripper D405` 보정 (거리 `18 ~ 32 cm` 구간, `12 ~ 16 Poses`)**:
   * 좌측 `Camera HUD` 드롭다운을 **`Gripper D405`** 로 선택합니다.
   * 테이블 바닥에 고정된 `50mm ArUco #7` 마커가 선명히 보이도록 로봇을 이동한 뒤 `0.5초` 정지 상태에서 하단 `Tab 5`의 **`AX=XB: +Pose`** 클릭 (`reproj <= 1.0 px` 확인).
   * 우측 `★ TOOL` 및 `BASE` 조깅으로 거리(`18cm ~ 32cm`)와 3축 기울기(`Roll/Pitch/Yaw ±15~25°`)를 바꿔가며 **총 `12 ~ 16개` 포즈**를 누적합니다.
   * **`Solve AX=XB`** 클릭 ➔ `RMS <= 0.8° / <= 2.0 mm` 확인! (계산된 OpenCV 광학축 기준 `T_link6_cam_optical` 4×4 행렬이 `artifacts/calibration/` YAML로 자동 저장되고 라이브 세션에 즉시 반영됩니다.)
2. **`Wrist D455f` 보정 (거리 `55 ~ 85 cm` 구간, `12 ~ 16 Poses`)**:
   * 좌측 `Camera HUD` 드롭다운을 **`Wrist D455f`** 로 전환하고 **`Reset HE`** 로 샘플 카운터를 비운 뒤, 거리 **`55 ~ 85 cm`** 높이에서 동일하게 다양한 손목 기울기로 `12 ~ 16개` 포즈를 찍고 **`Solve AX=XB`** 클릭!
3. **`config/calib_real.yaml` 반영**:
   * 생성된 두 카메라의 4×4 `T_link6_cam_optical` 행렬을 `team6_JIKJI/config/calib_real.yaml`의 `T_tool0_d405`, `T_tool0_d455f`에 복사해 고정합니다.

---

### Step 4.3 12대 표준 관찰·이음매 포즈(`OBS_*` / `Anchor Pose`) 티칭 (`Tab 1`)
우측 조깅 패드(`G2 15%` ➔ 근접 시 `G1 5%`)로 로봇을 아래 12개 위치로 차례대로 이동시켜 카메라 시야에 타겟이 정중앙으로 들어오는지 확인한 뒤, 하단 **`1. Pose Bank (link_6 + SE3)`** 탭에 정확한 이름을 넣고 **`Bookmark Current Pose`** 를 누릅니다.

| 번호 | 북마크 이름 (`poseNameInput` 정확히 입력) | 확인 카메라 및 거리 | 위치 선정 기준 |
| :---: | :--- | :---: | :--- |
| 1 | `HOME_SAFE` | 공통 | 모든 Zone 이동 시 간섭 없는 중앙 대기 자세 (`B=180°` 수직 하향) |
| 2 | `REF_ARUCO_BASE` | `D405` (`25cm`) | 바닥 고정 기준 마커가 `D405` 정중앙에 들어오는 일일 점검 자세 |
| 3 | `OBS_OUTPUT_OBLIQUE` | `D405` (`18cm`) | `Zone_C` 중앙 배지부 앞단 용지 들뜸 그림자가 잘 보이는 경사 시점 (`1-A` Anchor) |
| 4 | `OBS_EMPTY_BOX` | `D405` (`22cm`) | `Zone_R` 우측 경사 빈 박스 `+Y` 전면 개구부 정면 (`1-C` Anchor) |
| 5 | `OBS_ADF_TOP` | `D405` (`20cm`) | `Zone_C` 상단 `ADF` 투입 슬롯 롤러선과 좌·우 가이드 노출 (`2-A` Anchor) |
| 6 | `OBS_CONTROL_PANEL` | `D405` (`18cm`) | 전면 컨트롤 패널 `Copy` 버튼 수직 법선 정면 (`2-C` Anchor, 핑거 `0mm` 닫힘 간섭 확인) |
| 7 | `OBS_TONER_WIDE` | `D455f` (`60cm`) | 전면 커버 `90°` 개방 상태에서 4색 토너 베이 전체가 한눈에 들어오는 중거리 자세 |
| 8 | `OBS_TONER_CLOSE` | `D405` (`20cm`) | 열린 `90°` 커버와 손목 `D455f` 간섭 없이 토너 중앙 손잡이·슬롯이 보이는 자세 (`3-B/3-D` Anchor) |
| 9 | `OBS_SCALE_DROP` | `D405` (`20cm`) | `Zone_L` 전자저울 짐판 정중앙 수평 착지 직전 상공 자세 |
| 10 | `OBS_SCALE_LCD` | `D405` (`22cm`) | 토너 안착 후 `-X` 방향 파란색 백라이트 LCD 숫자창이 비가림으로 선명히 보이는 자세 |
| 11 | `OBS_INPUT_SLOT` | `D405` (`22cm`) | 카세트 분리 후 복합기 하부 빈 슬롯 레일 좌·우 입구가 보이는 낮은 자세 (`4-B` Anchor) |
| 12 | `OBS_ZONE_H_STAGE` | `D455f` (`65cm`) | `Zone_H` 메인 데크 위 인출된 카세트 내부 용지 유무와 주변이 한눈에 보이는 감시 자세 |

* 12개 모두 저장 후 같은 탭의 **`Export team6_JIKJI YAML`** 버튼 클릭 ➔ 생성된 파일을 `modules/robot_runtime/macro_motions/approved_motions/obs_anchor_poses_v1.yaml`로 복사합니다.

---

### Step 4.4 복합기 4대 기구 작동 저항력(`N`) 저속 실측 (`Tab 6: contact_50hz`)
1. 우측 패널에서 속도 기어를 **`G1 5%`**, `Stop@` 과부하 정지를 **`25 N`**, `Compliance: ON`으로 켭니다.
2. 하단 **`6. Raw RGB-D Session`** 탭에서 `capture_kind` = **`contact_50hz`**, `target_name` = 아래 기구명을 넣고 **`● Start Raw Session`** 클릭 ➔ `TOOL` 스텝/조깅으로 동작 1회 수행 ➔ **`■ Stop Session`** 클릭:
   * ① `front_cover_latch_open` (닫힌 전면 커버 상단 홈을 당겨 초기 래치가 풀리는 구간)
   * ② `toner_rail_slide` (토너 카트리지 수평 인출/삽입 마찰 및 끝단 클릭 구간)
   * ③ `lower_cassette_latch` (하부 카세트 끝단 밀어 넣어 결속되는 구간)
   * ④ `copy_button_press` (핑거를 닫고 `Copy` 버튼을 딸깍 눌렀다 떼는 구간)

---

## 5. 데이터 프로세싱 & 검수 명령어 (`team6_JIKJI`)

```bash
cd ~/ros2_ws/projects/team6_JIKJI

# 방금 녹화한 기구별 contact_50hz 세션에서 피크 클릭력·평균 마찰력·권장 안전 컷오프(N) YAML 자동 추출
/usr/bin/python3 -m modules.data.processors.contact_trimmer \
  --raw-jsonl ~/datasets/team6_JIKJI/00_local_staging/<세션폴더>/raw_contact_50hz.jsonl \
  --mechanism-name copy_button_press \
  --out-resistance-yaml ~/datasets/team6_JIKJI/01_drive_cache/03_공통_물리실측_및_HandEye/resistance_copy_button.yaml
```
* 추출된 `peak_force_n` 및 `recommended_cutoff_n`을 확인하여 `config/workcell_common.yaml`의 `subskill_force_limits_newton` 및 `modules/simulation/twin_calibration/apply_real_specs.py` 입력값으로 반영합니다.

---

## 6. 자주 발생하는 현장 실수 & 즉시 대처법

| 증상 | 원인 | 즉시 해결 방법 |
| :--- | :--- | :--- |
| `AX=XB` 샘플 클릭 시 `No ArUco marker detected` | 조명 반사 또는 `D405` 초근접 범위 이탈 | 마커를 무광 종이/판에 수평으로 놓고 `D405`는 `18~32cm`, `D455f`는 `55~85cm` 거리 유지 |
| `Wrist Singularity Locked (\|J5\| < 10°)` 경고로 조깅 멈춤 | 5번 손목 관절이 일자로 펴진 특이점 진입 | 우측 탭을 **`JOINT`** 로 바꿔 `J5`를 `15°` 이상 구부린 뒤 `★ TOOL` 탭으로 복귀 |
| `D455f` 영상은 나오는데 Depth가 시커멓게 비어 있음 | 실내 `750nm` 필터에서 `Emitter`가 꺼짐 | 터미널 3 런치 옵션 `depth_module.emitter_enabled:=1` 확인 또는 `Tab 6` 세션 시작 시 자동 활성화 확인 |

---

## 7. 완료 산출물 및 다음 단계(`Plan 02`) 인계 확인

* `config/calib_real.yaml` (`T_tool0_d405`, `T_tool0_d455f` 실측 갱신본)
* `modules/robot_runtime/macro_motions/approved_motions/obs_anchor_poses_v1.yaml` (12대 기준 포즈 실측본)
* `~/datasets/team6_JIKJI/01_drive_cache/03_공통_물리실측_및_HandEye/resistance_*.yaml` (기구 저항력 시트)
* 위 3종이 준비되었으면 즉시 **`세부 Plan 02` (단품 5종 다각도 자동 스윕 촬영)** 으로 진입합니다.
