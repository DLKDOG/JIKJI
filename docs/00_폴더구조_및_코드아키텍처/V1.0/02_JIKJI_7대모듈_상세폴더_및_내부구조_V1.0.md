# [아키텍처 기준서 02 · V1.0] JIKJI 7대 직교 모듈 전체 폴더 트리 및 모듈별(`1/7 ~ 7/7`) 내부 구조서 — V1.0

* **문서 버전 / 상태**: **`V1.0`** (`ADR-001 ~ ADR-005` 실전화·데이터 프로세싱·다회차 학습 `.pt` 외부 격리 반영 현행화본)
* **작성·개정일**: `2026-12-26` (초판) / `2026-12-28` (`ADR-002 ~ ADR-005` 및 Git 선택 문서 추적 반영)
* **상위 큰 그림 문서**: [`01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`](./01_JIKJI_7대직교모듈_전체큰그림_V1.0.md)
* **연계 의사결정 기록집**: [`decisions/00_ADR_목차_및_작성템플릿.md`](../../09_결정기록_및_계약/adr/00_ADR_목차_및_작성템플릿.md) (`ADR-001` ~ `ADR-005`)
* **연계 누적 토론 로그**: [`04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md`](./04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md)
* **연계 운영 규약**: [`03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md`](./03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md)

---

## 0. 문서 요약 — 본 구조안에 반영된 5대 확정 원칙

1. **`modules/` 하위 순수 영문 7대 직교 모듈 그룹핑**:
   루트 폴더의 혼잡을 막고, 파이썬 즉시 실행성(`Bare-Metal`), 탭 자동완성, `Orin` Docker 선택 복사를 극대화하기 위해 `modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}` 구조를 채택한다.
2. **3대 모듈 경계 헌법 준수**:
   * **`[경계 1]` 분업 & Google Drive `Data Pool` 일원화**: 다중 PC 분업 수집·티칭·실험 모션 코드(`.py`)·Drive `Data Pool` 동기화·정제를 모두 `modules/data/`가 전담하고, `modules/robot_runtime/`은 검수 통과(`curated`)된 공인 위치·시작동작과 모델만 받아 실전 제어에만 집중한다.
   * **`[경계 2]` `Container-Ready, Bare-Metal Native`**: 본체 코드는 컨테이너 유무와 무관하게 설정/환경변수로만 동작하며(`Orin` Docker 이식 시 코드 수정 `0줄`), 정식 단일 창구(`Runtime ↔ Control Tower ↔ vLLM`)와 단독/직결 진단 포트를 모두 기본 내장한다.
   * **`[경계 3]` 형제 모듈 간 직접 `import` 금지**: `modules/` 내 `common`을 제외한 나머지 6개 형제 모듈끼리는 서로의 Python 코드를 직접 `import` 하지 않으며, 오직 파일 산출물과 표준 통신(`ROS 2`, `HTTP JSON`)으로만 연결한다.
3. **3대 외부 루트(`~/ros2_ws`, `~/IsaacLab`, `~/IsaacSim`) 원본 무수정 100% 보장**:
   각 기술 패키지가 별도 루트 폴더로 흩어지지 않고 자기 주인 모듈 안(`common`, `simulation`, `training`, `robot_runtime`, `control_tower`)에 소속되면서도, `.ros2_src/` 내부 심볼릭 링크 게이트와 Out-of-Tree editable 등록을 통해 외부 루트를 단 1줄도 수정하지 않고 빌드·연동한다.
4. **`host (dgx_spark | jetson_orin)` × `mode (sim | real)` 완전 분리**:
   실전 운용 4모듈(`common`, `robot_runtime`, `vllm_service`, `control_tower`)은 `DGX Spark`와 `Jetson AGX Orin`에서 `100%` 동일한 코드로 구동되며, 호스트 차이는 `config/hosts/*.yaml`과 `deploy/orin_docker/`에서만 흡수한다.
5. **대용량 바이너리 · 로컬 학습 데이터 외부 격리 (`~/datasets/team6_JIKJI/` + `artifacts/data_pool` 심볼릭 링크)**:
   Google Drive `05_데이터풀`에서 내려받는 원본과 고속 학습용 데이터는 코드 폴더(`team6_JIKJI/`) 압축·복사 시 딸려가지 않도록 프로젝트 바깥 **`~/datasets/team6_JIKJI/`**(`JIKJI_DATA_ROOT`로 변경 가능; 내부 `01_drive_cache/` + `02_training_ready/`)에 실제 저장하고, `team6_JIKJI/artifacts/data_pool`은 심볼릭 링크 통로로만 연결한다. 출하 모델(`models/`)과 주행 로그(`logs/`) 역시 `.gitignore` 처리된 `artifacts/` 아래에서 관리한다.

---

## 1. `team6_JIKJI/` 전체 디렉터리 마스터 트리 (Top-to-Bottom Overview)

