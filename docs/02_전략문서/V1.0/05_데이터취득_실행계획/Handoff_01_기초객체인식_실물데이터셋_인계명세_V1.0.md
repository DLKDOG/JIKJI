# [데이터 인계 명세서 01] 기초 객체인식 · 키포인트(`K=3`) · 상태 분류 · 저울 OCR 실물 데이터셋 인계서 — V1.0 (`C02` · `ADR-008` · `ADR-009` 정합본)

* **연계 상위 계획**: [`00_데이터취득_및_프로세싱_마스터플랜_V1.0.md`](./00_데이터취득_및_프로세싱_마스터플랜_V1.0.md) · [`01_객체인식_비전_전략_V1.0.md`](../01_객체인식_비전_전략_V1.0.md)
* **단일 표준 온톨로지 헌법 (`SSOT`)**: [`config/workcell_ontology.yaml`](../../../../config/workcell_ontology.yaml) · [`C02_workcell_canonical_ontology_v1.md`](../../../09_결정기록_및_계약/contracts/C02_workcell_canonical_ontology_v1.md) · [`config/data_collection_plan.yaml`](../../../../config/data_collection_plan.yaml)
* **정식 타겟 기기 (`ADR-008`)**: **`HP Color Laser MFP 179 series`** (`HP Color Laser MFP 179fnw`, `canonical_id: "hp_color_laser_mfp_179"`, 구형 별칭 `"color_laser_mfp"`는 레거시 파일 호환용으로만 유지)
* **데이터 저장소 경로 (동일 PC 직결)**: `$JIKJI_DATA_ROOT/02_training_ready/` (레포 내 심볼릭 링크: `artifacts/data_pool/02_training_ready/`, 기본 물리 경로 `~/datasets/team6_JIKJI/02_training_ready/`)
* **인계 규모 (`C02` 층화 재분할 완료)**: **검증 완료 실물 `84` 세션 (`168` 클립 · `2,606` 클린 `1280×720` 정렬 RGB-D 프레임)**
  * **1차 활성(`train/val/test`)**: **`81` 세션 (`162` 클립 · `2,510` 프레임)** — `train` `56`세션(`112`클립, `1,728`장) / `val` `18`세션(`36`클립, `562`장) / `test` `7`세션(`14`클립, `220`장) · 파일럿 `toner_cartridge_C` `3`클립 `47`장 `K=3` 라벨 100% 보존
  * **미구현 보류 격리(`deferred_tbd`)**: **`3` 세션 (`6` 클립 · `96` 프레임)** — `scanner_glass_platen` (`DEFERRED_flatbed_scanner_copy`, `0..15` YOLO 학습 혼입 원천 차단)

---

## 1. 인계 목적 및 역할 분담 경계 (`AGENTS.md` 직교 모듈 준수)

본 문서는 현장 실물 로봇(`두산 E0509` + 그리퍼 `D405` + 손목 `D455f`)으로 취득·정제한 **`HP Color Laser MFP 179 series` (`hp_color_laser_mfp_179`) 기초 객체인식 실물 데이터셋(`Plan 02` 단품 5종 + `Plan 03` 복합기 인시투 전 구성품 + `Plan 04 Part A` 전자저울 LCD & 기구 예외)** 을 동일 PC에서 작업하는 **비전 라벨링·증류·모델 학습 담당 에이전트(`modules/training/`, `modules/vllm_service/`)** 에 무손실 인계하기 위한 공식 계약 명세입니다.

> [!IMPORTANT]
> **모듈 경계 불변 규칙 (`[경계 3]` 형제 모듈 직접 Import 금지)**:
> `modules/training/` 및 `modules/vllm_service/` 내부 코드에서는 절대 `modules.data.*`를 직접 `import`하지 마십시오. 공통 기하/투영/입출력/온톨로지 유틸리티는 반드시 `modules.common`(`modules.common.contracts`, `modules.common.math3d`, `modules.common.io_png`, `modules.common.runtime_env`)만 `import`하고, 데이터는 `resolve_data_root() / "02_training_ready"` 파일 아티팩트로만 읽고 씁니다. *(단, 라벨 생성 단계에서 CLI 도구로 `python3 -m modules.data.processors.k3_projector` 또는 `:8091` 웹 콘솔을 실행하는 것은 정상적인 표준 워크플로우입니다.)*

