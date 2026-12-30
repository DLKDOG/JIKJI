# Team 6 — JIKJI (`team6_JIKJI` · V1.0)

**Doosan E0509 단완 로봇 + ROBOTIS RH-P12-RN(A) + Intel RealSense 3종(`D405`·`D455f`·`D555`)** 기반 **`HP Color Laser MFP 179 series` (`hp_color_laser_mfp_179`, 상단 `ADF` 탑재형) 자율 관리 시스템**의 **7대 직교 모듈(`7-Module Orthogonal Architecture`)** 통합 저장소입니다.

> **헌법 제1조 (단일 표준 온톨로지 SSOT · `AGENTS.md` · [`ADR-008`](./docs/09_결정기록_및_계약/adr/ADR_008_20261230_단일표준온톨로지헌법_정식기기명HP179_CAG매뉴얼지식주입_및_YMCK정책_확정.md) · [`C02`](./docs/09_결정기록_및_계약/contracts/C02_workcell_canonical_ontology_v1.md))**: 각 모듈별 분업 에이전트는 부품/클래스명, `K=3` 키포인트, 기기 상태, VLM 스키마 작업 전 반드시 `config/workcell_ontology.yaml`을 먼저 확인해야 하며, 기능 추가·변경 시 임의 명명 없이 온톨로지 개정부터 논의·반영해야 합니다.

외부 3대 루트(`~/ros2_ws`, `~/IsaacLab`, `~/IsaacSim`) 원본 코드를 단 1줄도 수정하지 않으며, 평소 개발 시에는 Docker 없이 호스트(`Bare-Metal`)에서 즉시 실행되고 최종 `Jetson AGX Orin 64GB` 이식 시에만 `deploy/orin_docker/`로 코드 수정 `0줄` 컨테이너화됩니다.

---

## 1. 최초 1회 원클릭 환경 세팅 (`aarch64` DGX Spark & `x86_64` 팀원 PC 공통)

```bash
cd ~/ros2_ws/projects/team6_JIKJI
bash scripts/setup_env.sh
```

`setup_env.sh` 자동 수행 내역:
1. **외부 고속 데이터 창고 연결**: `~/datasets/team6_JIKJI` (`01_drive_cache/`, `02_training_ready/`) 생성 및 `artifacts/data_pool` 심볼릭 링크 연결
2. **ROS 2 안전 심볼릭 링크 게이트(`.ros2_src/`) 및 빌드**: 오직 ROS 2 패키지 4개(`jikji_interfaces`, `jikji_runtime_ros`, `jikji_bringup`, `jikji_control_ros`)만 `~/ros2_ws/src/team6_jikji -> ../projects/team6_JIKJI/.ros2_src`로 연결해 `/usr/bin/python3` 고정 `colcon build` 수행
3. **Isaac Lab 3.0 Out-of-Tree 등록**: `modules/training/residual_rl/jikji_isaaclab`을 `--no-build-isolation --no-deps -e`로 등록
4. **Isaac Sim 6.2 환경 및 USD 에셋 경로 검증**: `modules/simulation/usd/` 무결성 및 `libgomp.so.1` 프리로드 확인

---

## 2. 7대 직교 모듈 마스터 디렉터리 구조