```text
team6_JIKJI/
├── modules/                        # ★ 7대 직교 핵심 코드 모듈 구역
│   ├── common/                     #   [1/7] 공통 규격 · 3D 기하 수식 · 스키마 · ROS 2 메시지 (전 환경 공통 경량 커널)
│   ├── data/                       #   [2/7] 분업 수집 · 모션 실험(motion_lab) · Drive Data Pool · 정제/QC
│   ├── simulation/                 #   [3/7] 공인 가상 복합기·로봇 USD · Isaac Lab 에셋 & Isaac Sim 6.2 트윈
│   ├── training/                   #   [4/7] 비전 증류(YOLO) · 모방(ACT) · 잔차 RL(IsaacLab) · 교사 LLM 코칭
│   ├── robot_runtime/              #   [5/7] Tier 2 실시간 비전·시작동작·7대 소형두뇌(.trt)·FSM·3중 안전 가드
│   ├── vllm_service/               #   [6/7] 독립 로컬 vLLM 추론 서버 (.venv 기본 / Orin Docker 호환 · 25.6GB 캡)
│   └── control_tower/              #   [7/7] Tier 1 상위 관제 오케스트레이터 · Mission Control 웹 UI · 토너 무게 DB
│
├── config/                         # ★ 호스트 × 모드 직교 설정 계층
│   ├── workcell_common.yaml        #   • 5대 Zone(C/R/L/H/G) · 안전 한계 · 기기 중립(color_laser_mfp) 공통 상수
│   ├── hosts/                      #   • 구동 PC별 하드웨어 프로필 분리
│   │   ├── dgx_spark.yaml          #     - DGX GPU .trt 캐시 경로, DGX vLLM 0.21(~25.4GiB)·max_num_seqs 5 프로필
│   │   └── jetson_orin.yaml        #     - Orin GPU .trt 캐시 경로, Orin vLLM 0.40(25.6GB)·max_num_seqs 5 프로필
│   └── modes/                      #   • 연결 월드별 어댑터 프로필 분리
│       ├── sim.yaml                #     - Isaac Sim 6.2 디지털 트윈 브릿지 연결 설정
│       └── real.yaml               #     - 실물 E0509(micro_transport 스위치) · RH-P12-RN · RealSense 3종 연결 설정
│
├── artifacts/                      # ★ 산출물 · 데이터 로컬 연결 창고 (.gitignore 처리 — 코드 저장소 용량 오염 0%)
│   ├── data_pool -> ~/datasets/team6_JIKJI  # ★ 실제 대용량 파일은 프로젝트 외부 고속 NVMe(JIKJI_DATA_ROOT)에 저장!
│   │   ├── 01_drive_cache/         #     - ① Drive '05_데이터풀' 다운로드 원본 보관 (01_객체인식 / 02_로봇모션 / 03_공통실측)
│   │   ├── 02_training_ready/      #     - ② 불변 버전 폴더별(v1/v2) 정제 학습 데이터셋 (Training 초고속 로드)
│   │   └── 03_training_runs/       #     - ③ [ADR-005] 다회차 반복 학습 중간 .pt · TensorBoard · 영상 (~/IsaacLab 무오염)
│   ├── training_runs -> ~/datasets/team6_JIKJI/03_training_runs  # ★ 4대 학습(RL/ACT/YOLO/LoRA) .pt 창고 직통 링크!
│   ├── models/                     #   • Drive 08_학습모델_동결규칙_및_검증리포트 연동 번들 & 로컬 캐시
│   │   ├── releases/               #     - 승격 출하본: *.onnx(+ 재학습 시드용 우승 *_best.pt 1개 + run_lineage.json), skill_spec.json, rules_frozen.md
│   │   └── trt_cache/              #     - 호스트 자동 빌드 캐시: dgx_spark/*.trt vs jetson_orin/*.trt
│   └── logs/                       #   • 런타임 블랙박스 운행 로그(events.jsonl, rosbag2 *.mcap) & 벤치마크 리포트
│
├── deploy/                         # ★ 최종 엣지 이식 포장재 구역 (평소 Bare-Metal 개발 시에는 신경 쓸 필요 없음)
│   └── orin_docker/                #   • Jetson AGX Orin(JetPack/L4T) 컨테이너 이식 전용
│       ├── Dockerfile.runtime      #     - modules/{common, robot_runtime, control_tower} 패키징 (코드 수정 0줄)
│       ├── Dockerfile.vllm_orin    #     - modules/{common, vllm_service} L4T vLLM 패키징 (--gpu-memory-utilization 0.40)
│       └── docker-compose.orin.yml #     - Orin 64GB 통합 메모리/실시간 스케줄링(SCHED_FIFO)/장치 마운트 오케스트레이션
│
├── .ros2_src/                      # ★ colcon 전용 안전 심볼릭 링크 게이트 (setup_env.sh 자동 관리)
│   ├── jikji_interfaces -> ../modules/common/ros2_interfaces/jikji_interfaces
│   ├── jikji_runtime_ros -> ../modules/robot_runtime/ros2/jikji_runtime_ros
│   ├── jikji_bringup     -> ../modules/robot_runtime/ros2/jikji_bringup
│   └── jikji_control_ros -> ../modules/control_tower/ros2/jikji_control_ros
│
├── scripts/                        # ★ 다중 PC 호스트(Bare-Metal) 원클릭 세팅 & 직접 실행 스크립트
│   ├── setup_env.sh                #   • ros2_ws 링크(/usr/bin/python3 빌드) + IsaacLab editable 등록 원클릭 세팅
│   ├── isaacsim_env.sh             #   • ROS_DISTRO 격리 클린 서브셸 Isaac Sim 6.2 런처
│   ├── run_runtime.sh              #   • Robot Runtime 호스트 실행 (--host --mode --supervisor 선택)
│   ├── run_vllm_host.sh            #   • vLLM Service 호스트 전용 .venv 프로세스 기동 (Docker 불필요)
│   └── run_control_tower.sh        #   • Control Tower(오케스트레이터 + 웹 UI + 무게 DB) 호스트 기동
│
├── tools/                          # ★ 문서 · 저장소 거버넌스 유틸리티
│   ├── sync_gdrive_docs.py         #   • Google Drive 공식 문서(V1.0*) 선별 동기화 (Data Pool 제외)
│   ├── push_adr_to_gdrive.py       #   • 확정 ADR 문서 Drive 업로드 도구
│   └── check_doc_links.py          #   • 마크다운 상대경로 링크 무결성 감사기
│
├── tests/                          # ★ 자동 품질 · 아키텍처 경계 파수꾼
│   ├── architecture/               #   • test_import_boundaries.py (형제 모듈 간 불법 Python import 자동 적발!)
│   ├── unit/                       #   • 각 모듈 순수 로직(수식, 물리 Verifier, 안전 클램프, 보팅 합의 등) 단위 테스트
│   └── integration/                #   • 호스트별 vLLM 왕복 연동 & 50Hz 무간섭 자가진단 테스트
│
├── docs/                           # ★ 공식 문서 (00_아키텍처[ADR 포함]·01_PRD·02_전략문서는 Git+Drive 동시 추적 / 03_~04_는 Drive 전담)
├── notes/drafts/                   # ★ 로컬 전용 아키텍처 토론 · 스크래치 노트 (Git / Drive 미연동)
├── AGENTS.md                       # AI 에이전트 & 팀원 개발 헌법
├── pyproject.toml                  # 루트 공통 개발 도구(pytest, ruff) 및 modules/ 경로 설정
└── README.md
```

