# [아키텍처 집중 토론 기록 · V1.0] JIKJI 모듈러 코드 아키텍처 설계 및 질의응답 — V1.0
* **문서 버전**: **`V1.0`** ｜ `2026-12-26`
* **연계 기준 문서**: [`01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`](./01_JIKJI_7대직교모듈_전체큰그림_V1.0.md) · [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](./02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md)

---

## [저장 완료] 0. 1차 조사 결과 요약 (과제 문서 6종 전수 재탐색 & 초기 매핑 스케치)

### 0.1 조사 대상 문서
- `01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md`
- `02_전략문서/V1.0/01_객체인식_비전_전략_V1.0.md` ~ `05_데이터_취득_및_구축_전략_V1.0.md`

### 0.2 사용자 제안 3대 러프 구조와 과제 요구사항 1차 매핑 스케치
1. **`1. Data 관련 모듈` (데이터 취득 · 프로세싱 · 무오염 QC — `전략 05` 중심)**
   - [축 1 비전 영상 처리]: `D405/D455f` 다각도 스윕 `rosbag2 MCAP` -> RGB + 16-bit Depth 동기 언패킹 -> `Laplacian` 모션 블러 제거 -> `SSIM/TF` 중복 프레임 제거 -> 데이터 누수 방지용 **클립 단위 분할(`Clip-Level Split` 80/10/10)**
   - [축 2 특화 데이터 처리]: `Zone L` 전자저울 파란색 LCD 5프레임 버스트 + `gt_weight_g` 정답 매칭, 안전/예외(`UNKNOWN_OBJECT`, `Task 4` 사람 손 진입) 검증셋
   - [축 3 물리·기구 실측 처리]: 동심 이중 스케일 ArUco `Hand-Eye`, `t_settle`, 툴/토너/카세트 중량·CoM, 슬롯/버튼 저항력 실측 -> 엔지니어링 YAML 및 관절형 `color_laser_mfp.usd` 파라미터화
   - [축 4 접촉 시연 처리]: `Anchor Pose` 출발 `2~5mm` 접근 키포즈 + 접촉 `50Hz` 무압축 `raw_contact_50hz.parquet` (`motion_active` 트리밍, 부품 위 ArUco 마커 노출 `0%` 게이트) -> `LeRobotDataset` 변환
2. **`2. 학습 전용 모듈 (Training)` (오프라인 모델·정책·규칙 생산 공장 — `DGX Spark` 중심)**
   - [비전 교사 증류 (`전략 01`)]: `Grounding DINO + Florence-2 + SAM 2 Video` 자동라벨 증류 + 고유 조작점(`K=3`) 병합 `YOLO-Det/Seg/Pose` 동시 학습(`Joint Distillation`)
   - [모방학습 (`전략 03`)]: 7대 접촉 소형 두뇌 `LeRobot ACT` 기준 모방 정책($\pi_{\text{IL}}$) 학습 (`1-A` Visuomotor RGB-D / `1-C~4-B` Low-Dim)
   - [잔차 강화학습 & 트윈 검증 (`전략 03`)]: `Isaac Lab 3.0` 시작 분포 랜덤화(`±15mm, ±5°`) `RSL-RL` 잔차 PPO($\Delta\pi_{\text{RL}}$) 병렬 학습 + `Isaac Sim 6.2` 관절형 복합기 USD 이음매 체이닝 리허설
   - [오프라인 교사 LLM 코칭 (`전략 04`)]: 안 B(`SOLVE`형 2-Tool 오프셋 복구 마이크로 시드 증강 & `Merge & Freeze`) -> 안 A(`ml-amp` 비파지 트릭 탐색, RL 보상 코칭, 실기 `rosbag2` 실패 부검 및 핀포인트 `DAgger`)
   - [엔진 익스포트 게이트]: `.pt -> .onnx -> .trt(FP16) / .npz` 변환 및 수치 동치성(`equivalence_check.json`) 검증 출하
3. **`3. Application 모듈` (학습 산출물 적용 · 고속 제어 · 안전 · 상위 관제 — `Jetson AGX Orin 64GB` & 시뮬 겸용)**
   - [실시간 비전 런타임 (`30Hz`, `전략 01·02`)]: `W2 ArUco Stub <-> W3 TensorRT 학생 모델` 무수정 플러그인 스왑, 무수정 순정 `hand/person` 검출, 3D 복셀 점유/RANSAC 법선/`Z_stack`/`seam_delta_6d` 산출
   - [Tier 2 고속 실행·체이닝·안전 (`30~50Hz`, `전략 02·03`)]: 사람 고정 시작동작(`Anchor` 배달 + 전면 3구역 `FrontZoneMutex` + `PaperEdgeAssist`), `Anchor + t_settle + D405` 오차 `0` 리셋, 7대 `subskill_*.trt` 실행기, `HysteresisLatch` + 무오탐 물리 `Sub/Task Verifier`, `Task 4` 이중 확인 `AND` 게이트, `GuardedRobot` 3중 안전 클램핑, 블랙박스 `RunLogger`
   - [Tier 1 상위 관제 & UI (비동기, `전략 04`)]: `Orin` 로컬 `vLLM`(`--gpu-memory-utilization 0.40` 격리, Task 디스패치, 예외 `PROCEED/WAIT/STOP`, `Task 3-C` 저울 보팅 OCR) + `JIKJI Mission Control` 웹 대시보드(단일 Task 실행, 토너 무게 DB, `Task 4` 작업자 보충 완료 입력)
   - [하드웨어/시뮬 어댑터]: `Real`(`Doosan E0509 dsr_msgs2`, `RH-P12-RN`, `RealSense D405/D455f/D555`) <-> `Sim`(`Isaac Sim 6.2 SimTwin`)

### 0.3 추후 세부 단계에서 다룰 후보 쟁점 메모 (보류 — 큰 그림 합의 후 순차 논의)
- (보류 A) 공통 수식·데이터 스키마(`Training-Serving Skew` 방지) 처리 방식
- (보류 B) `ros2_pkgs` 및 `jikji_isaaclab`의 3대 모듈 편입 위치
- (보류 C) 현장 로봇 연동 원시 수집기(Recorder)의 경계
- (보류 D) `Training` 내부 이기종 가상환경 격리 방식

---

## [토론 주제 1] 일반 모듈러 디자인 이론으로 본 '3대 구조 (`Data` · `Training` · `Application`)'의 타당성 심층 분석

### 1. 다른 최상위 분할 방식(대안 패러다임)과의 비교
로보틱스·AI 시스템의 최상위 모듈을 나누는 일반적인 3가지 패러다임 비교:
1. **기술 컴포넌트별 분할 (`vision/` · `control/` · `llm/` · `sim/`)**:
   - 한 폴더 안에 데이터 정제, 무거운 PyTorch 학습, 경량 실시간 추론 코드가 혼재되어 실기(`Orin`) 배포 경계와 의존성 격리가 무너짐.
2. **태스크별 수직 분할 (`task1_eject/` · `task2_copy/` · `task3_toner/` · `task4_cassette/`)**:
   - 동일 로봇(`E0509`), 동일 카메라(`D405/D455f`), 동일 학습기(`ACT+RL`), 동일 관제 UI를 4번 중복 참조하게 되어 공통 모듈 재사용성이 깨짐.
3. **생명주기·파이프라인 단계별 분할 (`1. Data` · `2. Training` · `3. Application` — 사용자 제안 패러다임 / FTI 패턴)**:
   - **"원재료 정제(Data) -> 지능 부품 제조(Training) -> 완제품 조립·운용·관제(Application)"**의 가치 사슬(Value Chain)을 따라 분할하여 의존성과 물리 실행 환경이 자연스럽게 분리됨.

### 2. 모듈러 디자인 4대 고전·현대 이론에 의한 타당성 검증
1. **결합도 최소화 (Data/Artifact Coupling — Myers & Constantine)**:
   - 모듈 간 결합도 중 가장 이상적인 형태는 코드가 아니라 '순수 데이터/산출물'만 주고받는 것임 (`Data --[Dataset]--> Training --[Engine/Rules]--> Application`).
2. **변경의 축과 속도 분리 (Information Hiding & Rate of Change — Parnas 1972)**:
   - 가장 자주·과격하게 실험하며 바뀌는 `Training`과, 실물 로봇 안전 때문에 가장 보수적으로 동결해야 하는 `Application`을 물리적으로 분리하여 수정 파급 효과(Ripple Effect)를 차단함.
3. **물리적 실행 티어·시간 제약 일치 (Deployment & Real-Time Isolation)**:
   - Offline Batch (`DGX Spark`: `Data` + `Training`) vs Online Hard/Soft Real-Time (`Jetson Orin 64GB`: `Application` `30~50Hz` 제어 + `1Hz` 관제).
4. **부품 대체 가능성 (Substitutability / Open-Closed Principle)**:
   - `Training` 내부 학습 기법이 바뀌어도 출하 산출물 규격만 동일하면 `Application` 수정 `0줄`로 핀포인트 교체 가능.

### 3. 큰 그림에서 반드시 짚어야 할 이론적 보완 포인트 2가지 (토론 질문)
- **보완 포인트 A (순환 피드백 고리 — Closed-Loop Data Flywheel)**:
  - 직선(`1 -> 2 -> 3`)이 아니라, `3. Application`에서 나온 실기 시연/실패 블랙박스 로그(`rosbag2`)가 다시 `1. Data`로 들어가 `2. Training`에서 취약 소형 두뇌 1개만 재단련하는 **순환 구조(`1 -> 2 -> 3 -> 1`)**를 큰 그림의 기본 전제로 둘 것인가?
- **보완 포인트 B (모듈 간 '표준 규격서/공통 언어'의 존재)**:
  - 공장 비유에서 원재료 공장(`Data`), 부품 공장(`Training`), 조립 공장(`Application`)이 서로 간섭 없이 따로 돌아가려면 **'볼트·너트 치수 규격서(좌표계, 관측 벡터 순서, 모델 입출력 규격)'**가 명확히 정의되어야 함 (`Training-Serving Skew` 방지).


---

## [토론 주제 1-심화] 최상위 모듈 개수와 경계 탐색 — 3대 vs 4대 vs 5대 vs 6대 비교 (2026-12-26)

### 1. 왜 '3대 구조(`Data` · `Training` · `Application`)'에서 더 나눌 여지가 생기는가? (3대 구조의 4가지 경계 압력)
과제 문서(`PRD` + `전략 01~05`)를 3대 구조에 실제로 우겨넣어 보면, 아래 **4개 영역이 한 모듈 안에 갇히기에 너무 이질적이거나 양쪽에 걸치는 문제**가 드러남:

1. **`공통 계약·기하 커널 (Common / Contracts)`**:
   - 좌표계(`E0509` 베이스 `[m]`, `ZYZ`), `seam_delta_6d` 수식, 5대 Zone 상수, 7대 소형 두뇌 텐서 규격은 모든 모듈이 똑같이 써야 함. 독립된 바닥 계층이 없으면 모듈 간 역참조나 코드 복붙(`Training-Serving Skew`)이 발생함.
2. **`시뮬레이션 & 디지털 트윈 월드 (Simulation / Digital Twin)`**:
   - 관절형 `컬러 레이저 복합기` USD 월드와 가상 로봇/센서는 **`Training`(Isaac Lab 병렬 RL 학습)**에서도 쓰고, **`Application`(실기 투입 전 100-ep Seam 체이닝 리허설 & 가상 실행)**에서도 씀. 한쪽에 종속시키면 다른 쪽에서 역참조가 일어남.
3. **`Application` 내부의 두 이질적 세계 — 「Tier 2 실시간 로봇 런타임(`30~50Hz`)」 vs 「Tier 1 상위 관제탑(`vLLM` · Web UI · 무게 DB)」**:
   - **장애 격리(Fault Isolation) & 실시간성 분리**: 웹 대시보드나 `vLLM` 프로세스가 재시작·지연되더라도 `50Hz` 로봇 제어·안전 가드 루프는 절대 멈추거나 영향을 받으면 안 됨 (`전략 02·04` 핵심 원칙).
   - **Conway의 법칙 (팀 R&R 일치)**: 로봇 제어/비전 엔지니어(`전략 02`)와 `vLLM`/웹 관제/DB 엔지니어(`전략 04`)의 기술 스택이 완전히 다름.
4. **`정량 평가 · 벤치마크 · 실패 부검 (Evaluation & Diagnostics)`**:
   - `I1~I6` 물리 정밀도 시험, `Gate 1~3` 20회 반복 KPI 채점(`Pure IL` vs `IL+RL`), `rosbag2` 실패 부검 도구를 독립 모듈로 볼지 여부.

### 2. 최상위 모듈 분할 후보안 (3대 ~ 6대) 비교 매트릭스

| 후보안 | 최상위 모듈 구성 | 핵심 장점 | 단점 / 주의점 |
| :--- | :--- | :--- | :--- |
| **안 A: 3대 구조**<br>(초안) | ① `Data`<br>② `Training`<br>③ `Application` | • 가장 단순하고 직관적 | • 공통 수식/스키마 공유 위치 부재<br>• `Simulation` 소속 모호<br>• `Application`이 비대해짐 (실시간 제어 + 웹 관제 혼합) |
| **안 B: 4대 구조**<br>(3대 + 공통계약) | ⓪ `Common (Contracts)`<br>① `Data`<br>② `Training`<br>③ `Application` | • 3대 구조의 단순함 유지 + 학습/실기 수식·규격 불일치 원천 해결 | • 여전히 `Simulation` 경계 모호 및 `Application` 내부 비대 |
| **안 C-1: 5대 구조**<br>(시뮬레이션 독립형) | ⓪ `Common`<br>① `Data`<br>② `Simulation (Digital Twin)`<br>③ `Training`<br>④ `Application` | • 가상 복합기/로봇 디지털 트윈을 `Training`(RL)과 `Application`(가상 실행·리허설) 양쪽이 깔끔하게 공유 | • `Application` 안에 여전히 `50Hz` 로봇 제어와 `vLLM`/웹 대시보드가 함께 있음 |
| **안 C-2: 5대 구조**<br>(실행 vs 관제 분리형) | ⓪ `Common`<br>① `Data`<br>② `Training` *(시뮬 포함)*<br>③ `Robot Runtime (Tier 2 실시간)`<br>④ `Mission Control (Tier 1 vLLM·UI·DB)` | • `Master PRD`의 **Tier 2(고속 제어·비전·안전) vs Tier 1(vLLM·웹 관제·DB)** 아키텍처 및 팀 R&R과 1:1 일치, 장애 격리 탁월 | • `Simulation` 디지털 트윈을 `Training`과 `Robot Runtime` 중 어디에 둘지 정해야 함 |
| **안 D: 6대 구조**<br>(완전 직교 Physical-AI 스택) | ⓪ `Common (공통 계약·수식)`<br>① `Data (취득·정제·데이터셋)`<br>② `Simulation (디지털 트윈 월드)`<br>③ `Training (비전·ACT·RL·교사코칭)`<br>④ `Runtime (Tier 2 실시간 비전·제어·안전)`<br>⑤ `Control Tower (Tier 1 vLLM·웹UI·DB·평가)` | • **책임 중첩 0%**: 모든 모듈의 역할·실행 주기·기술 스택·팀 오너십이 완전히 직교(Orthogonal)<br>• 4~6인 팀 R&R 및 `DGX Spark / Orin` 분리 배포에 가장 깔끔함 | • 최상위 폴더가 6개로 늘어나므로 각 모듈 간 의존 방향(위->아래 단방향) 규칙을 명확히 지켜야 함 |


---

## [토론 주제 1-보강] DGX Spark 사전 검증 루프 vs AGX Orin 최종 이식(Porting) 경계 확인 (2026-12-26)

### 1. 핵심 합의 확인 ("직접 연결이 아닌 오프라인 산출물 이식 + DGX Spark 내 사전 동작 확인 완결")
- **실시간 직접 연결 여부**: **`DGX Spark`와 `Jetson AGX Orin`은 런타임에 네트워크로 묶여 함께 구동되는 직접 연결(Live Coupling) 관계가 아님.**
  - `AGX Orin`은 이식이 완료되면 `DGX Spark` 전원이 꺼져 있어도 단독(Standalone)으로 비전·제어·로컬 `vLLM`·웹 관제를 100% 자립 실행함.
- **2중 순환 루프(Dual-Loop) 작동 원리**:
  1. **내부 루프 (`DGX Spark` 단독 완결 — 주력 개발·검증 루프)**:
     `Data` -> `Training` -> **`Application (--mode sim: Isaac Sim 디지털 트윈 위에서 실제 제어 FSM·관제 로직 그대로 동작 확인)`** -> 미달 시 `Orin`에 넘기지 않고 `DGX Spark`에서 즉시 재학습.
  2. **외부 루프 (`DGX Spark` -> `AGX Orin` 최종 이식 & 로그 환류)**:
     `DGX Spark`에서 동작 확인을 통과한 **`Application` 코드 + 모델 번들(`.onnx` + `skill_spec.json` + `rules_frozen.md`)**만 마지막 단계에 `AGX Orin`으로 이식(`Orin`에서 아키텍처 맞춤 `.trt` 변환 1회 수행 후 `--mode real` 실행) -> 실기 `rosbag2` 실패 로그 파일만 다시 `DGX Spark`의 `Data`로 오프라인 환류.

### 2. 이 원칙이 모듈러 아키텍처 설계에 주는 핵심 시사점
1. **`Application` 모듈은 `DGX Spark`와 `AGX Orin` 양쪽 모두에서 돌아가는 '이식 가능한 자립 패키지(Portable Deployable Unit)'여야 함**:
   - `DGX Spark`에서는 `Sim Adapter`(`Isaac Sim`)를 꽂아 학습 후 동작 확인용으로 돌고,
   - `AGX Orin`으로 옮기면 똑같은 `Application` 코드가 `Real Adapter`(`E0509 + RealSense + RH-P12-RN`)만 꽂아 실기로 돌아야 "DGX에서 검증한 동작 == Orin 실기 동작"이 보장됨.
2. **GPU 아키텍처 차이에 따른 모델 이식 규약**:
   - `TensorRT (.trt)` 엔진 바이너리는 GPU 칩(`DGX Spark` vs `AGX Orin`) 간 직접 호환이 안 되므로, `Training`의 공식 출하 표준 포맷은 **`ONNX (.onnx) + skill_spec.json`**으로 두고 각 장비(`DGX Spark` 또는 `AGX Orin`)에서 `TensorRT` 엔진으로 컴파일해 로드하는 구조가 필수임.


---

## [토론 주제 2] 6대 직교 모듈 출발안 심층 검토 — ① `Simulation` 독립 분리의 실체 & ② `vLLM` 관련 모듈 배치 (2026-12-26)

### 1. 현재까지의 합의 및 출발선
- 실행 영역(`Application`)을 **`Robot Runtime` (Tier 2: `30~50Hz` 실시간 비전·시작동작·7대 소형 두뇌·3중 안전 가드)**과 **`Control Tower` (Tier 1: 로컬 `vLLM`·웹 관제 UI·저울 무게 DB·협업 확인 인터락)** 두 최상위 모듈로 분리하는 방향에 공감대 형성.
- **`6대 구조(완전 직교형)`**에서 출발하되, ① **`Simulation`을 별도 최상위 모듈로 빼는 것이 구체적으로 어떤 구조이고 왜 필요한지**, ② **`vLLM` 관련 기능들이 6대 구조에 어떻게 녹아드는지** 정밀 검증 진행.

### 2. 왜 `Simulation (가상 복합기·로봇 디지털 트윈)`을 별도 최상위 모듈로 빼는가? (`전략 03` 제4.1절 기반)

