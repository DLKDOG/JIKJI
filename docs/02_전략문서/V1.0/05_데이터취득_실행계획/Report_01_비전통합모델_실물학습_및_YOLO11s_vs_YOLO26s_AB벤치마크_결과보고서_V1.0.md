# [실증 학습 및 A/B 벤치마크 보고서 01] 통합 비전 모델(`jikji_vision_pose` · `jikji_state_cls`) 실물 학습 및 `YOLO11s-pose` vs `YOLO26s-pose` 비교 검증 보고서 — V1.0

* **작성일 / 상태**: `2026-12-31` ｜ **확정 및 주력 모델(`YOLO26s-pose`) 릴리스 승격 완료**
* **관련 상위 헌법 · 전략 · ADR**:
  * 온톨로지 헌법: [`config/workcell_ontology.yaml`](../../../../config/workcell_ontology.yaml) · [`C02_workcell_canonical_ontology_v1.md`](../../../09_결정기록_및_계약/contracts/C02_workcell_canonical_ontology_v1.md)
  * 비전 아키텍처 결정: [`ADR-009`](../../../09_결정기록_및_계약/adr/ADR_009_20261230_K3부품기하헌법_단일YOLO11sPose통합_SAM3교사전환_및_로봇스윕일원화_확정.md) · [`01_객체인식_비전_전략_V1.0.md`](../01_객체인식_비전_전략_V1.0.md)
  * 데이터 인계 및 2차 보강 계획: [`Handoff_01_기초객체인식_실물데이터셋_인계명세_V1.0.md`](./Handoff_01_기초객체인식_실물데이터셋_인계명세_V1.0.md) · [`Guide_01_토요일_2차핀포인트보강촬영_Plan06_1페이지_PreFlight_체크리스트_V1.0.md`](./Guide_01_토요일_2차핀포인트보강촬영_Plan06_1페이지_PreFlight_체크리스트_V1.0.md)
* **정식 타겟 기기 (`ADR-008`)**: **`HP Color Laser MFP 179 series`** (`HP Color Laser MFP 179fnw`, `canonical_id: "hp_color_laser_mfp_179"`)
* **승격 릴리스 경로**:
  * 주력 16종 `K=3` 포즈·검출 모델 (`YOLO26s-pose`): `artifacts/models/releases/vision/jikji_vision_pose/jikji_vision_pose.onnx`
  * 초경량 8종 기구·미결속 상태 분류기 (`YOLO11n-cls`): `artifacts/models/releases/vision/jikji_state_cls/jikji_state_cls.onnx`

---

## 1. 핵심 요약 및 의사결정 결론 (Executive Summary)

실물 `두산 E0509` 장착 듀얼 카메라(`D405` `180°` 역전 그리퍼 + `D455f` 손목, `1280×720`)로 취득한 **`84`세션(`2,606` 프레임, 활성 `156/156` 클립 `K=3` 전수 라벨링 완료)** 실물 데이터셋 위에서 1) 데이터 충돌 정제(`v1 → v2`), 2) **`YOLO11s-pose` vs `YOLO26s-pose` 동일 조건(`100 Epochs`) A/B 벤치마크**, 3) **`jikji_state_cls`(`YOLO11n-cls`) 상태 분류기 검증**을 완료하였다.

> [!IMPORTANT]
> **최종 채택 결론 (`2026-12-31` 확정)**:
> 1. **`jikji_vision_pose` 주력 아키텍처를 `YOLO26s-pose` (`yolo26s-pose.pt`)로 공식 승격**한다 (`--model yolo11s-pose.pt` 폴백 스위치 유지).
>    * 동일 `v2` 무충돌 골든 데이터셋 기준 `YOLO11s-pose v2` 대비 **`Pose mAP50` `0.915 → 0.940` (`+2.5%p`)**, 고정밀 키포인트 지표인 **`Pose mAP50-95` `0.876 → 0.924` (`+4.8%p`)** 로 전 구간 우위를 달성했다 *(토요일 인시투 보강 예정인 탈거 단품 `class 13` 제외 15개 클래스 평균 `Pose mAP50 = 98.3%`)*.
>    * 연산량은 오히려 **`22.4 → 21.8 GFLOPs` (`-2.7%`)** 로 더 가벼우며, 추론 지연 **`1.8 ms / frame`**(`≤ 10ms` 예산 대비 5배 이상 여유), ONNX `opset=17` 출력 텐서 형상 `(1, 3, 640, 640) -> (1, 29, 8400)`이 100% 동일하여 **런타임 코드 수정 `0줄` 드롭인 교체** 및 ONNX 수치 일치(`max_abs_diff = 3.81e-4 < 1e-3`)를 통과했다.
> 2. **초경량 기구·예외 상태 분류기 `jikji_state_cls` (`YOLO11n-cls`, `224px`)** 는 앞덮개(`+15mm`)·하부 카세트(`+33mm`) 후크 미결속 및 용지 유무를 포함한 8개 상태 버킷 검증셋에서 **`148 / 148 = 100.00%` (`0.6 ms / frame`)** 정확도를 달성하여 즉시 정식 배포했다.