---

## 2. 7대 모듈별(`1/7 ~ 7/7`) 상세 내부 구조 및 책임 명세

---

### `[1/7]` `modules/common/` — 공통 규격 · 기하 수식 · 스키마 바닥 모듈 *(기확정)*

* **구동 대상**: 전 호스트(`DGX`, 팀원 PC, `Orin`) · 전 가상환경(`ROS 2`, `IsaacLab`, `vLLM .venv`, `Orin Docker`) 100% 공통
* **공용 폴더 작성 규칙 (오해 주의)**:
  * `torch`(`training/` 전담), `cv2`(`data/`·`robot_runtime/` 전담), `isaacsim`/`isaaclab`(`simulation/`·`training/` 전담), `vllm`(`vllm_service/` 전담), `rclpy`(`robot_runtime/`·`control_tower/`·`data/` 전담) 등 **전문 라이브러리는 각 해당 모듈에서 100% 주력으로 사용**한다.
  * 단, **모든 모듈이 다 함께 불러다 쓰는 이 `modules/common/` 공용 폴더 내부 파일에만** 특정 환경 전용 라이브러리를 섞어 넣지 않고 순수 Python + `numpy` + `PyYAML`로만 작성한다 *(예: `Isaac Sim`이 설치되지 않은 `Jetson Orin`이나 `ROS 2`가 없는 `vLLM` 가상환경에서 `common`의 좌표 공식을 불러올 때 `ModuleNotFoundError`가 나지 않도록 보장하기 위함)*.

```text
modules/common/
├── io_png.py                # 외부 C 패키지 무의존 순수 표준 라이브러리 8-bit RGB / 16-bit Depth PNG 리더·라이터
├── math3d/
│   ├── transforms.py        # 두산 E0509 베이스 좌표계([m], intrinsic ZYZ [deg]) <-> SE(3) 행렬/쿼터니언 SLERP
│   ├── ortho6d.py           # 소형 두뇌 신경망용 연속 6D Ortho-Rotation <-> RPY/ZYZ 변환
│   ├── seam_delta.py        # Anchor Pose D405 재측정 6축 상대 오차(seam_delta_6d) 공식 (학습==실기 100% 일치)
│   └── pinhole_projection.py # [ADR-003] 표준 광학축(+X 우,+Y 하,+Z 광축) 핀홀 3D 역투영·재투영 & Depth Z-Buffer 가시성 판정
├── workcell/
│   ├── zones.py             # 5대 Zone(C/R/L/H/G) 경계, 전면 3구역 Mutex 식별자, color_laser_mfp 상수
│   └── collision_spec.py    # 손목 D455f + 그리퍼 D405 브래킷 외곽 충돌 구체(robot_spheres, 19.8cm TCP->Link-6 역변환)
├── contracts/
│   ├── skill_specs.py       # 7대 접촉 소형 두뇌(1-A ~ 4-B) 관측 벡터 차원·순서·출력 클램프·백오프 축 명세
│   ├── tier1_schemas.py     # JIKJI_DISPATCH_V1.0, JIKJI_ADVISORY_V1.0, 토너 무게 DB 레코드 JSON 스키마
│   └── data_manifest.py     # Data Pool(manifest.json 기본 / yaml 호환) & robo_pendant 원시 수집 세션 계약 (strict=False 기본)
├── runtime_env/
│   └── resolver.py          # 하드코딩 경로 0건! 환경변수(JIKJI_ARTIFACTS_DIR, VLLM_URL) 및 host×mode 설정 해석기
└── ros2_interfaces/
    └── jikji_interfaces/    # colcon 전용 순수 ROS 2 IDL(.msg / .srv / .action) 정의 패키지
```

---

### `[2/7]` `modules/data/` — 분업 수집 · 로봇 모션 실험 · Drive `Data Pool` · 정제소 *(기확정)*

* **구동 대상**: `DGX Spark` 및 데이터/모션을 분업 수집하는 모든 팀원 PC (`robot_runtime` 없이 단독 실행 가능하며, 범용 가상 펜던트 `robo_pendant`와는 코드 `import` 없는 단일 원시 세션 폴더 계약으로만 연결 — `ADR-003`)
* **취급 4종 자산**: ① 비전 원본 RGB + `16-bit` Depth(`mm`) + `link_6` 원천 포즈(`poses.jsonl` / `.mcap`), ② 로봇 기준 위치(`OBS_*`/`Anchor` `YAML`), ③ `50Hz` 무왜곡 움직임·외력 로그(`raw_contact_50hz.jsonl`, `parquet` 호환), ④ 실험/수집 로봇 움직임 코드(`.py`)
* **데이터 무결성 점진 적용 원칙 (`Permissive First` ★ 필수)**:
  * **개발 초기 단계(`qc_mode="permissive"` 기본값)**: 데이터가 적은 초기에는 엄격한 무결성 검사나 품질 컷오프로 실행·학습이 막히지 않도록 **하드 탈락/에러 차단을 금지하고 경고 로그(`WARN`)만 출력한 채 전량 통과**시킨다 (`raw` 데이터의 학습/실험 직결 투입도 허용).
  * **성숙 단계(`qc_mode="strict"`)**: 데이터가 충분히 모이고 전체 파이프라인 수준이 올라온 뒤, **사용자와 명시적으로 협의·합의한 시점에만** 엄격한 무결성·승격 게이트를 활성화한다.

