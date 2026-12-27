# AGENTS.md — Team 6 JIKJI (`team6_JIKJI`) Mandatory 7-Module Architecture & Safety Constitution

Before modifying code, launch files, RL tasks, or documentation in this workspace, read and strictly follow:
- `docs/00_폴더구조_및_코드아키텍처/V1.0/01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`
- `docs/00_폴더구조_및_코드아키텍처/V1.0/02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`
- `docs/00_폴더구조_및_코드아키텍처/V1.0/03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md`
- `docs/00_폴더구조_및_코드아키텍처/V1.0/04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md`
- `docs/00_폴더구조_및_코드아키텍처/V1.0/decisions/` (Finalized Architecture Decision Records)

## Invariant Rules (Zero Exceptions)

1. **7-Module Orthogonal Architecture & 3 Module Boundary Laws (`modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}`)**:
   - **Sibling Import Prohibition (`[경계 3]`)**: None of the 6 domain modules (`data`, `simulation`, `training`, `robot_runtime`, `vllm_service`, `control_tower`) may directly `import` Python code from any sibling module except `modules.common`. Inter-module coupling happens strictly via file artifacts (`artifacts/`, `usd_registry.yaml`) and standard wire protocols (`ROS 2`, `HTTP JSON`).
   - **Pure Lightweight `modules/common/`**: Keep `modules/common/` strictly pure Python + `numpy` + `PyYAML` (NEVER import `torch`, `cv2`, `isaacsim`, `isaaclab`, `omni.*`, `pxr`, `vllm`, `rclpy`, `dsr_msgs2`, `pyrealsense2`, or `dynamixel_sdk` inside `modules/common/`).
   - **ROS 2-Free `modules/vllm_service/`**: Keep `modules/vllm_service/` 100% free of `rclpy` / `colcon` so it launches natively in `.venv` or L4T Docker over HTTP (`:8000`) with `--gpu-memory-utilization 0.40 --max-model-len 4096 --max-num-seqs 1 --enforce-eager`.
   - **`Container-Ready, Bare-Metal Native` (`[경계 2]`)**: `common`, `robot_runtime`, `vllm_service`, and `control_tower` run identically across `host={dgx_spark | jetson_orin} x mode={sim | real}` via `config/` and `deploy/orin_docker/` with zero Python code edits. `robot_runtime` and `control_tower` Mode A MUST work 100% standalone even when `vllm_service` is OFF.
2. **Zero External Mutation**:
   - NEVER modify files inside `~/ros2_ws` (outside `projects/team6_JIKJI`), `~/IsaacLab`, or `~/IsaacSim`.
   - Connect ROS 2 packages exclusively via `~/ros2_ws/src/team6_jikji -> ../projects/team6_JIKJI/.ros2_src` (`jikji_interfaces`, `jikji_runtime_ros`, `jikji_bringup`, `jikji_control_ros`) built with `-DPython3_EXECUTABLE=/usr/bin/python3`.
   - Connect Isaac Lab tasks exclusively as an Out-of-Tree editable package (`modules/training/residual_rl/jikji_isaaclab`, `setuptools.build_meta`, `--no-build-isolation --no-deps -e`).
   - Use **Isaac Sim 6.2 APIs only** (`isaacsim.SimulationApp`, `isaacsim.core.experimental.prims`, `isaacsim.core.simulation_manager.SimulationManager`). Never import deprecated `omni.isaac.*`, `Lula`, or `World`.
3. **Multi-PC & Multi-Arch Portability (`aarch64` DGX Spark / Jetson Orin & `x86_64` Dev PC)**:
   - NEVER hardcode user home paths (e.g., `/home/<username>`) in code, YAML, USD references, or scripts. Resolve paths dynamically via `modules.common.runtime_env.resolver` (`PROJECT_ROOT`, `$JIKJI_ARTIFACTS_DIR`, `$JIKJI_DATA_ROOT`, `$VLLM_URL`).
   - Store heavy local datasets outside the repo in `~/datasets/team6_JIKJI` (`$JIKJI_DATA_ROOT`), exposed via the symlink `artifacts/data_pool`.
4. **Deterministic Real-Time Safety & Verifiers (`0ms` vLLM in `50Hz` Motor Loop)**:
   - All public poses use the **Doosan E0509 Robot Base Frame** (`[m]`, intrinsic ZYZ `[deg]`: `[x, y, z, A, B, C]`).
   - Every robot motion MUST pass through `HardwareSafetyWrapper` (`Layer 1` `2.5mm / 1.0°` step clamp & `<=35mm/s` creep speed + `Layer 2` `1mm` workspace segment & `8mm` `D455f/D405` sphere clearance + `Layer 3` tool CoM check, sub-skill force cutoff -> `10mm` backoff, and `0ms` `HUMAN_PRESENT` lock).
   - Enforce One-Way Fail-Safe (`RULE_G_01_ONE_WAY_FAILSAFE`): local `vLLM` can NEVER unlock 1st-line pure vision `HUMAN_PRESENT`; `Task 4` (`Zone_H`) requires the hardware Dual Confirmation Gate (`s2_latch_token` + continuous `>= 2.0s` `CLEAR` + `cassette_has_paper`).
5. **Domain, Model & Asset Governance**:
   - Always use brand-neutral **`컬러 레이저 복합기`** (`color_laser_mfp`), never vendor/model names.
   - Official standard local VLM notation across code and docs is **`Qwen3-VL`** (`Qwen/Qwen3-VL-4B-Instruct` pure FP16 / `Qwen/Qwen3-VL-8B-Instruct-AWQ`); record **`Qwen4`** (`Qwen/Qwen4-35B-A3B`) strictly as an `[Option · 시간 여유 시 검토 항목]`.
   - Run `/usr/bin/python3 -m pytest` (including `tests/architecture/test_import_boundaries.py`) after code edits and `/usr/bin/python3 tools/check_doc_links.py` after documentation edits.
6. **Progressive Data Integrity (`Permissive First -> Strict Later Only with User Approval`)**:
   - Default all data validators, manifest parsers, and `qc_gates` to **`permissive / warn_only` (`strict=False`)** during early/mid-stage development so small sample counts or raw episodes never block iteration. Switch to `strict=True` ONLY after explicit user agreement.
