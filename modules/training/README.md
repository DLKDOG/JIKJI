# `[4/7]` `modules/training/` — AI 모델 · 소형 두뇌 · 동결 규칙 생산 공장

* **구동 호스트**: `DGX Spark` 전용 (`Jetson AGX Orin` 엣지에는 배포하지 않음)
* **격리 가상환경 (`ADR-009` Q12)**: 비전 학습·증류·ONNX 변환은 **`modules/training/.venv`** (`GB10 CUDA 13.0 torch` + `ultralytics` + `onnx` + `onnxruntime` + `transformers`)에서 실행하며, `modules/vllm_service/.venv` (`vllm 0.13.0`)의 의존성은 절대 건드리지 않는다.
* **입력 데이터**: `$JIKJI_DATA_ROOT/02_training_ready/` (`artifacts/data_pool/02_training_ready/`) 및 `modules/simulation/asset_manifest/usd_registry.yaml` (파일 경로 참조)
* **비전 모델 라인업 (`ADR-009`)**:
  1. **`jikji_vision_pose` (`YOLO26s-pose` 주력, `640px`, `K=3`, `21.8 GFLOPs`)**: 16대 표준 온톨로지 부품(`0..15`) 단일 통합 2D BBox + `K=3` 부품 고유 기하점(`D405 + D455f` 동시 스윕, `fliplr=0.0, flipud=0.0`, `hsv_h=0.0`, `RLE` 서브픽셀 헤드; `--model yolo11s-pose.pt` 폴백 스위치 지원)
  2. **`jikji_state_cls` (`YOLO11n-cls`, `224px`)**: 무바운딩박스 폴더 분류 방식의 복합기 상태·후크 미결속(`ajar_unlatched`, `unlatched_33mm`, `tray_paper_empty/loaded`, `output_bin_empty/paper_present`) 초경량 분류기
  3. **오프라인 교사 (`Sam3ConceptRefiner`)**: `[1프레임 K=3 클릭 3D 투영 ➔ SAM 3 (facebook/sam3) BBox 정제 + 16-bit Depth 평면 필터]` (`Grounding DINO` · `Florence-2` 공식 제외)
* **출력 산출물**: 반드시 `exporter/` 품질 관문(`< 1e-3` ONNX 수치 일치 및 `<= 3.0mm` `K=3` 3D 역투영 게이트)을 통과하여 `$JIKJI_ARTIFACTS_DIR/models/releases/`에 `.onnx` + 메타 JSON 및 `rules_frozen.md`로만 납품한다.
* **형제 모듈 경계**: `modules.common` 외 다른 형제 모듈(`data`, `simulation`, `robot_runtime`, `vllm_service`, `control_tower`)의 Python 코드를 직접 `import` 하지 않는다.