---

## 2. 비전 학습 에이전트 필수 숙지 「4대 하드웨어 · 광학 · `K=3` 헌법 불변 규약」 (위반 시 오학습 발생 ★)

### 규약 1 — 좌우·상하 반전 데이터 증강 절대 금지 (`fliplr: 0.0`, `flipud: 0.0`, `flip_idx: []`)
* `HP Color Laser MFP 179 series` 토너 베이의 **`Y - M - C - K` 슬롯 좌우 순서**, 토너 카트리지의 **우측 흰색 기어 탭(`kp2`) vs 좌측 비기어 측면(`kp1`)**, 전면 조작부의 **우측 끝 `#20 Start` 흑백(`kp0=kp1`) vs 컬러(`kp2`) 다이아몬드 물리 버튼 쌍**, 그리고 **전자저울 `7-Segment` 숫자**는 모두 좌우 비대칭입니다.
* Ultralytics `YOLO26s-pose` 주력(`jikji_vision_pose`, `--model yolo11s-pose.pt` 폴백) / `YOLO11n-cls` (`jikji_state_cls`) 학습 시 반드시 **`fliplr=0.0`, `flipud=0.0`, `flip_idx=[]`, `hsv_h=0.0`** 으로 고정하십시오.

### 규약 2 — 그리퍼 `D405` 물리적 `180°` 상하 역전 장착, 무회전 픽셀 좌표계 및 물리적 좌/우(`kp1/kp2`) 기준
* 그리퍼 하우징 간섭 회피를 위해 **`D405`(`short_id: "d405"`) 카메라는 물리적으로 위아래가 `180°` 뒤집힌 상태로 장착**되어 있습니다(원본 `rgb/*.png` 좌측 절반에 검은 그리퍼 핑거가 보이고 우측 절반 `u ∈ [620..1268]`이 주 관측 시야창임).
* **핵심 주의사항 (`C02` 6절 `K=3` 헌법)**:
  1. 각 클립 폴더의 `camera_info.json` 내 **`T_link6_cam_optical` 행렬(`AX=XB Hand-Eye` 실측값)에는 이미 이 `180°` 광학축 회전이 정확히 반영**되어 있습니다.
  2. 따라서 **`3D <-> 2D` 키포인트 자동 투영(`k3_projector.py`) 및 `jikji_vision_pose`(`YOLO26s-pose` 주력) 학습·추론은 이미지를 회전하지 말고 원본(`1280×720`) 픽셀 좌표계 그대로 수행**해야 런타임 `deproject_pixel_to_base_m()`과 `1:1` 일치합니다! 또한 `kp1`은 항상 **부품을 정면에서 바라본 실제 물리적 좌측**, `kp2`는 **실제 물리적 우측**입니다.
  3. **유일한 예외 (`Qwen3-VL` 전자저울 무게 `OCR`)**: `D405` 이미지에서 파란색 LCD 숫자를 `Qwen3-VL`로 읽을 때만 숫자가 거꾸로 보이므로, **VLM/OCR 입력 크롭 전처리(`extract_upright_scale_lcd_crop` / `rotate_image_180`)에서만 `180°` 회전**을 적용하십시오(`D455f` 이미지는 정방향이므로 회전 불필요).

