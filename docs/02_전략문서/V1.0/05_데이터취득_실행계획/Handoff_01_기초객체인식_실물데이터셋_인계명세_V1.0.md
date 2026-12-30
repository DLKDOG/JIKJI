# [데이터 인계 명세서 01] 기초 객체인식 · 키포인트(`K=3`) · 세그멘테이션 · 저울 OCR 실물 데이터셋 인계서 — V1.0

* **연계 상위 계획**: [`00_데이터취득_및_프로세싱_마스터플랜_V1.0.md`](./00_데이터취득_및_프로세싱_마스터플랜_V1.0.md) · [`01_객체인식_비전_전략_V1.0.md`](../01_객체인식_비전_전략_V1.0.md)
* **샷 플랜 및 `K=3` 정의 기준**: [`config/data_collection_plan.yaml`](../../../../config/data_collection_plan.yaml)
* **데이터 저장소 경로 (동일 PC 직결)**: `$JIKJI_DATA_ROOT/02_training_ready/` (레포 내 심볼릭 링크: `artifacts/data_pool/02_training_ready/`, 기본 물리 경로 `~/datasets/team6_JIKJI/02_training_ready/`)
* **인계 규모**: **검증 완료 실물 `84` 세션 (`2,606` 클린 `1280×720` 정렬 RGB-D 프레임 · 블러/깊이결손 드롭 정제 완료)**

---

## 1. 인계 목적 및 역할 분담 경계 (`AGENTS.md` 직교 모듈 준수)

본 문서는 현장 실물 로봇(`두산 E0509` + 그리퍼 `D405` + 손목 `D455f`)으로 취득·정제한 **기초 객체인식 실물 데이터셋(`Plan 02` 단품 5종 + `Plan 03` `컬러 레이저 복합기` 인시투 전 구성품 + `Plan 04 Part A` 전자저울 LCD)** 을 동일 PC에서 작업하는 **비전 라벨링·증류·모델 학습 담당 에이전트(`modules/training/`, `modules/vllm_service/`)** 에 무손실 인계하기 위한 공식 계약 명세입니다.

> [!IMPORTANT]
> **모듈 경계 불변 규칙 (`[경계 3]` 형제 모듈 직접 Import 금지)**:
> `modules/training/` 및 `modules/vllm_service/` 내부 코드에서는 절대 `modules.data.*`를 직접 `import`하지 마십시오. 공통 기하/투영/입출력 유틸리티는 반드시 `modules.common`(`modules.common.math3d`, `modules.common.io_png`, `modules.common.runtime_env`)만 `import`하고, 데이터는 `resolve_data_root() / "02_training_ready"` 파일 아티팩트로만 읽고 씁니다. *(단, 라벨 생성 단계에서 CLI 도구로 `python3 -m modules.data.processors.k3_projector` 또는 `:8091` 웹 콘솔을 실행하는 것은 정상적인 표준 워크플로우입니다.)*

---

## 2. 비전 학습 에이전트 필수 숙지 「4대 하드웨어 · 광학 불변 규약」 (위반 시 오학습 발생 ★)

### 규약 1 — 좌우 반전 데이터 증강 절대 금지 (`fliplr: 0.0`, `flipud: 0.0`)
* `컬러 레이저 복합기` 토너 베이의 **`Y - M - C - K` 슬롯 좌우 순서**, 토너 카트리지의 **우측 흰색 기어/레버(`kp2`) vs 좌측 비기어 손잡이(`kp1`)**, 전면 조작부의 **좌측 `#8 Copy` 모드 버튼 vs 우측 `#20 Start` 흑백/컬러 버튼**, 그리고 **전자저울 `7-Segment` 숫자**는 모두 좌우 비대칭입니다.
* Ultralytics `YOLO-Pose` / `YOLO-Seg` / `State` 학습 시 반드시 **`fliplr=0.0`, `flipud=0.0`, `flip_idx=[]`** 로 고정하십시오.