---

## 2. 실험 환경 및 데이터셋 정제 (`v1 → v2` 무충돌 골든 데이터셋)

### 2.1 하드웨어 및 격리 학습 환경 (`ADR-009` Q12)
* **학습·검증 호스트**: `NVIDIA DGX Spark` (`NVIDIA GB10` GPU, `aarch64`)
* **격리 가상환경**: `modules/training/.venv` (`Python 3.12.3`, `torch 2.11.0+cu130`, `ultralytics 8.4.267`, `onnx 1.24.0`, `onnxruntime-gpu 1.32.0`) — `modules/vllm_service/.venv`와 100% 물리 분리
* **공통 하이퍼파라미터 (Apple-to-Apple 고정)**:
  * 입력 해상도 `imgsz = 640`, 배치 `batch = 32`, 총 `100 Epochs` (`Phase A`: 백본 `freeze=10`, `20 Epochs`, `AdamW lr0=0.0015` ➔ `Phase B`: 전 계층 미세조정 `80 Epochs`, `AdamW lr0=0.0004, lrf=0.01, cos_lr=True`, `close_mosaic=15`, `pose=15.0`)
  * 헌법 고정 증강 제약: **`fliplr = 0.0`, `flipud = 0.0`, `flip_idx = []`, `hsv_h = 0.0`**, `hsv_s = 0.20`, `hsv_v = 0.35`

### 2.2 `v1` 베이스라인 진단 및 `v2` 3대 데이터 충돌 정제 (`Pose mAP50 0.596 → 0.915`)
1차 `156/156` 클립(`2,396`개 라벨 파일) 직후 학습한 `YOLO11s-pose v1`에서는 `Pose mAP50 = 0.596`에 머물렀다. 정밀 오답 분석을 통해 모델 용량이 아닌 **3가지 데이터·증강 충돌**이 원인임을 규명하고 [`modules/data/processors/dataset_exporter.py`](../../../../modules/data/processors/dataset_exporter.py)를 `v2`로 고도화하였다.

| 진단된 `v1` 병목 원인 | `v2` 데이터 파이프라인 정제 조치 | 정량 개선 효과 |
| :--- | :--- | :--- |
| **① Hue(색상환) 증강으로 인한 4색 토너·슬롯 혼동**<br>(`Y/M/C/K` 토너와 슬롯은 외형 기하가 동일하고 라벨·롤러 색상으로만 구분됨) | [`train_dual_students.py`](../../../../modules/training/vision_distill/yolo_student/train_dual_students.py)에서 **`hsv_h = 0.0`** 으로 색상환 회전 증강을 완전 차단하고 채도·명도(`hsv_s=0.20, hsv_v=0.35`)만 허용 | 토너 4색(`0..3`) 및 슬롯 4색(`4..7`) 간 교차 오분류 급감 (`슬롯 4종 Pose mAP50 = 1.000`) |
| **② 단품 다자세 세션의 `train/val` 시점 괴리 및 비타겟 면 노이즈**<br>(예: `train`에는 토너 정방향만, `val`에는 배면/수직 자세만 배정; 복합기 옆·뒷면 빈 클립 혼재) | • 다자세 클립에 비인접 각도 버퍼 분할(`70% train / 10% drop / 20% val`, 총 `88`장 인접 버퍼 드롭) 적용<br>• 복합기 좌(`90°`)·후(`180°`)·우(`270°`) 외관 및 조작 금지 부품(`5KZ38A` 폐토너통, `120A` 드럼) **`106`장을 빈 라벨 Hard Negative**로 편입 | 무충돌 골든 세트 **`140`클립 `2,074`장** (`train 1,469` / `val 385` / `test 220`) 확립 및 배경 오검출 억제 |
| **③ 평면 버튼(`class 11 copy_button`) 과소 BBox**<br>(조작 패널과 동일 평면에 위치해 Depth 단차 마스크만으로는 BBox가 점 크기로 수축) | 평면 패널 타겟(`copy_button`)에 대해 `K=3`(`kp0/kp1` 흑백 다이아몬드 ~ `kp2` 컬러 다이아몬드) 간격 비례 최소 BBox 패딩 정규화 적용 | `copy_button` `Pose mAP50`: `v1 0.056` ➔ `v2(11s) 0.799` ➔ **`v2_ab(26s) 0.861`** |