### 규약 3 — 전자저울(`class_id 8`) 짐판 색상 단서(Shortcut) 차단 및 `platter_and_lcd_roi` 기하 모드
* 실측 결과 무도색 은색 스테인리스 짐판에서 `D405`/`D455f` 거울 반사 깊이 허상(`mirror_phantom`)이 **`0.0%`** 로 검증되어 기본 데이터는 실물 은색 짐판으로 촬영되어 있습니다.
* 절대 짐판 표면 색상(은색/검정색)으로 저울 유무를 판정하지 말고, **흰색 외곽 하우징 단차 + 전면 경사형 파란색 LCD/3버튼 베젤 기하 + `K=3`(`kp0` 짐판 중심, `kp1` 정방향 숫자 기준 LCD 좌상단, `kp2` LCD 우하단)** 구조만으로 학습하십시오 (`k3_geometry_mode="platter_and_lcd_roi"`이므로 `kp1~kp2`는 절대 3D 회전축 계산에 사용하지 않습니다).

### 규약 4 — `D405` 좌측 그리퍼 핑거 자가 가림(Self-Occlusion) 정상 영역 처리 및 `C02` 용지/보류 매핑
* 모든 `D405` 프레임의 좌측 영역(`u < ~580 px`)에는 고정 장착된 검은색 그리퍼 핑거가 상시 함께 찍힙니다 (`SAM 3` 정제 시 좌측 그리퍼 음성 점 프롬프트 자동 인가).
* **`C02` 16클래스(`0..15`) 용지 매핑 통일**: 단품 돌출 용지 스윕(`target_name == "paper_sheet"`, `3`세션/`6`클립)은 `C02` 표준 **`class_id: 15` (`canonical_target_id: "output_bin_paper"`)** 로 단일 통합되어 있습니다.
* **미구현 평판 스캐너 유리(`scanner_glass_platen`) 격리**: `ADR-008`에서 `DEFERRED_flatbed_scanner_copy`로 보류 확정된 `scanner_glass_platen` (`3`세션/`6`클립, `96`프레임)은 `01_extracted_vision_frames/deferred_tbd/`에 격리되어 있으므로 1차 `0..15` YOLO 학습에 절대 혼입하지 마십시오.

---

## 3. 인계 디렉터리 구조 및 파일 스키마 (`02_training_ready/`)

```text
$JIKJI_DATA_ROOT/02_training_ready/
├── dataset_handoff_v1.json                  # [C02 정합 완료] hp_color_laser_mfp_179 · 0..15 매핑 · 층화 분할 통계
├── 01_extracted_vision_frames/              # [층화 분할 완료] 총 84세션 (168클립 = 2,606 프레임)
│   ├── splits_manifest_v1.json              # 세션 쌍(d405+d455f 동반) train / val / test / deferred_tbd 분할표
│   ├── train/<session_id>_{d405,d455f}/     # 56 세션 (112 클립, 1,728 프레임 · 파일럿 C 토너 32라벨 포함)
│   ├── val/<session_id>_{d405,d455f}/       # 18 세션 ( 36 클립,   562 프레임 · 파일럿 C 토너 15라벨 포함)
│   ├── test/<session_id>_{d405,d455f}/      #  7 세션 ( 14 클립,   220 프레임)
│   └── deferred_tbd/<session_id>_{...}/     #  3 세션 (  6 클립,    96 프레임 · scanner_glass_platen 격리)
│       ├── session_meta.json                # target_device=hp_color_laser_mfp_179, canonical_class_id(0..15) 등
│       ├── camera_info.json                 # width=1280, height=720, K(3x3), D, T_link6_cam_optical(4x4)
│       ├── poses.jsonl                      # 프레임별 timestamp, q_rad, T_base_link6(4x4)
│       ├── rgb/frame_0000.png ...           # 8-bit RGB 무손실 PNG (1280x720, 원본 무회전 보존)
│       └── depth_mm/frame_0000.png ...      # 16-bit 정렬 Depth PNG (단위: mm, rgb와 1:1 픽셀 정렬)
├── 02_golden_vision_dataset_yolo/           # [통합 YOLO26s-pose 주력 타겟] 0..15 K=3 라벨 + 무충돌 2,074장(106 Hard Negative 포함)
├── 02b_state_classification_cls/            # [초경량 YOLO11n-cls 타겟] 8개 상태·미결속 폴더 분류 데이터셋
└── 03_vlm_sft_and_eval/                     # [완료] 전자저울 OCR (9이벤트) & 기구 예외 (2사례) + SFT JSONL
    ├── scale_lcd_bursts/
    │   ├── scale_ocr_ground_truth.csv       # 순수 전자저울 세션 정제 완료 (0.0g ~ 473.8g)
    │   └── <session_id>/frame_0000..0009.png
    ├── anomaly_and_unknown_objects/
    │   ├── expected_vllm_decisions.json     # hp_color_laser_mfp_179 앞덮개(+15mm)·카세트(+33mm) 후크 미결속
    │   └── images/*.png
    └── qwen3_vl_jikji_sft.jsonl
```

