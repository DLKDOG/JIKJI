# `[1/7]` `modules/common/` — 공통 규격 · 3D 기하 수식 · 스키마 · ROS 2 메시지

- **역할**: 나머지 6개 형제 모듈(`data`, `simulation`, `training`, `robot_runtime`, `vllm_service`, `control_tower`)이 유일하게 직접 `import` 할 수 있는 **경량 공통 표준 규격집**입니다.
- **의존성 규칙**: 모든 가상환경(`ROS 2`, `IsaacLab`, `vLLM .venv`, `Orin Docker`)에서 `ModuleNotFoundError` 없이 로드되도록 이 폴더 안에서는 **순수 Python + `numpy` + `PyYAML`**만 사용합니다 (`torch`, `cv2`, `isaacsim`, `vllm`, `rclpy`는 각 전문 모듈에서 100% 주력으로 사용).
- **하위 구성**:
  - `math3d/`: 두산 E0509 베이스 좌표계(`ZYZ Euler`) ↔ `SE(3)`/쿼터니언, 연속 `6D Ortho-Rotation`, `Anchor Pose` `seam_delta_6d` 및 경사 빈 박스 `Z_stack` 공식
  - `workcell/`: 5대 Zone(`Zone_C/R/L/H/G`), 전면 3구역 `FrontZoneMutex`, `color_laser_mfp` 중립 상수, `D455f/D405` 외곽 충돌 구체(`collision_spec.py`)
  - `contracts/`: 7대 접촉 소형 두뇌 텐서 명세(`skill_specs.py`), Tier 1 디스패치/예외/토너 무게 DB 3단계 스키마(`tier1_schemas.py`), 초기 비차단(`strict=False`) 데이터 매니페스트(`data_manifest.py`)
  - `runtime_env/`: 하드코딩 경로 `0건` 환경변수 및 `host × mode` 설정 병합 해석기(`resolver.py`)
  - `ros2_interfaces/jikji_interfaces/`: `colcon` 전용 순수 ROS 2 `.msg / .srv / .action` IDL 패키지