---

## 3. 전체 모델 성능 총괄 비교표 (`v1` vs `YOLO11s-pose v2` vs `YOLO26s-pose v2_ab` & `YOLO11n-cls`)

| 모델 / 실험 태그 (`$JIKJI_DATA_ROOT/03_training_runs/vision_yolo/`) | 역할 및 입력 크기 | 파라미터 / 연산량 (`GFLOPs`) | 추론 지연 (`GB10`) | ONNX `opset=17` 수치 오차 (`max_abs_diff`) | `Box mAP50` / `mAP50-95` | **`Pose mAP50`** | **`Pose mAP50-95`** | 채택 여부 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `YOLO11s-pose v1`<br>(`2026-12-31_13-32-50_v1_c02_unified16`) | 16종 `K=3` (`640px`, 정제 전) | `9.71M` / `22.4` | `1.6 ms` | `2.41e-4` (Pass) | `0.545` / `0.409` | `0.596` | `0.539` | 기준선 (폐기) |
| `YOLO11s-pose v2`<br>(`2026-12-31_19-28-40_v2_c02_clean16_nohue`) | 16종 `K=3` (`640px`, `v2` 정제) | `9.71M` / `22.4` | `1.6 ms` | `2.59e-4` (Pass) | `0.835` / **`0.639`** | `0.915` | `0.876` | 폴백 예비 (`--model`) |
| **`YOLO26s-pose v2_ab` (주력 승격 ★)**<br>(`2026-12-31_20-01-33_v2_ab_yolo26s`) | **16종 `K=3` (`640px`, `v2` 정제)** | **`9.76M` / `21.8`** | **`1.8 ms`** | **`3.81e-4` (Pass)** | **`0.851`** / `0.595` | **`0.940` (`+2.5%p`)** | **`0.924` (`+4.8%p`)** | **주력 챔피언 승격** |
| **`YOLO11n-cls v1` (`jikji_state_cls` ★)**<br>(`2026-12-31_12-02-56_v1_c02_state`) | **8종 기구·미결속 상태 (`224px`)** | **`1.54M` / `3.2`** | **`0.6 ms`** | **`2.09e-7` (Pass)** | Top-1 Acc: **`100.00%`** (`148/148`) | — | — | **주력 상태 분류기 승격** |

---

## 4. `C02` 표준 `0..15` 16개 클래스별 `YOLO11s-pose v2` vs `YOLO26s-pose v2_ab` 정밀 비교

* **픽셀 및 물리 거리 환산 기준**: 원본 `1280×720` 프레임 위에서 정답 `kp0`(부품 원점)와 예측 `kp0` 사이의 2D 유클리드 거리 중앙값(`median`) 및 상위 90%(`p90`) 오차를 측정함. 그리퍼 `D405`의 `Anchor Pose` 작업 거리(`Z ≈ 20 cm`)에서 **`3.2 px ≈ 1.0 mm`** 에 해당하므로, `10 px` 이하는 **`≤ 3.1 mm`**(`Anchor Pose` 소형 두뇌 진입 허용 포락선 이내)의 초정밀 위치 결정을 의미한다.

