# `[2/7]` `modules/data/` — 분업 수집 · 로봇 모션 실험 · Drive `Data Pool` · 정제소

- **독립 실행성**: `robot_runtime`이나 `vllm_service` 없이 기본 카메라/로봇 드라이버만으로 `DGX Spark` 및 팀원 분업 PC에서 단독 구동됩니다.
- **취급 4종 자산**: ① RGB-D 스윕 영상(`.mcap`/프레임), ② 기준 자세(`OBS_*`/`Anchor` `YAML`), ③ `50Hz` 움직임·외력 로그(`.parquet`), ④ 실험 모션 코드(`.py`).
- **점진적 데이터 무결성(`Permissive First`)**: 초기 개발 단계에서는 `qc_mode="permissive"`(`strict=False`, `warn_only`)를 기본으로 하여 소량/원시(`raw`) 데이터도 차단 없이 학습·실험 루프를 관통하도록 허용합니다.
- **로컬 데이터 경로**: 실제 대용량 파일은 프로젝트 외부 `~/datasets/team6_JIKJI/`(`$JIKJI_DATA_ROOT`: `00_local_staging/`, `01_drive_cache/`, `02_training_ready/`)에 저장되며 `artifacts/data_pool` 심볼릭 링크로 접근합니다.