#### 2.1 `Simulation` 모듈의 정체 ("훈련 코치도 조종사도 아닌, '공인 가상 워크셀 세트장'")
- `Simulation` 모듈은 스스로 학습을 돌리거나 스스로 로봇 제어 상태머신(FSM)을 갖지 않음. 대신 `Data` 모듈에서 실측한 물리 치수·질량·마찰계수를 받아 구축한 **단 하나의 공인된 가상 물리 세계(Single Source of Truth)**임.
- **내부 핵심 구성품 3가지**:
  1. **가상 워크셀 & 관절형 기구 에셋 (`USD / URDF`)**:
     - 관절형 **`컬러 레이저 복합기` (`color_laser_mfp.usd`)**: `90°` 회전 전면 커버(`revolute_front_cover`), `±5mm` 공차 + 끝단 디텐트 4색 토너 슬롯(`prismatic_toner_slot`), 하단 슬라이드 카세트(`prismatic_cassette_tray`), 상단 `ADF`, 스프링 반력 `Copy` 버튼 + `Zone R` 경사형 빈 박스 + `Zone L` 전자저울 등 5대 Zone 전체 배치.
     - 가상 로봇 조립체: `E0509` + `RH-P12-RN`(실리콘 패드 마찰) + 손목 `D455f`·그리퍼 `D405` 알루미늄 브래킷 **외곽 충돌 구체(`robot_spheres`)** + 가상 RGB-D 카메라 광학 파라미터.
  2. **플러그 A — 학습용 초고속 마이크로 환경 제공자 (`Isaac Lab` 연동 인터페이스)**:
     - `Training` 모듈이 `1,024~4,096`개 병렬 강화학습을 돌릴 때, `Simulation`에서 필요한 접촉 부위(예: 토너 슬롯 레일 1조 + 로봇 팔/충돌 구체)만 가져다 `Anchor Pose`에서 초고속 물리 학습을 수행하도록 공급.
  3. **플러그 B — 사전 동작 확인용 풀 디지털 트윈 런타임 브릿지 (`Isaac Sim` 가상 하드웨어 인터페이스)**:
     - `DGX Spark`에서 학습이 끝난 뒤 `AGX Orin`으로 이식하기 전, `Isaac Sim` 위에 5대 Zone 풀 워크셀과 가상 카메라 3종(`D405/D455f/D555`), 가상 `E0509`를 띄워 실물 로봇과 **100% 동일한 ROS 2 토픽/서비스 인터페이스**를 노출함.
     - 덕분에 `Robot Runtime`과 `Control Tower`는 코드 1줄 수정 없이(`--mode sim`) 가상 복합기를 상대로 100회 연속 이음매(Seam) 체이닝 리허설과 카메라/커버 충돌 `0건` 검증을 수행함.

#### 2.2 별도 최상위 모듈로 분리했을 때 얻는 3대 실익 (안 뺐을 때의 문제점과 대비)
1. **물리 치수 불일치(`Sim-to-Sim Skew`) 원천 차단**:
   - 학습용 가상 슬롯과 사전 검증용 가상 복합기가 따로 놀면(치수·마찰·충돌 구체 불일치), 학습에서 `98%` 성공한 모델이 리허설에서 커버에 부딪힘. `Simulation` 독립 모듈이 단일 원본 에셋을 양쪽에 공급하여 이를 방지함.
2. **의존성 꼬임 방지 (`Training` ↔ `Robot Runtime` 완전 단절 유지)**:
   - `Simulation`이 `Training` 안에 들어가 있으면, `Robot Runtime`이 사전 동작 확인을 할 때 `Training` 모듈을 역참조해야 함. 별도 모듈로 빼면 `Training -> Simulation` 과 `(DGX 리허설 시) Robot Runtime <-> Simulation`으로 깔끔히 정리됨.
3. **`AGX Orin` 최종 이식 시 초경량 클린 배포 (`Zero Dead-Weight Porting`)**:
   - `Simulation`이 `Robot Runtime` 안에 섞여 있으면, `AGX Orin`으로 이식할 때 `Orin`에서는 쓰지도 못하는 수 GB짜리 `Isaac Sim` 전용 코드와 USD 파일이 실기 런타임에 딸려 들어감.
   - 별도 최상위 모듈로 분리하면 **`DGX Spark`에만 `Data · Simulation · Training` 3개 모듈을 남겨두고, `AGX Orin`에는 `Common · Robot Runtime · Control Tower` 3개 모듈만 깔끔하게 복사/체크아웃**하면 됨 (**`3 : 3 대칭 이식 구조`** 완성!).

### 3. `vLLM` (및 오프라인 교사 LLM) 관련 요소의 6대 구조 내 배치 설계 (`전략 04` 기반)

우리 과제에서 LLM/VLM은 역할과 구동 위치가 완전히 다른 **두 개의 세계**로 나뉨:

1. **세계 ①: 오프라인 프론티어 교사 LLM (`Gemini 4 Carbon/Neon`, `Claude Opus 5.5`) ➔ `3. Training` 모듈 소속 (`DGX Spark` 전용)**
   - **역할**: ① 안 B(`SOLVE`형 2-Tool) 마이크로 오프셋 복구 시드 생성, ② 안 A(`ml-amp`) 비파지 접촉 트릭(`.py`) 탐색, ③ `Isaac Lab` RL 보상함수/커리큘럼 코칭, ④ 실기 `rosbag2` 실패 부검 및 핀포인트 `DAgger`, ⑤ 반복 검증된 경험 규칙을 **`rules_frozen.md` (`Merge & Freeze`)**로 동결 출하.
   - 실기 보드(`AGX Orin`)에는 코드도 API 키도 일절 배포되지 않음.
2. **세계 ②: 로컬 `vLLM` 서빙 & 상위 인지 에이전트 (`Qwen-VL` 4-bit AWQ) ➔ `5. Control Tower` 모듈의 핵심 두뇌로 배치 (`DGX Spark` 섀도우 검증 ➔ `AGX Orin` 이식)**
   - **핵심 구성요소 (`Control Tower` 내부 `vllm` 파트)**:
     1) **`vLLM` 런처 & 메모리 격리 가드**: `--gpu-memory-utilization 0.40` (`Orin 64GB` 중 `≤ 25.6GB` 하드 캡), `--max-model-len 4096 --max-num-seqs 1 --enforce-eager` 설정으로 기동하여 `Robot Runtime`(`30~50Hz`)에 지연 간섭 `0ms` 보장 (`Zero-Interference Contract`). `DGX Spark`에서도 동일한 4-bit 모델을 `orin-qwen-vl-shadow`로 띄워 사전 동작 확인 및 A/B 벤치마크(`rules_frozen.md` 주입 전후 성능 검증) 수행.
     2) **동결 지식 프롬프트 & Guided JSON 게이트웨이**: `Training`에서 넘어온 `rules_frozen.md`를 마운트하고, ① 자연어/UI 명령 ➔ 정형 Task 디스패치 JSON(`JIKJI_DISPATCH_V1.0`), ② `UNKNOWN_OBJECT` 비동기 예외 자문(`PROCEED | WAIT | STOP`, `JIKJI_ADVISORY_V1.0` — 단, `HUMAN_PRESENT` 안전 잠금 해제 권한 없음), ③ `Task 3-C` 파란색 전자저울 LCD 5~7프레임 다수결 보팅 OCR(`±1.0g` 합의) 수행.
     3) **웹 관제 UI (`JIKJI Mission Control`) & 토너 무게 이력 DB (`SQLite/JSONL`) & `Task 4` 작업자 보충 확인 게이트**: `vLLM` 게이트웨이와 직접 맞물려 돌아가는 Tier 1 관제 애플리케이션.
   - **토론 포인트**: 로컬 `vLLM` 파트를 `5. Control Tower` 내부의 핵심 서브모듈(`vllm_brain/` + `mission_ui/` + `toner_db/`)로 함께 둘지, 아니면 `vLLM` 서버/에이전트 자체를 웹 UI/DB와도 떼어 별도 모듈로 볼지 확인 필요.


---

## [토론 주제 2-심화] 로컬 `vLLM`의 아키텍처 위치 — 4가지 배치 안건 심층 비교 분석 (2026-12-26)

### 1. 합의 완료 사항
- **`2. Simulation (공인 가상 워크셀 세트장)` 최상위 모듈 독립 분리 확정**:
  `Training`(`Isaac Lab` 병렬 학습)과 `DGX Spark` 사전 동작 확인(`Isaac Sim` 풀 워크셀 리허설) 양쪽에 단일 원본 USD/물리 모델을 공급하고, `AGX Orin` 이식 시 시뮬레이션 덩어리를 깔끔히 떼어내는 구조 채택.

### 2. 왜 로컬 `vLLM`의 위치가 중요한 고민 포인트인가? ("실제로 `vLLM`에서 해야 할 엔지니어링 작업의 실체")
과제 문서(`전략 04` 제7~10절, `전략 01` 저울 OCR) 기준으로 로컬 `vLLM` 파트는 단순 API 호출 몇 줄이 아니라 아래 **4가지 꽤 묵직한 독자 작업**을 포함함:
1. **서빙 인프라 & 메모리 격리 작업 (`DGX Spark` & `AGX Orin` `aarch64`)**:
   - 4-bit 양자화 VLM(`Qwen-VL` 7B AWQ급) 모델 준비, 전용 컨테이너/가상환경 구축(ROS 2 시스템 Python과 충돌 방지 필수), `--gpu-memory-utilization 0.40 --max-model-len 4096 --max-num-seqs 1 --enforce-eager` 격리 기동 및 `50Hz` 제어 무간섭(`0ms` 지터) 스트레스 검증.
2. **동결 규칙(`rules_frozen.md`) 프롬프트 & Guided JSON 스키마 엔지니어링**:
   - 자연어 ➔ `JIKJI_DISPATCH_V1.0` 정형 라우팅, `UNKNOWN_OBJECT` ➔ `JIKJI_ADVISORY_V1.0`(`PROCEED/WAIT/STOP` 단방향 Fail-Safe) 스키마 제약 디코딩 구현.
3. **`Task 3-C` 파란색 전자저울 LCD 다중 프레임(`5~7장`) 보팅 VLM-OCR 엔진 구현**:
   - 백라이트 번짐/소수점 보정 프롬프트, `[파트 A]` 1차 ROI/OCR과의 교차 대조 및 `±1.0g` 중앙값 합의 로직.
4. **오프라인 정량 A/B 벤치마크 (`orin-qwen-vl-shadow`)**:
   - 로봇이나 웹 UI 없이 `Data` 모듈의 평가셋만 넣어서 `rules_frozen.md` 주입 전/후 라우팅·예외 정확도(`≥95%`) 및 저울 OCR 정확도(`≥98%`)를 채점하는 작업.

### 3. 로컬 `vLLM` 배치 4대 안건 비교 매트릭스

| 비교 안건 | 구조 요약 | 핵심 장점 | 단점 및 리스크 |
| :--- | :--- | :--- | :--- |
| **안 1: `Control Tower` 내부 서브모듈 통합형**<br>*(6대 구조 유지)* | `5. Control Tower` 아래에 `web_ui/`, `orchestrator/`, `toner_db/`, **`vllm_brain/`**을 함께 배치 | • 최상위 6개 모듈(`DGX 3 : Orin 3`)의 간결함과 대칭성 유지<br>• 상위 관제 1개 팀이 웹 UI부터 `vLLM`까지 전담할 때 한 폴더에서 작업 가능 | • 가벼운 웹/DB/ROS 2 코드와 무거운 25.6GB `vLLM` 컨테이너·프롬프트·벤치마크 작업이 한 모듈에 섞임<br>• `vLLM` 없이도 돌아야 하는 주력 **모드 A(웹 원클릭 실행)**와의 경계가 흐려질 수 있음 |
| **안 2: `vLLM Service` 최상위 독립 분리형**<br>*(7대 구조 — 마이크로서비스화)* | `5. Cognitive / vLLM Service`(로컬 VLM 서버·프롬프트·보팅OCR·벤치마크)와 `6. Control Tower`(웹 UI·ROS 2 디스패처·무게 DB)를 최상위에서 분리 (`HTTP localhost:8000` 통신) | • **`vLLM` 개발·튜닝·단독 벤치마크 작업 공간이 100% 명확히 독립됨**<br>• **환경/장애 완전 격리**: `vLLM` 전용 Docker/CUDA 환경이 ROS 2 Python과 절대 섞이지 않으며, `vLLM`이 꺼져도 웹 UI(모드 A 원클릭)는 100% 정상 작동<br>• 추후 다른 VLM 모델로 통째 교체 용이 | • 최상위 모듈이 6개 ➔ **7개**로 1개 늘어남 (`DGX 전용 3 + Orin 이식 4`) |
| **안 3: `교사 LLM + 로컬 vLLM` 수직 통합형**<br>*(LLM 전담 단일 모듈)* | `DGX` 오프라인 교사(`Gemini/Claude`, `ml-amp`)와 `Orin` 로컬 `vLLM`을 하나의 `LLM 모듈`로 통합 | • `전략 04` 문서의 모든 LLM 코드가 한 폴더에 모임 | • **치명적 단점**: `DGX` 전용 코드(특히 `Apple Sample Code License`인 `ml-amp` 및 외부 유료 API 키)와 `Orin` 실기 배포 코드가 한 모듈에 뒤섞여 이식 경계 원칙이 붕괴됨 **(비권장)** |
| **안 4: 생명주기 이원화형 (벤치마크는 `Training`, 서빙은 `Control Tower`)**<br>*(6대 구조 유지 + 역할 분할)* | • `3. Training`: 교사 코칭 + `rules_frozen.md` 생성 + **`vLLM` 양자화·프롬프트 튜닝·A/B 벤치마크(`shadow`)**<br>• `5. Control Tower`: 검증 끝난 설정을 받아 띄우는 **얇은 `vLLM` 런처 + API 클라이언트** | • 비전(`YOLO`)·소형두뇌(`ACT+RL`)와 100% 동일한 생명주기 철학("만들고 채점하는 건 `Training`, 받아서 돌리는 건 `Control Tower`") 유지<br>• 6대 구조(`3 : 3`) 완벽 보존 | • `vLLM` 작업자가 프롬프트/OCR 로직을 고칠 때 `Training`과 `Control Tower` 두 폴더를 오가야 하거나 프롬프트/스키마 코드 위치가 이원화될 수 있음 |

### 4. 아키텍처 관점의 핵심 선택지 압축 (`안 2` vs `안 1+4 절충`)
- `안 3`은 `DGX / Orin` 분리 및 `ml-amp` 라이선스 격리 원칙 위반으로 제외.
- 실질적 최선의 선택지는 두 가지로 압축됨:
  1. **[선택지 A — `안 2` (7대 구조: `vLLM` 최상위 독립)]**: `vLLM` 작업 비중과 컨테이너/환경 격리를 최우선으로 존중하여, `Orin` 이식 파트를 **`Robot Runtime`(몸체) + `vLLM Brain`(인지 AI 서버) + `Control Tower`(웹 관제·DB·오케스트레이션)** 3단으로 명확히 쪼개는 안.
  2. **[선택지 B — `안 1 + 안 4` 결합 (6대 구조 유지 + `Control Tower` 내부 컨테이너 격리)]**: 최상위 6개(`3 : 3`)는 깔끔히 유지하되, `5. Control Tower` 내부를 물리적으로 완전히 독립된 두 서브패키지(**`vllm_server/` [독립 컨테이너·프롬프트·보팅OCR]** ↔ **`mission_hub/` [웹 UI·ROS 2·SQLite DB — `vLLM` 꺼져도 모드 A 단독 구동]**)로 가르고, 오프라인 교사 코칭과 대규모 `shadow` 채점만 `3. Training`에 두는 안.


---

## [토론 주제 3] 7대 직교 모듈(`DGX 3 + Orin 이식 4`) 큰 그림 확정안 및 모듈 간 배선(경계) 검증 (2026-12-26)

### 1. 합의된 최상위 7대 모듈 구성 (`안 2` 채택)
로컬 `vLLM`을 `Control Tower` 내부에 묻지 않고 **독립된 최상위 모듈(`5. vLLM Service`)**로 격상하여, 담당자 독립 작업·단독 벤치마크·전용 컨테이너/CUDA 환경 격리·무중단 Fallback을 모두 확보하는 **7대 직교 구조**를 기준선으로 채택함.

- **그룹 A — `DGX Spark` 전용 (개발 · 시뮬 · 학습 3대 기둥, `Orin` 미배포)**:
  - **`1. Data`**: 데이터 정제 · 무오염 QC · 클립 분할 · `LeRobot`/평가 데이터셋 구축 (`전략 05`)
  - **`2. Simulation`**: 공인 가상 워크셀 세트장 — 관절형 `color_laser_mfp.usd` + 가상 `E0509`/충돌 구체 + `Isaac Lab`/`Isaac Sim` 양방향 플러그 (`전략 03·05`)
  - **`3. Training`**: 비전 교사 증류(`YOLO`) + 모방학습(`ACT`) + 잔차 강화학습(`Isaac Lab RSL-RL`) + 오프라인 교사 LLM 3종 코칭(`안 B` / `안 A ml-amp`) ➔ `.onnx` + `skill_spec.json` + `rules_frozen.md` 출하 (`전략 01·03·04`)
- **그룹 B — `DGX Spark` 사전 동작 확인 후 ➔ `AGX Orin 64GB` 그대로 이식 (실행 · 인지 · 관제 4대 기둥)**:
  - **`0. Common`**: 의존성 0 공통 규격서 — 좌표계/회전 수식, `seam_delta` 공식, 5대 Zone 상수, 7대 소형 두뇌 입출력 스펙, JSON/메시지 계약 스키마
  - **`4. Robot Runtime`**: Tier 2 실시간 로봇 몸체(`30~50Hz`) — 실시간 비전(`파트 A+B`), 고정 시작동작, 7대 소형 두뇌 `.trt` 실행기, 물리 `Verifier` 로컬 FSM, 3중 안전 래퍼, `Sim/Real` 하드웨어 어댑터, 블랙박스 로거 (`전략 01·02·03`)
  - **`5. vLLM Service`**: 독립 컨테이너 로컬 VLM 인지 추론 마이크로서비스(`HTTP localhost:8000`, `0.40` 메모리 캡) — `rules_frozen.md` 장착, 자연어 디스패치 JSON 변환, `UNKNOWN_OBJECT` 예외 자문(`PROCEED/WAIT/STOP`), `Task 3-C` 파란색 LCD 다중 프레임 보팅 OCR, 단독 `shadow` A/B 벤치마크 스위트 (`전략 04·01`)
  - **`6. Control Tower`**: Tier 1 상위 관제 허브 — `JIKJI Mission Control` 웹 대시보드(모드 A 원클릭 [`vLLM` OFF 시에도 단독 구동] / 모드 B 자연어 / 모드 C 연속 큐), Tier 1 ROS 2 오케스트레이터, `Task 4` 작업자 보충 완료 토큰 게이트, `Task 3-C` 토너 무게 이력 DB(`SQLite/JSONL/CSV`) (`전략 04`)

### 2. 큰 그림 완성을 위해 짚고 넘어가야 할 '모듈 간 배선(경계) 3대 핵심 질문'
박스가 7개로 정해졌으므로, 이제 박스들 사이의 **화살표(통신선과 책임 경계)**만 깔끔히 그으면 최상위 아키텍처가 흔들림 없이 완성됨:

1. **[배선 쟁점 A] 현장 원시 데이터 녹화(로봇/카메라 구동 수집)의 책임 경계 (`4. Robot Runtime` vs `1. Data`)**:
   - 현장에서 실물 `E0509`와 `D405/D455f`를 켜고 `rosbag2`나 `50Hz` 시연을 녹화하려면 실물 하드웨어 드라이버가 필요함.
   - **제안**: 로봇/카메라를 구동해 원시 파일(`.mcap`, 원시 로그)을 뱉어내는 '녹화 스위치'까지만 `4. Robot Runtime`이 맡고, `1. Data`는 **하드웨어 드라이버 코드 0줄(순수 오프라인 데이터 세척·트리밍·검수·변환 공장)**로 유지할 것인가?