```text
modules/data/
├── collectors/              # ① 현장 경량 분업 수집 · 티칭 도구
│   ├── camera_sweep.py      #   • 로봇 장착 듀얼 카메라(D405+D455f) 스윕 & 저울 LCD 버스트 세션 메타 생성기 (노출·WB·Emitter ON 고정)
│   ├── pose_teacher.py      #   • 로봇 OBS_* / Anchor Pose 위치 티칭 및 Hand-Eye / 중량·저항력 실측 기록
│   └── motion_recorder.py   #   • 로봇 구동 중 50Hz 위치·외력 토크·그리퍼 전류 + D405 프레임 동기 녹화
├── motion_lab/              # ② 수집·실험용 로봇 움직임 코드(.py) 작업장 (로그와 세트로 Data Pool에 패키징)
│   ├── sweep_motions/       #   • 로봇 자동 원뿔 촬영 스윕 모션 스크립트
│   ├── macro_candidates/    #   • 전면 커버 90° 개폐·카세트 인출·저울 수평 안착 등 시작동작 실험 스크립트
│   └── micro_trick_seeds/   #   • PaperEdgeAssist(용지 마찰 들뜸) 등 비파지·복구 미세 모션 시드 코드
├── pool_sync/               # ③ Google Drive '05_데이터풀_객체인식_로봇모션' 전용 패키저 & 동기화기 (문서 동기화와 완전 분리)
│   ├── packager.py          #   • [영상 + 위치 YAML + 움직임 로그 + 당시 모션 .py] 4종 세트 아카이브(무의존 .tar.gz 기본 / .tar.zst 호환)
│   └── gdrive_pool.py       #   • Drive 05 하위(01_객체인식 / 02_로봇모션 / 03_공통실측) 양방향 list / push / pull / unpack CLI
├── processors/              # ④ 오프라인 세척 · 정제 · 학습셋 변환기 (ADR-003)
│   ├── png_io.py            #   • 16-bit Depth(mm) 무손실 입출력 헬퍼
│   ├── vision_extractor.py  #   • 원시 세션/MCAP 언패킹 -> 블러(Laplacian) & 중복(SSIM/TF) 제거 -> 클립 단위 Split(80/10/10)
│   ├── contact_trimmer.py   #   • Dead-Time Trim Only(등속 retime 금지로 50Hz 힘-시간 파형 원형 보존) + 2~5mm 접근 키포즈 추출
│   ├── subskill_compiler.py #   • 원시 50Hz 로그 -> seam_delta_6d, Z_stack, d_clear, jam_flag, a_prev 7대 소형 두뇌 텐서 컴파일러
│   └── dataset_exporter.py  #   • YOLO 학습셋 / 소형 두뇌 학습셋 / 저울 gt_weight_g 매칭 CSV / 기구 저항력(N) YAML 출하
└── qc_gates/                # ⑤ 점진적 품질 진단 & 자산 승격 도구 (초기 warn_only 비차단 기본 -> 추후 협의 후 strict 전환)
    ├── field_quick_qc.py    #   • 현장 촬영 참고용 경량 상태 요약 (초기에는 탈락/차단 없이 수치 리포트만 표시)
    └── promotion_gate.py    #   • 데이터 성숙기 사용자 협의 후 활성화하는 정식 무결성·승격 검사기 (초기엔 raw 직결 허용)
```

---

### `[3/7]` `modules/simulation/` — 공인 가상 워크셀 디지털 트윈 세트장 *(권장안)*

* **구동 대상**: `DGX Spark` (및 `Isaac Sim 6.2` 설치 개발 PC)
* **핵심 역할**: 학습(`Training`)과 가상 동작 확인(`Robot Runtime --mode sim`) 양쪽이 공유하는 **단일 가상 복합기·로봇 원본** 관리

```text
modules/simulation/
├── usd/                     # ① 공인 3D 물리 에셋 단일 원본 (상대경로 참조 전용)
│   ├── props/               #   • 관절형 color_laser_mfp.usd (90° 커버, ±5mm 4색 토너레일, 하단 카세트, 스프링 버튼)
│   │                        #   • Zone R 경사형 빈 박스, Zone L 파란색 LCD 전자저울, 4색 토너, A4 용지
│   ├── robots/              #   • e0509_rhp12rn_dualcam.usd (손목 D455f + 그리퍼 D405 외곽 충돌 구체 내장)
│   └── scenes/              #   • jikji_workcell_5zones.usd (Zone C/R/L/H/G 실물 배치 동일 풀 세트장)
├── twin_calibration/        # ② 실물 실측치 -> USD 물리 동기화기
│   └── apply_real_specs.py  #   • Data(curated_pool) 실측 중량·CoM·슬롯 마찰·클릭 반력 YAML을 USD 조인트에 주입
├── asset_manifest/          # ③ [플러그 A: 학습 공급용] Training(Isaac Lab) 참조용 에셋 레지스트리
│   └── usd_registry.yaml    #   • 파이썬 결합 없이 병렬 강화학습용 부품 USD 상대경로 및 조인트/구체 명칭 제공
└── isaacsim_twin/           # ④ [플러그 B: 가상 동작 확인용] Isaac Sim 6.2 풀 디지털 트윈 런처
    ├── workcell_runner.py   #   • Isaac Sim 6.2 신규 API 기반 풀 워크셀 구동 및 카메라·커버 충돌(0건) 감사기
    └── ros2_sim_bridge.py   #   • 실물 E0509 / 그리퍼 / 카메라 3종과 100% 동일한 가상 ROS 2 토픽·서비스 제공
```

---

### `[4/7]` `modules/training/` — AI 모델 · 소형 두뇌 · 동결 규칙 생산 공장 *(권장안 ★ 신규 상세)*

