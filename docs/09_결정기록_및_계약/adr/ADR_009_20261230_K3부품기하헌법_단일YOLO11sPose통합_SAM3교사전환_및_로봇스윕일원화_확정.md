# [ADR-009] `K=3` 부품 고유 기하 헌법·모션 분리, 단일 `YOLO11s-pose` 통합, `SAM 3` 오프라인 교사 전환 및 로봇 장착 스윕 일원화 확정 (2026-12-30)

* **상태**: 확정 (Accepted)
* **관련 상위 문서**:
  - [`01_객체인식_비전_전략_V1.0.md`](../../02_전략문서/V1.0/01_객체인식_비전_전략_V1.0.md) · [`02_로봇동작_연계비전_전략_V1.0.md`](../../02_전략문서/V1.0/02_로봇동작_연계비전_전략_V1.0.md) · [`05_데이터_취득_및_구축_전략_V1.0.md`](../../02_전략문서/V1.0/05_데이터_취득_및_구축_전략_V1.0.md)
  - [`C02_workcell_canonical_ontology_v1.md`](../contracts/C02_workcell_canonical_ontology_v1.md) · [`ADR-003`](./ADR_003_20261228_로봇자동스윕수집_RoboPendant역할분리_및_3D자동투영데이터프로세싱_확정.md) · [`ADR-007`](./ADR_007_20261230_Level3_vLLM_2D시각어포던스_제어안전파라미터조율_및_이중비전_확정.md) · [`ADR-008`](./ADR_008_20261230_단일표준온톨로지헌법_정식기기명HP179_CAG매뉴얼지식주입_및_YMCK정책_확정.md)
* **관련 코드 모듈**: `config/{workcell_ontology.yaml, data_collection_plan.yaml, modes/real.yaml}`, `modules/common/{contracts/ontology.py, math3d/seam_delta.py}`, `modules/data/{collectors/camera_sweep.py, processors/k3_projector.py, processors/subskill_compiler.py}`, `modules/training/vision_distill/...`, `modules/robot_runtime/perception/...`

---

## 1. 고민 쟁점 및 배경 (Context & Grill-Me Questions)
- 실물 `두산 E0509`에 그리퍼 `D405`(`180°` 역전 장착)와 손목 `D455f`(`750nm` IR-Pass) 장착 및 `84`세션(`2,606` 클린 `1280×720` RGB-D 프레임) 로봇 자동 스윕 수집이 완료됨에 따라, 로봇 입고 전을 가정했던 **가짜 손목 수동 촬영·다중 학생 YOLO 분리·3중 거대 교사(`Grounding DINO + Florence-2 + SAM 2`)** 전략을 실행 단계에 맞게 단순화해야 했다.
- 특히 `K=3`(`kp0, kp1, kp2`) 키포인트를 로봇 파지 레시피(1단계/2단계 동작 지시)에 종속시킬 경우 추후 더 나은 로봇 동작이 나왔을 때 비전 재학습 병목을 유발할 우려가 있었으며, `copy_button`의 좌·우 버튼 모호성과 희소 단일 세션 클래스(`input_slot_lower` 등)의 `train/val` 분할 결손을 `/grill-me` 8문항으로 일괄 확정했다.

---

## 2. 검토한 대안 및 기각 사유 (Rejected Alternatives ★ 필수)

| 검토 대안 | 기각한 결정적 이유 (Why Rejected) |
| :--- | :--- |
| **대안 1**: 수동 가짜 손목(`Mock-Wrist Rig`) 촬영 트랙 및 부품 위 현장 `ArUco Stub` 부착 공정 병행 유지 | • 카메라별 `T_base_link6` 기구학 포즈가 없어 수천 장 수동 라벨링과 시점 오차(`I3/I4`)가 발생함. 실기 로봇 장착 듀얼 카메라 스윕 일원화로 도메인 갭이 `0%`가 됨. |
| **대안 2**: `K=3`를 로봇 파지 목표점(1단계/2단계 동작 지시)이나 화면 픽셀 좌/우 기준으로 정의하고, `subskill_compiler`는 시연 마지막 끝점(`tcp_se3s[-1]`)을 원점으로 유지 | • 모션 전략이 진화할 때마다 비전을 다시 라벨링·재학습해야 하며, `180°` 역전된 `D405`와 정방향 `D455f` 사이에서 `kp1/kp2` 3D 좌표가 뒤집힘. 시연 끝점 원점은 런타임 부품 외곽 원점과 불일치함. |
| **대안 3**: 커스텀 학생 모델을 `D455f-Det` + `D405-Pose` + `D405-Seg/LCD-ROI` 3종으로 분리 구축 | • `2,606`장 규모에서 라벨 포맷·데이터셋·학습·TensorRT 엔진 관리 비용이 3배로 증가함. `YOLO11s-pose (K=3)` 단일 모델이 `BBox + Class + K=3`를 동시 출력하여 전 타겟을 1개로 수용 가능함. |
| **대안 4**: `Grounding DINO + Florence-2 + SAM 2` 3종 교사 앙상블 유지 | • `Grounding DINO`의 `aarch64` 커스텀 CUDA 빌드 및 `Florence-2`의 `transformers` 구버전 충돌 부담 대비 복합기 고유 16종 타겟을 구분하지 못하며, `SAM 3` 단일 모델이 개념+점 프롬프트+비디오 추적을 통합 대체함. |

