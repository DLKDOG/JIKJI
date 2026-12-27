# `[6/7]` `modules/vllm_service/` — 독립 로컬 VLM 인지 추론 서버 (`Qwen3-VL` 공식 표준)

* **구동 대상**: `DGX Spark` (`Bare-Metal .venv`) & `Jetson AGX Orin 64GB` (`deploy/orin_docker/Dockerfile.vllm_orin`)
* **공식 표준 모델**: `Qwen/Qwen3-VL-4B-Instruct` (순정 FP16 무양자화 병합본) / `Qwen/Qwen3-VL-8B-Instruct-AWQ` *(※ `[Option]` 시간 여유 시 `Qwen/Qwen4-35B-A3B` 또는 `nvidia/Cosmos-Reason2` 벤치마크 비교 가능)*
* **`ROS 2` 비의존 & `Zero-Interference Contract`**:
  * 내부에 `rclpy`나 `colcon` 의존성이 단 1줄도 없으며 오직 HTTP JSON(`localhost:8000`)으로만 응답한다.
  * 양대 호스트 모두 `--gpu-memory-utilization 0.40 --max-model-len 4096 --max-num-seqs 1 --enforce-eager` 메모리 하드 캡을 강제하여 `50Hz` 로봇 제어를 간섭하지 않는다.