* **구동 대상**: `DGX Spark` 전용 (`Jetson Orin` 미배포 — 무거운 학습 프레임워크 및 `ml-amp` 라이선스·외부 교사 API 키 완전 격리)
* **핵심 설계 포인트**:
  1. 서로 파이썬/PyTorch 버전이 충돌하기 쉬운 **4대 학습 파이프라인(`비전 증류` · `ACT 모방학습` · `Isaac Lab 강화학습` · `교사 LLM 코칭`)을 완전히 독립된 하위 폴더(각자 독립 `.venv` / `IsaacLab` 런타임 실행 가능)**로 분리한다.
  2. 어느 파이프라인에서 학습한 모델이든 반드시 마지막 **`exporter/`(출하 관문)**를 통과하여 **표준 `.onnx` + `skill_spec.json` (수치 오차 `< 1e-3` 검증 통과본)** 및 **`rules_frozen.md`** 형태로만 `artifacts/models/releases/`에 납품한다.

```text
modules/training/
├── lineage.py               # ★ [ADR-005] 버전별 데이터셋 해석, 03_training_runs 회차별 폴더 할당 & run_lineage.json 자동 기록기
├── vision_distill/          # ① [전략 01 파트 A] 파운데이션 교사 증류 & 학생 비전 학습 (독립 .venv 가능)
│   ├── auto_labeler/        #   • 1단계 Grounding DINO + SAM 2 자동 마스크/박스 + 3D Depth 평면 검증 필터
│   ├── keypoint_merger/     #   • 2단계 고유 조작점(K=3) 병합 & auto_project_k3.py(대표 1장 클릭 -> 다각도 3D 자동 투영 + Depth Z-Buffer + SAM 2 점 프롬프트, fliplr=0.0 강제!)
│   └── yolo_student/        #   • D455f 전역 상태 학생 · D405 조작 Pose/Seg 학생 · 경량 LCD ROI 학생 학습 스크립트
│
├── imitation_act/           # ② [전략 03] 7대 접촉 소형 두뇌 기준 모방학습 (LeRobot ACT, pi_IL)
│   ├── configs/             #   • 7대 소형 두뇌별(1-A Visuomotor RGB-D / 1-C~4-B Low-Dim seam_delta) ACT 하이퍼파라미터
│   └── train_act.py         #   • Action Chunking(K=15~25) & Temporal Ensembling 기준 정책 학습 및 체크포인트 저장
│
├── residual_rl/             # ③ [전략 03] 잔차 강화학습 (Isaac Lab 3.0 Out-of-Tree 확장 패키지 내장!)
│   ├── jikji_isaaclab/      #   • ★ ~/IsaacLab 무수정 editable 등록 패키지 (setuptools.build_meta, isaaclab.tasks)
│   │   ├── pyproject.toml   #     - --no-build-isolation --no-deps -e 호환 메타데이터
│   │   └── src/jikji_isaaclab/
│   │       ├── env_assets/  #     - modules/simulation/asset_manifest/usd_registry.yaml 상대경로 로더
│   │       └── tasks/       #     - Anchor Pose 즉시 리셋 마이크로 환경 · 동결 ACT + alpha*Residual RL 결합
│   │                        #     - 6항 접촉 보상(끼임 백오프 스위치 r_unjam) · 3단계 모래주머니 악조건 DR(정답 컨닝 금지)
│   └── scripts/
│       └── train_skill.sh   #   • RSL-RL 병렬 학습 실행 및 Omniverse 5초 종료 행(Hang) 자동 방어 래퍼
│
├── teacher_coach/           # ④ [전략 04] 오프라인 프론티어 교사 LLM 3종 코칭 (Gemini 4 Carbon/Neon, Opus 5.5)
│   ├── phase1_micro_solve/  #   • [안 B 선행] SOLVE형 2-Tool(D405 query_points + 1~5mm move_eef) 오프셋 복구 시드 증강
│   ├── phase2_ml_amp/       #   • [안 A 후속] embodiment_e0509.py + Anchor 리셋 LinkClient (비파지 트릭 .py 자율 탐색,
│   │                        #     Isaac Lab RL 보상/커리큘럼 패치 코칭, 실기 rosbag2 미세 실패 부검 -> 핀포인트 DAgger)
│   └── merge_and_freeze.py  #   • 3x5 롤아웃 >=2회 반복 입증 규칙만 추출하여 'rules_frozen.md' 영구 동결 생성
│
├── vlm_lora/                # ⑤ [전략 04 제9.3절] 로컬 vLLM용 Qwen3-VL 핀포인트 멀티모달 LoRA 파인튜닝 (선택/보강)
│   ├── build_sft_jsonl.py   #   • Data Pool의 [저울 LCD 35% + 한국어 디스패치 40% + 시각 예외 25%] 통합 SFT 셋 변환
│   ├── configs/             #   • Qwen3-VL-4B-Instruct 순정 BF16 LoRA 학습 설정 (ViT 동결 + Projector & LLM 튜닝)
│   └── train_and_merge.sh   #   • LoRA 학습 후 재양자화 없이 순정 FP16 단일 모델로 정적 병합(merge)해 exporter 전달
│
└── exporter/                # ⑥ 단일 공식 출하 품질 관문 (artifacts/models/releases/ 납품 심판 · ADR-005)
    ├── export_onnx.py       #   • PyTorch(.pt) -> 표준 ONNX(.onnx) 변환 및 원본 대비 출력 오차(< 1e-3) 자동 검증
    └── bundle_release.py    #   • [.onnx + 재학습 시드용 우승 *_best.pt 1개 + run_lineage.json + skill_spec.json] 승격 번들 출하 (Orin엔 .onnx만 전달)
```

---

### `[5/7]` `modules/robot_runtime/` — Tier 2 실시간 로봇 실행 · 비전 · 안전 몸체 (`30~50Hz`) *(권장안 ★ 신규 상세)*