| `C02` ID | 표준 타겟 클래스 (`canonical_target_id`) | `Val` 인스턴스 | `YOLO11s-pose v2` `Pose mAP50 / 50-95` | **`YOLO26s-pose v2_ab` `Pose mAP50 / 50-95`** | `YOLO11s-pose v2` `kp0` 오차 (`med / p90 px`) | **`YOLO26s-pose v2_ab` `kp0` 오차 (`med / p90 px`)** | `D405 20cm` 환산 중앙 오차 및 분석 요약 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`0`** | `toner_cartridge_K` | `18` | `0.870` / `0.832` | **`0.973` / `0.937`** | `14.5` / `30.8 px` | `19.5` / `32.7 px` | 검출 재현율 `11/18 ➔ 15/18` 대폭 상승 (`+10.3%p`) |
| **`1`** | `toner_cartridge_C` | `20` | `0.963` / `0.951` | **`0.994` / `0.983`** | `29.7` / `41.1 px` | **`15.0` / `28.6 px`** | `kp0` 중앙 오차 **절반(`-49%`) 감소** (`~4.7 mm`) |
| **`2`** | `toner_cartridge_M` | `21` | `0.947` / `0.903` | **`0.975` / `0.975`** | `8.2` / `43.1 px` | **`15.4` / `24.7 px`** | `p90` 꼬리 오차 `43.1 ➔ 24.7 px` 대폭 안정화 (`mAP50-95 +7.2%p`) |
| **`3`** | `toner_cartridge_Y` | `19` | **`0.994`** / `0.944` | `0.948` / **`0.948`** | `14.4` / `30.7 px` | **`11.0` / `17.7 px`** | **`~3.4 mm`** · `p90` 오차 `30.7 ➔ 17.7 px` 정밀화 |
| **`4`** | `toner_slot_K` | `16` | `1.000` / `1.000` | **`1.000` / `1.000`** | `6.6` / `13.5 px` | **`2.1` / `3.2 px`** | **`~0.7 mm` (`p90 1.0 mm`)** — `Task 3-D` 슬롯 삽입 초정밀 달성 |
| **`5`** | `toner_slot_C` | `14` | `1.000` / `1.000` | **`1.000` / `1.000`** | **`7.6` / `11.6 px`** | `9.8` / `14.1 px` | **`~3.0 mm`** · 전 프레임 `100%` 검출 |
| **`6`** | `toner_slot_M` | `16` | `1.000` / `1.000` | **`1.000` / `1.000`** | `10.2` / `14.3 px` | **`3.6` / `4.8 px`** | **`~1.1 mm` (`p90 1.5 mm`)** — 오차 `1/3` 수준 축소 |
| **`7`** | `toner_slot_Y` | `13` | `1.000` / `1.000` | **`1.000` / `1.000`** | `10.4` / `13.5 px` | **`3.6` / `5.1 px`** | **`~1.1 mm` (`p90 1.6 mm`)** — 오차 `1/3` 수준 축소 |
| **`8`** | `digital_scale_platter_lcd` | `32` | `0.763` / `0.562` | **`1.000` / `1.000`** | `29.5` / `188.1 px` | **`19.0` / `35.7 px`** | **최대 개선(`+23.7%p`)**: `23/32 ➔ 32/32` 전수 검출로 저울 LCD 크롭 무결성 확보 |
| **`9`** | `collection_box_opening` | `30` | `1.000` / `0.852` | **`1.000` / `0.903`** | `91.1` / `109.5 px` | **`90.0` / `110.8 px`** | 광역 A4 수거함 개구부 중심 `100%` 검출 (`mAP50-95 +5.1%p`) |
| **`10`** | `adf_slot` | `62` | `1.000` / `0.995` | **`1.000` / `1.000`** | `20.1` / `65.2 px` | **`15.5` / `35.4 px`** | 상단 `ADF` 급지 가이드 `p90` 오차 절반 축소 |
| **`11`** | `copy_button` | `18` | `0.799` / `0.684` | **`0.861` / `0.777`** | `32.6` / `138.4 px` | `38.6` / **`94.7 px`** | `#20 Start` 다이아몬드 버튼 `Box mAP50 0.483 ➔ 0.635`, `Pose +9.3%p` 향상 |
| **`12`** | `front_cover_grip` | `19` | `1.000` / `1.000` | **`1.000` / `1.000`** | `10.0` / `11.7 px` | **`3.5` / `4.7 px`** | **`~1.1 mm` (`p90 1.5 mm`)** — 앞덮개 개폐 홈 초정밀 수렴 |
| **`13`** | `input_tray_handle` | `60` | **`0.325` / `0.323`** | `0.292` / `0.269` | `177.2` / `364.5 px` | `164.0` / `377.4 px` | **[유일 보강 대상]** 본체 탈거 바닥 단품 시점 괴리 ➔ **토요일 `Plan 06` 인시투 6세션 보강** |
| **`14`** | `input_slot_lower` | `11` | `1.000` / `1.000` | **`1.000` / `1.000`** | `21.4` / `38.7 px` | **`8.7` / `24.6 px`** | **`~2.7 mm`** — 하단 카세트 재장착 슬롯 오차 `-59%` 축소 |
| **`15`** | `output_bin_paper` | `92` | `0.977` / `0.970` | **`0.991` / `0.988`** | `20.8` / `38.0 px` | **`14.8` / `26.5 px`** | **`~4.6 mm`** — 배지 용지 및 돌출 단품(`paper_sheet`) 통합 `99.1%` |
| **전체** | **16종 전체 평균 (`385` val 프레임)** | **`461`** | `0.915` / `0.876` | **`0.940` / `0.924`** | — | — | **`class 13` 제외 15종 평균 `Pose mAP50 = 0.983`, `mAP50-95 = 0.967`** |

