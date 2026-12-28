# [아키텍처 기준서 01 · V1.0] JIKJI 최상위 「7대 직교 모듈」 전체 구성도 및 실행 워크플로우 — V1.0

* **문서 버전 / 상태**: **`V1.0`** (토론 합의 기반 1차 기준안 — 검토 완료 후 향후 전체 문서 `V2.0` 일괄 승격 예정)
* **상위 기준 문서**: [`JIKJI_6주_과제계획서_V1.0.md`](../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md)
* **하위 상세 구조서**: [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](./02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md)
* **작성·확정일**: `2026-12-26`
* **연계 토론 로그**: [`04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md`](./04_JIKJI_모듈러아키텍처_집중토론기록_V1.0.md)
* **대상 기기 및 하드웨어**: **`컬러 레이저 복합기` (`color_laser_mfp`)** ｜ 단일 팔 **`두산 E0509` + `로보티즈 RH-P12-RN`** ｜ 비전 3종(**`D405` 그리퍼 · `D455f` 손목 · `D555` Zone G**) ｜ 호스트 2종(**`NVIDIA DGX Spark` & `NVIDIA Jetson AGX Orin 64GB`**)

---

## 1. 아키텍처 핵심 설계 철학 (4대 원칙)

1. **책임 중첩 `0%`의 7대 직교 분할 (Orthogonal Modularity)**:
   기술 컴포넌트나 개별 Task 단위가 아니라 **생명주기(데이터 ➔ 시뮬 ➔ 학습 ➔ 실행)와 실시간성/장애 격리(Tier 2 `50Hz` 로봇 몸체 vs 독립 컨테이너 로컬 `vLLM` vs Tier 1 웹 관제탑)**를 기준으로 7개 최상위 모듈을 직교 분리한다.
2. **생산·시뮬 모듈(`DGX` 상주 3모듈)과 실전 운용 모듈(양대 PC 공통 4모듈)의 명확한 분리**:
   * **생산·시뮬 3대 모듈 (`1. Data`, `2. Simulation`, `3. Training`)**: `DGX Spark` 중심 상주(단, `1. Data`의 현장 경량 수집·티칭·모션 실험 도구는 팀원 분업 PC에서도 독립 실행 가능)하며 데이터 정제, 공인 디지털 트윈 제공, AI 모델(`.onnx`) 및 동결 규칙(`rules_frozen.md`) 생산을 전담한다.
   * **실전 운용 4대 모듈 (`0. Common`, `4. Robot Runtime`, `5. vLLM Service`, `6. Control Tower`)**: **`DGX Spark`와 `Jetson AGX Orin 64GB` 양쪽 모두에서 100% 동일한 코드**로 구동된다.
3. **`mode (sim | real)`와 `host (dgx_spark | jetson_orin)` 두 실행 축의 완전 분리**:
   "`real` 모드 = `Jetson Orin`"이라는 고정관념을 배제한다. **`DGX Spark`에서도 가상(`sim`) 통합 검증과 실물 로봇 직결 `Sim-to-Real`(`real`) 통합 검증(`DGX 로컬 vLLM` 연동 포함)을 모두 완결**한 뒤, 마지막에 호스트 PC만 **`Jetson AGX Orin`(`real` + `Orin 로컬 vLLM`)**으로 전환하여 최종 엣지 검증을 수행한다.
4. **3대 외부 루트 무수정 연결 (`Zero External Mutation`)**:
   `~/ros2_ws`, `~/IsaacLab`, `~/IsaacSim` 원본 코드는 단 1줄도 수정하지 않으며, 상대경로 심볼릭 링크와 Out-of-Tree 확장 패키지로만 연결한다.

---

## 2. 최상위 「7대 직교 모듈」 전체 구성도

