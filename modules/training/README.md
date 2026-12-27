# `[4/7]` `modules/training/` — AI 모델 · 소형 두뇌 · 동결 규칙 생산 공장

* **구동 호스트**: `DGX Spark` 전용 (`Jetson AGX Orin` 엣지에는 배포하지 않음)
* **입력 데이터**: `$JIKJI_DATA_ROOT/02_training_ready/` (`artifacts/data_pool/02_training_ready/`) 및 `modules/simulation/asset_manifest/usd_registry.yaml` (파일 경로 참조)
* **출력 산출물**: 반드시 `exporter/` 품질 관문을 통과하여 `$JIKJI_ARTIFACTS_DIR/models/releases/`에 `.onnx` + `skill_spec.json` (`< 1e-3` 수치 일치 검증본) 및 `rules_frozen.md`로만 납품한다.
* **형제 모듈 경계**: `modules.common` 외 다른 형제 모듈(`data`, `simulation`, `robot_runtime`, `vllm_service`, `control_tower`)의 Python 코드를 직접 `import` 하지 않는다.
