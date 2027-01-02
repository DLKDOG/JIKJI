# [현장 운영 가이드 01] 토요일 현장 2차 핀포인트 보강 촬영(`Plan 06` · 20세션) 1페이지 Pre-Flight 체크리스트 & 원클릭 실행 SOP — V1.0

* **연계 콘솔 매뉴얼**: [`Guide_00_데이터수집보조콘솔_8091_사전준비_및_사용매뉴얼_V1.0.md`](./Guide_00_데이터수집보조콘솔_8091_사전준비_및_사용매뉴얼_V1.0.md)
* **연계 헌법 · 인계 명세**: [`C02_workcell_canonical_ontology_v1.md`](../../../09_결정기록_및_계약/contracts/C02_workcell_canonical_ontology_v1.md) · [`ADR-009`](../../../09_결정기록_및_계약/adr/ADR_009_20261230_K3부품기하헌법_단일YOLO11sPose통합_SAM3교사전환_및_로봇스윕일원화_확정.md) · [`Handoff_01_기초객체인식_실물데이터셋_인계명세_V1.0.md`](./Handoff_01_기초객체인식_실물데이터셋_인계명세_V1.0.md)
* **대상 기기 / 샷 플랜**: **`HP Color Laser MFP 179 series`** (`hp_color_laser_mfp_179`) · [`config/data_collection_plan.yaml`](../../../../config/data_collection_plan.yaml) (`Plan 06` 트랙 · 총 `20`세션 = 스윕 `17` + 저울 버스트 `3`)

---

## 1. 현장 도착 직후 필수 「3대 Pre-Flight 체크리스트」 (촬영 시작 전 2분 점검 ★)

- [ ] **① 듀얼 카메라 해상도 `1280×720 @ 30fps` 일치 확인 ([`config/modes/real.yaml`](../../../../config/modes/real.yaml) 기준)**
  * 그리퍼 **`D405`** 와 손목 **`D455f`** 모두 **`1280×720 @ 30fps` + `align_depth=true`** 상태인지 `RoboPendant (:8090)` 상단 카메라 상태바에서 확인합니다(`848×480` 구형 프로파일 사용 금지 — `K=3` 무회전 원본 `1280×720` 좌표계 정합 필수).
- [ ] **② 손목 `D455f`(`750nm` IR-Pass) 적외선 `Emitter 상시 ON` 및 광학 잠금(`optical_lock_applied: true`) 확인**
  * 실내 조명에서 `750nm` 필터가 장착된 `D455f`의 깊이 결손을 막기 위해 **`emitter_enabled=1`(상시 ON)** 을 유지하고, `:8091` Tab 1에서 **`[▶ :8090 세션 준비]`** 를 먼저 눌러 수동 화이트밸런스(`4700K`)와 노출 상한이 잠긴 것(`광학잠금: ON`)을 확인한 뒤 스윕합니다.
- [ ] **③ 조작 대상 부품 위 임시 `ArUco` 마커 부착 절대 금지 (`REF_ARUCO_BASE` 1-Pose 점검만 수행)**
  * 복합기 본체·카세트·토너·저울 등 촬영 대상 물체 위에는 어떠한 임시 마커도 붙이지 않습니다. 카메라 외부 파라미터(`T_link6_cam_optical`) 이상 유무 확인은 작업대 바닥 고정 기준 마커(**`REF_ARUCO_BASE`, `ID=7`, `50mm`**) **1-Pose Hand-Eye 점검**만으로 끝냅니다.

---

## 2. 터미널 3개 기동 명령 (설정 지연 `0초`)

```bash
# [터미널 1] 두산 E0509 로봇 드라이버 (RViz GUI OFF)
export ROS_DOMAIN_ID=66
source /opt/ros/jazzy/setup.bash && source ~/ros2_ws/install/setup.bash
ros2 launch dsr_bringup2 dsr_bringup2_rviz.launch.py \
  mode:=real host:=110.120.1.52 port:=12345 model:=e0509 name:=dsr01 gui:=false

# [터미널 2] 주 로봇 콕핏 RoboPendant (:8090)
export ROS_DOMAIN_ID=66
source /opt/ros/jazzy/setup.bash && source ~/ros2_ws/install/setup.bash
export JIKJI_DATA_ROOT="$HOME/datasets/team6_JIKJI"
bash ~/ros2_ws/projects/robo_pendant/scripts/run_pendant.sh --robot doosan_e0509 --port 8090

# [터미널 3] 데이터 감독 콘솔 (:8091 — Plan 06 원클릭 연동 & 기존 84세션 라벨 자동 보호)
cd ~/ros2_ws/projects/team6_JIKJI
export JIKJI_DATA_ROOT="$HOME/datasets/team6_JIKJI"
bash scripts/run_data_console.sh
```

---

## 3. `:8091` Tab 1 **`Plan 06`** 원클릭 촬영 순서표 (총 `20`세션 = 스윕 `17` + 저울 버스트 `3`)

브라우저에서 `http://127.0.0.1:8091` 접속 ➔ **Tab 1 트랙 필터에서 `Plan 06 (2차 핀포인트 보강 · 20세션)` 선택** 후 위에서 아래 순서대로 세팅하고 우측 **`[▶ :8090 세션 준비]`** 클릭 ➔ `:8090`에서 스윕 실행(`▶ HOLD TO RUN`) ➔ **`:8091` 상단 `[■ :8090 세션 종료]`** 만 반복합니다.