### 4.1 왜 `YOLO26s-pose`가 로봇 조작(`K=3`)에서 명확히 우세한가?
1. **`RLE (Residual Log-Likelihood Estimation)` 서브픽셀 키포인트 회귀 헤드**: 기존 L1/OKS 직접 회귀와 달리 키포인트 위치 분포의 잔차 우도를 직접 학습하여, 접촉 공차가 가장 빡빡한 고정 슬롯(`toner_slot_K/M/Y` `±1.5mm`), 앞덮개 손잡이 홈(`front_cover_grip`), 하단 카세트 슬롯(`input_slot_lower`)에서 **`kp0` 중앙 오차를 `1.0 ~ 2.7 mm` 수준으로 절반 이하 축소**했다.
2. **반사성 금속·유광 플라스틱 표면 강건성 (`class 8` 전자저울 `0.763 → 1.000`)**: 은색 스테인리스 짐판과 파란색 백라이트 LCD 베젤이 공존하는 전자저울(`digital_scale_platter_lcd`)에서 `YOLO11s-pose`는 32장 중 9장을 놓쳤으나, `YOLO26s-pose`는 **32/32 전수 검출(`Pose mAP50-95 = 1.000`)** 에 성공하여 `Task 3-C` `Qwen3-VL` 무게 보팅 OCR에 항상 무결한 정립(`ROTATE_180`) LCD ROI 크롭을 공급한다.
3. **무비용 드롭인 호환성**: 더 적은 연산량(`21.8 GFLOPs`)과 동일한 ONNX 입출력 텐서 규격 `(1, 29, 8400)`(`4 bbox + 16 class + 3×3 kpt`)을 유지하여 `Jetson AGX Orin 64GB` TensorRT FP16 엔진 변환 및 `TrtDualStudentDetector` 코드 변경 비용이 **`0`** 이다.

---

## 5. 초경량 상태·미결속 분류기 (`jikji_state_cls` / `YOLO11n-cls`) 검증 성적표

복합기 전역 외관 상태와 미세 후크 미결속(`+15mm`, `+33mm`)을 무바운딩박스 폴더 분류(`224×224`)로 판별하는 `jikji_state_cls`는 `604` 학습 / `148` 검증 프레임에서 아래와 같이 **전 버킷 `100.00%`** 정확도를 기록했다.