### 규약 2 — 그리퍼 `D405` 물리적 `180°` 상하 역전 장착 및 좌표계 정합 주의
* 그리퍼 하우징 간섭 회피를 위해 **`D405`(`short_id: "d405"`) 카메라는 물리적으로 위아래가 `180°` 뒤집힌 상태로 장착**되어 있습니다(원본 `rgb/*.png` 좌측 절반에 검은 그리퍼 핑거가 보이고 우측 절반 `u ∈ [620..1268]`이 주 관측 시야창임).
* **핵심 주의사항**:
  1. 각 클립 폴더의 `camera_info.json` 내 **`T_link6_cam_optical` 행렬(`AX=XB Hand-Eye` 실측값)에는 이미 이 `180°` 광학축 회전이 정확히 반영**되어 있습니다.
  2. 따라서 **`3D <-> 2D` 키포인트 자동 투영(`k3_projector.py`) 및 `D405-Manip-Student`(`YOLO-Pose / YOLO-Seg`) 학습·추론은 이미지를 회전하지 말고 원본(`1280×720`) 픽셀 좌표계 그대로 수행**해야 런타임 `deproject_pixel_to_base_m()`과 `1:1` 일치합니다!
  3. **유일한 예외 (`Qwen3-VL` 전자저울 무게 `OCR`)**: `03_vlm_sft_and_eval/scale_lcd_bursts/`의 `D405` 이미지에서 파란색 LCD 숫자를 `Qwen3-VL`로 읽을 때만 숫자가 거꾸로 보이므로, **VLM/OCR 입력 크롭 전처리에서만 `cv2.rotate(img, cv2.ROTATE_180)`** 을 적용하십시오(`D455f` 이미지는 정방향이므로 회전 불필요).

### 규약 3 — 전자저울(`class_id 8`) 짐판 색상 단서(Shortcut) 차단
* 실측 결과 무도색 은색 스테인리스 짐판에서 `D405`/`D455f` 거울 반사 깊이 허상(`mirror_phantom`)이 **`0.0%`** 로 검증되어 기본 데이터는 실물 은색 짐판으로 촬영되어 있습니다.
* 절대 짐판 표면 색상(은색/검정색)으로 저울 유무를 판정하는 휴리스틱을 넣지 말고, **흰색 외곽 하우징 단차 + 전면 경사형 파란색 LCD/3버튼 베젤 기하 + `K=3`(`kp0` 짐판 중심, `kp1` LCD 좌상단, `kp2` LCD 우하단)** 구조만으로 학습하십시오.
* 또한 수동 반사형 `TN-LCD` 특성상 `180°` 배면 역방향 세션(`rot180`)에서는 액정 시야각 한계로 숫자가 흐릿하게 보이므로, 무게 `OCR` 정밀도 벤치마크 시 정면/내향 사선(`0°, ±30°~42°, ±90°`)과 배면(`180°` 내성 평가용)을 구분해 분석하십시오.

### 규약 4 — `D405` 좌측 그리퍼 핑거 자가 가림(Self-Occlusion) 정상 영역 처리
* 모든 `D405` 프레임의 좌측 영역(`u < ~580 px`)에는 고정 장착된 검은색 그리퍼 핑거가 상시 함께 찍힙니다. 타겟 물체와 `K=3` 조작점은 모두 우측 개방 시야창(`u ∈ [600..1270]`) 안에 배치되어 있으므로, 그리퍼 핑거를 오검출하지 않도록 배경(Negative)으로 자연스럽게 학습시키면 됩니다.

---

## 3. 인계 디렉터리 구조 및 파일 스키마 (`02_training_ready/`)

```text
$JIKJI_DATA_ROOT/02_training_ready/
├── dataset_handoff_v1.json                  # [자동 생성] 84세션 전수 메타·분할·클래스 매핑 요약 JSON
├── 01_extracted_vision_frames/              # [완료] 블러·중복·무효Depth 제거 완료 (84세션 = 2,606 프레임)
│   ├── splits_manifest_v1.json              # 세션 단위 train / val / test 결정론적 분할표 (데이터 누수 방지)
│   ├── train/<session_id>_{d405,d455f}/
│   ├── val/<session_id>_{d405,d455f}/
│   └── test/<session_id>_{d405,d455f}/
│       ├── session_meta.json                # zone_id, target_name, target_state, gt_weight_g 등
│       ├── camera_info.json                 # width=1280, height=720, K(3x3), D, T_link6_cam_optical(4x4)
│       ├── poses.jsonl                      # 프레임별 timestamp, q_rad, T_base_link6(4x4)
│       ├── rgb/frame_0000.png ...           # 8-bit RGB 무손실 PNG (1280x720)
│       └── depth_mm/frame_0000.png ...      # 16-bit 정렬 Depth PNG (단위: mm, rgb와 1:1 픽셀 정렬!)
├── 02_golden_vision_dataset_yolo/           # [비전 에이전트 출력 타겟] K=3 라벨 + SAM-2 증류 병합 YOLO 데이터셋
└── 03_vlm_sft_and_eval/                     # [완료] 전자저울 OCR (9이벤트) & 기구 예외 (2사례) + SFT JSONL
    ├── scale_lcd_bursts/
    │   ├── scale_ocr_ground_truth.csv       # 순수 전자저울 세션만 정제 완료 (0.0g ~ 473.8g)
    │   └── <session_id>/frame_0000..0009.png
    ├── anomaly_and_unknown_objects/
    │   ├── expected_vllm_decisions.json     # 앞덮개·카세트 후크 미결속 덜 닫힘 예외 장면
    │   └── images/*.png
    └── qwen3_vl_jikji_sft.jsonl
```