| 순서 | 항목 ID | Zone / 종류 | `target_name` (`class_id`) | 현장 물리 세팅 핵심 포인트 | 목표 수량 |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **1** | `P06_TRAY_C_DOCKED` | `Zone_C` / `vision_sweep` | `input_tray_handle` (`13`) | 본체 하단 **완전 결속(정상 닫힘)** 상태에서 카세트 전면 손잡이 다각도 스윕 | **`2`** |
| **2** | `P06_TRAY_C_SEMI_EMPTY` | `Zone_C` / `vision_sweep` | `input_tray_handle` (`13`) | 카세트 **`5~8cm` 반개방** · 내부 **빈 흰색 격자 리브 바닥(`0매`)** 노출 스윕 | **`1`** |
| **3** | `P06_TRAY_C_SEMI_LOADED` | `Zone_C` / `vision_sweep` | `input_tray_handle` (`13`) | 동일 **`5~8cm` 반개방** · 내부 **백색 `A4` 용지 적재** 대조 스윕 | **`1`** |
| **4** | `P06_TRAY_H_EMPTY` | `Zone_H` / `vision_sweep` | `input_tray_handle` (`13`) | `Task 4` 메인 데크 협업 급지 정위치 거치 · **용지 `0매` 빈 카세트** | **`1`** |
| **5** | `P06_TRAY_H_LOADED` | `Zone_H` / `vision_sweep` | `input_tray_handle` (`13`) | `Task 4` 메인 데크 협업 급지 정위치 거치 · **`A4 50~100매` 보충 완료** | **`1`** |
| **6** | `P06_COPY_BTN_ON` | `Zone_C` / `vision_sweep` | `copy_button` (`11`) | **전원 ON 점등** · 우측 끝 **`#20 Start` 흑백/컬러 다이아몬드 버튼 쌍** `15~25cm` 정면+`±20°` | **`2`** |
| **7** | `P06_SCALE_SWEEP_DIGIT6` | `Zone_L` / `vision_sweep` | `digital_scale_platter_lcd` (`8`) | 실전 `Zone_L` 라이저 위 · **숫자 `'6'` 포함 중량** 스윕(은색 짐판 `kp0` + 파란 LCD `kp1~2` 동시 노출) | **`2`** |
| **8** | `P06_SCALE_BURST_DIGIT6` | `Zone_L` / `scale_lcd_burst` | `digital_scale_platter_lcd` (`8`) | 토너+소품/분동으로 **`426.x g`, `461.x g`, `68.x g` 등 숫자 `'6'` 포함 서로 다른 중량 3회** *(★ `:8091` `저울 gt_g` 입력란에 소수 첫째 자리까지 필수 기입!)* | **`3`** |
| **9** | `P06_ANOM_COVER_AJAR` | `Zone_C` / `exception_scene` | `mfp_anomaly_state` (`-`) | 앞덮개 후크 걸리기 직전 **`+15mm` 반닫힘 V자 유격** (정면 + **좌/우 `±25°~35°` 사선 필수**) | **`2`** |
| **10** | `P06_ANOM_TRAY_33MM` | `Zone_C` / `exception_scene` | `mfp_anomaly_state` (`-`) | 하부 카세트 후크 결속 전 **`+33mm` 추가 돌출** (정상 `~10cm` 돌출 대비 **좌/우 사선 단차 필수**) | **`2`** |
| **11** | `P06_COVER_GRIP_VAL` | `Zone_C` / `vision_sweep` | `front_cover_grip` (`12`) | 닫힌 앞덮개 상단 중앙 손잡이 홈 실전 접근 시점 (`_val` 자동 분리) | **`1`** |
| **12** | `P06_LOWER_SLOT_VAL` | `Zone_C` / `vision_sweep` | `input_slot_lower` (`14`) | 카세트 제거 상태 본체 하단 빈 슬롯 및 좌우 레일 (`_val` 자동 분리) | **`1`** |
| **13** | `P06_TONER_BAY_4SLOTS` | `Zone_C` / `vision_sweep` | `toner_bay_insitu` (복합) | 앞덮개 `90°` 개방 · **`Y-M-C-K` 4개 빈 슬롯 입구가 한 화면에 모두 들어오는** 스윕 (`_val2` 자동 분리) | **`1`** |

---

## 4. 촬영 직후 `:8091` 증분 정제 & `13개` 신규 클립 `K=3` 라벨링 마감 (`15분`)

1. **Tab 2 ➔ `[❶ 전체 비전 세션 일괄 세척 · 80/10/10 분할]` 1회 클릭**:
   * 증분 보호(`skip_existing_labeled=True`)가 기본 적용되어 **기존 `84`세션(`158`개 라벨 완료 클립 및 `landmarks_3d.json`)은 단 1파일도 건드리지 않고 자동 스킵**되며, 토요일 신규 스윕(`17`세션: `vision_sweep 13` + `exception_scene 4`)만 안전하게 추가 추출됩니다(`4순위` 3세션은 자동으로 `val/`에 배치됨).
2. **Tab 3 ➔ 기본 필터 `미라벨 대표 클립 (d405 우선 · 트윈 자동전파)` 확인 (`대상 클립: 13개`)**:
   * 새로 추가된 `13`개 `d405` 대표 스윕만 목록에 표시됩니다(`exception_scene` 4건은 자동 제외). 각 클립 대표 1장에 `kp0 → kp1 → kp2` 3점만 클릭해 투영하면 `D455f` 트윈 클립까지 동시 완성됩니다(`P06_TONER_BAY_4SLOTS` 복합 씬만 `append` 체크 후 `slot Y/M/C/K` 4개 순차 클릭).
3. **Tab 4 ➔ `[❸ 저울 CSV + Qwen3-VL SFT JSONL 빌드]` 클릭**:
   * 숫자 **`'6'`** 셀이 초록색으로 전환되어 **`0 ~ 9` 전 숫자 `100%` 확보** 배지가 뜨는지 확인하면 데이터 취득팀 작업이 종료됩니다.