---

## 4. `C02` 표준 `0..15` 클래스 및 복합/보류 세션 층화 분할(`Stratified Split`) 전수 집계표

| 구분 (`C02 class_id`) | 수집 `target_name` → 표준 `canonical_target_id` | 세션 (`클립` / `프레임`) | `train` 세션(`프레임`) | `val` 세션(`프레임`) | `test` 세션(`프레임`) | `deferred_tbd` | 주요 포함 상태 및 비고 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`0`** | `toner_cartridge_K` → `toner_cartridge_K` | `3` (`6` / `98`) | `2` (`66`) | `1` (`32`) | `0` (`0`) | `0` | 블랙(`W2090A`) 정방향 · 배면(`180°`) · 수직 |
| **`1`** | `toner_cartridge_C` → `toner_cartridge_C` | `3` (`6` / `92`) | `2` (`62`) | `1` (`30`) | `0` (`0`) | `0` | **파일럿 `K=3` 라벨 `47`장(`train 32 + val 15`) 100% 보존** |
| **`2`** | `toner_cartridge_M` → `toner_cartridge_M` | `3` (`6` / `102`) | `2` (`68`) | `1` (`34`) | `0` (`0`) | `0` | 마젠타(`W2093A`) 정방향 · 배면(`180°`) · 수직 |
| **`3`** | `toner_cartridge_Y` → `toner_cartridge_Y` | `3` (`6` / `100`) | `2` (`68`) | `1` (`32`) | `0` (`0`) | `0` | 옐로(`W2092A`) 정방향 · 배면(`180°`) · 수직 |
| **`4`** | `toner_slot_K` → `toner_slot_K` | `1` (`2` / `32`) | `1` (`32`) | `0`* | `0` | `0` | 블랙 수평 가이드 레일 입구 *(`val`은 `toner_bay_insitu` 복합 라벨 + `70/10/20` 밸런서 보완)* |
| **`5`** | `toner_slot_C` → `toner_slot_C` | `1` (`2` / `32`) | `1` (`32`) | `0`* | `0` | `0` | 시안 상향 사선 가이드 레일 입구 |
| **`6`** | `toner_slot_M` → `toner_slot_M` | `1` (`2` / `32`) | `1` (`32`) | `0`* | `0` | `0` | 마젠타 상향 사선 가이드 레일 입구 |
| **`7`** | `toner_slot_Y` → `toner_slot_Y` | `1` (`2` / `32`) | `1` (`32`) | `0`* | `0` | `0` | 옐로 상향 사선 가이드 레일 입구 |
| **`8`** | `digital_scale_platter_lcd` → `digital_scale_platter_lcd` | `9` (`18` / `286`) | `8` (`254`) | `1` (`32`) | `0` (`0`) | `0` | `platter_and_lcd_roi` 모드 · 빈 은색 짐판(`0.0g`) + 4색 토너 계량(`'6'` 제외 `0~9` 포함) |
| **`9`** | `collection_box_opening` → `collection_box_opening` | `8` (`16` / `252`) | `5` (`158`) | `1` (`30`) | `2` (`64`) | `0` | 평탄(`0°`) & 후방 경사(`~12~15°`) × `0 / 1 / 10 / 50매` |
| **`10`** | `adf_slot` → `adf_slot` | `12` (`24` / `380`) | `7` (`224`) | `2` (`62`) | `3` (`94`) | `0` | 상단 `ADF` 좌우 폭 가이드 최대/최소/밀착 × `0 / 1 / 50매` |
| **`11`** | `copy_button` → `copy_button` | `2` (`4` / `64`) | `1` (`32`) | `1` (`32`) | `0` (`0`) | `0` | 우측 끝 **`#20 Start` 흑백(`kp0=kp1`)/컬러(`kp2`) 다이아몬드 버튼 쌍** (OFF / ON Ready) |
| **`12`** | `front_cover_grip` → `front_cover_grip` | `1` (`2` / `32`) | `1` (`32`) | `0`* | `0` | `0` | 닫힌 앞덮개 상단 중앙 오목 손잡이 홈 *(`val`은 `printer_global_state` 정면 씬 보완)* |
| **`13`** | `input_tray_handle` → `input_tray_handle` | `9` (`18` / `242`) | `6` (`152`) | `2` (`60`) | `1` (`30`) | `0` | 하단 급지 카세트(`val`에 `empty` 1세션 + `has_paper` 1세션 층화 배정 완료) |
| **`14`** | `input_slot_lower` → `input_slot_lower` | `1` (`2` / `32`) | `1` (`32`) | `0`* | `0` | `0` | 카세트 분리 상태 본체 하단 빈 슬롯 (`val→train` 이동으로 `train:0` 해소!) |
| **`15`** | `output_bin_paper` (`6`세션) + `paper_sheet` (`3`세션) → **`output_bin_paper` 통합** | `9` (`18` / `278`) | `6` (`186`) | `3` (`92`) | `0` (`0`) | `0` | 중앙 배지부(`0~50매`, 받침대 펼침/접힘) + 단품 돌출 파지 가능 용지(`can_pinch`) 단일 클래스 통합 |
| **복합 (`0~7`)** | `toner_bay_insitu` (다중 객체 `append_instance`) | `5` (`10` / `140`) | `4` (`108`) | `1` (`32`) | `0` (`0`) | `0` | `val`에 **4색 전체 빈 슬롯 세션(`101001`)** 배정 → 희소 슬롯(`4..7`) 세션 분리 검증 지원 |
| **복합 (`10~15`)** | `printer_global_state` (전역 외관 · 다중 객체) | `7` (`14` / `220`) | `4` (`126`) | `2` (`62`) | `1` (`32`) | `0` | `val`에 **정면 `0°` 상부/패널/앞덮개 세션(`090526`)** 외 1세션 배정 |
| **기구 예외** | `exception_scene:mfp_anomaly_state` (`YOLO11n-cls` & `vLLM`) | `2` (`4` / `64`) | `1` (`32`) | `1` (`32`) | `0` (`0`) | `0` | 앞덮개 후크 미결속(`+15mm`), 하부 카세트 후크 미결속(`+33mm`) |
| **`DEFERRED`** | `scanner_glass_platen` (`DEFERRED_flatbed_scanner_copy`) | `3` (`6` / `96`) | `0` | `0` | `0` | **`3` (`96`)** | `01_extracted_vision_frames/deferred_tbd/` 격리 완료 (1차 YOLO 학습 제외) |
| **합계** | **전수 `84` 세션 (`168` 클립 / `2,606` 프레임)** | **`84` (`168` / `2,606`)** | **`56` (`1,728`)** | **`18` (`562`)** | **`7` (`220`)** | **`3` (`96`)** | 활성 `81`세션(`2,510`장) + 보류 격리 `3`세션(`96`장) |

