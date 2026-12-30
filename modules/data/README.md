# `[2/7]` `modules/data/` — 분업 수집 · 로봇 모션 실험 · Drive `Data Pool` · 정제소

- **독립 실행성**: `robot_runtime`이나 `vllm_service` 없이 기본 카메라/로봇 드라이버만으로 `DGX Spark` 및 팀원 분업 PC에서 단독 구동됩니다.
- **취급 4종 자산**: ① RGB-D 스윕 영상(`.mcap`/프레임), ② 기준 자세(`OBS_*`/`Anchor` `YAML`), ③ `50Hz` 움직임·외력 로그(`.parquet`), ④ 실험 모션 코드(`.py`).
- **점진적 데이터 무결성(`Permissive First`)**: 초기 개발 단계에서는 `qc_mode="permissive"`(`strict=False`, `warn_only`)를 기본으로 하여 소량/원시(`raw`) 데이터도 차단 없이 학습·실험 루프를 관통하도록 허용합니다.
- **로컬 데이터 경로**: 실제 대용량 파일은 프로젝트 외부 `~/datasets/team6_JIKJI/`(`$JIKJI_DATA_ROOT`: `00_local_staging/`, `01_drive_cache/`, `02_training_ready/`)에 저장되며 `artifacts/data_pool` 심볼릭 링크로 접근합니다.
- **데이터 수집 · `K=3` 라벨링 보조 웹 콘솔 (`modules/data/console/`, `:8091`)**: 프로젝트 루트(`~/ros2_ws/projects/team6_JIKJI`)에서 `bash scripts/run_data_console.sh`로 기동하며 모터 구동 권한 0%(`motor_authority=False`) 원칙 아래 `config/data_collection_plan.yaml` 기반 샷 리스트 진행률·`:8090` 비모터 세션 준비 브리지, `00_local_staging/` 즉시 품질 점검(QC), 웹 `<canvas>` 대표 1장 3클릭 `K=3` 3D 자동 투영·`preview/` 검수, 저울 `0~9` 숫자 및 7대 소형 두뇌 컴파일 현황판을 제공합니다 (`RoboPendant :8090` 오프라인 시에도 100% 단독 동작). 사전 준비 및 탭별 상세 조작법은 [`Guide_00_데이터수집보조콘솔_8091_사전준비_및_사용매뉴얼_V1.0.md`](../../docs/02_전략문서/V1.0/05_데이터취득_실행계획/Guide_00_데이터수집보조콘솔_8091_사전준비_및_사용매뉴얼_V1.0.md)를 참조하세요.