```mermaid
flowchart TB
    subgraph COMMON["[0. Common] 공통 규격 · 계약 · 기하 커널 (양대 PC · 전 가상환경 공통 경량 공식집)"]
        C0["• E0509 베이스 좌표계/회전 수식 · seam_delta_6d 공식 · 5대 Zone(C/R/L/H/G) 기하 상수\n• 7대 접촉 소형 두뇌 입출력 텐서 명세(skill_spec) · 표준 JSON / ROS 2 인터페이스 스키마"]
    end

    subgraph FACTORY["그룹 A: 생산 · 시뮬레이션 3대 모듈 (DGX Spark 상주 · 1. Data 수집도구는 분업 PC 독립 실행 가능)"]
        M1["[1. Data] 분업 수집 · Drive Data Pool · 정제소\n• 경량 수집/티칭 도구 + Google Drive Data Pool(push/pull)\n• 취급 4종: 이미지/영상 + 로봇 위치 + 50Hz 움직임 로그 + 모션 코드(.py)\n• raw_pool -> 무오염 검수/정제 -> curated_pool 승격 출하"]
        M2["[2. Simulation] 공인 가상 워크셀 세트장\n• 관절형 컬러 레이저 복합기 USD (90° 커버/±5mm 레일/카세트/버튼)\n• 가상 E0509 + RH-P12-RN + D405/D455f 외곽 충돌 구체\n• 학습용(Isaac Lab) & 리허설용(Isaac Sim 6.2) 양방향 플러그"]
        M3["[3. Training] AI 모델 · 동결 규칙 생산 공장\n• 비전 교사 증류 (GroundingDINO + SAM2 -> 학생 YOLO)\n• 7대 접촉 소형 두뇌 학습 (LeRobot ACT -> Isaac Lab Residual RL)\n• 오프라인 교사 LLM 3종 코칭 (안 B 2-Tool -> 안 A ml-amp)"]

        M1 -- "무오염 Golden Dataset" --> M3
        M1 -- "실측 치수 · 질량 · 마찰 YAML" --> M2
        M2 -- "플러그 A: 4,096 병렬 마이크로 접촉 환경" --> M3
    end

    subgraph RUNTIME_STACK["그룹 B: 실전 운용 4대 모듈 (0 + 4 + 5 + 6) — DGX Spark & Jetson Orin 양쪽 100% 동일 구동"]
        M5["[5. vLLM Service] 독립 로컬 VLM 인지 추론 서버\n• 2-단 서빙(:8000 게이트웨이 <-> :8001 vllm serve) · 실효 <=25.6GB 캡(DGX 0.21 / Orin 0.40)\n• rules_frozen.md 탑재 + 단독 벤치마크 & 양대 호스트 연동 자가진단\n• 자연어 디스패치 JSON · 예외 자문(PROCEED/WAIT/STOP) · 저울 5장 독립 병렬 보팅(--max-num-seqs 5)"]
        M6["[6. Control Tower] Tier 1 상위 관제 허브 · 웹 UI · DB\n• 무의존 단일 프로세스(ThreadingHTTPServer + 10Hz SSE + 백그라운드 rclpy + 3중 DB)\n• JIKJI Mission Control 대시보드 (원클릭[vLLM 무관 동작] / 자연어 / 연속큐)\n• Task 4 작업자 보충 완료 신호 중계(토큰 발급 SSOT는 Robot Runtime)"]
        M4["[4. Robot Runtime] Tier 2 실시간 로봇 몸체 (30~50Hz)\n• 실시간 비전(파트 A+B 플러그인) & 그리퍼 D405 Anchor 오차 0 리셋\n• 사람 고정 시작동작(Macro) + 7대 접촉 소형 두뇌(.trt, Micro) 실행기\n• 물리 Sub/Task-Verifier(Task 4 s2_latch_token SSOT) + SE(3)/TCP -Z 3중 안전 래퍼"]

        M6 <-- "HTTP (localhost:8000)\n정지 · 비동기 시점에만 호출" --> M5
        M6 <-- "ROS 2 Action / Service / Topic" --> M4
    end

    M3 == "표준 출하 산출물 번들\n(YOLO.onnx + 7대 subskill_*.onnx + skill_spec.json + rules_frozen.md)" ==> RUNTIME_STACK
    M2 <-- "플러그 B: DGX 가상 통합 리허설 (--mode sim)\n100회 연속 이음매 체이닝 검증" --> M4
    M4 -. "실기 운용 블랙박스 로그 (rosbag2)\n재학습 역환류 (Closed-Loop)" .-> M1
    COMMON -. "표준 규격 참조" .-> FACTORY
    COMMON -. "표준 규격 참조" .-> RUNTIME_STACK
```

---

## 3. 7대 최상위 모듈별 역할 · 실행 환경 · 입출력 계약 명세표

