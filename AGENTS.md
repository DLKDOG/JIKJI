# AGENTS.md — Team 6 JIKJI (`team6_JIKJI`) Mandatory 7-Module Architecture, Canonical Ontology & Safety Constitution

Before modifying code, data plans, training scripts, launch files, RL tasks, or documentation in this workspace, read and strictly follow:
- **`config/workcell_ontology.yaml` & `modules/common/contracts/ontology.py` (Constitutional Canonical Ontology SSOT — MUST CHECK FIRST!)**
- **`docs/09_결정기록_및_계약/contracts/C02_workcell_canonical_ontology_v1.md` & `docs/09_결정기록_및_계약/adr/ADR_008_20261230_단일표준온톨로지헌법_정식기기명HP179_CAG매뉴얼지식주입_및_YMCK정책_확정.md`**
- `docs/00_폴더구조_및_코드아키텍처/V1.0/01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`
- `docs/00_폴더구조_및_코드아키텍처/V1.0/02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`
- `docs/00_폴더구조_및_코드아키텍처/V1.0/03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md`
- `docs/09_결정기록_및_계약/adr/` (Finalized Architecture Decision Records) and `docs/09_결정기록_및_계약/contracts/` (Interface Contracts)

## Invariant Rules (Zero Exceptions)

1. **Constitutional Canonical Ontology Law (`[헌법 제1조 — 전 모듈 에이전트 최우선 의무]`, `ADR-008` & `C02`)**:
   - Multiple agents work in parallel across individual modules (`common`, `data`, `simulation`, `training`, `robot_runtime`, `vllm_service`, `control_tower`). To prevent vocabulary mismatch and label drift (`0%` tolerance), **`config/workcell_ontology.yaml` (loaded via `modules.common.contracts.ontology`) is the sole Constitutional Single Source of Truth (SSOT)** for all part/class IDs (`0..15`), `K=3` keypoint definitions, affordance types, device states (`canonical_states`), forbidden parts (`FORBIDDEN_*`), deferred features (`DEFERRED_TBD`), human synonyms, and toner slot ordering (`Y -> M -> C -> K`).
   - **Mandatory Pre-Work Check**: Every agent MUST inspect `config/workcell_ontology.yaml` and `C02_workcell_canonical_ontology_v1.md` **BEFORE** starting any task involving object/part labels, YOLO classes, keypoint guides, VLM prompts/JSON schemas, FSM states, or UI terminology.
   - **Zero Ad-Hoc Naming & Mandatory Amendment Discussion**: NEVER invent, hardcode, or rename local part/class/state strings inside a module. Whenever a new feature, part, state, or behavior is added or changed, you **MUST discuss and agree on the ontology update with the user FIRST**, update `config/workcell_ontology.yaml` + `C02` together, and verify `/usr/bin/python3 -m pytest tests/architecture/test_ontology_constitution.py`.
2. **7-Module Orthogonal Architecture & 3 Module Boundary Laws (`modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}`)**:
   - **Sibling Import Prohibition (`[경계 3]`)**: None of the 6 domain modules (`data`, `simulation`, `training`, `robot_runtime`, `vllm_service`, `control_tower`) may directly `import` Python code from any sibling module except `modules.common`. Inter-module coupling happens strictly via file artifacts (`artifacts/`, `usd_registry.yaml`) and standard wire protocols (`ROS 2`, `HTTP JSON`).
   - **Pure Lightweight `modules/common/`**: Keep `modules/common/` strictly pure Python + `numpy` + `PyYAML` (NEVER import `torch`, `cv2`, `isaacsim`, `isaaclab`, `omni.*`, `pxr`, `vllm`, `rclpy`, `dsr_msgs2`, `pyrealsense2`, or `dynamixel_sdk` inside `modules/common/`).
   - **ROS 2-Free `modules/vllm_service/`**: Keep `modules/vllm_service/` 100% free of `rclpy` / `colcon` so it launches natively in `.venv` or L4T Docker over HTTP (`:8000`) within the `<= 25.6 GiB` effective memory budget (`--gpu-memory-utilization 0.21` on DGX Spark 128GB / `0.40` on Orin 64GB, `--max-model-len 4096`).
   - **`Container-Ready, Bare-Metal Native` (`[경계 2]`)**: `common`, `robot_runtime`, `vllm_service`, and `control_tower` run identically across `host={dgx_spark | jetson_orin} x mode={sim | real}` via `config/` and `deploy/orin_docker/` with zero Python code edits. `robot_runtime` and `control_tower` Mode A MUST work 100% standalone even when `vllm_service` is OFF.