* **구동 대상**: `DGX Spark` (`mode=sim` 및 `mode=real`) & `Jetson AGX Orin 64GB` (`mode=real`) **`100%` 동일 코드**
* **핵심 설계 포인트**:
  1. **`vLLM`이나 `Control Tower`가 전혀 켜져 있지 않아도 이 모듈 하나만으로 100% 단독 기동**되어, 개별 소형 두뇌 1개 테스트(`run_subskill`)부터 단일 Task 전체 완주(`run_task`)까지 즉시 수행할 수 있는 **`cli/` 및 `supervisor_port/`(단독/직결/관제탑 교체 플러그)**를 정식 내장한다.
  2. 비전 인식기(`W2 ArUco Stub` ↔ `W3+ 학생 YOLO .trt`)와 로봇 하드웨어(`Sim` ↔ `Real`) 모두 코드 수정 `0줄` **플러그인 스왑** 구조로 분리한다.
  3. 모든 모터 이동 명령은 예외 없이 **`safety/`(3중 결정론적 하드웨어 안전 래퍼)**를 통과해야만 실제 로봇/시뮬레이터로 송신된다 (`vLLM` 실시간 루프 개입 `0ms`).

```text
modules/robot_runtime/
├── perception/              # ① [전략 01 파트 A + 전략 02 파트 B] 실시간 비전(30Hz) & 이음매 오차 0 리셋
│   ├── detectors/           #   • 플러그인 스왑: trt_student.py(실물 YOLO .trt + 순정 hand/person) & aruco_stub.py(오프라인 단위테스트용 Mock)
│   └── geometry_3d/         #   • Hand-Eye TF2 변환, 그리퍼 D405 초근접 역투영 ANCHOR_RESET(seam_delta_6d 오차 0 초기화),
│                            #     백색 용지 외곽 평면 보간, Zone R 빈 박스 적층고 Z_stack, 3D 점유(HUMAN_PRESENT/UNKNOWN_OBJECT)
│
├── macro_motions/           # ② [전략 02] 사람 고정 시작동작(Macro Motion) 결정론적 배달기
│   ├── approved_motions/    #   • Data(curated_pool)에서 승격·납품된 공인 기준 자세(OBS_*, Anchor) 및 확정 시작동작 명세
│   └── macro_executor.py    #   • 전면 3구역 Mutex 확인 후 목표 Anchor Pose까지 무충돌 배달(<= +-10mm) 및 t_settle 정착 대기
│
├── micro_skills/            # ③ [전략 03] 7대 접촉 소형 두뇌(Micro 5~15cm, 30~50Hz) 실시간 실행기
│   ├── trt_engine_loader.py #   • 출하 .onnx를 현재 호스트(dgx_spark / jetson_orin) 전용 로컬 .trt(FP16) 캐시로 자동 컴파일·상주 로드(<5ms)
│   ├── paper_edge_assist.py #   • Task 1-A 용지 완전 밀착(can_pinch==false) 시 실리콘 패드 마찰 들뜸 전처리 모션
│   └── skill_runner.py      #   • common.contracts.skill_specs에 맞춘 50Hz 관측 조립 -> .trt 추론 -> 안전 래퍼 전달
│
├── fsm_verifiers/           # ④ [전략 02·03·04] 물리 Verifier 기반 고속 로컬 FSM (< 2ms 즉각 바통 터치)
│   ├── sub_verifiers.py     #   • HysteresisLatch 기반 7대 소형 두뇌별 무오탐 물리 성공 판정(전류·6축 외력·깊이·비전 상태) & <=2회 자동 백오프 재시도
│   ├── front_zone_mutex.py  #   • Zone C 복합기 전면 3구역(배지부 / 90° 토너 베이 / 하부 카세트) 상호배제 잠금기
│   └── task_fsm.py          #   • 4대 Core Task 로컬 상태기계, Task 4 이중 확인 게이트(s2_latch_token 발급 유일 SSOT!), 최종 Task Verifier
│
├── safety/                  # ⑤ [전략 02·03 · ADR-002] 3중 결정론적 하드웨어 안전 래퍼 (모터 명령 필수 최종 관문!)
│   ├── kinematic_clamp.py   #   • [Layer 1] SE(3)/쿼터니언 SLERP 기반 스텝 변위(2.5mm / 1.0°) 클램프 & 접촉 3cm 이내 creep 속도(<=35mm/s) 강제
│   ├── workspace_guard.py   #   • [Layer 2] 5대 Zone 경계(1mm SE(3) 보간) 및 19.8cm TCP->Link-6 역변환 후 D455f·D405 충돌 구체 5개 간섭 컷오프(8mm)
│   └── force_human_guard.py #   • [Layer 3] 툴 중량/CoM 검증, 외력 초과 시 TCP -Z(접근 반대 10mm 후퇴 + SubSkill 축 오버라이드) 백오프, HUMAN_PRESENT 0ms 잠금
│
├── ports_and_adapters/      # ⑥ 하드웨어(Sim/Real) & 상위 연동(단독/직결/관제탑) 플러그 어댑터 + 블랙박스 로거
│   ├── hardware_real/       #   • 실물 두산 E0509(move_macro_sync / stream_micro_step 분리), 로보티즈 RH-P12-RN, RealSense 3종
│   ├── hardware_sim/        #   • 가상 리허설 시 modules/simulation(isaacsim_twin) 가상 ROS 2 인터페이스 연결 어댑터
│   ├── supervisor_port/     #   • ★ 3모드 교체형 정식 포트: standalone_cli.py(단독 기본) | direct_vllm.py(직결 디버깅) | control_tower_ros.py(정식 단일 창구)
│   └── blackbox_logger.py   #   • 설정 SHA-256 지문 + 이벤트 JSONL + 실패 시 부검용 rosbag2 MCAP 자동 저장(-> artifacts/logs/)
│
├── cli/                     # ⑦ 단독 개발·현장 고장 진단용 직접 실행 CLI (관제탑/vLLM OFF 상태 즉시 구동)
│   ├── run_subskill.py      #   • 학습 직후 특정 소형 두뇌 1개(예: 3-D)만 Anchor Pose에서 핀포인트 단독 검증
│   └── run_task.py          #   • 단일 Core Task(1~4) 단독 완주 및 Hand-Eye / REF_ARUCO_BASE 1-Pose 상시 점검
│
└── ros2/                    # ⑧ colcon 빌드용 ROS 2 런타임 패키지 (.ros2_src 심볼릭 링크 연결)
    ├── jikji_runtime_ros/   #   • 실시간 비전·로컬 FSM·안전 제어 ROS 2 노드 래퍼
    └── jikji_bringup/       #   • host(dgx_spark/jetson_orin) & mode(sim/real) 통합 Launch 파일
```

