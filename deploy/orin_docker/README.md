# `deploy/orin_docker/` — Jetson AGX Orin 64GB Edge Deployment Packaging (`Step 3`)

* 평소 `DGX Spark` 및 팀원 개발 PC(`Step 0 ~ Step 2`)에서는 Docker 없이 호스트(`Bare-Metal`)의 `scripts/run_*.sh`로 즉시 개발·실행한다.
* 최종 `Step 3 (Jetson AGX Orin 64GB)` 실기 이식 시에만 본 폴더의 `docker-compose.orin.yml`을 사용하여 **본체 Python 코드 수정 `0줄`**로 `common`, `robot_runtime`, `control_tower`, `vllm_service`를 컨테이너화한다.