3. **Zero External Mutation**:
   - NEVER modify files inside `~/ros2_ws` (outside `projects/team6_JIKJI`), `~/IsaacLab`, or `~/IsaacSim`.
   - Connect ROS 2 packages exclusively via `~/ros2_ws/src/team6_jikji -> ../projects/team6_JIKJI/.ros2_src` (`jikji_interfaces`, `jikji_runtime_ros`, `jikji_bringup`, `jikji_control_ros`) built with `-DPython3_EXECUTABLE=/usr/bin/python3`.
   - Connect Isaac Lab tasks exclusively as an Out-of-Tree editable package (`modules/training/residual_rl/jikji_isaaclab`, `setuptools.build_meta`, `--no-build-isolation --no-deps -e`).
   - Use **Isaac Sim 6.2 APIs only** (`isaacsim.SimulationApp`, `isaacsim.core.experimental.prims`, `isaacsim.core.simulation_manager.SimulationManager`). Never import deprecated `omni.isaac.*`, `Lula`, or `World`.
4. **Multi-PC & Multi-Arch Portability (`aarch64` DGX Spark / Jetson Orin & `x86_64` Dev PC)**:
   - NEVER hardcode user home paths (e.g., `/home/<username>`) in code, YAML, USD references, or scripts. Resolve paths dynamically via `modules.common.runtime_env.resolver` (`PROJECT_ROOT`, `$JIKJI_ARTIFACTS_DIR`, `$JIKJI_DATA_ROOT`, `$VLLM_URL`).
   - Store heavy local datasets outside the repo in `~/datasets/team6_JIKJI` (`$JIKJI_DATA_ROOT`), exposed via the symlink `artifacts/data_pool`.
5. **Deterministic Real-Time Safety & Verifiers (`0ms` vLLM in `50Hz` Motor Loop)**:
   - All public poses use the **Doosan E0509 Robot Base Frame** (`[m]`, intrinsic ZYZ `[deg]`: `[x, y, z, A, B, C]`).
   - Every robot motion MUST pass through `HardwareSafetyWrapper` (`Layer 1` `2.5mm / 1.0°` step clamp & `<=35mm/s` creep speed + `Layer 2` `1mm` workspace segment & `8mm` `D455f/D405` sphere clearance + `Layer 3` tool CoM check, sub-skill force cutoff -> `10mm` backoff, Tighten-Only Level 3 scaling, and `0ms` `HUMAN_PRESENT` lock).
   - Enforce One-Way Fail-Safe (`RULE_G_01_ONE_WAY_FAILSAFE`): local `vLLM` can NEVER unlock 1st-line pure vision `HUMAN_PRESENT`; `Task 4` (`Zone_H`) requires the hardware Dual Confirmation Gate (`s2_latch_token` + continuous `>= 2.0s` `CLEAR` + `cassette_has_paper`).
6. **Official Target Hardware, Model & Verification Governance (`ADR-008`)**:
   - Official target MFP hardware is **`HP Color Laser MFP 179 series`** (`HP Color Laser MFP 179fnw`, `Type B` with Top ADF; canonical device ID: `hp_color_laser_mfp_179`). Do NOT revert new docs/UI/configs to anonymous neutral names; retain `"color_laser_mfp"` solely as an internal legacy compatibility alias (`LEGACY_TARGET_DEVICE_ALIASES`) for existing `.usd` file paths and historical logs.
   - Official standard local VLM notation across code and docs is **`Qwen3-VL`** (`Qwen/Qwen3-VL-4B-Instruct` pure FP16 / `Qwen/Qwen3-VL-8B-Instruct-AWQ`); record **`Qwen4`** (`Qwen/Qwen4-35B-A3B`) strictly as an `[Option · 시간 여유 시 검토 항목]`.
   - Run `/usr/bin/python3 -m pytest` (including `tests/architecture/test_import_boundaries.py` and `tests/architecture/test_ontology_constitution.py`) after code edits and `/usr/bin/python3 tools/check_doc_links.py` after documentation edits.
7. **Progressive Data Integrity (`Permissive First -> Strict Later Only with User Approval`)**:
   - Default all data validators, manifest parsers, and `qc_gates` to **`permissive / warn_only` (`strict=False`)** during early/mid-stage development so small sample counts or raw episodes never block iteration. Switch to `strict=True` ONLY after explicit user agreement.
8. **Document Versioning & Folder Creation Governance (`V1.0/` 고정 유지 & 신규 폴더 생성 시 사용자 사전 허락 필수)**:
   - When upgrading document versions (`V1.1`, `V1.2`, `V2.0`, etc.), **keep the existing `V1.0/` directory path and `*_V1.0.md` filenames unchanged as stable document addresses**, and update the version number ONLY inside the document's metadata header and `📝 문서 개정 이력` table, syncing to Google Drive in-place (`gdrive mutate update <FILE_ID>`). This prevents folder clutter, broken relative links, and invalidated Google Drive share URLs.
   - **NEVER create a new version folder (e.g., `V1.1/`, `V2.0/`) or new documentation subfolder on your own**: creating any new folder requires **explicit prior permission from the user**.