---

### `[6/7]` `modules/vllm_service/` — 독립 로컬 VLM 인지 추론 서버 *(권장안 ★ 신규 상세)*

* **구동 대상**: `DGX Spark` (단독 벤치마크 + `Sim`/`Real` 풀스택 연동) & `Jetson AGX Orin 64GB` (`Real` 풀스택 연동)
* **핵심 설계 포인트 (`ADR-002`)**:
  1. **`vllm_service` 2-단 서빙 구조 (`ROS 2` 비의존)**: 외부 `:8000` JIKJI 게이트웨이(`ThreadingHTTPServer`)와 내부 `127.0.0.1:8001` `vllm serve`로 분리하여 게이트웨이 프롬프트·보팅 로직 수정 시 `20초` 모델 재로딩 없이 즉시 반영하며(`--engine-only / --gateway-only / --mock`), 평소에는 `vllm_service/.venv`(또는 `$JIKJI_VLLM_VENV`)로 구동하고 `Orin` 이식 시에만 `Dockerfile.vllm_orin`으로 감싼다.
  2. **`Zero-Interference Contract` & 실효 메모리 `≤ 25.6 GB` 통일**: 양대 호스트 실효 상한을 `≤ 25.6 GB`로 맞춰 **`DGX Spark = 0.21`(`≈ 25.4 GiB`) / `Jetson Orin = 0.40`(`25.6 GB`)**을 적용하고, 저울 LCD 5~7장 확증 편향을 막기 위해 **`--max-model-len 4096 --max-num-seqs 5 --enforce-eager` 단일 이미지 독립 병렬 배치 추론(`~0.6초`)**을 수행한다. *(신규 `Qwen4-35B-A3B`는 총 저장 파라미터 `~56.8B`·`CUDA 13.2+` 요구로 실기 주력에서 기각하고 `Qwen3-VL-4B-Instruct` FP16을 표준 주력으로 확정)*

```text
modules/vllm_service/
├── launchers/               # ① 양대 호스트(DGX & Orin) 로컬 엔진 기동기 & 메모리 격리 설정 (공식 표준: Qwen3-VL)
│   ├── serve_dgx_venv.sh    #   • DGX Spark Bare-Metal .venv 기동기 (표준 Qwen3-VL-4B-FP16 / 8B-AWQ + 여유 시 Option Qwen4 등 교체 테스트 지원)
│   └── serve_orin_cfg.yaml  #   • Jetson AGX Orin 64GB 전용 Qwen3-VL 파라미터 (0.40 캡, float16 무양자화 병합본 또는 8B-AWQ)
│
├── knowledge_bank/          # ② 동결 규칙 로더 & 스키마 제약 프롬프트 엔진
│   ├── frozen_rules_loader.py # • artifacts/models/releases/의 'rules_frozen.md'(교사 전이 지식) 마운트 및 버전 검증
│   └── guided_json.py       #   • common.contracts.tier1_schemas 연동 100% 스키마 보장 Guided JSON 디코딩 래퍼
│
├── capabilities/            # ③ [전략 04·01 & ADR-007] 4대 비동기 인지 추론 모듈 (모션 중 호출 절대 없음, 정지 시에만 수행)
│   ├── intent_dispatcher.py #   • [모드 B] 자연어 지시 -> JIKJI_DISPATCH_V1.0 정형 작업 큐 변환 (모호/미지원 명령 보류)
│   ├── exception_advisor.py #   • [예외 자문] UNKNOWN_OBJECT / SCENE_BLOCKED 이미지 -> PROCEED | WAIT | STOP
│   │                        #     (단방향 Fail-Safe: 1선 비전 HUMAN_PRESENT 안전 잠금 해제 권한 원천 차단)
│   ├── scale_voting_ocr.py  #   • [Task 3-C] Zone L 파란색 백라이트 전자저울 LCD 5~7장 다수결 보팅 VLM-OCR
│   │                        #     (>=4장 +-1.0g 합의 시 중앙값 채택, 반사광 불일치 시 1cm 시프트 재촬영 코드 반환)
│   └── grounding_parameterizer.py # • [Level 3 · ADR-007] 1-Pass 2D 어포던스([0,1000] bbox+action_point) & 4축 단방향 제어/안전 파라미터 조율
│
├── api_server/              # ④ 경량 HTTP 추론 게이트웨이 (기본 http://localhost:8000)
│   └── app.py               #   • /health, /v1/warmup, /v1/dispatch_intent, /v1/advise_exception, /v1/read_scale_lcd, /v1/ground_and_parameterize
│
└── benchmarks/              # ⑤ 단독 정량 벤치마크 & 양대 호스트 연동 자가진단 스위트
    ├── eval_ab_shadow.py    #   • 표준 Qwen3-VL(4B-FP16 / 8B-AWQ) 파인튜닝 전/후 채점(>=95%, OCR >=98%) 및 [Option] 시간 여유 시 Qwen4 등 신규 모델 비교
    └── check_host_parity.py #   • DGX 및 Orin 각각에서 응답 지연(0.5~2.5s), 스키마 준수율, 50Hz 동시 부하 무간섭(0ms) 검증
```

---

### `[7/7]` `modules/control_tower/` — Tier 1 상위 관제 허브 · 웹 UI · 토너 무게 DB *(권장안 ★ 신규 상세)*