---

## 4. 확보 완료 `84` 세션 (`2,606` 프레임) 클래스별 전수 인벤토리

| 타겟 구분 | `target_name` | YOLO-Pose `class_id` | 세션 수 (`프레임`) | 주요 포함 상태 (`target_state` 요약) |
| :--- | :--- | :---: | :---: | :--- |
| **4색 토너 단품** | `toner_cartridge_K` | **`0`** | `3` (`98`) | 유색 롤러 상향 정방향 · 전면/배면(`180°`)/수직 회전 |
| | `toner_cartridge_C` | **`1`** | `3` (`92`) | 파일럿(`K=3` 라벨 샘플 포함) · 정방향 · 수직 회전 |
| | `toner_cartridge_M` | **`2`** | `3` (`102`) | 정방향 · 배면(`180°`) · 수직 회전 |
| | `toner_cartridge_Y` | **`3`** | `3` (`100`) | 정방향 · 배면(`180°`) · 수직 회전 |
| **4색 빈 토너 슬롯 & 베이** | `toner_slot_K` | **`4`** | `1` (`32`) | 블랙(`K`) 단독 탈거 **수평 가이드 레일** 입구 |
| | `toner_slot_C` | **`5`** | `1` (`32`) | 시안(`C`) 단독 탈거 **위로 사선 가이드 레일** 입구 |
| | `toner_slot_M` | **`6`** | `1` (`32`) | 마젠타(`M`) 단독 탈거 **위로 사선 가이드 레일** 입구 (녹색 드럼 노출) |
| | `toner_slot_Y` | **`7`** | `1` (`32`) | 옐로(`Y`) 단독 탈거 **위로 사선 가이드 레일** 입구 |
| | `toner_bay_insitu` | 복합 (`0~7`) | `5` (`140`) | 4색 전체 장착 / 4색 전체 탈거 / 사선·수평 레일 입구 정면 / 내부 스토퍼 접사 / 좌측 내벽 **폐토너통·드럼 손잡이** |
| **디지털 전자저울** | `digital_scale_platter_lcd` | **`8`** | `9` (`286`) | 빈 은색 짐판(`0.0g`: `0°, +42°, -42°, 180°`) + 4색 토너 적재(`Y 432.9g`, `M 419.8g`, `K 473.8g`, `C 422.5g / 422.7g` — 실물 숫자 `0,1,2,3,4,5,7,8,9` 9종 포함, `'6'`만 미포함) |
| **`A4` 수집 박스** | `collection_box_opening` | **`9`** | `8` (`252`) | 평탄(`0°`) & 받침대 후방 경사(`~12~15°`) × 정면(`0°`)/좌(`+30°`)/우(`-42°`) 대각선 × `0 / 1 / 10 / 50매` (`train/val/test` 완비) |
| **상단 `ADF` 급지·배지** | `adf_slot` | **`10`** | `12` (`380`) | 탁자/작업대 × 좌우 정렬 가이드 최대 개방/최소 닫힘/용지 밀착 × `0 / 1 / 50매` × 하단 배지 보조받침대 펼침 |
| **전면 조작 패널** | `copy_button` | **`11`** | `2` (`64`) | 전원 OFF / 전원 ON Ready(액정·LED 점등, `#8 Copy` 모드 + `#20 Start` 흑백/컬러 물리 버튼) |
| **앞덮개 개폐 손잡이** | `front_cover_grip` | **`12`** | `1` (`32`) | 닫힌 앞덮개 상단 중앙 손잡이 홈(`Front handle`) 접사 |
| **분리형 급지 카세트** | `input_tray_handle` | **`13`** | `9` (`242`) | 반투명 용지 덮개 닫힘/개방(내부 청록색 폭·길이 가이드 및 `A4/LTR` 레버) × `0 / 50매` × 바닥/탁자 손잡이 정면·대각선 |
| **하부 빈 카세트 슬롯** | `input_slot_lower` | **`14`** | `1` (`32`) | 카세트 제거 상태 본체 하단 빈 슬롯 및 좌우 레일 |
| **단품 & 인시투 용지 (Seg)** | `paper_sheet` | Seg `0` | `3` (`86`) | 탁자 전면 끝 돌출 파지 가능(`can_pinch=true`) `1 / 10 / 50매` |
| | `output_bin_paper` | Seg + 상태 | `6` (`192`) | 중앙 배지부 **배지 받침대 펼침/접힘** × `0 / 1 / 10 / 20 / 50매` |
| | `scanner_glass_platen` | 상태/보조 | `3` (`96`) | 스캔 덮개 개방 평판 유리(`0매` 빈 유리 / `1매` 좌상단 기준각 정렬) |
| **전역 외관 & 기구 예외** | `printer_global_state` | 전역 상태 | `7` (`220`) | 복합기 4면(`0°/90°/180°/270°`)·상면 외관·전원 ON/OFF |
| | `mfp_anomaly_state` | 예외 장면 | `2` (`64`) | 앞덮개 후크 미결속 덜 닫힘(`15mm`), 하부 카세트 후크 미결속 덜 들어감(`33mm`) |