---

## 3. 최종 결정 사항 (Decision)

1. **데이터 취득 일원화 (`가짜 손목` 및 현장 부품 `ArUco Stub` 폐기)**:
   - 모든 비전 원천 데이터는 `E0509` 장착 듀얼 카메라(`D405 + D455f`, 둘 다 `1280×720 @ 30fps`) 자동 스윕 단일 파이프라인으로 일원화하고 `config/modes/real.yaml`의 `D405` 해상도를 `1280×720`으로 통일한다(바닥 `REF_ARUCO_BASE` 1-Pose 점검만 유지).
2. **`K=3` 불변 부품 기하 헌법(`C02` 제6절) 및 모션 완벽 분리**:
   - `K=3`는 동작 지시어를 배제한 **불변 부품 고유 좌표계(`T_base_part`)** 로만 정의하고, 접촉 진입 전 `Anchor Pose` 정지 시점에 **1회 측정·래치(`Pre-Contact Latch`)** 하며 `subskill_compiler.py`도 동일 `T_base_part` 원점 기준으로 통일한다.
   - 카메라 회전과 무관하게 **실물 부품 정면 좌측=`kp1`, 우측=`kp2`** 및 **무회전 원본 `1280×720` 픽셀 좌표계**, `fliplr=0.0, flipud=0.0, flip_idx=[]`를 헌법으로 강제한다.
   - `class 11 (copy_button)`은 우측 `#20` 흑백 `Start` 다이아몬드(`kp0=kp1`)와 컬러 `Start` 다이아몬드(`kp2`)로 확정하고, 온톨로지에 `k3_geometry_mode`(`origin_and_lr_axis` 15종 vs `class 8` `platter_and_lcd_roi` 1종)를 명시한다.
3. **단일 커스텀 `YOLO26s-pose` 주력 승격 (`640px`, `K=3`, 16클래스 통합, `YOLO11s-pose` 폴백) + 순정 `yolo11n` `person` 안전 가드**:
   - `D405 + D455f` 데이터를 단일 `jikji_vision_pose` (2-Phase `Backbone Freeze` + `hsv_h=0.0` + `opset=17` ONNX → 호스트별 FP16 `.trt`)로 통합 학습한다.
   - **[`2026-12-31` 실물 A/B 실증 보완 확정]**: `156/156` 클립(`2,074` 무충돌 프레임, `106` Hard Negative 포함) 동일 조건(`100 Epochs`, `batch=32`, `NVIDIA GB10`) 비교 실험에서 **`YOLO26s-pose`**(`RLE` 서브픽셀 헤드, `21.8 GFLOPs`, `1.8ms`)가 `YOLO11s-pose`(`22.4 GFLOPs`, `1.6ms`) 대비 **`Pose mAP50` `0.915 → 0.940` (`+2.5%p`), `Pose mAP50-95` `0.876 → 0.924` (`+4.8%p`)**, 전자저울(`class 8`) 검출률 `0.763 → 1.000`, 고정 슬롯·손잡이(`toner_slot_K/M/Y`, `front_cover_grip`, `input_slot_lower`) `kp0` 중앙 오차 **`0.7 ~ 2.7 mm` (`2.1 ~ 8.7 px`)** 로 전 구간 우위를 입증함에 따라 **`YOLO26s-pose` (`yolo26s-pose.pt`)를 공식 주력 모델로 승격**하고 `--model yolo11s-pose.pt`를 폴백 스위치로 유지한다 *(상세 성적표: [`Report_01_비전통합모델_실물학습_및_YOLO11s_vs_YOLO26s_AB벤치마크_결과보고서_V1.0.md`](../../02_전략문서/V1.0/05_데이터취득_실행계획/Report_01_비전통합모델_실물학습_및_YOLO11s_vs_YOLO26s_AB벤치마크_결과보고서_V1.0.md); 병행 학습한 `jikji_state_cls` `YOLO11n-cls`는 검증셋 `148/148 = 100.0%`, `0.6ms` 달성)*.