* **구동 대상**: `DGX Spark` (`Sim`/`Real` 통합 관제) & `Jetson AGX Orin 64GB` (`Real` 실전 관제) **`100%` 동일 코드**
* **핵심 설계 포인트**:
  1. **단일 창구 허브 (`ROS 2 ↔ HTTP` 유일 중계기)**: `robot_runtime`과 `vllm_service` 사이를 깔끔히 중계하며, `Task 3-C` 저울 보팅 판독 직후 **토너 무게 DB 적재 + 웹 대시보드 갱신 + 로봇 재장착 진행 회신**을 한 흐름으로 완결한다.
  2. **`vLLM` 무중단 독립성**: 만약 `vllm_service`가 꺼져 있거나 재기동 중이더라도, **`Gate 2` 주력인 모드 A(웹 원클릭 단일 Task 실행), `Task 4` 작업자 보충 완료 인터락 버튼, 실시간 상태 모니터링, 무게 DB 조회는 `100%` 정상 작동**하며 저울 판독도 1차 비전 합의값/수동 확인창으로 안전하게 Fallback한다.

```text
modules/control_tower/
├── orchestrator/            # ① [전략 04 · ADR-002] Tier 1 중앙 작업 지휘 본부 & 단일 창구 중계기
│   ├── dispatch_manager.py  #   • 모드 A(원클릭 즉시 디스패치) / 모드 B(vLLM 자연어 변환) / 모드 C(Option 4 연속 큐 + Task Verifier 게이트)
│   ├── vllm_client.py       #   • 환경변수(VLLM_URL) 기반 vllm_service(:8000) HTTP 클라이언트 및 vLLM OFF 시 안전 Fallback 핸들러
│   └── operator_gate.py     #   • Robot Runtime(Task4DualGateMachine SSOT)이 발급한 s2_latch_token 캐시·검증 중계기
│
├── toner_db/                # ② [전략 04 제7.3절] Task 3-C 토너 무게 이력 영속화 엔진
│   ├── repository.py        #   • toner_weight_history 테이블 SQLite + JSONL + CSV 3중 동시 영속화
│   └── remaining_calc.py    #   • 4색(K/C/M/Y) 공카트리지/만충 기준 잔량(%) 산출 및 3단계(REINSERT_OK >=20% / LOW_TONER_ALERT 15~20% / REPLACE_RECOMMENDED <15%) 판정
│
├── web_ui/                  # ③ [전략 04 제7.2절 · ADR-002] 'JIKJI Mission Control' 무의존 단일 프로세스 웹 대시보드
│   ├── backend_fastapi.py   #   • 외부 패키지 의존성 0개인 표준 ThreadingHTTPServer(REST POST + 10Hz SSE 스트림 + 백그라운드 rclpy 통합)
│   └── frontend/            #   • 경량 웹 대시보드 UI (4대 Task 원클릭 패널, 자연어 입력창, 5대 Zone/3구역 Mutex/안전등급 모니터,
│                            #     Task 4 대형 [용지 보충 완료] 확인 버튼, 4색 토너 무게·잔량 이력 보드)
│
├── kpi_reporter/            # ④ Gate 1~3 공식 평가(20회 반복 시험) 정량 KPI 자동 집계 리포터
│   └── summarize_runs.py    #   • artifacts/logs/ 블랙박스 로그 및 무게 DB를 읽어 성공률·소요시간·OCR 정확도·오출발 0건 리포트 생성
│
└── ros2/                    # ⑤ colcon 빌드용 Tier 1 ROS 2 브릿지 패키지 (.ros2_src 심볼릭 링크 연결)
    └── jikji_control_ros/   #   • /jikji/tier1/dispatch_task(Action), /jikji/tier1/exception_advisory(Service),
                             #     /jikji/mission_control/operator_confirm & status_stream(10Hz) 노드
```

---

## 3. 외부 3대 루트 연결 및 `Orin` 컨테이너 이식 정합성 최종 체크표

| 검증 항목 | 본 상세 구조안에서의 작동 방식 | 기존 제약 통과 여부 |
| :--- | :--- | :---: |
| **`~/ros2_ws` 원본 무수정 & `colcon` 충돌 방지** | `~/ros2_ws/src/team6_jikji -> ../projects/team6_JIKJI/.ros2_src` 상대경로 링크 1개만 생성. `.ros2_src/`에는 오직 ROS 2 패키지 4개(`common`, `robot_runtime`×2, `control_tower`)만 링크되어 `colcon`이 `data`, `training`, `vllm_service`를 건드리지 않음 (`/usr/bin/python3` 고정 빌드). | **100% 통과** |
| **`~/IsaacLab` 원본 무수정 Out-of-Tree** | `modules/training/residual_rl/jikji_isaaclab`을 `isaaclab.sh -p -m pip install --no-build-isolation --no-deps -e`로 등록하며, 에셋은 `modules/simulation/asset_manifest/usd_registry.yaml`을 상대경로로 참조. | **100% 통과** |
| **`~/IsaacSim` 6.2 격리 구동** | `scripts/isaacsim_env.sh`가 `ROS_DISTRO` / `VIRTUAL_ENV`를 해제한 클린 서브셸에서 `modules/simulation/isaacsim_twin/` 및 상대경로 `usd/`를 구동. | **100% 통과** |
| **초기·중기 Docker 미사용 팀원 호환** | 모든 모듈이 `scripts/` 호스트 실행기 및 로컬 `.venv` / 호스트 ROS 2에서 즉시 구동되며, `robot_runtime/cli/`로 상위 모듈 없이 단독 실행·디버깅 가능. | **100% 통과** |
| **최종 `Jetson AGX Orin` Docker 이식** | `deploy/orin_docker/`가 `modules/{common, robot_runtime, vllm_service, control_tower}`와 `config/`만 그대로 `COPY`하여 본체 코드 수정 `0줄`로 컨테이너화. | **100% 통과** |
| **형제 모듈 간 스파게티 참조 차단** | `tests/architecture/test_import_boundaries.py`가 `modules/` 내 `common` 외 형제 폴더 간 상호 `import`를 AST로 검사해 위반 시 즉시 차단. | **100% 통과** |