| 번호 / 모듈 | 그룹 | 한 줄 정체성 | 구동 호스트 & 격리 환경 | 입력 ➔ 출력 산출물 계약 | 연계 전략문서 |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **`0. Common`** | **그룹 B**<br>(공통) | **볼트·너트 표준 규격서** | `DGX` & `Orin` 공통<br>*(순수 Python+`numpy`+`YAML`만 사용 — `torch`/`isaac`/`vllm` 등은 각 전담 모듈에서 사용)* | 전 모듈에 동일한 좌표계 수식, `seam_delta_6d` 공식, 5대 Zone 상수, 텐서/JSON/ROS 2 스키마 공급 | 전 문서 공통 |
| **`1. Data`** | **그룹 A** | **분업 수집 · Drive Data Pool · 정제소** | 정제: `DGX` 주력 / 수집·모션실험: `DGX` & 팀원 분업 PC<br>*(독립 Python + 기본 드라이버)* | **[입력]** 분업 수집 영상·위치 YAML·`50Hz` 로그·모션 `.py`, 실기 실패 로그<br>**[출력]** 학습셋(`~/datasets/team6_JIKJI/`), 저울/예외 평가셋, 물리 실측 `YAML` | `전략 05` |
| **`2. Simulation`** | **그룹 A** | **공인 가상 워크셀 세트장** | `DGX` 전용<br>*(`Isaac Sim 6.2` / `USD`)* | **[입력]** `1. Data` 실측 물리/기구 파라미터<br>**[출력]** 관절형 `color_laser_mfp.usd` + 가상 `E0509`/충돌 구체 (`Isaac Lab` & `Isaac Sim` 공용) | `전략 03·05` |
| **`3. Training`** | **그룹 A** | **AI 부품 · 동결 규칙 공장** | `DGX` 전용<br>*(`PyTorch`, `LeRobot`, `Isaac Lab 3.0`, 교사 LLM API)* | **[입력]** `1. Data` 데이터셋 + `2. Simulation` 병렬 물리<br>**[출력]** 비전 `.onnx`, 7대 소형 두뇌 `.onnx`(`+skill_spec`), **`rules_frozen.md`** | `전략 01·03·04` |
| **`4. Robot Runtime`** | **그룹 B** | **Tier 2 실시간 로봇 몸체 (`30~50Hz`)** | `DGX`(`Sim`/`Real`) & `Orin`(`Real`)<br>*(`ROS 2 Jazzy` + 호스트별 로컬 `.trt`)* | **[입력]** `.onnx`➔호스트별 `.trt`, `Control Tower` 작업 지령<br>**[출력]** `30~50Hz` 안전 제어, 물리 `Verifier` 판정, `rosbag2` 블랙박스 로그 | `전략 01·02·03` |
| **`5. vLLM Service`** | **그룹 B** | **독립 로컬 VLM 인지 추론 서버** | **2-단(`:8000` 게이트웨이 ↔ `:8001` 엔진)**<br>**개발(`DGX`)**: `.venv` (`0.21` 캡 = `~25.4GiB`)<br>**이식(`Orin`)**: `L4T Docker` (`0.40` 캡 = `25.6GB`) | **[입력]** `rules_frozen.md`, 자연어 문장, 예외/저울 LCD 프레임<br>**[출력]** 디스패치/자문 Guided JSON, 5장 독립 병렬 보팅(`--max-num-seqs 5`) 무게(`g`), 벤치마크 리포트 | `전략 04·01` |
| **`6. Control Tower`** | **그룹 B** | **Tier 1 상위 관제 허브 · 웹 UI · DB** | `DGX`(`Sim`/`Real`) & `Orin`(`Real`)<br>*(무의존 `ThreadingHTTPServer+SSE` + `SQLite` + `rclpy` 단일 프로세스)* | **[입력]** 작업자 웹 입력(원클릭/자연어/`Task 4` 확인), 상태 스트림<br>**[출력]** Tier 2 작업 디스패치, 실시간 `10Hz SSE` 대시보드, 토너 무게 이력 DB(`SQLite/JSONL/CSV`) | `전략 04` |

---

## 4. 전체 실행 · 연동 · 순환 워크플로우 (`Step 0 ➔ Step 3`)

`mode (sim | real)` 스위치와 `host (dgx_spark | jetson_orin)` 스위치를 완전히 분리하여, **`5. vLLM Service`를 포함한 실전 운용 풀스택을 `DGX(가상)` ➔ `DGX(실기 Sim-to-Real)` ➔ `Orin(최종 엣지 실기)` 순서로 검증·순환**한다.