2. **[배선 쟁점 B] 런타임 3총사(`4. Robot Runtime` ↔ `5. vLLM Service` ↔ `6. Control Tower`) 사이의 통신 창구 일원화**:
   - **안 B-1 (관제탑 단일 창구형 ★ 권장)**: `4. Robot Runtime`은 `5. vLLM Service`를 직접 호출하지 않고 오직 `6. Control Tower`와만 ROS 2로 통신함. `UNKNOWN_OBJECT` 예외 자문이나 `Task 3-C` 저울 LCD 보팅 OCR이 필요할 때도 `6. Control Tower`가 이미지를 받아 `5. vLLM Service`(`HTTP`)에 질의하고 DB 기록 및 결과를 `Robot Runtime`에 회신함. (`Robot Runtime`에서 LLM/HTTP 의존성 완전 제거 + `vLLM` 장애 시 `Control Tower` 한 곳에서 방어 가능)
   - **안 B-2 (직접 호출 허용형)**: `Robot Runtime`도 `vLLM Service`에 직접 HTTP 요청을 보냄.
3. **[배선 쟁점 C] 별도의 8번째 `Evaluation(평가)` 모듈 신설 여부 vs 각 모듈 내장**:
   - 최상위 모듈이 이미 7개이므로 8번째 모듈을 늘리지 않고, 각 모듈이 자기 영역의 정량 검증기(예: `5. vLLM Service` 안에 저울 OCR/라우팅 A/B 벤치마크, `3. Training` 안에 모델 평가, `6. Control Tower`에 20회 반복 실행 KPI 집계 리포터)를 내장하는 방식이 적절한가?


---

## [토론 주제 3-확정 & 워크플로우 교정] 7대 직교 모듈 큰 그림 확정 및 3단계 실행 워크플로우 (`Mode × Host` 직교 분리) (2026-12-26)

### 1. 최상위 7대 직교 모듈 큰 그림 — **확정 (Locked)**
- `0. Common` · `1. Data` · `2. Simulation` · `3. Training` · `4. Robot Runtime` · `5. vLLM Service` · `6. Control Tower` **7대 직교 모듈 구조** 확정.

### 2. 실행 워크플로우 핵심 교정 ("`DGX Spark`에서도 `Sim-to-Real` 실기 테스트를 수행한다!")
- **기존 설명의 오류 교정**:
  - `DGX Spark = Sim 전용`, `Jetson Orin = Real 전용`이라는 이분법은 틀림.
  - 실제로는 **`DGX Spark` 역시 실물 로봇(`E0509` + `RH-P12-RN` + `RealSense 3종`)과 직접 물리적으로 연결하여 `Sim-to-Real` 실기 테스트 및 디버깅·데이터 수집을 수행**하며, **`Jetson AGX Orin` 실기 테스트와의 차이는 오직 "구동하는 호스트 PC가 `DGX Spark`냐 `Jetson Orin`이냐"의 차이뿐**임!
- **올바른 3단계 실전 실행·검증 워크플로우**:
  1. **[Stage 1 — `DGX Spark` 가상 검증 (`host=dgx_spark`, `mode=sim`)]**:
     `Data` ➔ `Training` 학습 직후, `DGX Spark` 위에서 `그룹 B(운용 4모듈)` + `2. Simulation`(`Isaac Sim`)을 연결해 100회 연속 체이닝 가상 리허설 수행.
  2. **[Stage 2 — `DGX Spark` 1차 `Sim-to-Real` 실기 검증 (`host=dgx_spark`, `mode=real`)] ★ 핵심 고속 루프**:
     `AGX Orin`으로 넘기기 전에, **`DGX Spark`에 실물 `E0509`·그리퍼·카메라 3종을 직접 물려 `--mode real`로 실물 복합기 조작(Sim-to-Real)을 먼저 검증**함.
     - *엄청난 장점*: 실기에서 미세 실패(`rosbag2`)가 발생해도 기기 간 파일 이동 없이 **같은 `DGX Spark` 안에서 즉시 `1. Data` ➔ `3. Training`(핀포인트 재학습) ➔ 다시 `Stage 2` 실기 재투입**이라는 초고속 Sim-to-Real 개선 루프가 돌아감!
  3. **[Stage 3 — `Jetson AGX Orin 64GB` 엣지 타겟 실기 검증 (`host=jetson_orin`, `mode=real`)]**:
     `DGX Spark`에서 `Sim-to-Real` 실기 동작까지 검증 완료된 `그룹 B(0. Common, 4. Robot Runtime, 5. vLLM Service, 6. Control Tower)` 코드와 모델 번들(`.onnx` + `rules_frozen.md`)을 최종 엣지 타겟 보드인 `AGX Orin`에 올려, **PC만 `DGX Spark`에서 `Orin`으로 바뀐 상태(케이블 전환)에서 64GB 메모리 예산·실시간 주기 격리(`30~50Hz` 무간섭)·단독 완주**를 최종 실증함.

### 3. 이 워크플로우에서 도출되는 필수 아키텍처 설계 규칙: **`Mode(sim|real)`와 `Host(dgx_spark|jetson_orin)`의 완전 분리**
코드 어디에서도 `"real 모드이면 곧 Jetson Orin이다"`라고 가정하면 안 되며, 실행 설정 축을 반드시 **2개의 독립 스위치**로 분리해야 함:

| 실행 조합 | `mode` (연결 대상) | `host` (구동 PC) | 사용되는 모듈 | 목적 |
| :--- | :---: | :---: | :--- | :--- |
| **조합 ① 가상 리허설** | `sim` | `dgx_spark` | `그룹 B(0,4,5,6)` + `2. Simulation` | 학습 직후 무충돌 체이닝 사전 확인 |
| **조합 ② DGX 실기 (Sim-to-Real)** | **`real`** | **`dgx_spark`** | **`그룹 B(0,4,5,6)` + 실물 로봇/카메라** | **초고속 Sim-to-Real 실기 디버깅·데이터 수집·즉각 재학습 루프** |
| **조합 ③ Orin 실기 (Edge 배포)** | **`real`** | **`jetson_orin`** | **`그룹 B(0,4,5,6)` + 실물 로봇/카메라** | **최종 엣지 타겟 보드 자립 구동 및 64GB 실시간 격리 검증** |

- **`DGX Spark (real)`와 `Jetson Orin (real)` 간 코드 차이 = `0줄`**, 오직 **`host_profile` 설정(`config/hosts/*.yaml`) 3가지만 분리**:
  1. **GPU 아키텍처별 로컬 `.trt` 컴파일 캐시 경로** (동일 `.onnx` 원본 ➔ `DGX` GPU용 `.trt` vs `Orin` GPU용 `.trt` 자동 구분 빌드)
  2. **`5. vLLM Service` 컨테이너 이미지 및 메모리 캡 플래그** (`DGX` 컨테이너 vs `Jetson L4T` 컨테이너, `--gpu-memory-utilization` 비율)
  3. **호스트 물리 포트 매핑** (이더넷 인터페이스명 `E0509` / `D555 PoE`, USB 포트 경로)


---

## [토론 주제 3-보강] `5. vLLM Service`의 양대 호스트(`DGX Spark` & `Jetson AGX Orin`) 각각 연동·검증 원칙 (2026-12-26)

### 1. 핵심 요구사항 확인
- `5. vLLM Service` 역시 `Orin`에 가서야 처음 붙여보는 것이 아니라, **`DGX Spark`와 `Jetson AGX Orin` 두 장비 각각에서 전체 시스템(`Control Tower` + `Robot Runtime`)과 실제로 연동되어 동작 확인이 이루어져야 함.**

### 2. 양대 호스트(`DGX Spark` vs `Jetson Orin`)에서의 `vLLM` 단계별 연동·검증 매트릭스

| 검증 단계 | 구동 PC (`host`) | 연결 모드 (`mode`) | `5. vLLM Service` 연동 확인 내용 |
| :--- | :---: | :---: | :--- |
| **① `DGX` 단독 & 가상 통합** | `dgx_spark` | `standalone` / `sim` | • `DGX` 로컬 `vLLM` 기동 + `rules_frozen.md` A/B 정확도 벤치마크(`≥95%`, `OCR ≥98%`)<br>• `Control Tower` ↔ `vLLM` ↔ `Robot Runtime(Isaac Sim)` 가상 풀스택 왕복 연동 확인 |
| **② `DGX` 실기 통합 (`Sim-to-Real`)** | **`dgx_spark`** | **`real`** | • `DGX`에 연결된 **실물 `D405/D455f` 카메라 영상**(실제 파란색 저울 LCD 반사광 5~7장, 실제 `Zone H` 미등록 이물질)을 `DGX` 로컬 `vLLM`이 받아 보팅 OCR ➔ DB 적재 ➔ 실물 `E0509` 재장착까지 **End-to-End 실기 연동 확인** |
| **③ `Orin` 비간섭 & 실기 통합** | **`jetson_orin`** | **`real`** | • `Orin` 로컬 `vLLM` 기동(`0.40` = `25.6GB` 하드 캡) + **`30Hz` 비전 / `50Hz` 소형두뇌 동시 부하 시 제어 주기 침범 `0ms` 검증**<br>• `DGX(real)`에서 통과한 동일 실기 시나리오(자연어 지령 · 실물 저울 OCR · 예외 자문) 동일 완주 확인 |

### 3. `DGX Spark`와 `Jetson Orin` 양쪽 모두에서 `vLLM`이 매끄럽게 연동되기 위한 3대 아키텍처 장치
두 장비는 모두 `aarch64` Linux이지만 **GPU 아키텍처와 OS 커널이 다름** (`DGX Spark`: 서버급 SBSA ARM64 + Grace Blackwell 128GB vs `Jetson Orin`: 임베디드 Tegra L4T JetPack + Ampere `SM87` 64GB). 따라서 `5. vLLM Service` 모듈 내부에 아래 3가지를 반드시 설계해야 함:

1. **서빙 런처 어댑터 이원화 (`DGX SBSA 컨테이너` vs `Orin L4T 컨테이너`) + 상위 추론 코드 100% 단일화**:
   - 밑바닥 `vLLM` 엔진 기동 스크립트/컨테이너만 `launch_dgx.sh`(`docker-compose.dgx.yml`)와 `launch_orin.sh`(`docker-compose.orin.yml`)로 호스트별 제공.
   - 그 위에서 도는 **프롬프트(`rules_frozen.md`), Guided JSON 스키마, 저울 5프레임 보팅 OCR, REST 연동 인터페이스는 100% 동일 코드** 유지.
2. **양쪽 GPU(`DGX GB10` & `Orin SM87`) 공통 호환 양자화 가중치 선동결 & `DGX`에서의 `25.6GB` 메모리 캡 사전 모사**:
   - 특정 서버 GPU 전용 커널만 지원하는 양자화 포맷을 피하고 `W1`에 `DGX`와 `Orin` 양쪽에서 동일 모델 파일 로드를 선검증.
   - `DGX Spark`(128GB)에서 테스트할 때도 `Orin`과 동일한 `~25.6GB` VRAM 한도 및 `--max-model-len 4096 --max-num-seqs 1 --enforce-eager` 제약을 걸어 "`DGX`에선 됐는데 `Orin`에선 OOM 나는" 현상 원천 차단.
3. **공통 연동 자가진단 스위트 (`vllm_integration_check`) 내장**:
   - 어느 PC(`DGX`든 `Orin`이든)에서 실행하든 한 줄 명령으로 ① `vLLM` 응답 지연(`0.5~2.5s`), ② Guided JSON 스키마 준수율, ③ 저울 LCD 보팅 왕복, ④ `Robot Runtime` `50Hz` 루프 동시 실행 시 지터(`0ms`)를 똑같이 검증하는 통합 테스트 도구 구비.


---

## [큰 그림 1차 확정 종합본] JIKJI 7대 직교 모듈 아키텍처 & 양대 호스트(`DGX` / `Orin`) 실행 워크플로우 (2026-12-26)

### 1. 확정된 최상위 7대 직교 모듈 구성
1. **`0. Common` (공통 규격 · 기하 커널)** — *[양대 호스트 공통]*:
   좌표계/회전 수식, `seam_delta_6d` 공식, 5대 Zone 상수, 7대 소형 두뇌 텐서 스펙(`skill_spec`), 표준 JSON/ROS 2 스키마 (무거운 외부 의존성 `0`).
2. **`1. Data` (데이터 정제 · 품질검수소)** — *[`DGX Spark` 상주]*:
   원시 `rosbag2` 언패킹, 블러/중복 제거, 클립 분할(`80/10/10`), `50Hz` 무압축 접촉 시연 `motion_active` 트리밍, 마커 노출 `0%` 검수, 저울 LCD/예외 평가셋 및 실측 물리 `YAML` 구축.
3. **`2. Simulation` (공인 가상 워크셀 세트장)** — *[`DGX Spark` 상주]*:
   관절형 `컬러 레이저 복합기` USD(`90°` 커버, `±5mm` 토너 레일, 하단 카세트, `ADF`, `Copy` 버튼) + 가상 `E0509` & `D405/D455f` 충돌 구체 + 학습용(`Isaac Lab`) 및 리허설용(`Isaac Sim`) 양방향 플러그.
4. **`3. Training` (AI 모델 · 동결 규칙 생산 공장)** — *[`DGX Spark` 상주]*:
   비전 교사 증류(`YOLO`), 모방학습(`LeRobot ACT`), 잔차 강화학습(`Isaac Lab RSL-RL`), 오프라인 교사 LLM 3종 코칭(`안 B` ➔ `안 A ml-amp`) ➔ **표준 출하 번들(`YOLO.onnx` + 7대 `subskill_*.onnx` + `rules_frozen.md`)** 생산.
5. **`4. Robot Runtime` (Tier 2 실시간 로봇 몸체 `30~50Hz`)** — *[`DGX Spark` & `Jetson Orin` 100% 동일 코드]*:
   실시간 비전(`파트 A+B`) & 그리퍼 `D405` 오차 `0` 리셋, 고정 시작동작, 7대 접촉 소형 두뇌(`.trt`) 실행기, 물리 `Verifier` 고속 로컬 FSM, 3중 안전 래퍼, `Sim/Real` 어댑터, 블랙박스 로거.
6. **`5. vLLM Service` (독립 로컬 VLM 인지 추론 서버)** — *[`DGX Spark` & `Jetson Orin` 각각 독립 컨테이너 구동]*:
   호스트별 컨테이너 런처(`DGX`용 / `Orin L4T`용, `~25.6GB` 메모리 캡 공통) 위에 100% 동일한 `rules_frozen.md` 프롬프트·Guided JSON 디스패치/예외 자문·`Task 3-C` 파란색 저울 LCD 5~7장 보팅 OCR·자가진단/벤치마크 제공 (`HTTP localhost:8000`).
7. **`6. Control Tower` (Tier 1 상위 관제 허브 · 웹 UI · 무게 DB)** — *[`DGX Spark` & `Jetson Orin` 100% 동일 코드]*:
   `JIKJI Mission Control` 웹 UI(모드 A 원클릭 [`vLLM` 무관 단독 동작] / 모드 B 자연어 / 모드 C 연속 큐), Tier 1 ROS 2 오케스트레이터, `Task 4` 작업자 확인 토큰 게이트, `Task 3-C` 토너 무게 이력 DB(`SQLite/JSONL/CSV`).

### 2. 확정된 전체 실행 · 연동 · 순환 워크플로우 (4-Step Closed Loop)
- **Step 0 [생산 & 단독 검증 (`DGX Spark`)]**:
  `1. Data` 정제 ➔ `3. Training` (+ `2. Simulation` 병렬 물리) 학습 ➔ `.onnx` & `rules_frozen.md` 출하 + `5. vLLM Service (DGX)` 단독 A/B 벤치마크(`≥95%`, `OCR ≥98%`).
- **Step 1 [가상 풀스택 통합 연동 (`host=dgx_spark, mode=sim`)]**:
  `DGX` 위에서 `운용 4모듈(0, 4, 5[DGX vLLM], 6)` + `2. Simulation(Isaac Sim)` 구동 ➔ 자연어 지령·100회 연속 체이닝·저울 OCR·DB 적재 가상 완주 확인.
- **Step 2 [1차 실기 `Sim-to-Real` 풀스택 통합 연동 (`host=dgx_spark, mode=real`)]**:
  `DGX`에 **실물 `E0509`·그리퍼·카메라 3종·전자저울**을 직접 연결하고 **`DGX 로컬 vLLM`**까지 켠 상태에서 실물 복합기 조작 완주 확인.
  *(미세 실패 시 기기 간 파일 이동 없이 같은 `DGX` 안에서 `rosbag2` ➔ `1. Data` ➔ `3. Training` 핀포인트 재학습 후 즉시 실기 재투입!)*
- **Step 3 [최종 엣지 실기 통합 연동 (`host=jetson_orin, mode=real`)]**:
  `Step 2` 합격 후 **운용 4모듈(`0, 4, 5, 6`) + 출하 번들(`.onnx`, `rules_frozen.md`)**만 `Jetson AGX Orin 64GB`에 올리고 로봇/카메라 케이블을 `Orin`으로 전환 ➔ **`Orin`용 `.trt` 자동 변환 & `Orin 로컬 vLLM`(`0.40` = `25.6GB` 캡) 기동** ➔ `30Hz` 비전 / `50Hz` 제어 주기 무간섭(`0ms` 지터) 및 동일 실기 시나리오 최종 완주 확인!


---

> **[별도 문서 분리 저장 완료]** 확정된 최상위 7대 직교 모듈 전체 구성도 및 4단계 실행 워크플로우는 단독 기준 문서인 [`01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`](./01_JIKJI_7대직교모듈_전체큰그림_V1.0.md)로 별도 저장 완료함.

---

## [토론 주제 4] 7대 모듈 간 '3대 세부 경계선(배선 헌법)' 논의 (2026-12-26)

큰 그림(7개 박스 + 4단계 실행 워크플로우) 확정 직후, 모듈 간 책임 침범과 스파게티 참조를 원천 차단하기 위해 아래 **3가지 모듈 간 경계 규칙**을 검토함:

1. **[경계 1] 현장 원시 데이터 '녹화(촬영·시연 수집)' vs '오프라인 데이터 프로세싱' 경계 (`4. Robot Runtime` vs `1. Data`)**:
   - 현장에서 실물 `E0509`나 `RealSense` 카메라를 켜서 원시 파일(`rosbag2 .mcap`, `50Hz` 원시 시연 로그)을 디스크에 기록하는 **'녹화 스위치/수집기'**는 하드웨어 어댑터를 이미 보유한 **`4. Robot Runtime`**에 둠.
   - 덕분에 **`1. Data`**는 로봇·카메라 드라이버 의존성이 **0줄**인 순수 오프라인 데이터 세척·트리밍·검수·변환 공장으로 어디서든 독립 실행됨.
2. **[경계 2] 런타임 통신 창구 일원화 (`4. Robot Runtime` ↔ `6. Control Tower` ↔ `5. vLLM Service`)**:
   - **관제탑 단일 창구(Hub-and-Spoke) 제안**: `4. Robot Runtime`(`50Hz` 몸체)은 `5. vLLM Service`를 직접 호출하지 않고 오직 `6. Control Tower`하고만 ROS 2로 대화함.
   - `Task 3-C` 저울 LCD 5~7프레임 보팅 판독이나 `UNKNOWN_OBJECT` 예외 자문이 필요할 때도 `6. Control Tower`가 중계하여 `5. vLLM Service`(`HTTP localhost:8000`)에 질의 ➔ 결과를 **토너 무게 DB 기록 + 웹 대시보드 표시 + `Robot Runtime` 회신**까지 일괄 처리함. (`Robot Runtime`에서 LLM/HTTP 코드 완전 제거 + `vLLM` 장애 방어 창구 단일화)
3. **[경계 3] 형제 모듈 간 직접 코드 참조(`import`) 금지 규칙**:
   - `1 ~ 6`번 형제 모듈끼리는 서로의 내부 Python 코드를 직접 `import` 하지 못하도록 차단하고, **공통 코드 참조는 오직 바닥 계층인 `0. Common`만 허용**함.
   - 형제 모듈 간 연결은 오직 **표준 산출물 파일(`.mcap`, `Dataset`, `.usd`, `.onnx`, `rules_frozen.md`)**과 **표준 통신 프로토콜(`ROS 2`, `HTTP JSON`)**로만 수행함 (유일한 에셋 참조 예외: `3. Training`의 `Isaac Lab` 학습 환경이 `2. Simulation`의 USD 에셋 경로를 읽는 단방향 참조).


