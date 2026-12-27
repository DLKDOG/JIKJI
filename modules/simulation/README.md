# `[3/7]` `modules/simulation/` — 공인 가상 워크셀 디지털 트윈 세트장

- **역할**: 병렬 강화학습(`modules/training`, **플러그 A**)과 가상 풀스택 통합 리허설(`modules/robot_runtime --mode sim`, **플러그 B**) 양쪽이 공유하는 **단일 관절형 복합기(`color_laser_mfp.usd`) 및 가상 `E0509` 원본**을 관리합니다.
- **API 원칙**: `Isaac Sim 6.2` 신규 API(`isaacsim.SimulationApp`, `isaacsim.core.experimental.prims`, `isaacsim.core.simulation_manager.SimulationManager`)만 사용하며 구형 `omni.isaac.*`는 절대 사용하지 않습니다.
- **대용량 USD 보관**: 대용량 `.usd` 바이너리는 Google Drive `06_시뮬레이션_디지털트윈_USD/`에서 `modules/simulation/usd/{props,robots,scenes}/`로 선택 다운로드합니다.