4. **`SAM 3` (`facebook/sam3`) 2단 하이브리드 오프라인 교사 및 희소 클래스 층화 분할 보정**:
   - `Grounding DINO`·`Florence-2`를 제거하고 `[1장 K=3 클릭 3D 투영 -> SAM 3 정밀 BBox 리파인 + 16-bit Depth 단차 필터]`(무가중치 시 `3D 지지면 BBox` 폴백)로 슬림화한다.
   - 복합 클립(`toner_bay_insitu`, `printer_global_state`) 다중 객체 누적 라벨링과 1세션 희소 클래스 비인접 각도 층화 분할(`70% train / 10% 버퍼 제외 / 20% val`)로 16종 전 클래스 `train·val` 커버리지를 보장한다.
5. **격리 학습 가상환경(`modules/training/.venv`) · 초경량 상태 분류기(`jikji_state_cls`) · `Vision <-> vLLM` 공식 인터페이스 합의**:
   - `vllm_service/.venv`와 분리된 `modules/training/.venv`를 구축하고, 무바운딩박스 폴더 분류 방식의 초경량 `jikji_state_cls`(`YOLO11n-cls`, `224px`)를 병행하여 1선 상태 출력을 `C02` `canonical_states`(`AJAR_UNLATCHED`, `EMPTY`, `PAPER_LOADED` 등)로 표준화한다.
   - **`vLLM (:8000)` 전 엔드포인트 정립(Upright) 입력 표준 확정**:
     1) **`Task 3-C` (`/v1/read_scale_lcd`)**: `1280×720` 원본 `D405`에서 `class 8` `kp1~kp2` 영역을 `18%`(`15~20%`) 패딩으로 먼저 크롭한 뒤 `ROTATE_180` 회전하여 리사이즈 없이 전송하고, 미검출 시 전체 `D405` 이미지를 `ROTATE_180 + max_side_px=640`으로 폴백 전송한다.
     2) **`Level 3` (`/v1/ground_and_parameterize` & `/v1/advise_exception`)**: 시각 오버레이 마커를 절대 그리지 않은 클린 정립 이미지(`D405` `ROTATE_180`, `max_side_px=640` = `640×360`)를 전송하며, `retry >= 1` 시 이전 YOLO `K=3` 좌표는 `failure_context` 끝에 `prev_yolo_k3_norm1000={...}` 텍스트로만 첨부한다. `D405` `[0, 1000]` 응답 역변환은 `point_raw=[1000-px, 1000-py]`, `bbox_raw=[1000-x2, 1000-y2, 1000-x1, 1000-y1]` 수식을 엄수한다(`entry_offset_mm`는 물리 로봇 축이므로 부호 불변).
     3) **Zero-Shot 선검증 후 조건부 LoRA 2단계 및 `guided_json.py` SFT 스키마 일치**: `build_sft_jsonl.py` 출력을 `guided_json.py`(`reading_g`/`glare_obscured`, `advisory_decision`/`vllm_observation_summary`/`recommended_fsm_action`/`operator_ui_message`/`applied_frozen_rule_id`, `status`/`tasks`)와 100% 통일하되, 순정 `Qwen3-VL-4B-Instruct` Zero-Shot 벤치마크(`±0.2g`)를 먼저 검증한 뒤 실물 `TN-LCD` 오독 확인 시에만 LoRA를 적용한다.

---

## 4. 연쇄 반영 내역 (Consequences & Updated Files)
- **헌법·문서**: `C02_workcell_canonical_ontology_v1.md`, `ADR_009`, `00_ADR_목차_및_작성템플릿.md`, `01_객체인식_비전_전략_V1.0.md`, `02_로봇동작_연계비전_전략_V1.0.md`, `05_데이터_취득_및_구축_전략_V1.0.md`, `Handoff_01_기초객체인식_실물데이터셋_인계명세_V1.0.md`, `Report_01_비전통합모델_실물학습_및_YOLO11s_vs_YOLO26s_AB벤치마크_결과보고서_V1.0.md`
- **설정·코드·테스트**: `config/{workcell_ontology.yaml, data_collection_plan.yaml, modes/real.yaml}`, `modules/common/{contracts/ontology.py, io_png.py, math3d/seam_delta.py}`, `modules/data/{console/console_service.py, console/frontend/index.html, processors/vision_extractor.py, processors/dataset_exporter.py, processors/k3_projector.py, processors/subskill_compiler.py}`, `modules/training/{vision_distill/..., vlm_lora/build_sft_jsonl.py}`, `modules/robot_runtime/perception/...`, `tests/architecture/test_ontology_constitution.py`, `tests/unit/test_vision_k3_and_unified_pipeline.py`