---

## [토론 주제 4-1] `[경계 1]` 집중 토론 — 팀 분업 수집 및 Google Drive 데이터 허브 연동 설계 (2026-12-26)

### 1. 사용자 제시 현실 조건 (분업화 & Google Drive 데이터 허브)
- 데이터 수집은 한 대의 PC에서만 하는 것이 아니라 **분업화**되어 진행됨:
  - 사용자 PC(`DGX Spark` 등)에서 로봇이나 카메라를 연결해 수집할 수도 있고,
  - 다른 팀원이 자기 PC에서 카메라(예: 가짜 손목 `D405+D455f` 리그, 저울 LCD 촬영)나 로봇에 연결해 수집할 수도 있음.
- 이렇게 각자 모은 데이터를 **Google Drive의 데이터 저장 장소**에 모아두고, 필요한 PC에서 불러와서(`pull`) 정제·학습에 활용하는 방안을 고려 중임.

### 2. 기존 제안 수정 — 분업 수집을 위해 '표준 수집기 + 즉석 QC + Drive 허브 연동'을 `1. Data` 모듈로 일원화!
기존 초안("녹화 기능을 전부 `4. Robot Runtime`에 넣자")은 카메라만 꽂아 수집하는 다른 팀원 PC에도 무거운 로봇 제어 런타임을 요구하게 되어 분업에 불리함. 따라서 경계를 아래와 같이 재설계하는 것이 훨씬 합리적임:

- **`4. Robot Runtime`의 역할**: 오직 **"로봇팔·그리퍼를 실제로 움직여 주는 일"**만 담당 (예: 시연 수집 시 로봇을 `Anchor Pose`로 배달해 주거나 직접교시/텔레옵 구동, 그리고 실전 운행 중 장애 추적용 자체 블랙박스 로그 기록).
- **`1. Data` 모듈의 역할 (데이터의 '표준 수집 ➔ 즉석 검수 ➔ Drive 공유 ➔ 정제/변환' 전 과정 전담)**:
  1. **독립 수집 도구 (`collectors/`)**:
     - *카메라 단독 촬영기*: 로봇 없이 팀원 노트북에 `RealSense`만 꽂아도 노출(`≤10ms`)·화이트밸런스(`4500K`)·`D455f Emitter ON` 고정 규약을 자동 적용해 표준 파일명(`.mcap`)으로 녹화.
     - *로봇 시연 레코더*: `Robot Runtime` 코드를 단 1줄도 `import` 하지 않고, 표준 ROS 2 토픽만 구독해 `50Hz` 접촉 시연을 표준 포맷으로 기록.
     - *현장 즉석 QC(`quick_qc`)*: 찍자마자 그 자리에서 블러 과다·Depth 누락·마커 노출 여부를 3초 만에 검사해 불량 시 현장에서 즉시 재촬영 유도.
  2. **Google Drive 데이터 허브 동기화기 (`drive_hub/`)**:
     - 팀원들이 수집한 패키지나 정제 완료된 데이터셋(`Golden Dataset`, `LeRobotDataset`)을 Drive 데이터 저장소에 올리고(`push`), 학습 PC(`DGX Spark` 등)에서 원하는 버전만 로컬 데이터 경로(코드 폴더 바깥, 예: `~/jikji_datasets/`)로 불러오는(`pull`) 전용 도구.
  3. **오프라인 정제 · 변환 파이프라인 (`processors/`)**:
     - 스마트 프레임 추출(블러/중복 제거), 클립 단위 `Train/Val/Test` 분할, `motion_active` 정지 구간 트리밍, `YOLO` / `LeRobot` 학습 포맷 변환.

### 3. Google Drive를 데이터 저장소로 쓸 때 반드시 고려해야 할 현실 엔지니어링 체크포인트 3가지
1. **낱장 파일 업로드 금지 ➔ '단일 묶음 파일(`.mcap` 또는 `.tar.zst`) + `manifest.json`' 규칙**:
   - 추출된 PNG 이미지 7,000장을 낱개 파일로 Google Drive에 올리면 Drive API 파일당 처리 병목 때문에 수 시간이 걸리고 누락 사고가 남. 반드시 클립 단위 `.mcap` 또는 버전별 단일 압축 아카이브(`.tar.zst`)로 묶어서 올리고 내려받아야 최고 속도가 나옴.
2. **Drive 저장 용량에 따른 업로드 전략 선택 (`전략 05` 전체 예상 용량 기준)**:
   - 원시 다각도 영상 118클립(`.mcap` 전체 `~20~35GB`) + 시연 227건(`~8~12GB`) = **원시 원본 전체는 약 `30 ~ 45 GB`**.
   - 반면 각자 찍은 PC에서 `1. Data` 추출/트리밍을 1차로 돌려 블러·중복·정지 구간을 걷어낸 **알짜 패키지**는 전체 다 합쳐도 **약 `3 ~ 5 GB`**에 불과함!
   - 사용 중인 Google Drive 용량(무료 `15GB` vs 유료 `100GB / 2TB+`)에 따라 원시 `.mcap`까지 Drive에 다 올릴지, 1차 정제된 알짜 번들 위주로 올릴지 결정 필요.
3. **문서 동기화(`docs/`)와 데이터 동기화(`datasets/`)의 물리적 분리**:
   - 기존의 가벼운 문서 동기화(`tools/sync_gdrive_docs.py`)가 대용량 데이터 폴더를 건드리지 않도록 Drive 폴더(및 로컬 저장 위치 `team6_JIKJI/` 외부 데이터 디렉터리)를 분리해야 함.


---

## [토론 주제 4-1 보강] `Data Pool` 확장 정의 — 이미지뿐만 아니라 '로봇 위치 · 움직임 로그 · 모션 코드'까지 포괄하는 분업 구조 (2026-12-26)

### 1. 핵심 추가 요구사항
- Google Drive 기반 공유 **`Data Pool`**에서는 비전 이미지/영상 데이터뿐만 아니라, **① 로봇의 위치(`OBS_*`, `Anchor Pose`, 관절각/좌표), ② 로봇 움직임 관련 로그(`50Hz` 궤적·속도·외력 토크·그리퍼 로그, 주행/실패 로그), ③ 로봇 움직임 관련 코드(티칭·스윕·고정 시작동작·비파지 미세 접촉 모션 스크립트 `.py` 등)**까지 함께 취급·공유함.

### 2. 이에 맞춘 `[경계 1]` (`1. Data` vs `4. Robot Runtime`) 최종 재정의
초기에 제안했던 *"로봇 구동/녹화는 전부 `Robot Runtime`에 두고 `Data`는 오프라인 정제만 하자"*는 안을 **폐기**하고, 다중 PC 분업 현실에 맞춰 아래와 같이 명확히 역할을 재설정함:

```text
[각자 PC 현장 분업 수집/실험] (내 PC 로봇+카메라 / 팀원 PC 카메라 또는 로봇)
   │  • 1. Data 모듈의 경량 수집·티칭 도구 사용 (무거운 4. Robot Runtime 전체 구동 불필요, 기본 드라이버만 연결)
   ▼
[Google Drive 공유 Data Pool]  ◀──(1. Data 내 전용 pull / push 동기화기)──▶  [로컬 data_pool/ (Git 제외)]
   │  • 취급 자산 4종: ① 이미지/RGB-D 영상, ② 로봇 기준 위치(YAML), ③ 50Hz 움직임/토크 로그, ④ 실험·수집 모션 코드(.py)
   │  • 안전 칸막이: raw_pool/ (자유 업로드·실험본)  ──[1. Data 검수·정제]──▶  curated_pool/ (검증 통과 공인본)
   ▼
[소비처 공급]
   ├──▶ 3. Training      : 정제 이미지셋 + 50Hz 시연 로그 + 모션 시드 코드(.py)로 학습
   ├──▶ 2. Simulation    : 실측 위치·물리 상수 + 모션 코드로 디지털 트윈 리플레이 검증
   └──▶ 4. Robot Runtime : '검증 완료(approved)'된 기준 위치 & 고정 시작동작만 납품받아 본 프로그램(30~50Hz 안전 FSM) 실행
```

1. **`1. Data` 모듈의 완결된 책임**:
   - **수집·티칭 (`collectors/`)**: 카메라 스윕 녹화뿐 아니라 로봇 위치 티칭, 실험용 모션 스크립트 실행 및 `50Hz` 로봇 움직임 로그 수집 도구 제공 (`4. Robot Runtime` 본 프로그램 코드에 의존하지 않고 기본 하드웨어 드라이버/ROS 2 토픽만 사용하여 어느 PC에서든 가볍게 분업 실행 가능).
   - **공유 풀 연동 (`pool_sync/`)**: Google Drive `Data Pool`에서 이미지·위치·움직임 로그·모션 코드 패키지를 원하는 단위로 올리고(`push`) 불러오는(`pull`) 동기화 관리.
   - **검수·정제·출하 (`processors/`)**: `raw` 자산에서 블러/Dead-time/충돌 위험을 걸러내어 학습셋과 **검증된 로봇 기준 위치·모션 자산**으로 승격 출하.
2. **`4. Robot Runtime` 모듈과의 명확한 선 긋기**:
   - `4. Robot Runtime`은 현장에서 이것저것 모션을 실험·수집하는 스크립트 모음집이 아니라, **`Data Pool`(`1. Data`)에서 검증·승격되어 넘어온 '공인 기준 위치 & 고정 시작동작'과 `3. Training`의 '모델(`.trt`)'을 받아 실전 4대 Task를 안전하게 구동하는 본 제어 엔진**만 담당함. (실전 구동 중 쌓인 블랙박스 주행/실패 로그만 다시 `Data Pool`로 내보냄)

### 3. `Data Pool`에서 '모션 코드(`.py`)'까지 함께 다룰 때의 실무 안전·관리 장치 2가지
1. **`raw_pool`(실험/원본) vs `curated_pool`(검증 완료본) 2단 폴더 구분**:
   - 여러 팀원이 올린 미검증 로봇 모션 `.py` 코드를 실물 로봇 본 프로그램(`4. Robot Runtime`)이 바로 읽으면 충돌 위험이 있고 버전이 섞일 수 있음.
   - Drive `Data Pool` 내부를 **`01_raw_uploads/`**(누구나 자기 PC에서 찍은 이미지+로그+당시 모션 코드를 세트로 업로드 — 재현성 100% 보존)와 **`02_curated_assets/`**(`1. Data` 검수·시뮬 확인을 통과해 학습과 본 프로그램이 실제로 불러다 쓰는 공인 데이터·위치·모션) 두 칸으로 나누면 분업 자유도와 로봇 안전을 동시에 확보함.
2. **문서 Drive 동기화와의 분리 & 묶음 패키징**:
   - 문서 전용 `sync_gdrive_docs.py`가 수십 GB의 `Data Pool`을 건드리지 않도록 Drive 내 `Data Pool` 폴더를 분리하고, 로컬에서는 `.gitignore` 처리된 `data_pool/` 경로로 필요한 패키지만 선택해 불러오도록 구성.


---

### ✅ `[경계 1]` 합의 확정 (Locked)
- **`1. Data` 모듈 + Google Drive `Data Pool` (`01_raw_pool` ➔ `02_curated_pool`) 중심 분업 아키텍처 확정**:
  - 다중 PC 분업 수집·티칭 도구 + Drive `Data Pool` `push/pull` + 검수·정제를 모두 `1. Data`가 전담하며, 이미지/영상뿐 아니라 **로봇 기준 위치(`YAML`) · 움직임 로그(`.parquet/.mcap`) · 실험/수집 모션 코드(`.py`)** 4종 세트를 패키지로 취급함.
  - `4. Robot Runtime`은 `Data Pool`에서 검수 통과(`curated`)된 공인 기준 위치·고정 시작동작과 `3. Training`의 모델만 납품받아 실전 `30~50Hz` 안전 제어에만 집중함.

---

## [토론 주제 4-2] `[경계 2]` 집중 토론 — 런타임 3모듈(`4. Robot Runtime` ↔ `6. Control Tower` ↔ `5. vLLM Service`) 통신 배선 설계 (2026-12-26)

### 1. 핵심 질문
실전 구동 시 `4. Robot Runtime`(`30~50Hz` 제어 몸체), `6. Control Tower`(웹 UI · Tier 1 지휘 · 토너 무게 DB), `5. vLLM Service`(독립 컨테이너 VLM 추론 서버) 세 모듈 사이의 통신선을 **직렬 단일 창구(방식 A)**로 할지, **삼각 그물망(방식 B)**으로 할지 결정.

### 2. 두 가지 배선 안건 비교

| 비교 항목 | **방식 A: `6. Control Tower` 단일 창구형 (직렬 3계층 ★ 권장)**<br>`[4. Robot Runtime] ◀─(ROS 2)─▶ [6. Control Tower] ◀─(HTTP)─▶ [5. vLLM Service]` | **방식 B: 삼각 직접 호출 허용형 (Mesh)**<br>`4. Robot Runtime`도 `5. vLLM Service`에 직접 HTTP 호출 |
| :--- | :--- | :--- |
| **각 모듈의 기술 순수성** | • **`4. Robot Runtime`**: 순수 `ROS 2 + TensorRT` (HTTP/LLM 코드 **`0줄`**)<br>• **`5. vLLM Service`**: 순수 `HTTP REST + Docker` (**`ROS 2` 설치/빌드 불필요!**)<br>• **`6. Control Tower`**: 유일한 `ROS 2 ↔ HTTP` 통역기 + `SQLite DB` + `Web UI` | `4. Robot Runtime` 내부에 비동기 HTTP 클라이언트·타임아웃·프롬프트 파싱 코드가 침투함 |
| **`Task 3-C` 저울 LCD 보팅 & DB 적재 동선** | **가장 자연스러움**: `Runtime`(저울 안착·5~7장 촬영) ➔ `Control Tower` 전달 ➔ `vLLM` 보팅 판독 ➔ `Control Tower`가 즉시 **SQLite DB 적재 + 웹 표시 + `Runtime` 재장착 진행 회신** | `Runtime`이 `vLLM`에서 무게를 받은 뒤 DB에 적기 위해 다시 `Control Tower`로 토스해야 함 (이중 통신) |
| **`vLLM` OFF / 장애 시 방어 (Fallback)** | `Control Tower` 한 곳에서만 스위치 처리 가능 (`vLLM` 꺼져 있어도 모드 A 원클릭 실행, 1차 비전 OCR 대체 또는 웹 수동 확인창으로 우회 용이) | `Runtime`과 `Control Tower` 양쪽에서 `vLLM` 장애 예외 처리를 중복 구현해야 함 |
| **안전 불변칙 (`Task 4` 등)** | 1선 비전 `HUMAN_PRESENT`(사람 손 감지)는 `Runtime`이 즉시 하드웨어 모션 잠금(`vLLM` 개입 불허); `UNKNOWN_OBJECT`만 안전 정지 후 `Control Tower` 경유 자문 | 동일하나 호출 경로 관리 포인트가 늘어남 |


---

## [토론 주제 4-2 심화] '중간 개발 과정 Flow'와 '최종 완성본 Flow'의 명확한 구분 설계 (2026-12-26)

### 1. 사용자 핵심 지적 ("초반~중반 개발 현실 반영 필수!")
- 처음부터 `vLLM`이나 `Control Tower`를 다 붙여서 개발하지 않음.
- 개발 초반~중반(`W1~W3`)에 가장 많이 반복되는 핵심 워크플로우는 **`Data 모으기 ➔ Training 학습하기 ➔ 학습한 대로 Robot Runtime이 동작하는지 즉시 확인하기`**임.
- 또한 중간 개발·디버깅 과정에서는 필요에 따라 모듈끼리 **직접 연결(Direct Connection)**해서 빠르게 테스트해야 하는 경우가 반드시 발생함. 따라서 **'중간 개발 과정의 Flow'와 '최종 완성본의 Flow'를 구분해서 아키텍처가 둘 다 지원**해야 함.

### 2. 해결 아키텍처: 「하위 모듈 완전 자립 원칙 + 3모드 교체형 플러그(`SupervisorPort`)」

`4. Robot Runtime`이 상위 모듈(`Control Tower`, `vLLM`) 없이는 못 돌아가게 묶어버리면 초반 개발 속도가 마비됨. 따라서 **`4. Robot Runtime`을 100% 단독 자립 실행 가능한 엔진으로 설계**하고, 정지 상태 외부 연동 지점(작업 지시, 저울 판독, 작업자 확인, 예외 자문)만 설정 한 줄로 갈아끼우는 **3단계 플러그**로 구성함:

| 발전 단계 | 실행 Flow 명칭 | 켜는 모듈 구성 | 작동 방식 및 실제 개발 시나리오 |
| :--- | :--- | :--- | :--- |
| **1단계 (초반 주력 ★)**<br>`W1 ~ W3` 최다 반복 | **`Loop A: 코어 학습 검증 루프`**<br>(`supervisor: standalone_cli`) | **`4. Robot Runtime` 단독!**<br>*(`vLLM` OFF · `관제탑` OFF)* | • **`Data ➔ Training ➔ Runtime` 초고속 직결 루프**<br>• 터미널 명령 한 줄로 **① 방금 학습한 소형 두뇌 1개(`subskill_3D` 등)만 `Anchor Pose`에서 핀포인트 단독 실행**, 또는 **② 단일 Task 전체 체이닝 단독 실행**<br>• 저울 OCR은 기본값/1차 비전으로 스킵·통과하고, `Task 4` 확인은 터미널 `Enter` 키로 즉시 대체 |
| **2단계 (중반 부분 연동)**<br>필요 시 1:1 직결 디버깅 | **`Loop B: 부분 직결 테스트 루프`**<br>(`supervisor: direct_vllm` 또는 `mock_runtime`) | • **B-1**: `4. Runtime` ↔ `5. vLLM` 직결<br>• **B-2**: `Mock 로봇` ↔ `6. 관제탑` ↔ `5. vLLM` | • **B-1 (`Control Tower` 없이 직결)**: 로봇+실물 `D405` 카메라로 찍은 저울 LCD나 이물질 사진을 그 자리에서 바로 `vLLM`(`localhost:8000`)에 쏴서 응답 확인<br>• **B-2 (실물 로봇 없이 직결)**: 관제/UI 담당자가 로봇 없이 가짜 로봇 응답기를 붙여 웹 UI · 무게 DB · `vLLM` 연동 개발 |
| **3단계 (최종 완성본 ★)**<br>`W4 Gate 2 ~ W6` 실전 | **`Loop C: 최종 통합 운용 루프`**<br>(`supervisor: control_tower`) | **`4. Runtime` ◀─(ROS 2)─▶ `6. Control Tower` ◀─(HTTP)─▶ `5. vLLM`** | • 설정 스위치만 `control_tower`로 전환하면 코드 수정 `0줄`로 **관제탑 단일 창구 아키텍처**로 잠김<br>• 모든 저울 무게가 `Control Tower` SQLite DB에 공식 기록되고 웹 UI·이중 안전 게이트·`vLLM`이 정석 계층으로 통합 작동 |

### 3. 이 설계가 주는 핵심 실익
1. **초반 학습·제어 팀의 병목 `0%`**: `vLLM`이나 웹 관제탑이 아직 1줄도 안 만들어졌거나 꺼져 있어도, 로봇 학습 담당자는 소형 두뇌 1개 단위 / Task 단위로 하루 수십 번씩 `Sim`과 `Real` 동작을 즉시 확인할 수 있음.
2. **중간 디버깅 시 직접 연결 허용, 최종 배포 시 깔끔한 단일 창구 격리**: 개발 중 임시로 뚫어놓은 직결 테스트 코드가 본 프로그램을 더럽히지 않고 깔끔한 어댑터 플러그(`standalone_cli` / `direct_vllm` / `control_tower`) 3종으로 관리됨.


---