---

## 5. 비전 학습 에이전트 확정 실행 파이프라인 (`ADR-009` 반영)

1. **Step 1 — `K=3` 부품 고유 기하점(`class_id 0~15`) 다각도 `3D` 투영 + 트윈 카메라(`D405 ↔ D455f`) 자동 전파**:
   * [`modules/data/processors/k3_projector.py`](../../../../modules/data/processors/k3_projector.py)의 `project_k3_clip_interactive(..., auto_propagate_twin=True)` (또는 `http://127.0.0.1:8091` 웹 콘솔 3점 클릭 도구)를 사용해 대표 1장의 `(u0, v0), (u1, v1), (u2, v2)` 픽셀을 `3D Base` 좌표로 역투영하면, 해당 클립 전 프레임뿐 아니라 동시 촬영된 **트윈 카메라 클립(`<session>_d405 ↔ <session>_d455f`)까지 수동 클릭 0회로 자동 라벨링**됩니다 (`append_instance=True`로 `toner_bay_insitu`, `printer_global_state` 복합 다중 객체 중첩 라벨링 지원; [`config/workcell_ontology.yaml`](../../../../config/workcell_ontology.yaml) `C02` 6절 `K=3` 부품 고유 기하 헌법 엄수).
2. **Step 2 — `SAM 3` (`facebook/sam3`) 오프라인 BBox 정제 · 희소 클래스 비인접 분할 밸런싱 · 상태 분류 데이터셋 구축**:
   * `Grounding DINO` 및 `Florence-2`는 공식 제외하고, [`modules/training/vision_distill/auto_labeler/distill_ensemble.py`](../../../../modules/training/vision_distill/auto_labeler/distill_ensemble.py)의 `Sam3ConceptRefiner` (`K=3` 양성 점 + `D405` 좌측 그리퍼 음성 점 + `verify_mask_depth_plane`) 또는 오프라인 3D 지지면 분할로 BBox를 정제합니다.
   * [`modules/data/processors/dataset_exporter.py`](../../../../modules/data/processors/dataset_exporter.py)의 `export_balanced_golden_yolo_dataset()`을 실행하면 `val` 라벨이 아직 없는 희소 클래스(`4..7, 12, 14`)를 비인접 각도 버퍼(`70% train / 10% drop / 20% val`)로 자동 균형 분할하며(`fliplr=0.0, flipud=0.0`), `compile_state_classification_dataset()`으로 `02b_state_classification_cls/` 폴더 분류 데이터셋을 즉시 생성합니다.