```mermaid
flowchart LR
    S0["[Step 0: 생산 & 단독 검증]\n(host=dgx_spark)\n• Data -> Training 학습\n• .onnx + rules_frozen.md 출하\n• DGX vLLM 단독 A/B 벤치마크"]

    S1["[Step 1: DGX 가상 풀스택 연동]\n(host=dgx_spark, mode=sim)\n• 운용 4모듈(0,4,5,6) + [2. Simulation]\n• DGX 로컬 vLLM ON\n• 100회 체이닝 & 자연어/OCR/DB 가상 확인"]

    S2["[Step 2: DGX 1차 실기 Sim-to-Real 연동]\n(host=dgx_spark, mode=real) ★\n• DGX에 실물 E0509·카메라·저울 직결\n• DGX 로컬 vLLM ON (실물 LCD 보팅/예외 자문)\n• 풀스택 실기 완주 1차 검증!"]

    S3["[Step 3: Jetson Orin 최종 엣지 실기 연동]\n(host=jetson_orin, mode=real) ★\n• 운용 4모듈(0,4,5,6) + 출하번들 Orin 탑재\n• 케이블만 Orin 전환 & Orin 로컬 vLLM ON\n• 64GB 예산 · 50Hz 제어 무간섭(0ms) · 최종 완주!"]

    S0 ==> S1 ==> S2 ==> S3
    S1 -. "가상 충돌/이음매 실패 시 즉시 재학습" .-> S0
    S2 -. "실기 실패(rosbag2) 시 같은 DGX 내 초고속 재학습!" .-> S0
    S3 -. "엣지 실기 로그 오프라인 환류" .-> S0
```

---

## 5. 호스트 · 모드별 모듈 가동 총괄표 (한눈에 보는 요약)

| 실행 단계 | 구동 PC (`host`) | 연결 대상 (`mode`) | 켜지는 모듈 및 `vLLM` 구성 | 핵심 확인 목표 | 호스트 프로필(`config/hosts/*.yaml`) 자동 전환 항목 |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **Step 0 (생산)** | `dgx_spark` | 오프라인 배치 | `0` + `1. Data` + `2. Simulation` + `3. Training` (+ `5` 단독 채점) | 무오염 데이터셋 구축, `.onnx` 8종(비전1+두뇌7) & `rules_frozen.md` 생산, `vLLM` A/B 정확도(`≥95%`, `OCR ≥98%`) | 해당 없음 (데이터 정제 및 모델·규칙 생산 파이프라인) |
| **Step 1 (가상 통합)** | `dgx_spark` | **`sim`** | `0, 4, 5(DGX 로컬 vLLM), 6` **+ `2. Simulation`** | 실물 투입 전 가상 복합기 상대 무충돌 100회 체이닝 + 웹 UI ↔ `DGX vLLM` ↔ DB 왕복 연동 | `DGX` GPU `.trt` 캐시, `DGX vLLM` 로컬 `.venv` 런처(`25.6GB` 모사 캡), `Isaac Sim` 브릿지 |
| **Step 2 (1차 실기)** | **`dgx_spark`** | **`real`** | `0, 4, 5(DGX 로컬 vLLM), 6` **+ 실물 로봇/카메라/저울** | **`DGX` 위에서 `Sim-to-Real` 실기 풀스택 완주** (`DGX vLLM` 실물 저울 반사광 OCR 포함) 및 실패 시 즉각 재학습 | `DGX` GPU `.trt` 캐시, `DGX vLLM` 로컬 `.venv` 런처, `DGX` 물리 LAN/USB 포트 매핑 |
| **Step 3 (엣지 실기)** | **`jetson_orin`** | **`real`** | `0, 4, 5, 6` **(`Orin Docker` 컨테이너 패키징) + 실물 로봇/카메라/저울** | **코드 수정 `0줄`로 `Orin` 컨테이너 이식** (`Orin`용 `.trt` + `Orin vLLM 25.6GB` 캡), `50Hz` 제어 지연 `0ms` 및 단독 실기 완주 | `deploy/orin_docker/` 컨테이너 런처, `Orin` GPU `.trt` 캐시, `Orin` 물리 LAN/USB 포트 매핑 |

---

## 6. 3대 외부 루트 무수정 연결 매핑 요약

| 외부 루트 (원본 무수정) | 연결 대상 모듈 (7대 구조 내 접점) | 연결 방식 |
| :--- | :--- | :--- |
| **`~/IsaacSim`** | 오직 **`2. Simulation`** 모듈만 참조 | `scripts/isaacsim_env.sh` 격리 서브셸 + 상대경로 USD 로드 |
| **`~/IsaacLab`** | 오직 **`3. Training`** 모듈만 등록 (`2. Simulation` 에셋 참조) | Out-of-Tree 확장 패키지 (`pip install --no-build-isolation --no-deps -e`) |
| **`~/ros2_ws`** | **`0. Common`**(메시지) · **`4. Robot Runtime`** · **`6. Control Tower`** | `~/ros2_ws/src/team6_jikji` 상대경로 심볼릭 링크 + `/usr/bin/python3` 고정 빌드 *(※ `1. Data`, `5. vLLM Service`는 ROS 2 빌드 불필요)* |