## [토론 운영 원칙 합의] 「Part 1. 코드 아키텍처 구조(정적 모듈·인터페이스 설계)」와 「Part 2. 개발·실행 단계 계획(동적 워크플로우)」 분리 진행 (2026-12-26)

- **분리 이유**: '모듈의 코드 구조/경계'와 '초반~후반 어떤 순서로 모듈을 켜고 조합해 개발·검증할지(실행 단계 계획)'를 한꺼번에 섞어 논의하면 구조 설계의 초점이 흐려짐.
- **진행 순서**:
  1. **[Part 1: 정적 코드 아키텍처 구조 확정 (현재 진행 중)]**:
     - 7대 모듈의 책임 경계(`경계 1~3`) 확정 ➔ 각 모듈의 표준 입출력 포트(자립 실행 가능 인터페이스) 및 폴더/패키지 구조 확정.
  2. **[Part 2: 단계별 개발 · 연동 · 실행 계획 확정 (구조 확정 후 별도 논의 및 문서화)]**:
     - 확정된 구조 위에서 `초반(Data -> Training -> Runtime 단독 루프)` ➔ `중반(부분 직결 디버깅)` ➔ `후반(DGX Sim -> DGX Real -> Orin Real 풀스택 통합)`의 단계별 실행 Flow와 검증 계획을 별도 정리.


---

### 💡 `[경계 2 보완]` 실행 환경 대원칙 — **`Bare-Metal First` (Docker 미사용 기본 · 모듈별 독립 `.venv` 프로세스 격리)**
- **현실 제약 반영**: 초기 및 주력 개발 단계에서는 **Docker를 사용하지 않고 호스트 OS(Bare-Metal) 위에서 직접 실행**하는 경우가 대부분임 (`ros2_ws`, `IsaacLab`, `IsaacSim` 역시 현재 호스트에 직접 설치되어 있음).
- **Docker 없이도 완벽한 환경 격리를 달성하는 방법**:
  - `5. vLLM Service`를 Docker 컨테이너 전제가 아니라 **자기 모듈 전용 Python 가상환경(`vllm_service/.venv` / `uv`)에서 실행되는 일반 로컬 백그라운드 프로세스(`localhost:8000`)**를 기본 표준으로 설계함.
  - 이렇게 하면 Docker 빌드/마운트 번거로움 없이 파이썬 스크립트 실행 한 줄로 즉시 기동·수정·디버깅할 수 있으면서도, ROS 2 시스템 Python(`/usr/bin/python3`)과 패키지 충돌은 `100%` 방지되고 `--gpu-memory-utilization 0.40` 메모리 캡도 동일하게 작동함. (Docker는 추후 배포 시 필요할 때만 씌우는 선택 옵션으로 격하)


---

## [토론 주제 4-2 핵심 정리] `Part 1(코드 구조)`의 기준점 — 「최종 적용 관점」 vs 「과도기 관점」 어떻게 잡을 것인가? (2026-12-26)

### 1. 현실 전제 확정
- **초기 ~ 주력 개발 단계 (`DGX Spark` 및 팀원 각자 PC)**: 여러 사정상 Docker를 쓰기 어렵고 팀원들도 Docker 없이 **호스트(Bare-Metal)에서 직접 실행**함. 또한 초반엔 `vLLM`이나 `Control Tower` 없이 단독/직결로 돌려야 함.
- **최종 엣지 이식 단계 (`Jetson AGX Orin 64GB`)**: JetPack/L4T 환경 격리 및 안정적 배포를 위해 **Docker 컨테이너 기반 실행**이 필요함.

### 2. 결론: **"코드 뼈대는 『최종(Orin 컨테이너 호환)』 관점으로 맞추되, 『Bare-Metal 실행기 & 단독/직결 포트』를 임시 과도기 코드가 아닌 정식 구조에 함께 포함한다 (`Container-Ready, Bare-Metal Native`)"**

왜 둘 중 하나만 택하면 실패하고 이 방식이 정답인가?
1. *과도기 관점으로만 짜면*: 로컬 절대경로나 로컬 프로세스 결합이 코드에 박혀, 나중에 `Orin`에서 Docker 컨테이너로 감쌀 때 코드를 대대적으로 뜯어고쳐야 함.
2. *최종 Docker 전용 관점으로만 짜면*: 지금 당장 Docker를 안 쓰는 팀원들과 `DGX Spark` 초기 개발이 막힘.
3. **따라서 `Part 1 (코드 구조)`에 반영할 3가지 설계 규칙**:
   - **규칙 ① (코드는 컨테이너 무관 순수성 유지 — `Container-Ready`)**:
     파이썬/ROS 2 본체 코드는 자기가 호스트에서 도는지 Docker 안에서 도는지 전혀 몰라야 함. 모든 엔드포인트(`VLLM_URL`), 데이터/모델 경로(`JIKJI_MODEL_DIR`), 통신(`ROS 2` / `HTTP`)을 환경변수·설정 기반으로만 참조하여 **나중에 Docker 이미지를 씌울 때 파이썬 코드 수정 `0줄`**을 보장함.
   - **규칙 ② (실행 진입점 2종 공존 — `호스트 scripts/` + `이식용 deploy/orin_docker/`)**:
     구조 안에 평소 팀원들이 Docker 없이 바로 돌리는 호스트 실행 스크립트(`.venv` / 시스템 ROS 2 기반)와, 최종 `Orin` 이식 시 똑같은 코드를 감싸기만 하는 컨테이너 정의 폴더(`deploy/orin_docker/`) 자리를 분리해 공존시킴.
   - **규칙 ③ (초반 단독/직결 실행 포트는 '과도기 임시 코드'가 아닌 '영구 정식 기능')**:
     `4. Robot Runtime`을 `Control Tower`나 `vLLM` 없이 단독 CLI로 돌리거나 직결 테스트하는 포트는 나중에 `Orin` 컨테이너 안에서도 개별 소형 두뇌 현장 디버깅용으로 계속 쓰이므로, 버려질 임시 코드가 아니라 **정식 아키텍처 구조(`Part 1`)의 기본 포트**로 설계함.


---

### ✅ `[경계 2]` 합의 확정 (Locked)
- **`Container-Ready, Bare-Metal Native` 구조 및 통신 배선 확정**:
  - 본체 코드는 컨테이너 유무와 무관하게 설정/환경변수로만 연결(`Orin` Docker 이식 시 코드 수정 `0줄`), 실행 진입점은 `호스트 직접 실행 스크립트(scripts/)`와 `Orin 컨테이너 포장 폴더(deploy/orin_docker/)`를 분리 공존시킴.
  - 정식 배선은 `4. Robot Runtime ◀─(ROS 2)─▶ 6. Control Tower ◀─(HTTP)─▶ 5. vLLM Service` 직렬 단일 창구로 하되, 각 모듈에 단독 기동 및 직결 디버깅이 가능한 정식 교체형 포트를 기본 내장함.

---

## [토론 주제 4-3] `[경계 3]` 집중 토론 — 형제 모듈(`1~6`) 간 직접 코드 `import` 금지 & `0. Common` 공유 헌법 (2026-12-26)

### 1. 왜 이 경계 규칙이 필요한가?
- 7개 모듈은 파이썬 런타임과 설치 라이브러리가 서로 다름 (`Isaac Sim/Lab Python` vs `ROS 2 /usr/bin/python3` vs `vLLM .venv` vs `팀원 노트북`).
- 만약 `4. Robot Runtime`이 `3. Training`이나 `1. Data`의 파이썬 파일을 한 줄이라도 직접 `import` 하면, 무거운 라이브러리가 딸려 들어와 환경이 깨지고 **`Jetson Orin`에 운용 4모듈(`0, 4, 5, 6`)만 떼어 컨테이너로 올릴 때 `ModuleNotFoundError`가 발생**함.

### 2. `[경계 3]` 3대 설계 수칙 제안
1. **형제 모듈(`1 ~ 6`) 간 내부 Python 코드 직접 `import` 전면 금지**:
   - `1. Data`, `2. Simulation`, `3. Training`, `4. Robot Runtime`, `5. vLLM Service`, `6. Control Tower`는 서로의 파이썬 패키지를 직접 `import` 하지 않음.
   - 형제 모듈 간 연결은 오직 **표준 산출물 파일(`.mcap`, `Dataset`, `.usd`, `.onnx`, `rules_frozen.md`, 확정 자세/모션 스펙)**과 **표준 통신(`ROS 2`, `HTTP JSON`)**으로만 수행함.
2. **유일한 공통 코드 공유 창구 = `0. Common` (무거운 프레임워크 의존성 `0%` 강제)**:
   - 모든 모듈이 직접 `import` 할 수 있는 유일한 패키지는 `0. Common`뿐임.
   - `0. Common`에는 `torch`, `isaacsim`, `vllm`, `cv2`, `pyrealsense2` 등을 절대 넣지 않고 **순수 Python + `numpy` + `PyYAML`(+ 별도 ROS 2 메시지 정의 `jikji_interfaces`)**만 두어 어떤 환경/컨테이너에서도 100% 에러 없이 로드되게 보장함.
   - *포함 대상*: 좌표계/회전 변환 수식, `seam_delta_6d` 공식(학습-실기 수식 불일치 원천 차단), 5대 Zone/안전 상수, 7대 소형 두뇌 텐서 명세(`skill_spec`), JSON 페이로드 스키마.
3. **현실적 접점 2곳의 깔끔한 처리 방식**:
   - *접점 ① (`1. Data` `Data Pool` 실험 모션 코드 ➔ `4. Robot Runtime` 반영)*: `Runtime`이 `1. Data` 폴더를 `import` 하는 대신, `Data Pool`에서 검수가 끝난 확정 기준 위치(`YAML`)와 확정 고정 시작동작만 정식 출하 산출물(또는 `Runtime`의 고정 시작동작 슬롯)로 승격·장착함.
   - *접점 ② (`3. Training` 강화학습 ➔ `2. Simulation` `.usd` 참조)*: 파이썬 로직 결합 없이 경로 설정을 통해 `2. Simulation`의 공인 `.usd` 3D 파일만 단방향으로 로드함.
   - *(자동 파수꾼)* `pytest`에 자동 경계 검사 테스트(`AST` 스캔)를 넣어 누군가 실수로 형제 모듈을 직접 `import` 하면 테스트에서 즉시 잡아냄.


---

### ✅ `[경계 3]` 합의 확정 (Locked)
- 형제 모듈(`1 ~ 6`) 간 내부 Python 코드 직접 `import` 전면 금지 (오직 의존성 `0`인 `0. Common`만 공통 `import` 허용).
- 형제 모듈 간 연결은 표준 산출물 파일 및 표준 통신(`ROS 2`, `HTTP JSON`)으로만 수행하며, `pytest` 자동 `import` 경계 검사기로 스파게티화를 영구 차단함.

---

## [토론 주제 5] `Part 1` 최상위 폴더 트리 매핑 — 7대 모듈 배치 스타일 및 3대 외부 루트 연결 구조 (2026-12-26)

### 1. 기존 임시 폴더(`jikji_core/`, `ros2_pkgs/`, `isaac/`, `assets/`)의 문제점과 7대 모듈 편입 해법
초기 임시 세팅에서는 기술 도구별로 폴더(`ros2_pkgs/`, `isaac/`, `assets/`)가 흩어져 있었으나, 7대 직교 모듈 체계에서는 모든 코드와 에셋이 자기 책임 모듈 안으로 응집되어야 함:
- **가상 복합기 `.usd` & `Isaac Sim` 트윈** ➔ `2. Simulation` 내부로 편입
- **`jikji_isaaclab` Out-of-Tree 강화학습 패키지** ➔ `3. Training` (`residual_rl/`) 내부로 편입 (`setup_env.sh`가 해당 경로를 `IsaacLab`에 editable 등록)
- **ROS 2 패키지들의 모듈별 소속 유지 + 안전한 `colcon` 연결 (`.ros2_links/` 또는 `ros2_ws` 브릿지)**:
  - ROS 2 패키지가 필요한 곳은 딱 3곳(`0. Common`의 `jikji_interfaces`, `4. Robot Runtime`의 실시간 노드/브링업, `6. Control Tower`의 관제 브릿지)뿐임.
  - 각 모듈 폴더 안에 자기 ROS 2 패키지를 두되, 숨김 링크 폴더(`.ros2_src/`)에 이 ROS 2 패키지들만 상대경로로 모아 `~/ros2_ws/src/team6_jikji -> ../projects/team6_JIKJI/.ros2_src`로 연결하면:
    1) 모듈 응집도가 깨지지 않고,
    2) `colcon build`가 `data/`, `training/`, `vllm_service/`의 `pyproject.toml`을 건드려 빌드 충돌을 일으킬 가능성도 `0%`가 됨!

### 2. 최상위 폴더 트리 배치 스타일 3가지 후보 비교

- **후보 A: 루트 직결 영문 도메인명**
  `team6_JIKJI/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}` + `{config, artifacts, deploy, scripts, tools, tests, docs, notes}`
  - *특징*: 경로가 짧고 파이썬/리눅스 표준적임. 단, 루트에서 `ls` 실행 시 코드 모듈 7개와 지원 폴더 8개가 알파벳순으로 섞여 보임.
- **후보 B: 루트 직결 번호+도메인명**
  `team6_JIKJI/{00_common, 01_data, 02_simulation, 03_training, 04_robot_runtime, 05_vllm_service, 06_control_tower}` + 지원 폴더
  - *특징*: 루트에서 항상 `00 ~ 06` 아키텍처 번호순으로 맨 위에 나란히 정렬되어 한눈에 7대 모듈이 보임 (내부 파이썬 패키지명은 `jikji_common` 등 영문 시작 유지).
- **후보 C: `modules/` 폴더 아래 7대 핵심 모듈 그룹핑 (★ 정돈성 우수)**
  - 루트에는 `modules/` · `config/` · `artifacts/`(Git 제외: `data_pool`, `models`, `logs`) · `deploy/orin_docker/` · `scripts/` · `tools/` · `tests/` · `docs/` · `notes/`만 깔끔하게 두고,
  - `modules/` 열면 딱 **7대 직교 모듈만** 순수하게 모여 있는 구조 (`modules/common` ~ `modules/control_tower` 또는 `modules/00_common` ~ `modules/06_control_tower`).


### 3. 폴더 배치 스타일 아키텍처 권장안 — **「후보 C (번호 없는 순수 영문 `modules/` 그룹핑)」 강력 추천**
- **추천 구조**: `team6_JIKJI/modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}`
- **5대 실무 추천 근거**:
  1. **루트 정돈성**: 루트에서 코드 모듈(`common`, `control_tower`)과 설정/문서(`config`, `docs`, `deploy`)가 알파벳순으로 뒤섞이지 않고 `modules/` 한곳에 7대 핵심 코드만 깔끔히 모임.
  2. **Bare-Metal 즉시 실행성 (`번호 00_~06_` 미사용 이유 ①)**: 파이썬은 숫자로 시작하는 폴더를 바로 `import` 할 수 없어(`SyntaxError`), 번호를 붙이면 매번 별도 패키지 설치 과정을 강제해야 함. 영문 폴더명(`modules/common` 등)을 쓰면 Docker나 복잡한 설치 없이 `PYTHONPATH` 하나로 팀원 누구나 즉시 실행 가능함.
  3. **터미널 탭(`Tab`) 자동완성 및 유지보수성 (`번호` 미사용 이유 ②)**: `00_~06_`은 모두 `0`으로 시작해 `cd` 탭 자동완성이 매번 멈추고, 나중에 모듈이 추가/변경될 때 번호를 밀어 고치면 스크립트와 `Dockerfile` 경로가 깨짐.
  4. **`Jetson Orin` Docker 이식 최적화**: `Dockerfile`에서 `modules/{common, robot_runtime, vllm_service, control_tower}` 4줄만 `COPY`하면 이식 구조가 100% 동일하게 재현됨.
  5. **`[경계 3]` 자동 검사 일치**: "`modules/` 하위에서 `common` 외 형제 폴더 간 상호 `import` 금지" 규칙이 물리 폴더 구조와 1:1로 맞아떨어짐.


### ✅ 최상위 폴더 트리 배치 확정 (Locked)
- **`team6_JIKJI/modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}`** + 루트 보조 폴더(`artifacts/`, `config/`, `deploy/orin_docker/`, `docs/`, `notes/`, `scripts/`, `tests/`, `tools/`) 구조로 최종 확정함.

---

## [토론 주제 6] 7대 모듈 내부 구조 순차 확정 (`1/7` ~ `7/7`)

### `[1/7]` `modules/common/` (공통 규격 · 수식 · 스키마 바닥 모듈) 내부 설계안
- **핵심 원칙**: 무거운 외부 프레임워크(`torch`, `isaacsim`, `vllm`, `cv2`, `rclpy` 등) 의존성 `0%` 강제 (순수 Python + `numpy` + `PyYAML`).
- **제안 서브 구성 (5개 파트)**:
  1. `math3d/`: `E0509` 베이스 좌표계(`[m]`, `ZYZ [deg]`) 변환, 연속 `6D Ortho-Rotation` 변환, `seam_delta_6d` 오차 계산 공식 *(학습과 실기가 100% 동일 함수를 사용하여 수식 불일치 원천 차단)*.
  2. `workcell/`: 기기 중립 명칭(`color_laser_mfp`), 5대 Zone(`Zone C/R/L/H/G`) 경계, 전면 3구역 `Mutex` 상수, `D455f/D405` 충돌 구체(`robot_spheres`) 기하 데이터 구조.
  3. `contracts/`: 7대 접촉 소형 두뇌 입출력 명세(`skill_specs`), `vLLM ↔ 관제탑` JSON 계약(`JIKJI_DISPATCH_V1.0`, `JIKJI_ADVISORY_V1.0`, 무게 DB 스키마), `Data Pool` 패키지 및 `Micro Seed Pack` 매니페스트 검증기.
  4. `runtime_env/`: `Container-Ready` 설정/경로 해석기 (하드코딩 경로 `0건`, 환경변수 `JIKJI_ARTIFACTS_DIR`, `VLLM_URL` 및 `host`×`mode` 프로필 로더).
  5. `ros2_interfaces/jikji_interfaces/`: `Robot Runtime`과 `Control Tower`가 공유하는 순수 ROS 2 `.msg/.srv/.action` 정의 패키지 (`common` 일반 파이썬 코드와는 분리되어 `ROS 2` 미설치 환경에서도 파이썬 `import common`에 영향 없음).


- ✅ **`[1/7]` `modules/common/` 내부 구성 확정 완료**

### `[2/7]` `modules/data/` (분업 수집 · 로봇 모션 실험 · Google Drive Data Pool · 정제소) 내부 설계안
- **핵심 반영 사항**: 다중 PC 분업 수집(`robot_runtime` 없이 기본 드라이버만으로 단독 실행 가능) 및 Google Drive `Data Pool`을 통한 **4종 자산(이미지/영상 + 로봇 기준 위치 + 움직임 로그 + 모션 코드 `.py`)** 취급 요구사항 반영.
- **제안 서브 구성 (5개 파트)**:
  1. `collectors/`: 현장 경량 수집·티칭 도구 — `camera_sweep.py`(노출·WB·`D455f Emitter ON` 고정 스윕/저울 LCD 촬영), `pose_teacher.py`(`OBS_*/Anchor` 위치 티칭 및 `Hand-Eye`/중량·저항력 실측 기록), `motion_recorder.py`(`50Hz` 접촉 시연 위치·외력·그리퍼 + `D405` 동기 녹화).
  2. `motion_lab/`: 수집·실험 단계 로봇 움직임 코드 작업장 — 자동 촬영 스윕 모션(`sweep_trajectories/`), 커버 개폐·카세트 인출·저울 안착 등 고정 시작동작 실험 스크립트(`macro_candidates/`), 비파지/미세 접촉 시드 코드(`micro_trick_seeds/`).
  3. `pool_sync/`: Google Drive `Data Pool` 전용 패키저 및 동기화기 — `[영상 + 위치 YAML + 움직임 로그 + 당시 모션 .py 스냅샷]` 4종 세트를 묶음 아카이브(`.tar.zst`/`.mcap` + 매니페스트)로 패키징하여 Drive(`01_raw_pool` / `02_curated_pool`)와 로컬 `artifacts/data_pool/` 간 선택적 `push / pull` 수행.
  4. `processors/`: 오프라인 정제·변환기 — `vision_extractor.py`(블러 `Laplacian`·중복 `SSIM` 제거 및 클립 단위 `80/10/10` Split), `contact_trimmer.py`(`50Hz` 접촉 무압축 보존 + `motion_active` 정지 절단 + `2~5mm` 키포즈 추출), `dataset_exporter.py`(`YOLO` / `LeRobotDataset` / 평가셋 / 물리 `YAML` 출하).
  5. `qc_gates/`: 품질 승인 게이트 — `field_quick_qc.py`(현장 촬영 직후 3초 불량 판독) 및 `promotion_gate.py`(부품 ArUco 마커 노출 `0%`, 오차/충돌 검수 통과분만 `curated` 공인 자산으로 승격).