3. **Step 3 — 단일 통합 `YOLO26s-pose` 주력 (`jikji_vision_pose`) + `YOLO11n-cls` (`jikji_state_cls`) 학습 · ONNX 검증 & 저울 `OCR` 연계 (1차 실증 완료 ★)**:
   * 격리 가상환경 `modules/training/.venv`에서 [`modules/training/vision_distill/yolo_student/train_dual_students.py`](../../../../modules/training/vision_distill/yolo_student/train_dual_students.py)로 `jikji_vision_pose` (**`YOLO26s-pose` 주력 확정**, 16클래스 `0..15`, `Pose mAP50=0.940, mAP50-95=0.924`, `--model yolo11s-pose.pt` 폴백 가능) 및 `jikji_state_cls` (`YOLO11n-cls` `224px`, `148/148 = 100.0%`)를 2-Phase 학습 후 `< 1e-3` ONNX 수치 일치 및 `<= 3.0mm` `K=3` 3D 역투영 게이트를 검증·승격 완료했습니다 *(전체 16클래스 비교 성적표: [`Report_01_비전통합모델_실물학습_및_YOLO11s_vs_YOLO26s_AB벤치마크_결과보고서_V1.0.md`](./Report_01_비전통합모델_실물학습_및_YOLO11s_vs_YOLO26s_AB벤치마크_결과보고서_V1.0.md) 참조)*.
   * 런타임 [`modules/robot_runtime/perception/dual_tier_grounder.py`](../../../../modules/robot_runtime/perception/dual_tier_grounder.py)의 `extract_upright_scale_lcd_crop()`이 `D405` 역전 영상의 저울 파란색 LCD(`kp1~kp2`, `18%` 여유 패딩)만 `180°` 정립 회전 크롭하여 `vLLM` 무게 보팅 `OCR`(`±0.2g` 목표)로 인계합니다.

