# `[5/7]` `modules/robot_runtime/` — Tier 2 실시간 로봇 실행 · 비전 · 안전 몸체 (`30~50Hz`)

* **구동 대상**: `DGX Spark` (`mode=sim` 및 `mode=real`) & `Jetson AGX Orin 64GB` (`mode=real`) **`100%` 동일 코드**
* **단독 기동 보장**: `vllm_service`나 `control_tower`가 꺼져 있어도 `cli/run_subskill.py` 및 `cli/run_task.py` (`supervisor=standalone_cli`)로 즉시 기동·검증 가능하다.
* **필수 안전 불변식**: 모든 모터 이동 명령은 `safety/` 3중 결정론적 하드웨어 안전 래퍼(`Layer 1 변위/속도 클램프` + `Layer 2 1mm 보간 구역/카메라 구체 간섭` + `Layer 3 툴 CoM/외력 컷오프/HUMAN_PRESENT 0ms 잠금`)를 통과해야만 하드웨어 어댑터로 송신된다.