- ✅ **`[2/7]` `modules/data/` 내부 구성 확정 완료**

### `[3/7]` `modules/simulation/` (공인 가상 워크셀 디지털 트윈 세트장) 내부 설계안
- **핵심 원칙**:
  - 가상 복합기·로봇 물리 모델의 **단일 원본(Single Source of Truth)**만 보관하여 학습(`Isaac Lab`)과 가상 리허설(`Isaac Sim 6.2`) 간 치수·물리 불일치(`Sim-to-Sim Skew`)를 원천 차단함.
  - 로컬 환경 제약(`Isaac Sim 6.2` 신규 API 전용, 구형 `omni.isaac.*` 배제, 상대경로 USD) 100% 준수.
- **제안 서브 구성 (4개 파트)**:
  1. `usd/`: 공인 3D 물리 에셋 원본 — `props/`(관절형 `color_laser_mfp.usd`: `90°` 커버·`±5mm` 4색 토너 레일·하단 카세트·`Copy` 버튼 스프링 + 빈 박스 + 전자저울), `robots/`(`E0509 + RH-P12-RN + D455f/D405` 충돌 구체 내장), `scenes/`(5대 Zone 풀 워크셀).
  2. `twin_calibration/`: 실측 물리 동기화기 — `modules/data/`에서 넘어온 실측 중량·CoM·슬롯 마찰·버튼 반력 `YAML`을 `.usd` 관절 물리 속성에 자동 반영.
  3. `asset_manifest/`: **[플러그 A — 학습 공급용]** `modules/training/`(`Isaac Lab`)이 파이썬 코드 결합 없이 국소 접촉 부위 `.usd` 상대경로와 조인트/충돌 구체 이름을 읽어가는 표준 레지스트리(`usd_registry.yaml`).
  4. `isaacsim_twin/`: **[플러그 B — 가상 리허설용]** `Isaac Sim 6.2` 풀 워크셀 구동 및 실물 로봇/카메라 3종과 100% 동일한 가상 ROS 2 하드웨어 브릿지 + 100회 체이닝 충돌(`0건`) 감사기.


- ✅ **`[3/7]` `modules/simulation/` ~ `[7/7]` `modules/control_tower/` 및 루트 보조 폴더(`config/`, `artifacts/`, `deploy/orin_docker/`, `.ros2_src/`, `scripts/`, `tests/`) 전체 권장 구조안 작성 완료**:
  - 단독 상세 구조 문서로 분리 저장: [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](./02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md)
  - 다음 단계: 사용자가 해당 문서를 검토하며 항목별로 질의응답(`/grill-me`) 및 수정·보완 진행 예정.


---

## [상세 문서 검토 질의응답 & 보완 로그] (2026-12-26)

### Q1. `modules/common/`의 "핵심 제약: `torch`, `cv2`, `isaacsim`, `vllm`, `rclpy` 등 무거운 외부 패키지 `import` 절대 금지"는 그 라이브러리들을 우리 과제에서 안 쓴다는 뜻인가?
- **답변 및 명확화**:
  - **전혀 아님!** 과제에서 안 쓴다는 뜻이 아니라, **오직 7개 모듈이 다 같이 공유하는 바닥 폴더인 `modules/common/` 딱 한 곳 안에서만 섞어 넣지 않는다**는 뜻임.
  - 해당 라이브러리들은 각자의 **전담 모듈 안에서 100% 주력으로 사용**함:
    - `torch` ➔ `modules/training/`
    - `cv2`, `pyrealsense2` ➔ `modules/data/`, `modules/robot_runtime/`
    - `isaacsim`, `isaaclab` ➔ `modules/simulation/`, `modules/training/residual_rl/`
    - `vllm` ➔ `modules/vllm_service/`
    - `rclpy`, `dsr_msgs2` ➔ `modules/robot_runtime/`, `modules/control_tower/` (및 `data/collectors/`)
  - **왜 `modules/common/` 한 곳에만 안 넣는가?**: 만약 `common` 파일 안에 `import isaacsim`이 한 줄이라도 들어 있으면, `Isaac Sim`이 설치되지 않은 `Jetson Orin`이나 팀원 노트북, 혹은 `vLLM` 가상환경에서 `common`의 좌표 변환 공식 하나만 불러 쓰려 해도 "`isaacsim`이 없다"며 에러(`ModuleNotFoundError`)가 터지기 때문임.
- **문서 보완 메모**: 팀원들이 읽을 때 오해하지 않도록 향후 정식 문서 반영 시 *"과제 전체 미사용이 아니라, `common/` 공용 폴더 내부에서만 특정 환경 전용 라이브러리를 배제하고 각 전담 모듈에서 사용한다"*로 표현을 명확히 다듬기로 함.


---

## [토론 주제 7] `modules/vllm_service/` 탑재용 로컬 VLM 모델 선정 비교 분석 (2026-12-26)

### 1. 최신 모델 출시 현황 팩트 체크 (`Qwen4` 존재 여부 및 2026 최신 라인업)
- **`Qwen4` 현황**: 아직 `Qwen4`는 출시되지 않았으며, 현재 Qwen 멀티모달 최신 세대는 **`Qwen3-VL` (`2B / 4B / 8B / 30B-A3B`)**과 하이브리드 네이티브 멀티모달인 **`Qwen3.5` (`4B / 9B` 등)**임.
- 이와 경쟁하는 최신 오픈웨이트 VLM 후보군으로는 **NVIDIA `Cosmos-Reason2` (`2B / 8B`, 로보틱스·Physical AI 특화 — 현재 본 `DGX Spark` 로컬 HuggingFace 캐시에도 `Cosmos-Reason2-2B`가 이미 다운로드되어 있음)**, **Google `Gemma 4` (`E2B / E4B`)**, **OpenGVLab `InternVL3.5` (`4B / 8B`)**가 있음.

### 2. JIKJI 과제 고유 선정 기준 4가지 (단순 리더보드 점수가 아닌 실전 기준!)
1. **`Task 3-C` 파란색 백라이트 전자저울 7-Segment LCD 숫자·소수점 OCR 정확도 (`≥ 98%`)**
2. **한국어 자연어 작업 지시 이해 및 `Guided JSON` 스키마 100% 준수 (`≥ 95%`)**
3. **`UNKNOWN_OBJECT` / `Task 4` 작업 구역 안전 예외 시각 판단 (`PROCEED / WAIT / STOP`)**
4. **양대 호스트(`DGX Spark` Blackwell & `Jetson AGX Orin 64GB` Ampere `SM 8.7`) `vLLM` 커널 호환성 및 `25.6GB`(`0.40` 캡) 내 고속 응답(`0.5 ~ 2.0초`)**:
   - **중요 하드웨어 제약 ① (`FP8` 주의)**: `Jetson AGX Orin`은 Ampere(`SM 8.7`)여서 `SM 8.9+` 전용 네이티브 `FP8` 가속 커널이 지원되지 않거나 에러/폴백이 발생함. 따라서 **`4-bit AWQ (W4A16)`** 또는 `4B` 모델의 **순정 `BF16/FP16`**을 써야 `DGX`와 `Orin` 양쪽에서 똑같이 고속 동작함!
   - **중요 하드웨어 제약 ② (`Qwen3.5` 커널 리스크)**: `Qwen3.5`는 `Gated DeltaNet` 선형 어텐션 하이브리드 구조를 채택해 `Triton Flash Linear Attention (FLA)` 커스텀 커널에 의존하므로, `Jetson Orin (SM 8.7)` 컨테이너 이식 시 커널 컴파일/레이아웃 호환성 이슈 리스크가 있음.

### 3. 4대 유력 최신 VLM 후보 비교 매트릭스

| 후보 모델 | 파라미터 / 권장 정밀도 (`25.6GB` 예산 내) | 강점 (JIKJI 임무 기준) | 약점 / 주의점 (`Jetson Orin` 이식 기준) | 추천 등급 |
| :--- | :--- | :--- | :--- | :---: |
| **① `Qwen/Qwen3-VL-8B-Instruct`**<br>*(+ 경량 형제 `Qwen3-VL-4B-Instruct`)* | • `8B`: **4-bit AWQ** (`~7~8GB`)<br>• `4B`: **순정 BF16/FP16** (`~8.5GB`, 양자화 손실 `0%`!) | • 기존 `Qwen2.5-VL-7B` 대비 공간 이해·OCR·JSON 추론 대폭 향상<br>• **오픈소스 최강의 숫자/디스플레이 OCR 및 한국어 명령 이해**<br>• 표준 Attention 구조로 **`DGX` & `Jetson Orin` 양쪽 `vLLM` 완벽 호환** | • `Thinking` 변종(`-Thinking`) 대신 단답 JSON이 빠른 **`-Instruct`** 버전 선택 필수 (`0.5~1.5초` 응답 유지) | **★ 1순위 주력 권장** |
| **② `nvidia/Cosmos-Reason2-8B`**<br>*(+ 로컬 캐시 보유 `Cosmos-Reason2-2B`)* | • `8B`: **4-bit AWQ** (`~7~8GB`)<br>• `2B`: **순정 BF16/FP16** (`~4.5GB`) | • `Qwen3-VL` 백본 위에 **NVIDIA가 직접 로보틱스·물리 공간·안전 이상 감지·OCR로 특화 학습**한 Physical AI 모델<br>• **Jetson AI Lab & `DGX Spark` 공식 최적화** (현재 본 장비에도 `2B` 설치됨) | • 긴 물리 추론(CoT) 모드가 켜지면 지연시간(`>2.5s`)이 길어질 수 있어 짧은 추론/JSON 제한 설정 필요<br>• 한국어 발화 및 파란색 LCD OCR은 `Qwen3-VL` 순정과 A/B 대조 필요 | **★ 공동 1순위 / A/B 비교 후보** |
| **③ `Qwen/Qwen3.5-9B` / `4B`** | • `9B`: 4-bit (`~8GB`)<br>• `4B`: BF16 (`~8.5GB`) | • 가장 최신 세대 네이티브 얼리퓨전 멀티모달 구조 | • `Gated DeltaNet` 하이브리드 커널(`Triton FLA`) 의존으로 **`Jetson Orin (SM 8.7)` 이식 시 커널 트러블 리스크** 존재 (`vLLM >= 0.17` 필수) | 2순위 (실험 후보) |
| **④ `google/gemma-4-E4B-it`** | • `E4B`: 순정 BF16 (`~9GB`) | • KV 캐시 메모리 효율 우수, 깔끔한 JSON Function Calling 및 다국어 | • 고정 시각 토큰 압축 특성상 반사광 낀 작은 7-Segment LCD 소수점 OCR에서는 동적 고해상도 타일링의 `Qwen3-VL`이 우세 | 3순위 |

### 4. 실전 권장 운용안
- 기존 문서(`전략 04`)에 적힌 구형 `Qwen2.5-VL-7B` 대신 **1세대 업그레이드된 `Qwen3-VL-8B-Instruct (AWQ 4-bit)` (또는 무양자화 `Qwen3-VL-4B-Instruct FP16`)를 기본 주력 타겟**으로 잡고,
- `modules/vllm_service/`에서 설정(`model_id`) 한 줄만 바꾸면 모델을 갈아끼울 수 있으므로, **`nvidia/Cosmos-Reason2-8B (및 로컬 보유 2B)`**와 우리 자체 벤치마크(`benchmarks/eval_ab_shadow.py`: 한국어 명령 + 파란색 저울 LCD 60건 + `Zone H` 예외 사진)로 1시간 A/B 테스트를 돌려 승자를 최종 동결하는 전략이 가장 안전하고 강력함.


---

### Q2. "Gemini로 코딩을 하는데, 파인튜닝하기 가장 쉬운 모델은 `Gemma`인가, 아니면 `Qwen`인가?" (VLM 파인튜닝 난이도 & `Orin` 배포 실전 비교)

- **1. 솔직한 팩트 체크 ("Gemini 코딩 어시스턴트 기준 파인튜닝 코드 작성 난이도")**:
  - 로컬 오픈소스 VLM 파인튜닝은 모델 제조사 전용 툴이 아니라 **표준 오픈소스 생태계(`HuggingFace TRL + PEFT`, `LLaMA-Factory`, `Unsloth`)**로 수행하므로, Gemini로 코딩할 때 `Qwen3-VL`과 `Gemma 4` 둘 다 코드 작성은 동일하게 쉬움.
  - 오히려 **멀티모달(이미지 + JSON) Vision LoRA 파인튜닝 ➔ `vLLM` 서빙 파이프라인의 성숙도와 에러 없는 안정성은 `Qwen3-VL`이 `Gemma 3/4`보다 한발 앞서 있음**:
    1) **`vLLM` 멀티모달 LoRA 및 재양자화 호환성**: `Qwen3-VL`은 `vLLM`에서 언어+비전 커넥터 LoRA(`--enable-tower-connector-lora`) 및 정적 병합, AWQ 양자화 레시피가 오픈소스 표준 1위로 검증되어 있음. 반면 `Gemma` 계열은 `vLLM` 동적 비전 LoRA 매핑 제약이 더 까다롭고 4-bit 양자화 시 정밀도 민감도가 높음.
    2) **다운로드 편의성**: `Qwen3-VL`(`Apache 2.0`)은 HuggingFace 게이트 승인 토큰(`HF_TOKEN`) 없이도 `DGX`·`Orin` 어디서나 즉시 다운로드 가능함.
- **2. 파인튜닝까지 염두에 둘 때의 ★ 최고 실전 꿀팁 — "`8B 4-bit 양자화` 대신 `4B 순정 FP16/BF16`으로 파인튜닝 ➔ 무양자화 직결 배포!"**:
  - `8B` 모델을 파인튜닝하면 `Orin`에 올리기 위해 **[파인튜닝 ➔ 가중치 병합 ➔ 4-bit AWQ 재양자화 캘리브레이션]** 3단계를 거쳐야 하며 재양자화 과정에서 커널/정밀도 이슈가 생길 수 있음.
  - 반면 **`4B`급 모델(`Qwen/Qwen3-VL-4B-Instruct` 또는 `google/gemma-4-E4B-it`)**은 양자화를 전혀 하지 않은 **순정 `FP16/BF16` 전체 용량이 `~8.8GB`(+ KV 캐시 포함 총 `< 12GB`)**에 불과해 `Jetson Orin`의 `25.6GB`(`0.40` 캡) 예산 안에 절반 이하로 거뜬히 들어감!
  - 즉, `DGX Spark (128GB)`에서 표준 `HuggingFace TRL + PEFT`로 `15~20분` 만에 `LoRA` 파인튜닝 ➔ `merge_and_unload()` 병합 ➔ **양자화 과정 0단계 생략하고 순정 `FP16` 폴더 그대로 `DGX`와 `Orin` `vLLM`에 올리면 커널 에러 `0%`, 소수점 OCR 열화 `0%`로 끝남!**
- **3. 파인튜닝 추천 순위 결론**:
  - **1순위 (파인튜닝 난이도 최하 + OCR 성능 최상)**: **`Qwen/Qwen3-VL-4B-Instruct` (순정 `BF16/FP16` LoRA ➔ 무양자화 병합 배포)** *(제로샷으로 먼저 쓸 때는 `Qwen3-VL-8B-Instruct AWQ`와 비교 가능)*
  - **2순위 (깔끔한 대안)**: **`google/gemma-4-E4B-it` (순정 `BF16/FP16` LoRA ➔ 무양자화 병합 배포)**
  - *(아키텍처 연계)* 향후 필요 시 `modules/training/` 안에 선택적 VLM 파인튜닝 폴더(`vlm_lora/`)를 두면 기존 7대 직교 구조(`Data ➔ Training ➔ artifacts/models/ ➔ vllm_service`) 안에서 깔끔하게 수용됨.


- ✅ **`vLLM` 모델 라인업(초반 1시간 A/B 대결 동결) 및 파인튜닝 전략 최종 확정**:
  - **기본 주력 기준선**: **`Qwen3-VL-8B-Instruct (4-bit AWQ)` / `Qwen3-VL-4B-Instruct (순정 FP16)`**로 한 세대 업그레이드하고, 초반 `modules/vllm_service/benchmarks/` 채점기에서 NVIDIA 로보틱스 특화 모델인 **`nvidia/Cosmos-Reason2 (8B / 현재 DGX에 깔린 2B)`**와 실제 파란색 전자저울 LCD 사진 + 한국어 명령으로 **1시간 A/B 대결**을 시켜 고득점 모델을 최종 동결하기로 확정함.
  - **파인튜닝 전략(`Qwen3-VL` 백본 공통)**: 세부 파인튜닝 설계(2단계 진입 게이트, 3종 도메인 통합 멀티모달 데이터셋 구성 비율, ViT 동결 + Projector/LLM `BF16` LoRA 레시피, 무양자화 정적 병합 및 `DGX`/`Orin` 공통 `vLLM` 서빙 규약)를 **`docs/02_전략문서/V1.0/04_LLM_상위관제_전략_V1.0.md` 제9.3절**에 신설하고, **`docs/00_폴더구조_및_코드아키텍처/V1.0/02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md` (`modules/training/vlm_lora/`, `benchmarks/eval_ab_shadow.py`)**와 동기화하여 Google Drive에 업데이트함.


---

## [토론 주제 8] Google Drive `05 ~ 08` 폴더명 및 `Data Pool` 하위 구조 재정리 논의 (2026-12-26)

### 1. 현재 Google Drive `05 ~ 08` 상태 점검 결과
- Drive 조회 결과 현재 `05_데이터셋_및_물리실측`, `06_모델가중치_및_3D시뮬에셋`, `07_코드쉐어_및_릴리스패키지`, `08_실기검증_로그_및_부검리포트` 4개 폴더 모두 **내부 파일 `0개`(완전 빈 폴더)** 상태이며, `01_PRD`~`04_공통에셋` 문서 어디에서도 구 폴더명을 하드링크하고 있지 않음을 확인함 ➔ **지금이 새 7대 모듈 아키텍처에 맞춰 가장 깔끔하게 재정비할 최적 타이밍임.**
- **기존 명칭의 3가지 개선 필요점**:
  1. `05_데이터셋_및_물리실측`이라는 이름만으로는 우리가 합의한 **'로봇 위치 · `50Hz` 움직임 로그 · 로봇 움직임 코드(`.py`)'**를 어디에 올려야 할지 모호하여 `05`, `07(코드쉐어)`, `08(실기검증 로그)` 세 곳으로 분산될 우려가 있음.
  2. `06_모델가중치_및_3D시뮬에셋`에 `DGX` 시뮬 전용인 대용량 `.usd` 에셋과 `Orin` 실기 보드에 배포해야 할 학습 완료 모델(`.onnx`, `Qwen3-VL`, `rules_frozen.md`)이 한데 섞여 있음.
  3. 문서 동기화 스크립트(`tools/sync_gdrive_docs.py`)가 `00 ~ 04`(문서 구역)만 동기화하고 **`05 ~ 08`(대용량 데이터·에셋·쉐어 구역)은 자동으로 건너뛰도록** 경계를 명확히 박아두어야 추후 수십 GB 데이터가 `docs/` 폴더로 쏟아지는 사고를 막을 수 있음.

