# `[7/7]` `modules/control_tower/` — Tier 1 상위 관제 허브 · 웹 UI · 토너 무게 DB

* **구동 대상**: `DGX Spark` (`Sim`/`Real` 통합 관제) & `Jetson AGX Orin 64GB` (`Real` 실전 관제) **`100%` 동일 코드**
* **단일 창구 (`ROS 2 <-> HTTP` 유일 중계기)**: `robot_runtime`과 `vllm_service` 사이를 중계하며, `Task 3-C` 전자저울 판독 직후 **토너 무게 3중 영속화(`SQLite + JSONL + CSV`) + 대시보드 갱신 + 재장착 진행 회신**을 일괄 처리한다.
* **`vLLM` 무중단 독립성**: `vllm_service`가 꺼져 있어도 **모드 A(웹 원클릭 단일 Task 실행), `Task 4` `[용지 보충 완료]` 인터락 버튼, 상태 스트림, 토너 무게 DB 조회/기록은 `100%` 정상 작동**한다.