```text
team6_JIKJI/
├── modules/                        # ★ 7대 직교 핵심 코드 모듈 (형제 간 직접 import 금지 -> common만 공유)
│   ├── common/                     #   [1/7] 공통 규격 · 3D 기하 수식 · 스키마 · ROS 2 IDL (jikji_interfaces)
│   ├── data/                       #   [2/7] 분업 수집 · 모션 실험(motion_lab) · Drive Data Pool · 정제/QC(Permissive 기본)
│   ├── simulation/                 #   [3/7] 공인 가상 복합기·로봇 USD · 에셋 레지스트리 · Isaac Sim 6.2 트윈
│   ├── training/                   #   [4/7] 비전 증류(YOLO) · 모방(ACT) · 잔차 RL(jikji_isaaclab) · 교사 코칭 · Qwen3-VL LoRA
│   ├── robot_runtime/              #   [5/7] Tier 2 실시간 비전·시작동작·7대 소형두뇌(.trt)·로컬 FSM·3중 하드웨어 안전 래퍼
│   ├── vllm_service/               #   [6/7] ROS 2 비의존 독립 로컬 vLLM 서버 (표준 Qwen3-VL · 0.40 메모리 하드 캡)
│   └── control_tower/              #   [7/7] Tier 1 관제 허브 · Mission Control 웹 UI · 3중(SQLite/JSONL/CSV) 토너 무게 DB
├── config/                         # ★ host(dgx_spark | jetson_orin) × mode(sim | real) 직교 설정 계층
├── artifacts/                      # ★ 산출물·모델·로그·데이터 심볼릭 링크 창고 (.gitignore 처리)
│   └── data_pool -> ~/datasets/team6_JIKJI
├── .ros2_src/                      # ★ colcon 전용 4개 ROS 2 패키지 심볼릭 링크 게이트
├── deploy/orin_docker/             # ★ Jetson AGX Orin 64GB 컨테이너 이식 전용 포장재 (본체 코드 수정 0줄)
├── scripts/                        # ★ Bare-Metal 세팅 및 즉시 실행기 (setup_env, isaacsim_env, run_runtime/vllm_host/control_tower)
├── tools/                          # ★ Google Drive 문서 동기화 및 마크다운 링크 감사 도구
├── tests/                          # ★ architecture/ (경계 파수꾼) · unit/ · integration/
├── docs/                           # ★ Google Drive SSOT 공식 문서 (00_ ~ 04_)
└── notes/drafts/                   # ★ 로컬 전용 스크래치 노트
```

---

## 3. 호스트(Bare-Metal) 즉시 실행 & 품질 검증 명령어

```bash
# 1) 아키텍처 경계 파수꾼(형제 불법 import 0건) + 단위/통합 테스트 전수 실행
/usr/bin/python3 -m pytest -v

# 2) [5/7] Robot Runtime 단독 실행 (vLLM & Control Tower가 완전히 꺼져 있어도 100% 구동!)
bash scripts/run_runtime.sh --subskill 3-D --host dgx_spark --mode sim
bash scripts/run_runtime.sh --task TASK_3_TONER_WEIGH --host dgx_spark --mode sim --supervisor standalone_cli

# 3) [6/7] Local vLLM Service 호스트 기동 점검 (표준 Qwen3-VL / Zero-Interference 플래그 확인)
bash scripts/run_vllm_host.sh --dry-run

# 4) [7/7] Control Tower 웹 대시보드 기동 (http://localhost:8088)
bash scripts/run_control_tower.sh --port 8088

# 5) 공식 문서 상대경로 링크 & 한글 NFC 정규화 검사
/usr/bin/python3 tools/check_doc_links.py
```

---

## 4. 필독 아키텍처 기준 문서 (`docs/00_폴더구조_및_코드아키텍처/V1.0/`)

1. [`01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`](./docs/00_폴더구조_및_코드아키텍처/V1.0/01_JIKJI_7대직교모듈_전체큰그림_V1.0.md)
2. [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](./docs/00_폴더구조_및_코드아키텍처/V1.0/02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md)
3. [`03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md`](./docs/00_폴더구조_및_코드아키텍처/V1.0/03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md)
4. [`04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md`](./docs/00_폴더구조_및_코드아키텍처/V1.0/04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md)
5. [`05_워크셀_하드웨어_네트워크_및_카메라연결_규약_V1.0.md`](./docs/00_폴더구조_및_코드아키텍처/V1.0/05_워크셀_하드웨어_네트워크_및_카메라연결_규약_V1.0.md)
6. [`06_팀원PC_x86_64_동일환경구축_및_AI에이전트지시문_V1.0.md`](./docs/00_폴더구조_및_코드아키텍처/V1.0/06_팀원PC_x86_64_동일환경구축_및_AI에이전트지시문_V1.0.md)
7. [`09_결정기록_및_계약/adr/00_ADR_목차_및_작성템플릿.md`](./docs/09_결정기록_및_계약/adr/00_ADR_목차_및_작성템플릿.md) · [`contracts/C02_workcell_canonical_ontology_v1.md`](./docs/09_결정기록_및_계약/contracts/C02_workcell_canonical_ontology_v1.md)