### 2. 최상위 `05 ~ 08` 폴더 재구성 2대 후보안 비교

| 폴더 번호 | **안 1: 기존 골격 개선형**<br>(실기 로그는 `08` 유지, `06` 내부에서 모델/USD 분리) | **안 2: 7대 모듈 & 배포 경계 직교형 (★ 추천)**<br>(모든 데이터·모션·주행로그는 `05` 통합, `시뮬 USD`와 `배포 모델` 완전 분리) |
| :---: | :--- | :--- |
| **`05`** | **`05_데이터풀_영상_로봇모션_실측`**<br>(비전 영상 + 저울/예외 + 로봇 위치/모션코드/시연로그 + 물리 실측) | **`05_데이터풀_영상_로봇모션_실측`**<br>(위 항목 전체 + **실기 실패 블랙박스 `rosbag2` 로그까지 재학습 원천 데이터로 단일 통합!**) |
| **`06`** | **`06_학습모델_및_시뮬USD`**<br>(내부를 `01_sim_usd` / `02_model_releases`로 분리) | **`06_시뮬레이션_디지털트윈_USD`**<br>(`modules/simulation/` 전용 3D `.usd` 에셋 — `DGX` 전용, `Orin` 다운로드 불필요) |
| **`07`** | **`07_코드쉐어_및_배포패키지`** *(기존 07 유지)*<br>(팀 코드 스냅샷 공유 & `Orin` 이식 패키지) | **`07_코드쉐어_및_배포패키지`** *(기존 07 위치 유지)*<br>(팀 전체 코드 스냅샷 공유 & `Orin` 컨테이너/릴리스 패키지) |
| **`08`** | **`08_실기검증_로그_및_부검리포트`**<br>(실기 실패 `rosbag2` + `Gate 1~3` 평가 리포트/영상) | **`08_학습모델_및_검증리포트`** *(또는 `06 시뮬` · `07 학습모델` · `08 코드쉐어`)*<br>(`Training` 출하 `.onnx` · `Qwen3-VL` · `rules_frozen.md` + 벤치마크/Gate 성적표) |

### 3. `05_데이터풀` 내부 하위 폴더 구조 2가지 방식 비교 (팀원 분업 편의성 관점)
- **방식 A (검수 단계 우선 — `01_raw_pool` / `02_curated_pool` 최상위 분리)**:
  - `01_raw_pool/` 아래에 `{01_vision_sweeps, 02_scale_and_safety, 03_robot_poses_and_motions, 04_physical_specs}` 배치 ➔ 검수 통과분만 `02_curated_pool/`로 이동.
  - *장점*: 학습/본 프로그램이 `02_curated_pool/`만 바라보므로 미검증 실험 모션 코드 유입 차단에 가장 엄격함.
- **방식 B (분업 도메인 우선 — `비전` / `로봇모션·코드` / `물리실측` 최상위 분리)**:
  - `01_비전영상_및_저울LCD/{raw, curated}` · `02_로봇위치_모션코드_및_주행로그/{raw, curated}` · `03_물리실측_및_캘리브레이션/`
  - *장점*: 비전 촬영 팀원과 로봇 티칭/모션 담당 팀원이 Drive 웹 화면에서 자기 작업 폴더를 한눈에 찾아 들어가기 가장 직관적임.


---

### [토론 주제 8-심화] 팀 R&R 분담(비전 담당 vs 로봇 모션 담당 분리)을 반영한 `05 ~ 08` 최적 추천안

- **핵심 추가 조건**: 팀 내에서 **'비전 분야 담당'**과 **'로봇 모션 분야 담당'**이 명확히 나뉘어 작업함.
- **아키텍처 추천 결론 — 「`Data Pool` 자체를 최상위에서 `05_비전_데이터풀`과 `06_로봇모션_데이터풀` 두 방으로 분리!」**:
  하나의 `05_데이터풀` 안에 두 팀을 합숙시키면 대용량 영상 파일과 로봇 모션 `.py`/시연 로그가 뒤섞이고 로컬 다운로드 용량도 낭비됨. 현재 `05~08` 4칸이 모두 비어 있으므로 아래와 같이 **팀 R&R 및 작업 흐름(`원재료[05 비전 · 06 모션] ➔ 코드공유[07] ➔ 완성 출하품[08]`) 순서로 배정**하는 안을 1순위로 강력 추천함:

  1. **`05_비전_데이터풀` (비전 · 저울 LCD · VLM 시각 데이터 담당 전담 방)**
     - `01_raw_촬영원본_MCAP/`: 가짜 손목/로봇 다각도 스윕 `.mcap`, 파란색 전자저울 LCD 버스트, `Zone H` 안전/예외 원본
     - `02_curated_정제학습셋/`: 블러·중복 제거 프레임(`Train/Val/Test` 클립 분할), `YOLO` 교사증류+키포인트 병합셋, `Qwen3-VL` 저울 OCR/예외 평가 및 SFT 셋
     - `03_카메라_광학_캘리브레이션/`: 카메라 내부 파라미터, 노출/WB 고정 프로파일, `Hand-Eye` 보드 촬영본
  2. **`06_로봇모션_데이터풀` (로봇 위치 · 움직임 코드 `.py` · `50Hz` 시연 · 실기 주행로그 담당 전담 방)**
     - `01_raw_티칭위치_모션코드_시연로그/`: `[관찰/Anchor 위치 YAML + 실험/시작동작 모션 .py 코드 + 50Hz 접촉 시연 .mcap/.parquet]` 세트 자유 업로드
     - `02_curated_승인모션_및_학습시연셋/`: 오차·무마커 검수 통과 **공인 기준 위치 & 확정 고정 시작동작**, 무오염 `LeRobotDataset`, 물리·중량·저항력 실측 `YAML`
     - `03_실기주행_및_실패부검_로그/`: 실기 테스트 블랙박스 `rosbag2` 주행/실패 로그 (부검 및 핀포인트 `DAgger` 재학습 직결)
  3. **`07_코드쉐어_및_배포패키지` (기존 `07` 쉐어 위치 그대로 유지 — 전체 통합 코드 공유 방)**
     - `01_team6_JIKJI_코드스냅샷/` (팀 공유용 프로젝트 스냅샷)
     - `02_orin_이식배포_번들/` (`Jetson AGX Orin` 오프라인 컨테이너/실행 배포 패키지)
  4. **`08_학습모델_시뮬USD_및_성과리포트` (완성 산출물 출하 & 공식 평가 창고 — 내부 3칸 분리)**
     - `01_배포용_학습모델_및_동결규칙/`: `YOLO.onnx` + 7대 `subskill_*.onnx`(`+skill_spec`) + `Qwen3-VL` 병합 모델 + `rules_frozen.md` *(★ `Jetson Orin` 실기 보드는 딱 이 폴더 하나만 내려받으면 모델 세팅 끝!)*
     - `02_시뮬레이션_디지털트윈_USD/`: 관절형 `color_laser_mfp.usd` + 가상 `E0509` 충돌구체 `.usd` *(`DGX` 시뮬/강화학습 전용)*
     - `03_Gate평가_및_벤치마크_리포트/`: `Gate 1~3` 20회 반복 KPI 성적표, `vLLM` 1시간 A/B 결과표, 최종 시연 영상

- **로컬 `modules/data/pool_sync`와의 1:1 매핑 실익**:
  - 비전 팀원은 `--pool vision`(`Drive 05`만 동기화), 로봇 모션 팀원은 `--pool motion`(`Drive 06`만 동기화)으로 **자기 담당 데이터만 빠르고 가볍게 `push / pull`** 가능해짐!


---

### [토론 주제 8-절충 완성안] 최상위는 `[안 2]`(05 데이터 일원화 · 06 시뮬USD · 07 코드쉐어 · 08 학습모델 분리) + `05` 내부를 `비전 / 로봇모션 / 공통실측`으로 분리!

- **사용자 제안 핵심 결합**:
  - 최상위 큰 구조는 **`[안 2]`**(`05` 데이터 통합 대문 + `06` 시뮬 USD + `07` 코드 쉐어 + `08` 배포 모델·리포트 완전 분리)를 채택하고,
  - **`05` 하위 구조**를 팀 R&R에 맞춰 **`01_비전_데이터` vs `02_로봇모션_및_주행로그` (+ `03_공통_물리실측_및_HandEye`)**로 분리하는 방안 검토.
- **아키텍처 평가 — "양쪽 장점만 결합한 최상의 직교 구조 (10/10)"**:
  1. **최상위 `05 ~ 08`에서 이질적인 자산 합숙 `0%`**: 아까 `05 비전 / 06 모션`으로 최상위를 나누면 `08`에 `학습모델`과 `시뮬 USD`를 다시 합쳐야 했으나, 사용자 결합안에서는 **`05(데이터)` · `06(시뮬 USD)` · `07(코드쉐어)` · `08(학습모델 & 성적표)`** 4개가 우리 코드 아키텍처 모듈(`1. Data` / `2. Simulation` / `Repo` / `3. Training 출하물`)과 **1:1로 완벽히 일치**함!
  2. **팀 분업 독립성 100% 유지**: `05` 대문 바로 아래가 `01_비전_데이터/`와 `02_로봇모션_및_주행로그/`로 갈라져 각 내부에 `raw / curated` 안전 칸막이를 가지므로, 비전 팀원과 로봇 모션 팀원이 서로 간섭 없이 작업하고 로컬 `pull`도 `--pool vision` / `--pool motion`으로 따로 받을 수 있음.
  3. **양 팀 접점 깔끔 해결**: 두 팀과 시뮬팀이 공통 참조하는 `Hand-Eye` 최종 변환행렬과 중량/치수 실측 `YAML`만 `05 / 03_공통_물리실측_및_HandEye/`에 두면 경계 모호성까지 `0%`가 됨.


- **💡 명칭 정밀 보완 (`"비전"` ➔ `"객체인식"` 채택)**:
  - 막연히 `비전_데이터`라고 부르면 로봇 접촉 시연(`50Hz`) 때 함께 찍히는 `D405` 카메라 영상까지 `01`에 넣어야 할지 혼선이 생김.
  - 반면 우리 전략문서 명칭(`01_객체인식_비전_전략` vs `02_로봇동작_...`·`03_소형두뇌_...`)과 일치하게 **`객체인식`**으로 명명하면:
    - **`05_데이터풀_객체인식_로봇모션/`**
      - **`01_객체인식_및_저울OCR/`** (`[전략 01 파트 A]` 사물·키포인트·상태 인식 및 저울 LCD/예외 VLM 학습용 촬영 데이터 전담)
      - **`02_로봇모션_및_주행로그/`** (`[전략 02·03]` 로봇 위치 YAML + 모션 `.py` 코드 + `D405`가 함께 녹화된 `50Hz` 접촉 시연 + 실기 주행/실패 로그 전담)
      - **`03_공통_물리실측_및_HandEye/`**
    로 **'카메라 종류'가 아니라 '데이터의 목적과 담당 파트(`파트 A 객체인식` vs `파트 B/학습 로봇모션`)' 기준으로 경계가 100% 명확**해짐!


- ✅ **Google Drive `05 ~ 08` 폴더 구조 및 하위 트리 최종 확정 & 반영 완료**:
  - `05_데이터풀_객체인식_로봇모션/{01_객체인식_및_저울OCR, 02_로봇모션_및_주행로그, 03_공통_물리실측_및_HandEye}`
  - `06_시뮬레이션_디지털트윈_USD/{01_props_복합기_및_워크셀, 02_robots_E0509_충돌구체, 03_scenes_5대Zone_통합세트장}`
  - `07_코드쉐어_및_릴리스패키지/{01_team6_JIKJI_코드스냅샷, 02_orin_컨테이너_배포번들}`
  - `08_학습모델_동결규칙_및_검증리포트/{01_배포용_모델릴리스_ONNX_VLM, 02_Gate평가_및_벤치마크_리포트}`
  - `tools/sync_gdrive_docs.py`에 `05_ ~ 08_` 대용량 폴더 자동 제외 가드를 추가하고, `02`, `03`, `04` 아키텍처 문서 및 `전략문서 05` 제6.1절에 동기화 업로드 완료함.


---

## [토론 주제 9] 데이터 무결성(Data Integrity) 및 QC 게이트의 점진적 적용 원칙 확정 (2026-12-26)

- **배경 및 현실적 문제의식**:
  - 개발 초기 단계에는 확보된 데이터 수량이 많지 않은데, 처음부터 스키마·해시·블러·마커 검수 등 데이터 무결성 규칙을 엄격한 하드 차단(`Hard Block / Reject`)으로 걸어버리면 파이프라인 진행 자체가 막혀 개발 속도가 저하됨.
- **확정 운영 원칙 (`Permissive First ➔ Strict Later by User Agreement`)**:
  1. **초기 개발 단계 (`qc_mode="permissive"` / `strict=False` 기본값 강제)**:
     - 모든 데이터 로더, 매니페스트 파서, `qc_gates`는 에러나 데이터 강제 탈락 없이 **참고용 경고(`WARN`)만 출력하고 통과**시켜 소량·원시(`raw`) 데이터로도 즉시 학습과 동작 확인이 돌아가도록 보장함.
  2. **성숙 단계 (`qc_mode="strict"` 전환 조건)**:
     - 데이터가 충분히 축적되고 전반적인 시스템 수준이 올라왔을 때, 코드/AI가 임의로 전환하지 않고 **반드시 사용자와 협의하여 합의된 시점과 항목부터 엄격한 무결성 검증을 적용**함.
- **반영 위치**: `AGENTS.md`(6번 불변 수칙 신설), `02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`(`common/contracts`, `modules/data`), `05_데이터_취득_및_구축_전략_V1.0.md`(제6.3절 상단 중요 원칙 박스) 및 Google Drive 동기화 반영.


---

## [토론 주제 10] 로컬 데이터 다운로드 및 학습 실행 폴더 위치 설계 (`DGX Spark` 디스크 실측 반영) (2026-12-26)

### 1. 현재 로컬 디스크 및 폴더 실측 현황
1. **현재 `team6_JIKJI/` 실제 폴더 상태**: 아직 아키텍처 설계 검토 단계이므로 물리 폴더는 초기 임시 구조 상태이며, **로컬 데이터 다운로드·학습용 폴더는 아직 실제 디스크에 생성되지 않음** (설계 문서 `02_..._V1.0.md`에만 `artifacts/data_pool/` 논리 경로가 정의된 상태).
2. **`DGX Spark` 로컬 스토리지 실측 (`df -h` 및 권한 점검)**:
   - `/` (`/home/epod` 포함) 단일 초고속 NVMe SSD(`3.7 TB`)에 현재 **`2.7 TB` 여유 공간** 확보됨.
   - **중요 발견**: 기존 `전략 05` 문서 예시에 적혀 있던 `/raid` 폴더는 `root:root`(`755`) 권한이라 일반 사용자 계정(`epod`)에서 쓰기가 불가능함! 반면 사용자 홈 아래 **`/home/epod/datasets/` (`~/datasets/`)**가 이미 존재하고 `2.7 TB` 고속 NVMe를 그대로 사용할 수 있음.

### 2. 로컬 데이터 폴더 위치 3가지 후보 비교 및 추천안

| 후보 | 실제 데이터 저장 위치 | 장점 | 단점 / 리스크 |
| :--- | :--- | :--- | :--- |
| **후보 1: 프로젝트 내부 직접 저장** | `~/ros2_ws/projects/team6_JIKJI/artifacts/data_pool/` | • 프로젝트 폴더 안에서 바로 보임 | • **치명적 단점**: `team6_JIKJI`를 압축해 `07_코드쉐어`에 올리거나 `Jetson Orin`에 폴더 복사할 때 수십 GB 학습 데이터가 통째로 딸려 들어감 |
| **후보 2: 프로젝트 외부 완전 분리** | `~/datasets/team6_JIKJI/` | • 코드 폴더가 항상 수십 MB로 가볍고 안전함 | • IDE에서 코드 폴더와 데이터 폴더 두 곳을 따로 열어야 함 |
| **★ 후보 3: 외부 실제 저장 + 내부 심볼릭 링크 (추천)** | 실제 파일: **`~/datasets/team6_JIKJI/`**<br>내부 통로: `team6_JIKJI/artifacts/data_pool -> ~/datasets/team6_JIKJI` | • **양쪽 장점 100% 결합**: 코드는 가볍게 유지(복사/압축 시 데이터 미포함) + IDE에서는 바로 옆 폴더처럼 접근 + 용량 부족 PC는 `JIKJI_DATA_ROOT`로 외장 SSD 지정 가능 | • `setup_env.sh`가 최초 1회 폴더 생성 및 링크 자동 연결 수행 |

### 3. 추천 내부 2단 구조 ("내려받는 곳"과 "학습 코드가 읽는 곳" 분리)
`~/datasets/team6_JIKJI/` 내부를 아래 두 방으로 나누면 다운로드 캐시와 고속 학습용 데이터가 섞이지 않음:
1. **`01_drive_cache/`** (`Drive 05_데이터풀` 미러 캐시): Google Drive `05_데이터풀_객체인식_로봇모션`에서 내려받은 압축 번들/`.mcap` 원본 보관 (이미 받은 파일은 재다운로드 스킵).
2. **`02_training_ready/`** (로컬 NVMe 고속 학습 입력 전용): 압축을 풀거나 정제 변환이 끝난 `yolo_datasets/`, `lerobot_datasets/`, `vllm_sft_datasets/`가 놓여 `modules/training/`의 `DataLoader`가 네트워크 지연 `0ms`로 초고속 반복 로드하는 공간.


- ✅ **로컬 데이터 다운로드·학습 경로 문서 표준 단일화 완료** *(물리 폴더/코드 작업 미수행, 문서 및 Drive만 반영)*:
  - `02`, `03`, `04` 아키텍처 문서와 `전략문서 05`의 구 `/raid/datasets/jikji_v1/` 표기를 모두 **`~/datasets/team6_JIKJI/` (`$JIKJI_DATA_ROOT`, 내부 `01_drive_cache/` + `02_training_ready/`, 프로젝트 내부 `team6_JIKJI/artifacts/data_pool` 심볼릭 링크 연결)** 기준으로 통일하여 Google Drive 업데이트 완료.


---

## [토론 주제 11] `00_폴더구조_및_코드아키텍처/V1.0` 기준 전체 문서(`01_PRD` · `02_전략문서` · `03_레퍼런스` · `04_발표자료`) 정합성 및 충돌 전수 감사 (2026-12-26)

- **감사 기준선**: Google Drive `team6_real_project/00_폴더구조_및_코드아키텍처/V1.0` (`1et-nnAp11a3dyURDWp5Uobd5TySEGyCM`, 로컬 `docs/00_폴더구조_및_코드아키텍처/V1.0/`와 파일 100% 일치 확인 완료)
- **감사 범위**: `01_PRD/V1.0/`(1종), `02_전략문서/V1.0/`(5종 전수), `03_기술검토_및_레퍼런스/`(28종), `04_공통에셋_및_발표자료/`(노션·PPT 스크립트), `00_폴더구조_및_코드아키텍처/V1.0/`(내부 교차 점검)

### 1. [심각도 🔴] 아키텍처 · 실행 워크플로우 · 공유 계약 **직접 충돌** 항목 (6건 — 수정 필수)

