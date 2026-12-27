# `artifacts/` — 런타임 산출물 · 모델 · 데이터풀 로컬 연결 창고

본 폴더 내 대용량 바이너리와 로그 파일은 `.gitignore`로 보호되어 코드 저장소(`Git` / `07_코드쉐어`)를 오염시키지 않습니다.

- `data_pool -> ~/datasets/team6_JIKJI` (`$JIKJI_DATA_ROOT` 심볼릭 링크 — `scripts/setup_env.sh` 자동 연결)
  - `00_local_staging/`: 당일 현장 촬영·시연 수집 로컬 버퍼
  - `01_drive_cache/`: Google Drive `05_데이터풀_객체인식_로봇모션` 다운로드 원본 캐시
  - `02_training_ready/`: 압축 해제 및 정제 완료 고속 학습 데이터셋 (`YOLO`, `LeRobotDataset`, `Qwen3-VL SFT`)
- `models/releases/`: `modules/training/exporter` 출하 번들 (`vision/*.onnx`, `subskills/*.onnx + skill_spec.json`, `rules_frozen.md` — Drive `08` 연동)
- `models/trt_cache/{dgx_spark,jetson_orin}/`: 각 호스트 GPU에서 로컬 컴파일된 `.trt` 엔진 캐시
- `toner_db/`: `Control Tower` 토너 무게 이력 영속화 DB (`toner_history.db`, `.jsonl`, `.csv`)
- `logs/`: `Robot Runtime` 블랙박스 주행 로그 (`events.jsonl`, `rosbag2 *.mcap`) 및 KPI 리포트