---

## 5. 비전 학습 에이전트 권장 작업 순서 (Step-by-Step)

1. **Step 1 — `K=3` 조작점(`class_id 0~14`) 다각도 `3D` 투영 라벨 생성**:
   * [`modules/data/processors/k3_projector.py`](../../../../modules/data/processors/k3_projector.py)의 `project_k3_across_clip()` (또는 `http://127.0.0.1:8091` 웹 콘솔 3점 클릭 도구)를 사용해 각 클립 대표 프레임 1장의 `(u0, v0), (u1, v1), (u2, v2)` 픽셀 좌표를 `3D Base` 좌표로 역투영한 뒤 전 프레임 `14`열 `YOLO-Pose` 라벨(`labels/*.txt`)과 `preview/*.png`를 생성·검수합니다 (`config/data_collection_plan.yaml`의 `k3_classes` 순서 엄수).
2. **Step 2 — 범용 객체 세그멘테이션/박스 교사 자동 증류 및 병합 (`modules/training/vision_distill/`)**:
   * `Grounded-SAM-2` (또는 `Depth RANSAC` + `OpenCV fitLine` 검증 게이트)로 `paper_sheet`, `collection_box_inner_roi`, `printer`, `digital_scale` 마스크를 추출하고 `02_golden_vision_dataset_yolo/` 아래에 `export_yolo_data_yaml(..., fliplr=0.0)` 규격으로 통합합니다.
   * 참고: `1`세션만 촬영된 고정 슬롯 클래스(`class_id 4, 5, 6, 7, 12, 14`)는 `toner_bay_insitu`(`5`세션) 및 `printer_global_state` 프레임들에도 동일 부위가 다수 포함되어 있으므로, 해당 클립들에서 추가 라벨을 함께 추출하거나 프레임 일부를 검증용으로 활용하면 `train/val` 평가 커버리지를 높일 수 있습니다.
3. **Step 3 — 베이스라인 모델 학습 · ONNX 내보내기 & 저울 `OCR` 벤치마크**:
   * `D405-Manip-Student` (`YOLO11n-pose` + `YOLO11n-seg`) 및 `D455f-State-Student` 학습 후 [`modules/training/exporter/`](../../../../modules/training/exporter/)를 통해 아티팩트 번들로 내보냅니다.
   * [`modules/vllm_service/capabilities/scale_voting_ocr.py`](../../../../modules/vllm_service/capabilities/scale_voting_ocr.py)에서 `D405` `180°` 회전 전처리를 적용하여 `03_vlm_sft_and_eval/scale_lcd_bursts/scale_ocr_ground_truth.csv` `9`개 실물 저울 이벤트에 대한 무게 인식 오차(`±0.2g` 이내 목표)를 검증합니다.