| # | 충돌 주제 | `00_아키텍처/V1.0` 확정 기준 | 타 문서 내 현재 충돌 내용 및 위치 |
| :---: | :--- | :--- | :--- |
| **A-1** | **`DGX Spark` vs `Jetson Orin` 하드웨어 역할 이분법 충돌** | `host × mode` 분리: **`DGX Spark`에서도 가상(`mode=sim`)뿐 아니라 실물 로봇·카메라·저울 직결 `Sim-to-Real`(`mode=real` + `DGX 로컬 vLLM`, Step 2) 및 분업 데이터 수집**을 먼저 완수한 후 `Orin`(Step 3)으로 이식함 | • `01_PRD` (`L11`, `L83~84`, `L200~227`), `전략 01`(`L13`), `전략 02`(`L79`), `전략 03`(`L11`): `DGX Spark = 오프라인 학습·시뮬 전용`, `Jetson Orin = 유일한 실기·vLLM 런타임`으로 이분법 표기<br>• `전략 05` (`L9`, `L318`): 현장 데이터 수집을 `Jetson Orin` 내장 SSD(`/data/jikji_raw_staging/`) 전용으로 기술 (`DGX`/분업 PC 직접 수집 및 `~/datasets/team6_JIKJI/` 체계와 충돌) |
| **A-2** | **`Control Tower` ↔ `vLLM Service` 분리 및 `ROS 2 ↔ HTTP` 경계 충돌** | `vllm_service`는 **`ROS 2` 비의존 순수 HTTP(`:8000`) 추론 서버**이고, `control_tower`가 유일한 `ROS 2 ↔ HTTP` 허브(웹 UI + 오케스트레이터 + 토너 무게 DB + `vLLM OFF` 시 원클릭 정상 작동)임 | • `01_PRD` (`L198~227` 구조도): `Control Tower` 계층 없이 `UI ↔ 로컬 vLLM`, `파트 A 비전 → 로컬 vLLM` 직접 연결로 도시됨<br>• `전략 04` (`L401~418` 구조도, `L468` 표): `Tier 2 FSM → Tier 1 vLLM`이 ROS 2 Service(`/jikji/tier1/exception_advisory`)로 직결되고 `vLLM`이 직접 SQLite DB에 적재하는 것으로 기술됨 |
| **A-3** | **모델 배포 포맷 충돌 (`*.trt` 직접 이식 vs `*.onnx` 출하)** | `.trt` 엔진은 GPU 아키텍처(`DGX` Blackwell vs `Orin` Ampere `SM 8.7`) 간 호환 불가 → `Training`은 플랫폼 중립 **`*.onnx + skill_spec.json`**만 출하(Drive `08`)하고 각 호스트가 로컬 `trt_cache/<host>/*.trt`로 자동 컴파일함 | • `01_PRD` (`L224` 구조도): `DGX Spark`에서 `Orin`으로 `"7대 소형 두뇌 *.trt 배포"`로 표기<br>• `전략 02` (`L103`, `L163`) & `전략 03` (`L48`, `L458`): 학습 트랙 출하·클라우드 동결 산출물을 `subskill_*.trt`로 기술 (`*.onnx + skill_spec.json` 출하 → 호스트별 로컬 `.trt` 빌드로 정정 필요) |
| **A-4** | **초기 데이터 무결성 정책 충돌 (`엄격 차단` vs `Permissive First`)** | 초기 개발(`qc_mode="permissive"`, `strict=False`)에서는 데이터 부족으로 진행이 막히지 않도록 **하드 탈락/차단을 금지(`WARN`만 출력, `raw` 직결 허용)**하고, 성숙기에 사용자 협의 후 `strict`로 전환함 | • `전략 03` (`L227~231` 제3.2절 `CAUTION`, `L503` 체크리스트): *"3대 오염 차단 규약을 거치지 않은 원시 `rosbag2`나 압축 로그를 `LeRobot ACT` 학습에 직접 투입하는 것을 엄격히 금지"*로 하드 차단만 명시되어 초기 브링업 정책과 충돌 |
| **A-5** | **`Bare-Metal Native` vs 컨테이너 전용 및 루트 경로(`/var/lib`, `/data`) 하드코딩** | 평소 개발(`DGX`/팀원 PC)은 Docker 없이 Bare-Metal(`.venv` + 호스트 ROS 2) 구동, `Orin` 이식 시에만 `deploy/orin_docker/` 패키징, 모든 경로는 일반 계정 쓰기 가능한 `artifacts/` 및 `~/datasets/team6_JIKJI/` 사용 | • `전략 01` (`L263`): 로컬 `vLLM`을 `"JetPack 6.2+ 전용 컨테이너"`로만 한정<br>• `전략 04` (`L545`): 토너 무게 SQLite DB 경로를 `root` 권한 경로인 **`/var/lib/jikji/toner_history.db`**로 하드코딩<br>• `전략 05` (`L318`): 수집 버퍼를 **`/data/jikji_raw_staging/`**으로 표기 |
| **A-6** | **하위 전략문서 간 공유 계약(`common/contracts` · `jikji_interfaces`) 4종 내부 불일치** | `modules/common/contracts/` 및 `jikji_interfaces`에서 전 모듈이 **단 하나의 스키마·토픽·상수**를 공유해야 함 | 1) **ROS 2 메시지 패키지 & `Task 4` 확인 토픽명**: `아키텍처 02`/`전략 04`는 `jikji_interfaces` + `/jikji/mission_control/operator_confirm` ↔ `전략 01`은 `jikji_perception_msgs`, `전략 02`는 `/mission_control/cassette_refill_confirm`<br>2) **토너 무게 DB 스키마·임계치**: `전략 01`(`REINSERT_OK` `>20%` / `LOW_TONER_ALERT` `10~20%` / `REPLACE_RECOMMENDED` `<10%`) ↔ `전략 04`·`아키텍처 02`(`reinsert_to_slot` `≥15%` / `alert_replacement_needed` `<15%`)<br>3) **`Task 4` `CLEAR` 디바운싱 시간**: `전략 01·02·05`(`≥ 2.0초`) ↔ `전략 04`·`OSS_12`(`≥ 1.0초`)<br>4) **소형 두뇌 파일명**: `전략 02`(`1A_paper_grasp`, `1C_box_stack`, `4B_cassette_insert`) ↔ `전략 03`(`1A_paper_pinch`, `1C_box_zstack`, `4B_cassette_dock`) |

### 2. [심각도 🟡] Drive 폴더 체계(`00~08`) · 코드 경로 · `vLLM` 모델명 구버전 표기 (4건 — 동기화 권장)

1. **Google Drive 거버넌스 도식의 `"클라우드 4대 폴더"` 및 `"4대 전략문서"` 구버전 표기**:
   - `01_PRD` (`L6`, `L29~60` 0절 전체, `L194`, `L274`) 및 `전략 01~04` 각 0절 도식에 신규 확정된 **`00_폴더구조_및_코드아키텍처/V1.0`**와 **`05_데이터풀_객체인식_로봇모션` ~ `08_학습모델_동결규칙_및_검증리포트`**가 누락되어 있고, 본문에 `"4대 전략문서"`(`전략 05` 신설 전 표현)가 남아 있음.
2. **로컬 `vLLM` 모델 라인업 구버전 표기 잔존**:
   - `전략 04` 제9.2~9.3절은 `Qwen3-VL-8B-AWQ / 4B-FP16` vs `Cosmos-Reason2 (8B/2B)` 1시간 A/B 대결 기준으로 갱신되었으나, 같은 `전략 04`의 제7.1절(`L404`, `L432`, `L446`, `L828`)과 `전략 01`(`L106`, `L263`), `전략 03`(`L415`)에는 아직 `"4-bit Qwen-VL 7B급"` 표기가 남아 있음.
3. **전략문서 예시 설정/USD 경로와 `아키텍처 02` 마스터 트리 간 경로 차이**:
   - `전략 02·03·04·05` 내 코드 블록 주석의 `config/isaac_lab/...`, `config/orin_runtime/...`, `assets/color_laser_mfp.usd`, `knowledge/<task_id>/rules_frozen.md` → `아키텍처 02`의 `modules/{simulation,training,robot_runtime}/...`, `config/{hosts,modes}/...`, `artifacts/models/releases/rules_frozen.md` 체계로 매핑 업데이트 권장.
4. **기준 폴더(`00_폴더구조_및_코드아키텍처/V1.0/`) 자체 내부의 미세 구 표기 4곳**:
   - `아키텍처 01` `L67` 표의 `1. Data = DGX 전용` 문구(`DGX 및 분업 수집 PC`로 보완), `아키텍처 02` `L84` 주석 `00_ ~ 07_` 오타(`00_ ~ 04_`), `아키텍처 03` `L20/40/50`의 구 경로(`assets/usd/`, `policies/`, `scene_layout.yaml`), `decisions/` 템플릿·`ADR_001`의 초기 폴더명(`jikji_core`, `ros2_pkgs` → `modules/`, `.ros2_src` 승계 주석).

### 3. [심각도 🟢] 참고 레퍼런스(`03_`) 및 대외 발표자료(`04_`) 괴리 현황 (2건 — 추후 선택 현행화)

1. **`03_기술검토_및_레퍼런스/`**: `Ref_09`는 `Isaac Sim 6.2`(`isaacsim.*`) 신규 API와 100% 정합(`omni.isaac.*` 충돌 0건). 다만 `Ref_11` 및 `OSS_10, 11` 예시는 `Qwen2.5-VL-7B-Instruct-AWQ`·Docker 전용·`/var/lib/jikji` 기준으로 작성되어 있고 `OSS_05, 06` 예시는 `/opt/jikji` 경로를 사용함 (참고 가이드이므로 필요 시 추후 보완).
2. **`04_공통에셋_및_발표자료/` (`JIKJI_노션_페이지_본문.md`, `PPT_제작스크립트/*.py`)**: `V1.0` 이전 초기 기획안(`Ver_initial`: `두산 팔 + 쏘암 101` 2팔 Core, 평판 스캐너·직접 급지 Core, `Qwen2.5-VL` `--gpu-memory-utilization 0.45`) 상태 그대로 남아 있음 (최종 설계 동결 또는 대외 발표 자료 제작 시점에 일괄 갱신 권장).

### 4. 정합성 일괄 반영 및 Google Drive 동기화 완료 기록 (`V1.0` 유지 · 2026-12-26)
- **반영 범위 (`V1.0` 유지, `03_레퍼런스`·`04_발표자료` 제외 본체 헌법 12종 전수 반영)**:
  1. **`00_폴더구조_및_코드아키텍처/V1.0/`**: `01`, `02`, `03` 및 `decisions/{00_ADR_목차_..., ADR_001_...}` 내부 잔존 구 경로·호스트 표기 4곳 정비 완료.
  2. **`01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md`**: 클라우드 `00~08` 전체 폴더 위임 체계, `DGX(Sim/Real 1차 실기)` ➔ `Orin(Real 최종 엣지)` 양대 호스트 구조, `Control Tower(ROS 2 허브)` ↔ `vLLM Service(순수 HTTP · Qwen3-VL / Cosmos-Reason2)` 분리, 플랫폼 중립 `*.onnx` 출하 규약 반영.
  3. **`02_전략문서/V1.0/01 ~ 05`**:
     - 양대 호스트(`DGX` & `Orin`) 동일 런타임 구동 및 `Bare-Metal Native / Orin Docker` 반영, 루트 권한 하드코딩 경로(`/var/lib/jikji/...`, `/data/jikji_raw_staging/`) 전면 제거(`$JIKJI_ARTIFACTS_DIR/toner_db/`, `~/datasets/team6_JIKJI/`로 통일).
     - `전략 03` 제3.2절 오염 차단 규약에 초기 개발 `Permissive First`(`warn_only`) ➔ 성숙기 사용자 협의 후 `strict` 전환 단서 명시.
     - **`common/contracts` 공유 계약 4종 전 문서 단일화 확정**:
       - ROS 2 메시지 패키지 & 확인 토픽: **`jikji_interfaces`** + **`/jikji/mission_control/operator_confirm`**
       - `Task 3-C` 토너 DB 판정 열거값: **`REINSERT_OK` (`≥20%`) / `LOW_TONER_ALERT` (`15~20%`) / `REPLACE_RECOMMENDED` (`<15%`)** 및 `vision_ocr_weight_g`, `workcell_zone`
       - `Task 4` `Zone H` 이탈 디바운싱: **`연속 ≥ 2.0초` `CLEAR`**
       - 7대 접촉 소형 두뇌 명칭: **`subskill_1A_paper_pinch` · `1C_box_zstack` · `2A_adf_insert` · `2C_copy_click` · `3B_toner_extract` · `3D_toner_insert` · `4B_cassette_dock`** (`*.onnx` 출하 → 호스트별 로컬 `*.trt` 빌드)


---

## [토론 주제 12] 전 문서 로컬 `vLLM` 공식 표준 표기 `Qwen3-VL` 단일화 및 신규 출시 `Qwen4` 계열 Option 검토 편입 (2026-12-26)

- **사용자 결정 사항**:
  1. 전 문서(`00_아키텍처`, `01_PRD`, `02_전략문서 01~05`)의 로컬 `vLLM` 공식 표준 표기를 **`Qwen3-VL` (`Qwen3-VL-4B-Instruct` 순정 FP16 / `Qwen3-VL-8B-Instruct` 4-bit AWQ)**로 깔끔하게 단일화함.
  2. 최근 출시된 **`Qwen4` 계열**은 본 작업 일정에 영향을 주지 않도록 **시간 여유 시 테스트해 보는 선택 검토(`Option`) 항목**으로 명시함.
- **최신 `Qwen4` 출시 팩트 및 공학적 검토 메모 (`2026.12` 기준)**:
  - Alibaba에서 `2026년 12월 초` 첫 오픈웨이트(`Apache-2.0`) 네이티브 멀티모달 MoE 모델인 **`Qwen4-35B-A3B`**(`~35B` 본체 / 토큰당 `~3B` 활성, `vLLM` Day-Zero 지원)를 출시함.
  - 단, `Qwen4-35B-A3B`는 약 `20.5B` 규모의 `Per-Layer N-gram Embedding(PLE)` 테이블과 `Gated DeltaNet + Qwen Sparse Attention(QSA)` 하이브리드 레이어를 함께 포함하므로, `128GB` 메모리를 가진 `DGX Spark`에서는 실험 구동이 가능하지만 **`Jetson AGX Orin 64GB`의 `25.6GB`(`--gpu-memory-utilization 0.40`) 실시간 무간섭 예산 내 상주 및 Ampere(`SM 8.7`) 커널 호환성은 별도 검증이 필요**함.
  - 따라서 **Core 본 작업은 양대 호스트 검증이 끝난 `Qwen3-VL`로 흔들림 없이 직행**하고, `Gate 2` 완수 후 시간 여유 시(또는 `4B~8B`급 경량 `Qwen4` 모델 추가 공개 시) `modules/vllm_service/benchmarks/eval_ab_shadow.py`에서 `model_id`만 교체하여 비교 실험하는 `Option` 구조가 최적임.
- **반영 완료 문서**: `02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`, `JIKJI_6주_과제계획서_V1.0.md`, `01_객체인식_비전_전략_V1.0.md`, `03_모듈형_소형두뇌_학습_전략_V1.0.md`, `04_LLM_상위관제_전략_V1.0.md` 및 본 토론 기록 Google Drive 동기화 반영.


---

## [토론 주제 13] 로컬 7대 직교 모듈(`modules/ 1/7 ~ 7/7`) 디렉터리 구축 및 프로토타입 스켈레톤 코드 완주 (2026-12-27)

- **실행 범위 (`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md` 100% 일치 구현)**:
  1. **7대 직교 모듈 전체 구현 (`modules/`)**:
     - `[1/7] modules/common/`: 외부 무거운 프레임워크 비의존(`Python + numpy + PyYAML`) `math3d`(ZYZ/SE3/Ortho6D/`seam_delta_6d`/`Z_stack`), `workcell`(5대 Zone, 전면 3구역 Mutex, `D455f/D405` 충돌 구체), `contracts`(7대 소형 두뇌 규격, Tier 1 통합 스키마, `strict=False` 기본 `Permissive First` 데이터 매니페스트), `runtime_env`(`host × mode` 직교 해석기), `ros2_interfaces/jikji_interfaces`.
     - `[2/7] modules/data/`: 분업 수집기(`collectors/`), 로봇 모션 코드 실험실(`motion_lab/`), Google Drive `05_데이터풀` 4종 세트 패키저·동기화기(`pool_sync/`), 정제기(`processors/`), 비차단 기본 품질 진단기(`qc_gates/`).
     - `[3/7] modules/simulation/`: 공인 USD 폴더(`usd/{props,robots,scenes}`), 실물 실측 동기화기(`twin_calibration/`), 학습 공유 레지스트리(`asset_manifest/usd_registry.yaml`), `Isaac Sim 6.2` 전용 디지털 트윈 런처·브릿지(`isaacsim_twin/`).
     - `[4/7] modules/training/`: 비전 교사 증류·키포인트 병합(`fliplr=0.0` 강제)·학생 YOLO(`vision_distill/`), `LeRobot ACT` 모방학습(`imitation_act/`), `~/IsaacLab` Out-of-Tree editable 등록 잔차 RL 패키지(`residual_rl/jikji_isaaclab 1.0.0`), 오프라인 교사 LLM 코칭·동결기(`teacher_coach/`), `Qwen3-VL` 순정 BF16 LoRA ➔ 정적 FP16 병합(`vlm_lora/`), `< 1e-3` 수치 일치 ONNX 출하 관문(`exporter/`).
     - `[5/7] modules/robot_runtime/`: 비전 플러그인(`aruco_stub` ↔ `trt_student`) 및 3D `ANCHOR_RESET`, 12대 공인 기준 자세 배달기(`macro_motions/`), 호스트별 `.trt` 캐시 로더·`PaperEdgeAssist`·`50Hz` 실행기(`micro_skills/`), `HysteresisLatch` 7대 물리 Verifier·전면 3구역 Mutex·`Task 4` 이중 확인 하드웨어 게이트(`S0~S5`, 확인 직후 연속 `≥ 2.0s` `CLEAR` 리셋 검증), 3중 결정론적 하드웨어 안전 래퍼(`safety/`), `Sim/Real` 및 3모드 상위 포트(`standalone_cli` / `direct_vllm` / `control_tower_ros`), 단독 실행 `cli/`, ROS 2 패키지 2종(`jikji_runtime_ros`, `jikji_bringup`).
     - `[6/7] modules/vllm_service/`: `ROS 2` 비의존 순수 HTTP(`:8000`) 추론 게이트웨이, 양대 호스트 `0.40` 메모리 하드 캡 런처(`Qwen3-VL` 공식 표준 + `[Option] Qwen4` 교체 플래그), `rules_frozen.md` 단방향 Fail-Safe(`HUMAN_PRESENT` 해제 원천 차단), `Zone L` 전자저울 5~7프레임 다수결 보팅 OCR, A/B 벤치마크 스위트.
     - `[7/7] modules/control_tower/`: `vLLM OFF` 시에도 모드 A 원클릭이 100% 작동하는 `DispatchManager`, `Task 4` 시퀀스 토큰 게이트(`OperatorConfirmGate`), `SQLite + JSONL + CSV` 3중 동시 영속화 토너 무게 DB(`toner_db/`), `JIKJI Mission Control` 웹 대시보드(`web_ui/`), KPI 집계기(`kpi_reporter/`), ROS 2 브릿지(`jikji_control_ros`).
  2. **외부 3대 루트 원본 무수정 연동 & 구 임시 폴더 정리 완료**:
     - `~/datasets/team6_JIKJI/` (`01_drive_cache/` + `02_training_ready/`) 외부 고속 데이터 루트 생성 및 `artifacts/data_pool` 심볼릭 링크 연결.
     - `.ros2_src/` 게이트에 4개 ROS 2 패키지만 상대경로 심볼릭 링크로 노출하고 `~/ros2_ws/src/team6_jikji -> ../projects/team6_JIKJI/.ros2_src` 갱신.
     - `~/IsaacLab` editable 패키지를 `modules/training/residual_rl/jikji_isaaclab` (`1.0.0`)으로 재연결하고, 구 임시 루트 폴더(`jikji_core/`, `adapters/`, `ros2_pkgs/`, `isaac/`, `assets/`, `policies/`, `logs/`) 제거 완료.
  3. **정적 아키텍처 경계 및 계약 검증 (`pytest` & 문서 링크 감사)**:
     - `tests/architecture/test_import_boundaries.py` AST 파수꾼을 통해 형제 모듈 간 불법 `import` `0건`, `modules/common` 무거운 패키지 `0건`, `vllm_service` 내 `ROS 2` 의존 `0건`, 구 `omni.isaac.*` `0건`, 사용자 홈 경로 하드코딩 `0건` 전수 통과 확인.