---

## 6. 데이터 취득 담당팀 추가 실물 촬영 요청 명세 (`ADR-009` Q10 — 3대 핀포인트 보강 항목)

현재 확보된 활성 `81`세션(`2,510` 프레임)만으로도 베이스라인 학습·검증 착수가 즉시 가능하나, **`Gate 2 (W4)` 실기 신뢰도(`≥ 90%`) 및 예외 감지 완결성**을 위해 데이터 취득 담당팀에 아래 **3가지 핀포인트 추가 스윕 촬영**을 공식 요청합니다 *(현장 실행 세팅 완료: [`config/data_collection_plan.yaml`](../../../../config/data_collection_plan.yaml) `Plan 06` 트랙 20세션 & [`Guide_01 1페이지 Pre-Flight 체크리스트`](./Guide_01_토요일_2차핀포인트보강촬영_Plan06_1페이지_PreFlight_체크리스트_V1.0.md))*.

| 우선순위 | 추가 촬영 요청 항목 (`target_name` / `target_state`) | 권장 세션 수 | 촬영 조건 및 비전/vLLM 학습 목적 |
| :---: | :--- | :---: | :--- |
| **1순위** | **본체 장착 상태(`Zone C` 인시투) 급지 카세트 내부 용지 유무 및 반개방 촬영**<br>(`input_tray_handle` / `insitu_docked_empty` vs `insitu_docked_loaded_a4`) | **`4` 세션**<br>(빈 카세트 2 + 적재 2) | • 현재 `input_tray_handle` 9세션은 대부분 본체에서 완전 분리된 단품(바닥/탁자) 촬영본이며, 실물 카세트 빈 바닥은 암색 패드가 아니라 **흰색 격자 리브 플라스틱**이어서 백색 A4 적재면과 색상 대비가 낮음.<br>• `Task 4`에서 카세트를 살짝 당긴 반개방 상태 및 `Zone H` 거치 상태에서 **`YOLO11n-cls`(`tray_paper_empty` vs `tray_paper_loaded`) + `vLLM` 보조 판정** 정확도를 높이기 위한 실기 장착 시점(`D455f + D405`) 스윕 필요. |
| **2순위** | **앞덮개(`+15mm`) 및 하부 급지 카세트(`+33mm`) 후크 미결속 예외 다각도 보강**<br>(`mfp_anomaly_state` / `front_cover_ajar_15mm`, `input_tray_unlatched_33mm` vs 정상 결속 대조쌍) | **`4 ~ 6` 세션**<br>(미결속 4 + 정상 대조 2) | • 실물 `HP Color Laser MFP 179fnw`는 정상 결속 시에도 하단 카세트가 전면으로 `~10cm` 돌출되는 구조라 단일 정면 이미지의 `vLLM` 단독 추론만으로는 `+33mm` 미결속 구분이 까다로움.<br>• 현재 각 `1`세션뿐인 미결속 장면을 좌/우 사선(`±25°~35°`) 및 조명 변화 포함 다세션으로 확충하여 **`YOLO11n-cls` 이미지 상태 학습 + Depth 단차 검증**의 일반화 성능을 확보. |
| **3순위** | **희소 `1`세션 고정 슬롯·버튼 독립 검증(`val/test`) 세션 및 전자저울 숫자 `'6'` 보강**<br>(`input_slot_lower`, `front_cover_grip`, `copy_button`, `digital_scale_platter_lcd` `'6'` 포함 중량) | **`4` 세션**<br>(각 1세션) | • 현재 단품 `1`세션만 존재하는 `input_slot_lower`(`class 14`), `front_cover_grip`(`class 12`)의 순수 세션 분리 검증셋(`val/test`) 확보 및 전자저울 `scale_ocr_ground_truth.csv`에서 유일하게 빠져 있는 숫자 **`'6'`**(예: `426.x g` 또는 분동/소품 적재) `0~9` 전 숫자 커버리지 완성. |