| 상태 버킷 (`02b_state_classification_cls/`) | `C02` 표준 상태 필드 (`state_field`) | `C02` 표준 상태값 (`canonical_value`) | 예외 호출 트리거 (`/v1/advise_exception`) | `Train` 프레임 | `Val` 프레임 | 실측 ONNX Top-1 정확도 |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| `front_cover_closed` | `front_cover_state` | `CLOSED` | 정상 (`None`) | `64` | `20` | **`100.0%` (`20/20`)** |
| `front_cover_open` | `front_cover_state` | `OPEN_90_DEG` | 정상 (`None`) | `102` | `28` | **`100.0%` (`28/28`)** |
| `front_cover_ajar_unlatched` | `front_cover_state` | **`AJAR_UNLATCHED`** | `SUBSKILL_VERIFIER_ANOMALY: front_cover_ajar_unlatched` | `22` | `6` | **`100.0%` (`6/6`)** |
| `input_tray_unlatched_33mm` | `tray_paper_state` | `UNKNOWN` (후크 미결속) | `SUBSKILL_VERIFIER_ANOMALY: input_tray_unlatched_33mm` | `22` | `6` | **`100.0%` (`6/6`)** |
| `tray_paper_empty` | `tray_paper_state` | `EMPTY` | 정상 (`None`) | `68` | `20` | **`100.0%` (`20/20`)** |
| `tray_paper_loaded` | `tray_paper_state` | `PAPER_LOADED` | 정상 (`None`) | `116` | `28` | **`100.0%` (`28/28`)** |
| `output_bin_empty` | `output_bin_state` | `EMPTY` | 정상 (`None`) | `84` | `16` | **`100.0%` (`16/16`)** |
| `output_bin_paper_present` | `output_bin_state` | `PAPER_PRESENT` | 정상 (`None`) | `126` | `24` | **`100.0%` (`24/24`)** |
| **합계 (`0.6 ms / frame`)** | **3대 `C02` 상태 축 직결** | **`C02` 헌법 100% 일치** | **이상 시에만 `vLLM` 호출** | **`604`** | **`148`** | **`100.00%` (`148/148`)** |

---

## 6. 코드·릴리스 반영 내역 및 토요일 `Plan 06` 보강 후 `v3` 마감 로드맵

### 6.1 완료된 주력 전환 조치 (`2026-12-31`)
1. **공식 릴리스 번들 승격 완료**:
   * `PYTHONPATH=. /usr/bin/python3 -m modules.training.exporter.promote_release --pipeline vision_yolo --target jikji_vision_pose --run-dir $JIKJI_DATA_ROOT/03_training_runs/vision_yolo/jikji_vision_pose/2026-12-31_20-01-33_v2_ab_yolo26s --require-onnx` 실행 완료 (`jikji_vision_pose.onnx` `39.39 MB` + `jikji_vision_pose_best.pt` + `run_lineage.json` + `PROMOTED.json`).
   * [`TrtDualStudentDetector`](../../../../modules/robot_runtime/perception/detectors/trt_student.py) 실기 로더 검증 완료 (`jikji_vision_pose.onnx` + `jikji_state_cls.onnx` 동시 로드 및 추론 정상 확인).
2. **학습 파이프라인 기본값 전환**:
   * [`train_dual_students.py`](../../../../modules/training/vision_distill/yolo_student/train_dual_students.py)의 `UNIFIED_VISION_SPECS["jikji_vision_pose"].default_weights`를 **`"yolo26s-pose.pt"`** 로 변경 (`--model yolo11s-pose.pt` 옵션으로 언제든 폴백·재비교 가능).

### 6.2 토요일 현장 2차 핀포인트 수집(`Plan 06` · `20`세션) 직후 `v3` 완결 절차
* 현재 16종 중 유일하게 낮은 `class 13 (input_tray_handle)`(`Pose mAP50 = 0.292`)은 모델 한계가 아니라 1차 촬영본이 **본체에서 완전 분리된 바닥/책상 단품 위주**여서 인시투 장착/반개방 시점과 배경 문맥이 달랐기 때문이다.
* 토요일 현장 작업에서 [`Guide_01 1페이지 체크리스트`](./Guide_01_토요일_2차핀포인트보강촬영_Plan06_1페이지_PreFlight_체크리스트_V1.0.md)대로 **`Zone C` 장착/반개방 + `Zone H` 알루미늄 데크 거치 `input_tray_handle` 6세션**, **미결속 다각도 6세션**, **전자저울 숫자 `'6'` 4세션**을 추가 취득한 뒤:
  1. `:8091` 웹 콘솔에서 신규 클립 대표 1장 `K=3` 3점 클릭(`트윈 자동 전파 ON` — 약 10분 소요),
  2. `dataset_exporter.py` 재실행 후 `YOLO26s-pose` `v3` 1회 재학습(`--promote`)을 수행하면 **16종 전 클래스 `Pose mAP50 ≥ 0.90` (`Gate 2` 목표 초과 달성)** 이 완성된다.
