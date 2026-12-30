# [전략문서 04] 오프라인 교사 LLM 코칭 및 엣지 vLLM 상위 관제 전략 — V1.0

**「큰 동작 = 사람 고정 시작동작 / 세부동작(`5~15cm`) = 학습·LLM 집중 승부처」 기반 오프라인 교사 코칭(안 B 선행 → 안 A `ml-amp` 후속) 및 `Jetson AGX Orin` 로컬 `vLLM` 상위 관제·사용자 인터페이스 규격**

| 항목 | 확정 내용 (`V1.0` 정식 기준선) |
| :--- | :--- |
| **문서 위상 / 버전** | **하위 기술 전략문서 04 (`Strategy 04`) — `V1.0` 정식판** ｜ `2026-12-23` *(초안 `v0.1 → v0.2 → v0.3` 전면 고도화 및 정식 승격)* |
| **상위 기준 문서 (SSOT)** | [`../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md`](../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md) *(Google Drive `team6_real_project/` 단일 공식 저장소 기준)* |
| **연계 하위 전략문서** | • **`[파트 A 비전]`** [`01_객체인식_비전_전략_V1.0.md`](01_객체인식_비전_전략_V1.0.md) *(파운데이션 교사 증류 · 고유 조작점 · 순정 `hand/person` · 저울 LCD 전처리/보팅 OCR)*<br>• **`[파트 B 비전·시작동작]`** [`02_로봇동작_연계비전_전략_V1.0.md`](02_로봇동작_연계비전_전략_V1.0.md) *(브래킷·충돌 구체 · `Hand-Eye/TF2` · `Look-then-Move` · 고정 시작동작 · `Anchor + D405` 리셋 · Tier 2 로컬 FSM)*<br>• **`[로봇 학습]`** [`03_모듈형_소형두뇌_학습_전략_V1.0.md`](03_모듈형_소형두뇌_학습_전략_V1.0.md) *(7대 접촉 소형 두뇌 `subskill_*.trt` · 초미세 시연 · `LeRobot ACT → Isaac Lab Residual RL → Isaac Sim` 체이닝)* |
| **선행 조사 · 기술 레퍼런스** | • [`../../03_기술검토_및_레퍼런스/2026_4_jikji.html`](../../03_기술검토_및_레퍼런스/2026_4_jikji.html) *(4대 최신 LLM 로보틱스 선행 연구 비교 분석)*<br>• [`../../03_기술검토_및_레퍼런스/RealSense 카메라 4종 스펙 비교 및 과제 활용 전략 v0.3.md`](../../03_기술검토_및_레퍼런스/RealSense%20카메라%204종%20스펙%20비교%20및%20과제%20활용%20전략%20v0.3.md) |
| **문서 범위 (Scope)** | 전체 로봇·비전·RL 일반론이 아닌, **① 오프라인 프론티어 교사 LLM 3종을 투입해 접촉 직전 `5~15cm` 세부동작(7대 접촉 소형 두뇌)을 단련·부검하는 코칭 파이프라인**과 **② 동결 지식(`Merge & Freeze`)을 전이받은 `Jetson AGX Orin 64GB` Tier 1 로컬 `vLLM` 상위 관제 · `JIKJI Mission Control` 인터페이스 · `Task 3-C` 토너 무게 DB · `Task 4` 이중 협업 인터락 상세 규격** |
| **대상 기기 · 단일 로봇** | • **타겟 기기**: **`컬러 레이저 복합기`** (`color_laser_mfp`)<br>• **단일 매니퓰레이터**: **`두산로보틱스 E0509`** (`900mm`, `5kg`, **1대 단독 운용** · `쏘암 101`은 `Option 3` 분리) + **`로보티즈 RH-P12-RN`** (`0~109mm`, 2-Finger, 고마찰 실리콘 패드) |
| **비전 센서 3종 & 5대 Zone** | • **카메라 3종**: **`RealSense D405`**(**그리퍼 전면 장착**, `~35°` 하향, `7~50cm` 초근접 계측 & `Anchor Pose` 오차 리셋) + **`RealSense D455f`**(**손목 장착[그리퍼 위]**, `~10°` 하향, `750nm` IR-Pass, 실내 **`Emitter 상시 ON`**, `55~90cm` 탐색·점유, 외곽 충돌 구체 필수) + **`RealSense D555`**(**`Zone G` 좌측 외곽 상부 스탠드 고정**, `1.1~1.4m`, `PoE` + 온칩 `SafeDDS → ROS 2 Fast DDS`, 온카메라 `People Detection`, 복합기 전면 직교 관제·기록 및 **추후 안전 정책[`W5~` 거리별 자동 감속·예방 정지] 활용 예정**)<br>• **워크셀 5대 구획(`base_link` `+X` 전방 기준)**: `Zone C`(우측 전방 `+10~15cm` 상향 단상 `90°` `+Y` 내향 배치 복합기 + 전면 3구역 `Mutex Lock` + `REF_ARUCO_BASE`) · `Zone R`(우측 근접 보조 테이블 후방 `~10°~15°` 웨지 경사형 전면 개방 `A4 빈 박스`) · `Zone L`(좌측 보조 테이블 라이저 단상 위 외부 디지털 전자저울 — 전방 `+X` 수평 짐판 & 후방 `-X` 베이스 향 파란색 LCD 비가림 배치) · `Zone H`(전방 중앙 알루미늄 메인 데크 카세트 `+Y` 인출 거치 & `+X` 최전방 작업자 협업 급지 구역) · `Zone G`(좌측 외곽 상부 스탠드 `D555` 광역 관제) |
| **확정 LLM 라인업** | • **오프라인 교사 LLM (`DGX Spark`)**: **`Gemini 4 Carbon`** · **`Gemini 4 Neon`** · **`Claude Opus 5.5`** *(3종 확정)*<br>• **로컬 상위 관제 표준 (`DGX Spark` & `Jetson AGX Orin 64GB` 공통 `vLLM`)**: **`Qwen3-VL`** (**`Qwen/Qwen3-VL-4B-Instruct` 순정 FP16** / **`Qwen/Qwen3-VL-8B-Instruct-AWQ`**, `--gpu-memory-utilization 0.40` 격리 + 필요 시 핀포인트 LoRA 파인튜닝)<br>• **[Option · 시간 여유 시 검토]**: 신규 출시된 **`Qwen4` 계열**(`Qwen4-35B-A3B` 오픈웨이트 멀티모달 등; 보조 후보 `Cosmos-Reason2` 포함) 벤치마크 비교 검토 |
| **핵심 추진 대원칙** | 1) **역할 분리**: 큰 동작(접근·이송) = **사람 고정 시작동작(`Anchor Pose` 배달)** / 세부동작(`5~15cm`) = **7대 접촉 소형 두뇌 & 교사 LLM 100% 집중 승부처**<br>2) **2단계 교사 아키텍처**: **[Phase 1 선행]** 안 B(`SOLVE`형 2-Tool 마이크로 미니 하네스) → **`[Gate 1 · W2 말 Go/No-Go]`** → **[Phase 2 후속]** 안 A(`apple-aiml-research/ml-amp` 마이크로 에피소드 포팅)<br>3) **엣지 실시간 보호**: `Orin vLLM`은 Tier 1 Task 디스패치(단일 실행 주력)·비동기 예외(`PROCEED/WAIT/STOP`)·저울 LCD 판독만 전담하며 **실시간 `30~50Hz` 제어 및 서브-스킬 전환 루프 개입 절대 금지** |

---

## 📝 문서 개정 이력 (Revision History)

| 버전 | 개정일 | 구분 | 주요 개정 및 확정 내용 |
| :---: | :---: | :---: | :--- |
| `v0.1` | `2026-12-23` | 초안 수립 | • 4대 선행 연구(`SOLVE`, `AMP1/AMP1+`, `Astranomy`, `RoboColosseum`) 원논문·소스코드 심층 분석, 안 B 선행 → 안 A 후속 2단계 전략 및 확정 교사 LLM 3종(`Gemini 4 Carbon/Neon`, `Claude Opus 5.5`) 수립 |
| `v0.2` | `2026-12-23` | 아키텍처 정합 | • `team7_pinky` 계승 2계층 모듈형 구조, 7대 접촉 소형 두뇌, `Anchor Pose + D405` 오차 리셋, `Orin vLLM` Tier 1 디스패처 및 서브-스킬 비개입 원칙 반영 |
| `v0.3` | `2026-12-23` | 마이크로 집중화 | • **「큰 동작 = 사람 고정 시작동작 / 세부동작(`5~15cm`) = 학습·LLM 집중 승부처」 전면 재정렬**: 큰 동작에서 LLM 경로 탐색 제거, 전 에피소드 `Anchor Pose` 시작 마이크로화, 거친 `2cm RDP` 배제 및 **`2~5mm` 접근 키포즈 + 접촉 `50Hz` 무압축 보존** 규격 도입, 오프라인 교사 4대 집중 화력 구체화 |
| **`V1.0`** | **`2026-12-23`** | **정식 전략 승격** | • **Master PRD `V1.0` 및 `안건 A` 클라우드 4대 폴더 거버넌스(`team6_real_project/`) 100% 동기화** (상위 PRD 및 `전략 01~03` 인터페이스 정합, 기기 명칭 **`컬러 레이저 복합기`** 단일화)<br>• **단일 팔(`900mm`) 5대 워크셀 구획(`Zone C / R / L / H / G`) 및 3종 카메라 확정 역할** 전 섹션 반영<br>• **Section 7 대폭 확장 신설**: ① `Jetson AGX Orin 64GB` 메모리·실시간 주기 격리 계약(`--gpu-memory-utilization 0.40`), ② **`JIKJI Mission Control` Web UI / ROS 2 디스패치 JSON 계약**(단일 Task 주력 · 자연어 라우팅 · `Option 4` 멀티 Job 큐), ③ **`Task 3-C` 외부 전자저울 다중 프레임 보팅 OCR 및 토너 무게 이력 DB 스키마**, ④ **`Task 4` 사람-로봇 협업 급지 이중 확인 인터락 상태전이표 및 비동기 예외(`PROCEED/WAIT/STOP`) 프로토콜** 명문화<br>• **Master PRD 3-Gate 마일스톤(`Gate 1 [W2 말]` · `Gate 2 [W4 말 ★ 필수]` · `Gate 3 [W6 말]`)** 기반 6주 로드맵 및 KPI 완전 정렬 |
| **`V1.0` (현행화)** | **`2026-12-26`** | **현장 세팅 및 `Qwen3-VL` 파인튜닝 반영** | • **실물 워크셀(`99_temp`) 공간 구획 동기화**: 우측 전방 상향 단상(`+10~15cm`) `90°` 내향 복합기(`Zone C`), 우측 근접 경사형 `A4 빈 박스`(`Zone R`), 좌측 라이저 단상 베이스(`-X`) 향 파란색 LCD 전자저울(`Zone L`), 전방 중앙 알루미늄 메인 데크 카세트 협업 급지 구역(`Zone H`), 좌측 외곽 상부 스탠드 `D555`(`Zone G`) 반영<br>• **로컬 `vLLM` 표준 모델(`Qwen3-VL`) 확정 및 제9.3절 파인튜닝 전략 신설**: `Jetson Orin`(`SM 8.7`) 커널·메모리(`25.6GB`) 최적 호환 모델로 **`Qwen3-VL-4B-Instruct`(순정 `FP16` LoRA 파인튜닝 → 무양자화 병합 직결 배포 주력)** 및 **`Qwen3-VL-8B-Instruct-AWQ`**를 확정하고, `DGX Spark` 3종 도메인(파란색 LCD OCR · 한국어 디스패치 · 시각 예외) 멀티모달 LoRA SFT 규격 명문화 |

---

## 0. 문서 거버넌스 및 `00_아키텍처` · 5대 전략문서 인터페이스 경계 (`Cloud SSOT`)

본 문서는 클라우드 단일 기준 저장소(`team6_real_project/`) 산하 최상위 헌법인 [`JIKJI_6주_과제계획서_V1.0.md`](../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md) 제4.3~4.4절 및 [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](../../00_폴더구조_및_코드아키텍처/V1.0/02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md)(`modules/training/teacher_coach`, `modules/training/vlm_lora`, `modules/vllm_service`, `modules/control_tower`)의 위임을 받아, **오프라인 프론티어 교사 LLM 코칭 체계(`DGX Spark`)**와 **양대 호스트(`DGX Spark` 1차 실기 & `Jetson AGX Orin 64GB` 최종 엣지) 공통 상위 관제 스택(`Control Tower` 허브 ↔ 독립 로컬 `vLLM Service`)**의 세부 설계와 데이터 계약을 규정합니다.

```mermaid
flowchart TB
    PRD["최상위 기준서: 01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md &\n00_폴더구조_및_코드아키텍처/V1.0/ (7대 직교 모듈 헌법)"]

    subgraph Strategies["02_전략문서/V1.0/ (하위 5대 기술 전략문서 상호 인터페이스)"]
        S1["전략 01: 01_객체인식_비전_전략_V1.0.md\n• 교사 증류 학생 YOLO .onnx->.trt + 순정 hand/person\n• 고유 조작점 2D 키포인트 & 저울 LCD ROI 크롭/1차 OCR"]
        S2["전략 02: 02_로봇동작_연계비전_전략_V1.0.md\n• 브래킷/충돌 구체 · Hand-Eye TF2 · Look-then-Move\n• 사람 고정 시작동작 · Anchor+D405 리셋 · Tier 2 로컬 FSM"]
        S3["전략 03: 03_모듈형_소형두뇌_학습_전략_V1.0.md\n• 7대 접촉 소형 두뇌(subskill_*.onnx -> 로컬 .trt, 30~50Hz)\n• LeRobot ACT -> Isaac Lab Residual RL -> Isaac Sim"]
        S4["전략 04 (본 문서): 04_LLM_상위관제_전략_V1.0.md\n• 오프라인 교사 3종 세부동작 코칭(안 B -> 안 A ml-amp)\n• Control Tower(ROS 2/UI/무게 DB) <-> vLLM Service(HTTP :8000)"]
        S5["전략 05: 05_데이터_취득_및_구축_전략_V1.0.md\n• 저울 LCD 60이벤트 & 안전/예외 데이터 (Drive 05_데이터풀)"]
    end

    PRD ==> S4
    S5 -- "LCD 버스트 / 안전·예외 골든 평가·SFT셋" --> S4
    S1 -- "LCD 프레임 / 미등록 물체 ROI (Control Tower 경유)" --> S4
    S4 -- "오프셋 복구 시드 / 비파지 트릭 / RL 보상 패치 / 핀포인트 DAgger" --> S3
    S2 -- "동결 Anchor Pose / D455f 충돌 구체 / rosbag2 실패 로그" --> S4
    S4 -- "Task 디스패치 / PROCEED-WAIT-STOP / Task 4 확인 신호 (jikji_interfaces)" --> S2
```

| 연계 대상 문서 | 본 문서(`전략 04`)가 입력받는 자산 ( Upstream ) | 본 문서(`전략 04`)가 공급하는 산출물 ( Downstream ) |
| :--- | :--- | :--- |
| **`전략 01` (`[파트 A]` 객체 인식)** | • `Zone L` 전자저울 전면 파란색 LCD 크롭 프레임 및 1차 숫자 후보<br>• 복합기 상태 태그(`input_tray: has_paper`, `adf: has_paper` 등) 및 `UNKNOWN_OBJECT` 크롭 이미지 | • `Task 3-C` 다중 프레임 보팅 최종 확정 무게(`g`) 및 토너 이력 DB 레코드<br>• `UNKNOWN_OBJECT` 및 반사광 오독 상황에 대한 `Merge & Freeze` 보정 규칙(`rules_frozen.md`) |
| **`전략 02` (`[파트 B]` 동작 연계·FSM)** | • 동결된 4대 Task 관찰 자세(`OBS_*`) 및 7대 소형 두뇌 진입점(`Anchor Pose`)<br>• 손목 위 `D455f` + 그리퍼 `D405` 실측 브래킷 외곽 부피 및 5대 워크셀 Zone 좌표계 | • 시작동작 최초 1회 충돌·Keep-out 사전 검증 피드백<br>• `JIKJI Mission Control` → Tier 1 `vLLM` → Tier 2 로컬 FSM 간 **Task 디스패치 · `Task 4` 작업자 완료 확인 신호 · 비동기 예외(`PROCEED/WAIT/STOP`) JSON 계약** |
| **`전략 03` (7대 접촉 소형 두뇌 학습)** | • 사람 1~2회 초미세 기준 시연(`2~5mm` 접근 + 접촉 `50Hz` 무압축 `raw_contact_50hz.parquet`)<br>• `Isaac Lab` 마이크로 `PS` 탈락률 리포트 및 실기 `rosbag2` 미세 실패 블랙박스 | • `Anchor Pose ±오차` 기반 **오프셋 복구 마이크로 시드** 및 비파지 미세 접촉 `.py` 시드(`PaperEdgeAssist`, 레일 걸기)<br>• `Isaac Lab RSL-RL` 밀집 보상·커리큘럼 패치 및 실패 소형 두뇌 1종 **핀포인트 `Orchestrated DAgger`** 회수 데이터 |

---

## 1. 전략 대원칙: 「큰 동작 = 사람 고정 시작동작 / 세부동작(`5~15cm`) = 학습·LLM 집중 승부처」

로봇팔의 작업 전 과정을 하나의 거대 학습 문제나 단일 LLM 에이전트 제어 문제로 뭉뚱그리면, **사람이 이미 정답 경로를 명확히 아는 단순 이동·접근 구간**에 시연 공수, 시뮬레이션 시간, 프론티어 LLM API 비용의 대부분이 낭비됩니다. 반대로 실제 실기 완주의 성패를 가르는 지점은 **`컬러 레이저 복합기`·용지·토너 카트리지·하단 급지함과 그리퍼가 물리적으로 맞닿는 마지막 `5~15cm`의 미세 정렬·파지·삽입(세부동작)**입니다.

> [!IMPORTANT]
> **JIKJI `V1.0` 핵심 승부 전략 (`Macro Fixed, Micro Learned & Coached`)**
> 1. **큰 동작 (`Macro Motion` = 사람 고정 시작동작 / 접근·원호·이송):** 사람이 최적 궤적을 파악한 접근·커버 개폐·구역 간(`Zone C ↔ Zone R / L / H`) 이송은 **결정론적 고정 시작동작(`Fixed Starting Motion`)**으로 로봇에 직접 지정해 각 세부동작의 **`Anchor Pose`(접촉 직전 `5~15cm`)**까지 빠르고 일관되게 배달합니다. *(LLM 경로 탐색 및 RL 학습 대상에서 전면 제외)*
> 2. **세부동작 (`Micro Motion` = 7대 접촉 소형 두뇌):** 시작동작 끝점에 항상 남는 현실 잔류 오차(`±10~15mm, ±3~5°`), 유연 용지의 밀착·휘어짐, 토너 슬롯 `±5mm` 레일 공차, 보충된 급지함 중량(`0.42~0.8kg`)을 이겨내는 **7개 미세 접촉 구간(`1-A, 1-C, 2-A, 2-C, 3-B, 3-D, 4-B`)에 로봇 학습(`LeRobot ACT + Isaac Lab Residual RL`)과 오프라인 교사 LLM의 화력을 100% 집중**합니다.

### 1.1 구간별 실행 주체 및 역할 분담 총괄

| 제어 · 학습 구간 | 담당 주체 | 구체적 수행 역할 및 워크셀 범위 | 아키텍처 경계 및 비고 |
| :--- | :--- | :--- | :--- |
| **큰 동작 (시작동작 · 접근 · 이송)**<br>*(`1-B, 2-B, 3-A/3-C/3-E, 4-A`)* | **사람 고정 티칭 · 결정론적 코드**<br>(`MoveIt2` / `dsr_ros2`, `전략 02`) | 파악된 최적 안전 경로를 **고정 시작동작(`Anchor Entry`)**으로 동결해 EEF를 `Zone C/R/L/H` 각 세부동작의 접촉 직전 `Anchor Pose`까지 배달 | LLM 경로 생성·RL 제외 *(최초 1회 손목 `D455f` 외곽 Keep-out 충돌 검증만 선택 보조)* |
| **세부동작 학습 코칭 (오프라인 승부처)**<br>*(`1-A, 1-C, 2-A, 2-C, 3-B, 3-D, 4-B`)* | **오프라인 교사 LLM 3종**<br>(`Gemini 4 Carbon/Neon` · `Claude Opus 5.5`)<br>**+ `DGX Spark` (`ACT + RSL-RL`)** | `Anchor Pose ±오차`에서 즉시 출발해 **① 오프셋 복구 마이크로 시드 증강 · ② 비파지 접촉 트릭 탐색 · ③ 마이크로 RL 보상/커리큘럼 자동 튜닝 · ④ `rosbag2` 미세 실패 부검 → 핀포인트 `DAgger`** 수행 | **★ 과제 실기 완주율을 결정짓는 핵심 투자 구간** (`전략 03` 직결) |
| **세부동작 실시간 실행 (실기 `30~50Hz`)** | **7대 접촉 소형 두뇌 (`subskill_*.trt`)**<br>+ 고속 `ROS 2 로컬 FSM` (Tier 2) | `Anchor Pose` 정착(`t_settle`) 후 그리퍼 **`D405` 근접 3D 재측정(오차 `0` 리셋)** → 관절/그리퍼/외력 토크 기반 실시간 미세 정렬·파지·삽입 수행 | LLM 실시간 루프 호출 절대 금지 (`SOLVE` 원논문 접촉 실패 `84.1%`) |
| **상위 관제 · 사용자 인터페이스 (비동기)** | **`Jetson AGX Orin 64GB` 로컬 `vLLM` (Tier 1)**<br>+ **`JIKJI Mission Control` Web UI** | **단일 Core Task 개별 디스패치(주력)** / 자연어 라우팅 / `Option 4` 연속 큐(`Task Verifier`), 비동기 예외 판단(`PROCEED/WAIT/STOP`), `Task 3-C` `Zone L` 저울 LCD 판독·DB 로깅, `Task 4` 작업자 보충 완료 입력 연동 | 교사 동결 지식(`Merge & Freeze`) 전이 적용 / **Task 내부 서브-스킬 바통 터치 비개입** |

### 1.2 세부동작 승부처 기준 LLM의 역할 경계 (집중할 일 vs 절대 배제선)

| 구분 | 구체 항목 | 설계 근거 (`4대 선행 연구` & `Master PRD V1.0`) |
| :--- | :--- | :--- |
| **LLM이 100% 집중할 일**<br>*(세부동작 승부처 4대 화력 + 엣지 전이)* | **① 오프셋·실패 복구용 '마이크로 시드' 대량 증강 (안 B 주력):** 사람 1~2회 정중앙 정상 시드에 더해, `Anchor Pose`에서 일부러 `±10~15mm, ±3~5°` 틀어진 시작 상태들을 부여하고 **`D405` 근접 영상 기반 미세 재정렬·복구 시드**를 생성해 `ACT` 모방학습의 분포 이탈(Covariate Shift)을 원천 차단<br>**② 비파지·미세 접촉 트릭 자동 탐색 (안 A `ml-amp` 주력):** `1-A` 평평하게 밀착된 배지 용지 들뜸 유도(`PaperEdgeAssist`), `3-D` 토너 `2~3°` 피치 기울여 하단 레일 걸기 등 사람 텔레옵으로도 균일하게 시연하기 까다로운 미세 해법을 `Isaac Lab` 마이크로 공간에서 `amp practice` Python 코드로 자율 탐색·검증<br>**③ `Isaac Lab` 마이크로 RL 보상함수·커리큘럼 자동 튜닝 (`Eureka`형 코치):** 시뮬 접촉 로그(마이크로 `PS` 구간별 탈락률, 끼임 정체 시간, 삽입 깊이 `Δd`, 기울기, 접촉 토크)를 분석해 `RSL-RL` Residual RL의 보상식·난이도 커리큘럼·Domain Randomization 범위를 반복 패치<br>**④ 실기 `rosbag2` 미세 실패 부검 → 핀포인트 `DAgger` & `Orin vLLM` 지식 전이:** `D405` 클로즈업 + EEF/그리퍼 전류/토크 로그로 실패 원인을 부검해 **실패한 소형 두뇌 1개(`subskill_*.trt`)만 핀포인트 재학습·교체**, 반복 검증된 운용 규칙(`Merge & Freeze`)만 `Orin` Tier 1 로컬 `vLLM`에 동결 전이 | • **`SOLVE`**: 짧은 구간 `1-Demo Guide` 결합 시 초저비용·고성공률(`$0.17/ep`, `94.8%`) 달성<br>• **`AMP1+`**: 2라운드 자율 연습만으로 `.py` 코드 라이브러리 구축(`26.4% → 84.1%`), 프론티어 교사 → 소형 모델(`Qwen`) 메모리 전이 시 성능 `2배+` 도약(`19.3% → 45.4%`)<br>• **`Astranomy`**: `Orchestrated Override` 개입으로 하위 정책 성공률 `+29.7%p`(`36.8% → 66.5%`) 향상<br>• `Anchor Pose` 마이크로 에피소드화로 에피소드 길이 `1/3~1/5` 단축 → API·시뮬 샘플 효율 극대화 |
| **LLM이 절대 하지 않을 일**<br>*(명시적 배제 5선)* | **① `30~50Hz` 실시간 연속 모터 제어 및 미세 접촉 직접 실행**<br>**② 사람이 이미 파악해 고정한 큰 동작(시작동작·단순 이송)의 불필요한 재탐색/궤적 생성**<br>**③ 런타임 실기 로봇 3D 목표 좌표 직접 출력**<br>**④ 소형 엣지 모델(`Orin 7B`급 `vLLM`) 단독 제로샷 물리 탐색·자체 연습**<br>**⑤ Task 내부 서브-스킬(`A → B → C`) 전환마다 `vLLM` 동기 호출** | • LLM 추론 지연(`11.7~18.6s/call`) 및 LLM 단독 접촉 제어 실패율 `84.1%` (`SOLVE` 실증)<br>• 큰 동작 고정으로 불필요한 API 비용·지연·충돌 위험 원천 제거<br>• Master PRD `V1.0`: 실기 3D 좌표는 `[파트 A + 파트 B]` 실측 비전 전용이며, 서브-스킬 전환은 Tier 2 고속 `ROS 2 로컬 FSM` 전담 |

### 1.3 원논문 실증 및 마이크로 조작 기준 5대 설계 금기사항 (Anti-Patterns)

1. **관절각(`Joint`) · `B-spline` 직접 출력 금지:** `NVIDIA Astranomy` 실증 결과(`Abs. EEF 66.3%` > `Joint 50.2%` > `B-spline 38.8%`)에 따라, 교사 LLM은 **무조건 `Abs. EEF`**(물체·`Anchor Pose` 기준 미세 절대 목표 및 축별 부분 지정 포함)로만 출력하고 관절각 변환은 `MoveIt2` / `Isaac Lab DifferentialIK`에 위임합니다.
2. **세부동작에 거친 `2cm / 10° RDP` 궤적 압축 적용 절대 금지:** `SOLVE` 기본 설정인 `2cm / 10°` RDP 압축은 광역 이동 구간용입니다. **`±5mm` 토너 슬롯 재장착(`3-D`) · 돌출 용지 핀치 파지(`1-A`) · 상단 ADF 끝단 정렬 투입(`2-A`)**에 `2cm` 압축을 적용하면 핵심 미세 정렬 궤적이 통째로 삭제됩니다. 따라서 모든 접촉 서브-스킬은 **접근 구간 `2~5mm / 2~3°` 초미세 키포즈 + 접촉 직전~완료 구간 무압축(`50Hz` 원시 궤적 `raw_contact_50hz.parquet` 100% 보존)**을 강제합니다.
3. **시각 이미지를 텍스트 상황 설명으로 대체 금지:** `Apple AMP1` 실험에서 카메라 이미지를 텍스트 묘사로 치환했을 때 성공률이 `82.8% → 36.8%`로 급락했습니다. 모든 오프라인 교사 호출에는 **반드시 그리퍼 `D405` 근접 원본 RGB-D 프레임**을 직접 입력합니다.
4. **강한 프론티어 모델에 고수준 `grasp()`/`place()` 하드코딩 보조 스킬 강제 금지:** `AMP1`(Sec. 2D.2) 분석에서 고수준 파지 프리미티브 강제는 프론티어 모델의 비파지 창발 전략(`1-A` 용지 상면을 실리콘 패드로 눌러 밀어 들뜸 유도 등)을 오히려 봉쇄함이 확인되었습니다. 저수준 미세 `Abs. EEF`와 그리퍼 폭/전류 제어 자유도를 열어둡니다.
5. **경험 노트의 온라인 무한 덮어쓰기 금지:** `SOLVE`에서 경험 규칙을 20라운드 연속 온라인 갱신했을 때 규칙 오염으로 성공률이 `69.0% → 65.6%`로 역주행했습니다. 반드시 검증된 소수 정예 규칙만 잠그는 **`Merge & Freeze` 동결 프로토콜**을 적용합니다.

---

## 2. 4대 선행 연구 원논문 심층 분석 및 「세부동작 집중형」 차용 매트릭스

사전 레퍼런스 검토([`2026_4_jikji.html`](../../03_기술검토_및_레퍼런스/2026_4_jikji.html))를 넘어 4대 최신 연구의 원논문 실험 수치·부록·공식 소스코드를 정밀 해부한 뒤, **큰 동작이 아닌 '7대 접촉 소형 두뇌(`5~15cm`) 단련 및 엣지 관제 전이'에 실질적 이득을 주는 핵심 메커니즘만** 추출·개조한 차용 매트릭스입니다.

| 연구명 (원문 · 공식 코드) | 원논문 핵심 정량 수치 및 아키텍처 발견 | 안 B (`Phase 1` 선행 · 마이크로 개조) 차용 부품 | 안 A (`Phase 2` 후속 · `ml-amp` 마이크로 포팅) 차용 부품 |
| :--- | :--- | :--- | :--- |
| **SOLVE**<br>(`arXiv:2611.34750v1`) | • `RoboTwin 2.0` **`1-Demo Guide`** 결합 시 경량 교사 모델도 **`$0.17/ep`, `94.8%`** 달성<br>• `query_points`에 Depth 출처 **`source tag`** 도입 시 3D 점 선택 정밀도 `32.5% → 60.0%` 향상<br>• 실패 82건 중 **미세 접촉 실패가 `84.1%`**(파지 45 + 정렬 24) → *LLM 직접 제어의 한계 및 `IL+RL` 소형 두뇌 필수 근거*<br>• **`Merge & Freeze`** (`3×5` 롤아웃, `≥2회` 반복 지지, 태스크당 `≤5규칙` 동결) | **★ Phase 1 본체 (마이크로 모드 개조):**<br>• 거친 `2cm RDP` 배제 → **`2~5mm` 초미세 시드 + `50Hz` 무압축 접촉 보존**<br>• `Anchor Pose ±오차` 출발 **오프셋 복구 마이크로 시드** 대량 생성<br>• 그리퍼 `D405` 근접 `query_points(source, confidence)`<br>• `Merge & Freeze` 규칙 동결 | • 초미세 `Micro Seed Pack` 디렉터리 및 `Merge & Freeze` 프로토콜 그대로 계승<br>• 세부동작 물리 검증기(`Sub-Verifier`) 성공 판정 기준 연동 |
| **Apple AMP1 / AMP1+**<br>(`arXiv:2611.09892v4`)<br>[`apple-aiml-research/ml-amp`](https://github.com/apple-aiml-research/ml-amp) | • 실기 매니퓰레이션 **`96.3%`** (사전 에러 복구 피드백 API 제거 시 `87.0%`로 하락)<br>• `AMP1+` 자율 연습(`B=4` 배치, `0/1` 검증 신호): **단 2라운드 만에 `.py` 코드 스킬 라이브러리 구축(`26.4% → 84.1%`)**<br>• **Cross-Model Memory Transfer:** `Opus 5.5`가 축적한 메모리를 소형 `Qwen3.8-Flash-Next`에 이식 시 **`19.3% → 45.4%` (`2.35배`)** 도약<br>• 표준 HTTP `/sim/*` 기반 로봇 분리(`LinkClient`), `EmbodimentSpec(chain)` 및 로컬 `vLLM` 네이티브 지원 | • **사전 안전 거부 게이트** (`IK` · 손목 `D455f` Keep-out · `E0509` 협동 토크 상한) 및 구조화된 에러 복구 피드백 문자열<br>• 사람 고정 시작동작의 최초 1회 기구 간섭 검증 보조 | **★ Phase 2 본체 (마이크로 에피소드 포팅):**<br>• `Anchor Pose` 즉시 리셋 `isaaclab_link_client.py` + `embodiment_e0509.py` (`D455f` 충돌 구체 내장)<br>• `amp practice` 기반 **비파지·미세 접촉 트릭** 자율 탐색 및 `.py` 시드 생성기화<br>• 프론티어 교사 → `Orin` 로컬 `vLLM` 동결 메모리 전이 |
| **NVIDIA Astranomy**<br>(`CoRL 2026 LBR`) | • 행동 표현 비교: **`Abs. EEF 66.3%`** > `Joint 50.2%` > `B-spline 38.8%`<br>• `Base + Gripper + Camera` 명시적 기하 프롬프트 필수<br>• **`Orchestrated Override`**: 하위 학습 정책 단독(`36.8%`) 실행 중 위험 구간만 상위 모델이 개입·교정하여 **`66.5%` (`+29.7%p`)** 달성 | • 미세 `Abs. EEF` (축별 Partial Spec 포함) 출력 강제<br>• `E0509 + RH-P12-RN + 그리퍼 D405` 근접 기하 프롬프트 템플릿 | • `Orchestrated Override` 메커니즘을 실기 `rosbag2` 미세 실패 구간 전용 **핀포인트 `DAgger` 회수기**로 적용 |
| **RoboColosseum**<br>(`arXiv:2611.02497v1`) | • 태스크당 `100 demos` 파인튜닝 기준선 제시, 제로샷 순위와 파인튜닝 후 순위 역전(`Kendall W = 0.24`) 확인<br>• 이진 성공(`0/1`) 외 **마일스톤 부분 진행률(`PS`, Progress Score)** 및 실패 영상 아카이빙 필수 | • 7대 세부동작 내부를 **`접근 → 정렬 → 초기접촉 → 완전안착`** 4단계 마이크로 `PS`로 세분화하여 실패 병목 정밀 계측 | • 소형 두뇌별 `LeRobot` 표준 데이터셋 추출 & 마이크로 `PS` 분포 기반 **`Isaac Lab` RL 보상함수·커리큘럼 자동 튜닝** |

---

## 3. 2단계 오프라인 교사 추진 전략: 「Phase 1 안 B 선검증 → W2 말 게이트 → Phase 2 안 A 후속 포팅」

큰 동작(접근·원호 개폐·구역 간 수평 이송)은 `전략 02`에서 사람이 고정 시작동작으로 동결하고, **7대 접촉 소형 두뇌(`5~15cm`) 영역에만 `Phase 1 (안 B 경량 미니 하네스 선행)` → `W2 말 Go/No-Go 게이트 (Master PRD Gate 1 연동)` → `Phase 2 (안 A ml-amp 마이크로 포팅)`** 2단계 전략을 집행합니다.

```mermaid
flowchart LR
    MACRO["큰 동작 (Macro)\n사람 고정 시작동작\n(Zone C/R/L/H -> Anchor 배달)"] -->|"최초 1회 충돌 검증만 수행\n(LLM 경로탐색/RL 제외)"| SIM["Isaac Sim 체이닝 리허설\n& 실기 Tier 2 ROS 2 로컬 FSM"]

    SEED["세부동작 (Micro 승부처)\n사람 1~2회 초미세 교시\n(Anchor 시작 · 5~15cm)"] --> P1

    subgraph P1["Phase 1 (선행 · W1~W2): 안 B 마이크로 미니 하네스"]
        B1["Anchor Pose + 의도적 오차\n(±10~15mm, ±3~5도) 부여"]
        B2["SOLVE형 2-Tool 마이크로 모드\n(D405 query_points + 1~5mm move_eef)"]
        B3["오프셋 복구 마이크로 시드 생성\n& Merge-and-Freeze 규칙 동결"]
        B1 --> B2 --> B3
    end

    P1 --> GATE{"W2 말 Go / No-Go 게이트\n(Master PRD Gate 1 연동)\n시작동작 ±10mm 배달 +\n복구 시드 4/5 성공?"}

    GATE -->|"미달 시 보완 유지"| P1
    GATE -->|"통과 시 W3 착수"| P2

    subgraph P2["Phase 2 (후속 · W3~W6): 안 A ml-amp 마이크로 포팅"]
        A1["ml-amp 마이크로 에피소드 어댑터\n(Anchor 즉시 리셋 LinkClient)"]
        A2["AMP1+ 비파지 접촉 트릭 탐색 &\nIsaac Lab RL 보상/커리큘럼 코칭"]
        A3["실기 rosbag2 미세 실패 부검 ->\n단일 소형 두뇌 핀포인트 DAgger"]
        A1 --> A2 --> A3
    end

    P1 --> LAB["DGX Spark 세부동작 집중 학습\n(ACT -> RSL-RL Residual -> subskill_*.trt)"]
    P2 --> LAB
    LAB --> SIM
    P1 --> ORIN["rules_frozen.md 지식 전이\n-> Orin 로컬 vLLM & Mission Control"]
    P2 --> ORIN
```

### 3.1 「큰 동작 고정 + 세부동작 마이크로 에피소드화」의 3대 공학적 레버리지

1. **에피소드 길이 `1/3 ~ 1/5` 압축 (API 비용 절감 및 RL 수렴 속도 폭증):** 홈 포지션부터 `Zone C` 복합기까지 날아가는 허공 이동을 제거하고 **`Anchor Pose`(접촉 직전 `5~15cm`)에서 곧바로 에피소드를 시작**하므로, 안 B의 에피소드당 교사 호출 수와 비용(`≤ $0.5/ep`)이 급감하며 안 A `amp practice`와 `Isaac Lab RSL-RL`의 탐색 공간도 순수 접촉 물리 구간에만 응축됩니다.
2. **실기 실패 1순위 원인(시작동작 끝점 잔류 오차) 정면 돌파:** 사람이 고정한 시작동작과 `Look-then-Move`가 실기에서 `±10~15mm, ±3~5°`의 잔류 편차를 남기더라도, **7대 접촉 소형 두뇌가 애초에 해당 오차 포락선(Perturbation Envelope) 바깥에서 중심을 찾아 복구하며 진입하도록 시드 단계부터 훈련**되므로 `Sim-to-Real` 성공률이 비약적으로 상승합니다.
3. **무손실 자산 승격 (`Zero-Waste Upgrade`):** `Phase 1`(안 B)에서 구축한 **`Anchor Pose` 좌표 계약 · 초미세 `Micro Seed Pack` · `rules_frozen.md`**는 한 줄의 포맷 변환 없이 `Phase 2`(안 A `ml-amp`)의 `--workspace/human_seed/` 및 `Orin vLLM` 프롬프트 뱅크에 100% 그대로 마운트됩니다.

### 3.2 안 B (`Phase 1` 선행) vs 안 A (`Phase 2` 후속) 기술·운용 비교 총괄

| 비교 축 | **안 B (`Phase 1` 선행 · `W1~W2` 주력)**<br>`SOLVE`형 2-Tool 마이크로 미니 하네스 | **안 A (`Phase 2` 후속 · `W3~W6` 고도화)**<br>`apple-aiml-research/ml-amp` 마이크로 에피소드 포팅 |
| :--- | :--- | :--- |
| **세부동작 승부처 핵심 임무** | **`Anchor Pose ±오차` 출발 오프셋 복구 마이크로 시드 최단기 대량 확보** (`ACT` Covariate Shift 조기 해소) | **비파지 미세 접촉 트릭(`.py`) 자율 탐색 · `Isaac Lab` 마이크로 RL 보상/커리큘럼 코칭 · `rosbag2` 핀포인트 `DAgger` · 타 로봇 공용 자산화** |
| **구현 공수 및 일정 리스크** | **2~3일** (`MoveIt2`/`dsr_ros2` 및 `Isaac Lab` 위 얇은 JSON 2-Tool 래퍼 · 본 과제 일정 침범 `0%`) | **1~1.5주** (`embodiment_e0509.py`, `isaaclab_link_client.py`, 시드/데이터셋 브릿지 2종 — `Gate 1` 통과 후 병렬 착수) |
| **교사 LLM 제어 인터페이스** | 정형 **JSON 2-Tool 마이크로 모드** (`D405 query_points` + `1~5mm move_eef`) | **지속형 Python 샌드박스 커널** + 3계층 로보틱스 SDK + `amp.robot_server` (3D 점군·법선 직접 연산) |
| **주력 오프라인 교사 LLM** | **`Gemini 4 Carbon`** 1순위 주력 *(+ 고난도 구간 `Gemini 4 Neon` · `Claude Opus 5.5` 교차 검증)* | **`Claude Opus 5.5`** & **`Gemini 4 Neon`** 주력 *(+ 대량 롤아웃 시 `Gemini 4 Carbon` 병행)* |
| **마이크로 에피소드당 비용** | **초저가 (`≤ $0.5 / ep`)** *(큰 이동 제거로 스텝 수 최소화)* | 중 (`amp practice` `B=4` 배치 연습 2라운드 만에 `.py` 코드화 후 LLM 호출 절반 이하 절감) |
| **비파지·미세 접촉 창발력** | 제한적 (기하 정렬·오프셋 복구·후퇴 재진입 키포즈 중심) | **최상** (`1-A` `PaperEdgeAssist` 용지 눌러 밀어 들뜨게 하기, `3-D` 피치 기울여 하단 레일 걸기 등 코드 창발) |
| **타 로봇·차기 과제 확장성** | 중간 (JIKJI 파이프라인 직결형) | **최상** (`isaaclab_link_client.py` 무수정 영구 재사용, 신규 로봇은 `embodiment_*.py` `~80줄`만 추가) |
| **라이선스 및 배포 경계** | 팀 자체 작성 코드 (`100%` 독자 소유) | **`Apple Sample Code License`** *(오프라인 `DGX Spark` 학습 교사 전용 격리 · 실기 `Orin` 미배포로 리스크 완전 분리)* |

---

## 4. [Phase 1 · 선행] 안 B: `SOLVE`형 2-Tool 마이크로 미니 하네스 상세 설계

`Phase 1`의 목표는 **사람이 고정한 시작동작의 도착점(`Anchor Pose`)에서 곧장 출발하여, 7대 접촉 소형 두뇌의 초기 모방학습(`Base IL`)이 겪는 치명적 약점인 '미세 위치·자세 어긋남에 의한 분포 이탈(Covariate Shift)'을 교사 LLM 오프셋 복구 시드로 `W2` 내에 조기 해결하는 것**입니다.

### 4.1 2-Tool 마이크로 모드 명세 (`그리퍼 D405` 초근접 특화 + `1~5mm` 미세 제어)

큰 이동은 시작동작이 전담하므로, 안 B가 교사 LLM에 노출하는 2개 도구는 **접촉 직전 `5~15cm` 구간(`RealSense D405` 최적 광학 유효거리 `7~50cm`, RGB-Depth 시차 오차 `0`)**에만 100% 특화합니다.

1. **`query_points(pixels: list[(camera, u, v)]) -> list[{xyz_base, xyz_anchor_rel, source, confidence, normal_vec}]`**
   - **그리퍼 `D405` 이음매 오차 리셋 전담:** 시작동작이 `Anchor Pose`에 도달해 진동 정착 대기(`t_settle`)를 마친 직후, **`cam_d405` 근접 프레임** 위에서 타겟의 미세 조작 특징점(`Zone C` 배지 용지 돌출 모서리, 토너 중앙 손잡이 및 슬롯 좌/우 립, 상단 `ADF` 가이드 경계, 패널 `Copy` 버튼 중심, 하부 급지함 슬롯 레일, `Zone R` 빈 박스 내부 현재 적층면 `Z_stack`)을 3D 역투영하여 앞단계 누적 오차를 `0`으로 리셋합니다.
   - **필수 출처·신뢰도 메타데이터 (`source` & `confidence`, `SOLVE` Precision `32.5% → 60.0%` 핵심 기법):**
     - `source`: `"d405_stereo"` (근접 주력) ｜ `"d455f_ir_stereo"` (중거리 보조, `Emitter ON`) ｜ `"d555_scene"` (`Zone G` 광역 참조) ｜ `"plane_fit_interpolated"` (백색 용지 평면 보간) ｜ `"sim_gt"` (`Isaac Lab` 전용)
     - `confidence`: `"high"` ｜ `"medium"` ｜ `"low"`
     - **백색 A4 중앙 무특징(Textureless) 방어 규칙:** 백색 용지 한가운데에서 `D405` 스테레오 Depth 결손(`confidence="low"`)이 반환되면 즉시 파지 추정을 보류하고, 무광 암색 배경과 맞닿는 **고대비 용지 외곽 테두리·배지부 턱으로 픽셀 쿼리를 옮기거나 손목을 `1~2cm` 측방 시프트해 재측정**하도록 프롬프트 불변 규칙으로 강제합니다 (`전략 01·02` 정합).
2. **`move_eef(keyposes: list[MicroKeypose]) -> ExecutionFeedback`**
   - **마이크로 스텝 특화 4대 제어 원칙:**
     - **Micro-Ordered Batch:** 1회 도구 호출당 `1~5개` 이내의 초미세 절대 키포즈(`1~5mm` / `1~3°` 해상도) 시퀀스를 순차 실행합니다.
     - **Absolute Targets + Partial Axis Lock:** `Abs. EEF`(`x, y, z, roll, pitch, yaw, gripper_width_mm`) 중 **미세 보정이 필요한 축만 명시하고 나머지 자세 축은 하드 잠금**합니다. (예: `Task 3`의 `3-B` 토너 수평 인출 및 `3-D` 슬롯 재장착 시 `roll=0.0, pitch=0.0` 수평 잠금을 유지한 채 `y, z`만 `±2~3mm` 미세 정렬)
     - **Arrive-then-Actuate:** 목표 미세 정렬 자세 도달 및 속도 `0` 수렴 확인 직후에만 `RH-P12-RN` 그리퍼 폭(`0~109mm`) 및 목표 전류(파지력)를 구동합니다.
     - **Micro Speed Ramp (`creep | slow | normal`):** 접촉 직전 `3cm` 이내 구간에서는 무조건 `creep`(`≤ 15 mm/s`) 또는 `slow`(`≤ 35 mm/s`) 프로파일을 강제합니다.

### 4.2 초미세 시드 규격(`2~5mm` + 접촉 `50Hz` 무압축) 및 오프셋 복구 마이크로 시드 증강

1. **큰 동작 동결 (`Macro Starting Motion` — LLM/RL 학습 제외):**
   - `전략 02`에서 사람이 티칭·검증한 큰 접근·이송 궤적(`1-B` `Zone C → Zone R` 수평 직선 이송, `2-B` `ADF → 패널` 이동, `3-A/3-E` 전면 커버 `90°` 원호 개폐, `3-C` `Zone C → Zone L` 전자저울 수평 착지·이완, `4-A` 하단 카세트 직선 인출·`Zone H` 배치·안전 대기 후퇴)을 결정론적 코드로 고정합니다.
2. **사람 1~2회 정상 세부동작 시연 → 초미세 `Micro Seed Pack` 구축:**
   - 사람이 각 세부동작의 `Anchor Pose`에서 출발해 접촉 완료 지점까지 `5~15cm` 구간을 1~2회 정밀 시연합니다.
   - **★ 거친 `2cm RDP` 전면 금지 및 이원화 보존 규격:**
     - **비접촉 미세 접근 구간(`5~15cm → 접촉 직전`):** **`2~5mm / 2~3°` 초미세 RDP 키포즈**(`micro_keyposes_3mm.json`)로 추출해 교사 LLM 프롬프트용 `1-Demo Guide`로 제공합니다.
     - **물리 접촉 구간(`외력 토크 상승·그리퍼 접촉 시점 ~ 결속 완료`):** **어떠한 궤적 압축도 가하지 않고 `50Hz` 원시 시계열(`raw_contact_50hz.parquet`: 관절각, EEF 포즈, 그리퍼 폭·전류, `E0509` 6축 추정 외력/토크, `D405` 동기화 프레임 인덱스)을 100% 무압축 보존**하여 `전략 03` `LeRobot ACT` 학습 시 미세 순응 감각이 소실되지 않게 합니다.
3. **핵심 승부수 — `Anchor Pose` 의도적 오차 기반 '오프셋 복구 마이크로 시드' 대량 생성:**
   - 사람의 1~2회 시연은 정중앙에서 매끄럽게 들어가는 이상적 궤적뿐이므로, 실기에서 시작동작이 `8~12mm`만 어긋나 도착해도 순수 `ACT`는 미경험 상태에 빠져 레일 모서리에 박히거나 멈춰버립니다.
   - 이를 원천 타파하기 위해 `DGX Spark` `Isaac Lab`에서 **`Anchor Pose`에 의도적 초기 섭동(`dx, dy, dz ∈ [-15, +15] mm`, `droll, dpitch, dyaw ∈ [-5°, +5°]`) 및 경미한 초기 레일 걸림 상태**를 무작위 샘플링한 뒤, 주력 교사 **`Gemini 4 Carbon`**에 **`D405` 근접 RGB-D 프레임 + 정상 `Micro Seed Pack`**을 입력하여 **"틀어진 오프셋 상태에서 타겟 립을 재정렬 → 안전 진입(끼임 감지 시 `1cm` 수평 후퇴 후 각도 교정 재진입)"하는 복구 마이크로 시드**를 생성하게 합니다.
   - 물리 `Sub-Verifier`를 통과한 복구 시드들은 **`Isaac Lab SkillGen`**에 투입해 외형·조명·초기 오차가 변주된 수백 건의 고품질 접촉 데모로 증폭하여 `전략 03` `Base IL` 학습 데이터셋으로 직결합니다.

```json
{
  "target_device": "color_laser_mfp",
  "task_id": "TASK_3_TONER_WEIGH",
  "schema_version": "V1.0_micro_focus",
  "workcell_zones": ["Zone_C", "Zone_L"],
  "subskills": [
    {
      "subskill_id": "3-A",
      "motion_tier": "macro_fixed_starting_motion",
      "zone": "Zone_C",
      "mutex_lock_required": "FRONT_TONER_BAY",
      "owner": "human_fixed_moveit2_code",
      "llm_scope": "initial_d455f_keepout_verify_only",
      "delivers_to_anchor": "anchor_3B_toner_front"
    },
    {
      "subskill_id": "3-B",
      "mini_brain_index": 5,
      "motion_tier": "micro_learning_battleground",
      "zone": "Zone_C",
      "artifact_target": "subskill_3B_toner_extract.trt",
      "learning_paradigm": "Base_IL_ACT",
      "anchor_pose_start": {
        "frame": "toner_slot_center_handle",
        "offset_cm": [0.0, -10.0, 0.0],
        "settle_wait_sec": 0.3,
        "use_d405_closeup_reset": true,
        "perturbation_envelope": {"xyz_mm": 12, "rpy_deg": 4}
      },
      "micro_seed_spec": {
        "approach_rdp_mm": 3,
        "approach_rdp_deg": 2,
        "contact_segment_uncompressed_hz": 50,
        "raw_trajectory_file": "raw_contact_50hz.parquet",
        "generate_offset_recovery_seeds": true
      },
      "constraint": "single_arm_center_handle_roll0_pitch0_linear",
      "micro_ps_milestones": ["aligned_center_handle", "gripped_silicone_pad_stable", "cleared_bay_5cm", "extracted_level_free"],
      "sub_verifier": "gripper_current_ok && payload_420_480g_detected"
    },
    {
      "subskill_id": "3-C",
      "motion_tier": "macro_fixed_starting_motion_plus_tier1_ocr",
      "zone": "Zone_L",
      "owner": "human_fixed_scale_placement_plus_orin_vllm_voting_ocr",
      "scale_settle_after_release_sec": 1.5,
      "delivers_to_anchor": "anchor_3D_toner_slot_front"
    },
    {
      "subskill_id": "3-D",
      "mini_brain_index": 6,
      "motion_tier": "micro_learning_battleground",
      "zone": "Zone_C",
      "artifact_target": "subskill_3D_toner_insert.trt",
      "learning_paradigm": "Base_IL_plus_IsaacLab_Residual_RL",
      "anchor_pose_start": {
        "frame": "toner_slot_rail_entry",
        "offset_cm": [0.0, -10.0, 0.0],
        "settle_wait_sec": 0.3,
        "use_d405_closeup_reset": true,
        "perturbation_envelope": {"xyz_mm": 15, "rpy_deg": 5}
      },
      "micro_seed_spec": {
        "approach_rdp_mm": 2,
        "approach_rdp_deg": 2,
        "contact_segment_uncompressed_hz": 50,
        "raw_trajectory_file": "raw_contact_50hz.parquet",
        "generate_offset_recovery_seeds": true,
        "jam_backoff_recovery_cm": 1.0
      },
      "constraint": "rail_tolerance_pm5mm_roll0_pitch0_torque_guard",
      "micro_ps_milestones": ["aligned_slot_lip", "entered_rail_20pct", "pushed_80pct_no_jam", "seated_full_click"],
      "sub_verifier": "slot_seated_depth_ok && joint_external_torque_below_limit"
    },
    {
      "subskill_id": "3-E",
      "motion_tier": "macro_fixed_starting_motion",
      "zone": "Zone_C",
      "owner": "human_fixed_arc_close_90deg",
      "releases_mutex_lock": "FRONT_TONER_BAY"
    }
  ]
}
```

> [!TIP]
> **세부동작 `LeRobot ACT` 학습 데이터 오염 차단 2대 필수 규칙 (`전략 03` 공통 강제)**
> 1. **`motion_active` Dead-time 자동 트리밍:** 안 B 오프라인 실행 중 교사 LLM API의 추론 대기 정지 구간(`10~25초` 속도 `0` 구간)이 그대로 기록되면 소형 두뇌가 실기 접촉 직전에 멍하니 멈추는 현상을 학습합니다. 데이터 로거는 반드시 `||v_eef|| > ε_v` 또는 `|Δgripper| > ε_g`인 **`motion_active == true` 구간만 자동 슬라이싱**하여 저장합니다.
> 2. **`REF_ARUCO_BASE` 기준 분리 녹화 (ArUco Shortcut Learning 원천 차단):** `D405` 근접 학습 영상 안에 복합기 본체 부착 대체 마커가 노출된 채로 `ACT`(`Visuomotor`)를 학습시키면, 신경망이 실제 슬롯 형상 대신 마커 모서리만 컨닝하다가 `W4` 마커 제거 즉시 붕괴합니다. 모든 최종 학습 시드는 **바닥 고정 기준 마커(`Zone C` `REF_ARUCO_BASE`) + 물리 고정 지그 오프셋**만 참조하고 본체 마커가 없는 클린 실물/렌더링 상태에서 녹화합니다.

### 4.3 사전 안전 거부 게이트 (`AMP1` 차용) 및 미세 접촉 에러 복구 루프

- **고정 시작동작 최초 1회 기구 간섭 검증:** 사람이 티칭한 시작동작 전 구간을 `5cm / 20°` 간격으로 정밀 보간하여 **IK 해 존재성 · 특이점 여유도 · `Zone C` 복합기 본체 및 `90°` 개방 전면 커버 · 손목 위 `D455f`(`124×29×26.8mm`) + L브래킷 + 그리퍼 `D405` 외곽 부피 Keep-out**을 오프라인에서 1회 완결 검증한 뒤 동결합니다.
- **세부동작 마이크로 가드 및 구조화 에러 피드백:** 안 B `move_eef` 실행 시 매 스텝 미세 IK·Keep-out·관절 각속도·**`E0509` 외력 토크 상한**을 감시합니다. 슬롯 레일 편심 접촉으로 토크 가드가 트립되면 단순 실패 종료 대신 **`AMP1`식 구조화 에러 문자열**(`"REJECTED at keypose[2]: external_torque_exceeded (Fy=+14.2N, Mx=-2.1Nm) near left_rail_lip; auto_backed_off -10mm along approach_axis"`)을 교사 LLM에 즉시 반환해 각도 미세 교정 후 재진입 복구 궤적을 유도합니다. *(원논문에서 에러 복구 피드백 유무가 `87.0% → 96.3%`의 차이를 만듦)*

### 4.4 `Isaac Lab` 마이크로 RL 보상 · 커리큘럼 자동 튜닝 코치 (`Phase 1 ~ 2` 공통)

좁은 공차와 하중 변화가 걸리는 4대 핵심 접촉 소형 두뇌(`1-C` `Zone R` 빈 박스 `Z_stack` 적층, `2-A` `ADF` 끝단 삽입, `3-D` `±5mm` 토너 레일 재장착, `4-B` 중량 카세트 하부 결속)의 최종 강인성은 `전략 03`의 **`Base IL` 위에 얹는 `Isaac Lab RSL-RL` Residual RL**($\pi_{\text{total}} = \pi_{\text{IL}} + \alpha \Delta\pi_{\text{RL}}$)에서 완성됩니다. 접촉 RL에서 가장 많은 시행착오가 발생하는 보상함수·커리큘럼 설계에 **`Claude Opus 5.5` 및 `Gemini 4 Neon`**을 오프라인 RL 코치로 투입합니다.

- **교사 입력 (RL 배치 진단 리포트 JSON):** `Isaac Lab` 1회 학습 배치(`4,096` 병렬 환경) 종료 후 자동 집계된 **4단계 마이크로 `PS` 구간별 탈락률**(`aligned → entered_20pct → pushed_80pct → seated_full`), 평균 끼임 정체 스텝 수, 피크 측면 반력/토크, 삽입 진행 깊이 변화량(`Δd`), 잔류 자세 오차(`roll/pitch/yaw`) 히스토그램, Residual 보정 크기($\|\alpha \Delta\pi_{\text{RL}}\|$) 포화율.
- **교사 출력 (보상 수식 및 커리큘럼 Python 패치 PR):**
  1. **밀집 보상(Dense Reward) 병목 교정:** 예컨대 `3-D`가 레일 입구 `20%` 지점에서 토크 페널티를 피하려고 멈춰 서는 보상 해킹(Reward Hacking)이 포착되면 → 축 방향 순전진 보상(`k_prog * max(0, Δd)`) 가중치 상향 + 정체 시간 페널티(`-k_stall * I(|Δd| < 0.2mm)`) 신설 + 수평 이탈 페널티(`-k_tilt * (roll^2 + pitch^2)`) 조합 패치를 생성합니다.
  2. **자동 난이도 커리큘럼(Auto-Curriculum) 스케줄링:** 초기 Stage 1에서는 완화된 슬롯 공차(`±8mm`) 및 작은 `Anchor Pose` 초기 오차(`±5mm, ±1.5°`)에서 빠르게 `80%` 수렴을 달성시킨 뒤, Stage 2~3에서 실물 공차(`±5mm`) · 최대 초기 오차(`±15mm, ±5°`) · `Task 4-B` 카세트 용지 보충 중량 변동(`0.42 ~ 0.80 kg`) · 실리콘 패드/플라스틱 마찰계수 Domain Randomization으로 점진 확장하는 스케줄러 파라미터를 제안합니다.

### 4.5 `SOLVE`식 `Merge & Freeze` 동결 프로토콜 및 `Phase 2` 무손실 호환 계약

- **`Merge & Freeze` 규칙 동결 절차:** 각 세부동작 및 상위 관제 시나리오별 `3 세션 × 5 롤아웃` 실험 로그에서 **서로 다른 `≥ 2회` 이상의 롤아웃에서 일관되게 성능 향상이 입증된 규칙만** 추출하여 `When <관측 조건>: <보수적 행동 지침> (최대 재시도 N회)` 포맷(규칙당 `≤ 70단어`, 태스크별 `≤ 5규칙` + 전역 공통 `≤ 8규칙`)으로 `rules_frozen.md`에 영구 동결합니다. 런타임 중 온라인 자동 덮어쓰기는 엄격히 금지합니다.
- **`Phase 1 (안 B)` → `Phase 2 (안 A ml-amp)` 3대 무손실 호환성 계약:**

| 호환 계약 항목 | `Phase 1` (안 B 마이크로 하네스) 준수 표준 규격 | `Phase 2` (안 A `ml-amp` 마이크로 포팅) 무변환 재사용 방식 |
| :--- | :--- | :--- |
| **① 관측 · 행동 텐서 스키마** | `q(6)`, `dq(6)`, `gripper_width(0~109mm)`, `gripper_current`, `ext_wrench(6)`, `ee_pos/quat`, `cam_d405/d455f/d555` + `K/T_extrinsic`, 출력 `Abs. EEF` / `joint_pos_target` | `ml-amp` `LinkClient` `/sim/step` 표준 관측 패킷(`amp.link.obs.pack_observation`)과 1:1 무손실 매핑 |
| **② 초미세 `Micro Seed Pack`** | `~/datasets/team6_JIKJI/02_training_ready/04_robot_micro_lerobot/micro_seed_packs/subskill_<ID>/seed_XX/{keyframes_d405/*.png, micro_keyposes_3mm.json, raw_contact_50hz.parquet, anchor_pose.json}` | `ml-amp` 기동 시 `--workspace/human_seed/` 경로로 디렉터리 통째로 읽기 전용 마운트 |
| **③ 동결 지식 뱅크 (`Frozen Rules`)** | `artifacts/models/releases/rules_frozen.md` (Drive `08_학습모델_동결규칙_및_검증리포트` 공식 출하본) | `ml-amp` 초기 `--workspace/notes.md` 시드 주입 및 **`DGX` / `Orin` 독립 로컬 `vLLM Service` 시스템 프롬프트**에 동시 배포 |

---

## 5. `Phase 1 → Phase 2` 전환 게이트 (`Master PRD Gate 1 [W2 말]` 연동 `Go / No-Go`)

안 A(`ml-amp` 직접 포팅)는 본 과제 6주 Core 실기 완주 일정을 침범하지 않도록, **`W2` 말 `Master PRD Gate 1` 시점에 아래 4대 정량 기준을 모두 통과했을 때만 공식 착수**합니다.

| 게이트 판정 축 | 통과 기준 (`Go` 조건 — `W2` 말 판정) | 미달 시 안전 폴백 조치 (`No-Go` 시) |
| :--- | :--- | :--- |
| **1. 고정 시작동작 `Anchor Pose` 배달 정밀도** *(Master PRD `Gate 1` 직결)* | 파일럿 Task(`Task 4`의 `4-A → 4-B Anchor` 또는 `Task 3`의 `3-A → 3-B/3-D Anchor`)에서 사람 고정 시작동작이 손목 `D455f` 간섭 없이 **`Anchor Pose` 기준 `≤ ±10mm, ±3°` 이내로 연속 `5/5회` 무충돌 도달** | 시작동작 웨이포인트·물리 고정 지그(`Zone C/H`) 및 `D455f` Keep-out 마진 즉시 보정 |
| **2. 세부동작 오프셋 복구 시드 실효성 검증 *(★ 핵심 게이트)*** | **`4-B`(중량 카세트 하부 슬롯 결속)** 또는 **`3-D`(`±5mm` 토너 레일 재장착)**에서 `Anchor Pose`에 의도적 오차(`±10~15mm, ±3~5°`)를 부여한 상태로부터 안 B가 **`D405` 근접 재측정 + 미세 정렬로 연속 `4/5회` 성공** 및 `Isaac Lab SkillGen` 변형 시드 **`20건+` 자동 생성** 완료 | `D405` `query_points` 좌표 변환 · 미세 `Abs. EEF` 부분 축 잠금 · `Sub-Verifier` 임계치 디버깅에 집중 (안 A 포팅 보류) |
| **3. 마이크로 API 비용 및 `Merge & Freeze` 통제** | `Anchor Pose` 출발 단축 효과로 `Gemini 4 Carbon` 기준 마이크로 에피소드당 평균 비용 **`≤ $0.5 / ep`** 달성, `rules_frozen.md` 적용 후 마이크로 `PS` 또는 성공률 정량 개선 확인 | `Micro Seed` 키프레임 수 압축 및 에피소드 최대 호출 스텝 상한(`≤ 6 steps`) 축소 |
| **4. 6주 Core 트랙 일정 무침범 여부** | Master PRD `Gate 1 [W2 말]` 필수 요건(`[파트 A]` 학생 모델 `Orin TensorRT` 추론 통과, `[파트 B]` `ArUco Stub` 포인터 위치 검증 통과, `Base IL` 1차 학습 착수) 지연이 `0`이고 `DGX Spark`에서 안 A 독립 개발 가능 | 본 과제 **`Gate 2 [W4 말 · 4대 Core 단독 ≥85~90%]` 달성 이후(`W5~` 또는 차기 과제)로 안 A 포팅 이관** (안 B + RL 코치 체제로 Core 완주 무지장) |

---

## 6. [Phase 2 · 후속] 안 A: `apple-aiml-research/ml-amp` 마이크로 에피소드 포팅 및 장기 플랫폼화

`W2` 말 게이트를 통과하면, 안 B의 정형 2-Tool JSON 인터페이스만으로는 도달하기 어려운 **고난도 미세 접촉 승부처** — ① 지속형 Python 커널에서 `D405` 3D 점군·표면 법선을 직접 연산하는 비파지(Non-Prehensile) 접촉 트릭 창발, ② `amp practice` 자율 연습을 통한 실행 가능한 `.py` 미세 접촉 시드 생성기 구축, ③ 타 로봇·차기 과제 100% 공용 플랫폼 자산화 — 를 달성하기 위해 `ml-amp`를 **`Anchor Pose` 즉시 시작 마이크로 에피소드 구조**로 `DGX Spark` `Isaac Lab`에 포팅합니다.

### 6.1 `ml-amp` 마이크로 포팅 시스템 아키텍처 (공식 소스코드 구조 기반)

`apple-aiml-research/ml-amp`는 상위 에이전트 코어(`Agent Loop` · `Python Sandbox` · `amp.robot_server` · `AMP1+ Practice`)와 하위 물리 시뮬레이터 백엔드(`amp.link.LinkClient`)가 **순수 표준 HTTP 프로토콜(`/sim/hello`, `/sim/robot`, `/sim/step`)**로 완전 격리되어 있어 코어 수정 없이 어댑터 4종만으로 깔끔하게 결합됩니다.

```mermaid
flowchart TB
    subgraph Core["ml-amp 상위 코어 (무수정 그대로 활용 — DGX Spark 오프라인 전용)"]
        AG["Agent Loop (Claude Opus 5.5 · Gemini 4 Neon/Carbon)\n+ 지속형 Python Sandbox + AMP1+ Practice (--workspace)"]
        RS["amp.robot_server\n(Sensing · Perception · Motion SDK + 내장 Chain FK/IK · 충돌 구체 검사기)"]
        AG --> RS
    end

    subgraph Adapter["JIKJI 전용 마이크로 포팅 어댑터 (src/amp/robots/isaaclab_jikji/)"]
        E1["1. embodiment_e0509.py (~80줄)\nE0509 + RH-P12-RN + D405/D455f/D555 + 손목 D455f 외곽 충돌 구체 등록"]
        E2["2. isaaclab_link_client.py (~250줄)\n범용 Isaac Lab HTTP LinkClient + Anchor Pose ±랜덤 오차 즉시 리셋 훅"]
        E3["3. human_seed_to_workspace.py\nPhase 1 초미세 Micro Seed Pack & rules_frozen.md -> --workspace 마운트"]
        E4["4. amp_to_skillgen_lerobot.py\nSub-Verifier 통과 Trace -> 접촉 50Hz 무압축 보존 HDF5 & LeRobot 추출"]
    end

    RS <-->|"표준 HTTP Link (/sim/hello, /sim/robot, /sim/step)"| E2
    E1 --> E2
    E3 --> AG
    E2 --> E4
    E4 --> GYM["전략 03: Isaac Lab (ACT + RSL-RL) 단련 -> Isaac Sim 관절형 복합기 USD 체이닝"]
```

### 6.2 구현 대상 4대 어댑터 모듈 엔지니어링 명세

1. **`embodiment_e0509.py` (`robots/robodojo/embodiment.py` 템플릿 기반, `~80줄`)**
   - `ArmSpec`(`E0509` 6-DOF, 작업반경 `900mm`, 가반하중 `5kg`, `Kinematics(kind="chain", description_sha256=urdf_sha)`), `GripperSpec`(`RH-P12-RN`, `stroke_m=0.109`, 고마찰 실리콘 패드 팁 프레임), `CameraSpec`(`cam_d405` 그리퍼 근접, `cam_d455f` 손목 상단, `cam_d555` `Zone G` 외부 고정)을 선언합니다.
   - **★ 필수 외곽 충돌 구체(`robot_spheres`) 1순위 등록:** 손목 플랜지 상단 후면 L브래킷으로 돌출된 **`RealSense D455f`(`124 × 29 × 26.8 mm`) + 브래킷 볼륨**과 그리퍼 고정부 측면 **`D405` 볼륨**을 다중 충돌 구체로 정밀 근사해 등록합니다. 이를 통해 `Zone C` 전면 커버 `90°` 개방 내부의 좁은 토너 베이(`3-B`, `3-D`)에서 교사 LLM이 미세 각도 보정 코드를 실행할 때 상단 하우징과의 카메라 간섭을 `amp.robot_server` 단에서 사전 차단합니다.
2. **`isaaclab_link_client.py` (`robots/robolab/client.py` + `amp/link/client.py` 기반, `~250줄`)**
   - `Isaac Lab` `ManagerBasedRLEnv` 시뮬레이션 루프 내부에서 `/sim/hello` → `/sim/robot` → `/sim/step` HTTP 핸드셰이크를 중계합니다.
   - **★ 마이크로 에피소드 즉시 리셋 훅 (`Anchor Pose Reset Hook`):** 환경 `reset()` 호출 시 로봇을 베이스 홈 자세로 보내지 않고, **타겟 서브-스킬(`1-A ~ 4-B`)의 `Anchor Pose + 샘플링된 초기 섭동(±10~15mm, ±3~5°)` 상태**로 관절·물체를 0초 만에 즉시 텔레포트 리셋합니다. 허공 접근 시간 `0초`, 100% 미세 접촉 물리 상호작용만 집중 연습합니다.
   - **범용 재사용 설계:** 복합기 고유 상태 로직을 클라이언트 코드에 하드코딩하지 않고 환경 설정 YAML로 주입받아, 향후 어떤 `Isaac Lab` 태스크에도 무수정 재사용 가능하게 유지합니다.
3. **`human_seed_to_workspace.py` (`Phase 1` 자산 무손실 직결기)**
   - `Phase 1`(안 B)에서 검증된 초미세 `Micro Seed Pack`(`D405` 클로즈업 키프레임 + `2~5mm` 접근 키포즈 + 접촉 구간 토크 프로파일)과 `rules_frozen.md`를 `./workspace/human_seed/` 및 `./workspace/notes.md`로 자동 배치하여 `uv run amp practice fewshot --workspace ./workspace` 한 줄로 미세 접촉 자율 연습을 즉시 가동합니다.
4. **`amp_to_skillgen_lerobot.py` (`50Hz` 무압축 미세 궤적 보존 추출기)**
   - 물리 `Sub-Verifier`를 통과하고 `motion_active` 트리밍을 마친 성공 에피소드들을 **접촉 구간 `50Hz` 원시 제어·토크 시계열 손실 없이** `subskill_<id>.hdf5`(`SkillGen` 입력용) 및 `LeRobotDataset v2` 포맷으로 변환하여 `전략 03` 소형 두뇌 학습 파이프라인에 공급합니다.

### 6.3 `Phase 2` 전용 세부동작 고부가 돌파 기법 2선

1. **비파지(Non-Prehensile) · 미세 접촉 트릭 자율 코드 탐색 (`AMP1+` 최고 강점 활용):**
   - **`Task 1-A` (`Zone C` 인바디 배지부 `PaperEdgeAssist` 들뜸 유도):** 배지된 소량 용지가 트레이 바닥에 납작하게 밀착되어 핀치 틈이 보이지 않을 때, 고마찰 실리콘 패드 끝단으로 용지 상면을 수직 경하중(`~2~3N`)으로 살짝 누른 채 `10~15mm` 뒤로 수평 스윕하여 앞단 모서리 들뜸(Buckling)을 만든 뒤 핀치 파지하는 비파지 마이크로 스킬을 Python 코드로 자율 실험·발굴합니다.
   - **`Task 3-D` (`±5mm` 토너 레일 걸기) & `Task 2-A` (상단 `ADF` 끝단 밀착 투입):** 완전 직선 진입 시 레일 입구 모서리 걸림이 빈발할 경우, `2~3°` 미세 피치 하향 각도로 하단 가이드 립에 카트리지/원고 끝단을 먼저 안착시킨 뒤 수평(`pitch = 0°`)으로 복원하며 밀어 넣는 인간 숙련공급 손기술을 시뮬레이션 실험으로 도출해 `.py` 시드 생성기로 자산화합니다.
2. **실기 `rosbag2` 미세 실패 블랙박스 부검 → 단일 소형 두뇌 핀포인트 `Orchestrated DAgger` (`W4 ~ W5` 실기 고도화 핵심):**
   - `W4` 실기 단독 검증(`Gate 2`) 또는 `Isaac Sim` 연속 체이닝 리허설 중 특정 서브-스킬에서 반복 실패가 포착되면(예: `3-D` 토너 재장착이 `70%` 깊이에서 우측 편심 토크로 정지, 또는 `1-C` `Zone R` 빈 박스 적층 중 `Z_stack` `25mm` 이상에서 종이 앞코 말림 발생), 전체 시스템을 뜯어고치지 않습니다.
   - 실패 시점 전후 `3초` 구간의 **`rosbag2` 블랙박스(`D405` 클로즈업 RGB-D 시퀀스 + EEF 3D 궤적/자세 편차 + `RH-P12-RN` 전류 + `E0509` 6축 외력 추정치)**를 **`Claude Opus 5.5` / `Gemini 4 Neon`**에 투입해 근본 물리 원인을 정밀 부검합니다.
   - 진단 결과에 따라 **`Isaac Lab`에 동일한 실패 직전 마이크로 상태를 재현한 뒤 `ml-amp`가 개입(`Orchestrated Override`)하여 복구 시연(`30~50건`)만 핀포인트 회수(`DAgger`)**하거나 `RSL-RL` 보상 가중치를 패치하여 **문제가 된 소형 두뇌 단 1개(`subskill_*.trt`)만 재컴파일·핫스왑 교체**합니다 (`team7_pinky` 모듈형 분리의 최대 이점).

### 6.4 타 로봇 · 차기 과제 영구 재사용 가이드 및 라이선스 격리 정책

- **타 로봇 `≤ 1일` 확장성:** 범용 `isaaclab_link_client.py`는 한 줄도 고치지 않고 영구 재사용합니다. 향후 `Option 3`의 `쏘암 101`(`SO-ARM101`)이나 차기 과제의 `UR`·양팔 로봇 등으로 확장할 때는 해당 로봇 URDF와 **`embodiment_<robot>.py` (`~80줄`) 설정 파일 1개**만 추가하면 동일한 마이크로 연습·시드 증강 플랫폼이 즉시 기동됩니다.
- **`Apple Sample Code License` 완전 격리 아키텍처:** `ml-amp` 오픈소스는 연구 및 사내 R&D 학습 데이터 생성용 수정·활용이 허용되나 명시적 특허 라이선스 조항이 제한적이므로, **오직 `DGX Spark` 오프라인 학습·시뮬레이션 서버 내부의 '데이터·보상 코칭 도구'로만 격리 운용**합니다. 실기 엣지 런타임(`Jetson AGX Orin 64GB`)에는 `ml-amp` 소스코드나 런타임 의존성을 일절 탑재하지 않고, **순수 자체 학습 가중치(`subskill_*.trt`)와 자체 텍스트 규칙(`rules_frozen.md`)만 배포**하여 라이선스 오염 가능성을 구조적으로 `0%`로 차단합니다.

---

## 7. Tier 1 상위 관제 허브(`Control Tower`) ↔ 독립 로컬 `vLLM Service` · 토너 무게 DB · `Task 4` 이중 인터락 상세 규격

실전 운용 호스트(`DGX Spark` 가상/1차 실기 `Sim-to-Real` & `Jetson AGX Orin 64GB` 최종 엣지)에서는 **`6. Control Tower`(`modules/control_tower`: 웹 UI + ROS 2 오케스트레이터 + 토너 무게 DB + `Task 4` 확인 게이트)**와 **`5. vLLM Service`(`modules/vllm_service`: `ROS 2` 의존성 `0%` 순수 HTTP `:8000` 추론 서버)**를 직교 분리하여 구동합니다. 덕분에 평소 개발 시에는 Docker 없이 Bare-Metal(`.venv`)로 즉시 실행하고 `Orin` 이식 시에만 코드 수정 `0줄`로 컨테이너 패키징하며, `vLLM`이 꺼져 있어도 원클릭 Task 실행과 안전 인터락·무게 DB가 100% 정상 작동합니다.

```mermaid
flowchart TB
    TEACH["오프라인 프론티어 교사 3종 (DGX Spark: modules/training/teacher_coach)\nGemini 4 Carbon · Gemini 4 Neon · Claude Opus 5.5"] -->|"시뮬/실기 부검 & SOLVE Merge-and-Freeze\n(>=2회 검증 · 태스크당 <=5규칙 동결)"| FROZEN["동결 지식 출하본\nartifacts/models/releases/rules_frozen.md"]

    UI["작업자 브라우저 / CLI: JIKJI Mission Control\n• 단일 Core Task 원클릭 실행 [주력 · vLLM 무관 동작] / 자연어 명령 / Option 4 연속 큐\n• 실시간 상태 스트림 · 4색 토너 무게(g)/잔량(%) 보드 · Task 4 [용지 보충 완료] 입력"]

    subgraph HostStack["실전 운용 호스트 공통 스택: DGX Spark (Sim/Real) & Jetson AGX Orin 64GB (Unified 64GB RAM)"]
        CT["[6. Control Tower] Tier 1 무의존 단일 프로세스 관제 허브 (ThreadingHTTPServer + 10Hz SSE + rclpy)\n• 단일 창구 중계기 (ROS 2 <-> HTTP :8000) & vLLM OFF 안전 Fallback\n• Task 4 작업자 [용지 보충 완료] 신호 중계 (s2_latch_token 발급 SSOT는 Robot Runtime)"]
        VLLM["[5. vLLM Service] 독립 로컬 VLM 2-단 서버 (:8000 게이트웨이 <-> :8001 vllm serve · ROS 2 비의존)\n• 공식 표준 모델: Qwen3-VL-4B-Instruct (FP16 주력 / 8B-AWQ) · --max-num-seqs 5 독립 병렬 보팅\n• 실효 <=25.6GB 엄격 상한 격리 (DGX 0.21 .venv / Orin 0.40 Docker)"]
        DB[("Control Tower 토너 무게 이력 DB\n$JIKJI_ARTIFACTS_DIR/toner_db/toner_history.db\n(SQLite + JSONL + CSV 3중 영속화)")]
        VIS["[4. Robot Runtime] 실시간 비전 (전략 01 · 02)\n파트 A 학생 YOLO 로컬 TensorRT + 순정 hand/person (30Hz)\n파트 B Hand-Eye TF2 · Z_stack · 3D 점유 · Anchor D405 리셋"]
        FSM["[4. Robot Runtime] Tier 2 고속 실행기: ROS 2 로컬 FSM & 하드 인터락\n• 전면 3구역(배지/토너/급지) Mutex Lock\n• Task 4 이중 확인 게이트 (UI 확인 AND 비전 >=2.0s CLEAR+has_paper)\n• Sub-Verifier / Task Verifier"]
        RT["[4. Robot Runtime] 동작·안전 계층 (30~50Hz 최우선 실시간 보호)\n사람 고정 시작동작 + 7대 접촉 소형 두뇌(호스트별 로컬 subskill_*.trt) + 3중 안전 래퍼"]
    end

    FROZEN ==>|"시스템 프롬프트 & 판정 규칙 마운트"| VLLM
    UI <-->|"REST / WebSocket"| CT
    CT <-->|"HTTP (localhost:8000)\n정지·비동기 시점만 호출"| VLLM
    CT ==>|"Task 단위 Action 지령 & Task 4 확인 신호 직결"| FSM
    FSM -- "저울 LCD 5~7프레임 / UNKNOWN_OBJECT 자문 요청 (ROS 2)" --> CT
    CT -- "확정 무게(g) · 잔량(%) · 3단계 판정 기록" --> DB
    DB -- "실시간 이력 보드 동기화" --> CT
    VIS ==>|"1선 안전(HUMAN_PRESENT/CLEAR) & 3D 오차 리셋"| FSM
    FSM ==> RT
```

### 7.1 `Jetson AGX Orin 64GB` 메모리 · 실시간 주기 격리 계약 (`Zero-Interference Contract`)

단일 `Jetson AGX Orin 64GB`(CPU-GPU 통합 공유 메모리 `64GB`) 위에서 비전·제어·소형 두뇌와 로컬 `vLLM`이 동시 상주하므로, **`vLLM`의 KV 캐시 확장이나 디코딩 스파이크가 실시간 로봇 제어 루프(`30~50Hz`)를 단 `1ms`도 지연시키지 못하도록** 아래 하드웨어·소프트웨어 격리 계약을 강제합니다 (`전략 01` 추론 예산과 100% 정합).

| 런타임 계층 (`Orin 64GB` 상주) | 통합 메모리 할당 상한 | 실행 주기 · 우선순위 | 실시간 간섭 차단(Isolation) 강제 수칙 |
| :--- | :---: | :---: | :--- |
| **1. OS · ROS 2 DDS · 카메라 DMA 버퍼**<br>(`D405` USB3 + `D455f` 분리 USB3 + `D555` `PoE` Fast DDS) | **`~8.0 GB`** | 상시 커널/데몬 | `D405`와 `D455f` 물리 USB 컨트롤러 분리, `D555`는 온칩 `Vision SoC V5` 처리로 `Orin` GPU 부하 `0%` |
| **2. 실시간 비전 (`[파트 A]` + `[파트 B]`)**<br>(학생 `YOLO TensorRT` FP16 + 순정 `hand/person` + Depth/복셀) | **`~6.5 GB`** | **`30 Hz`**<br>(CUDA High Priority) | 고정 배치(`batch=1`) 정적 TensorRT 엔진 프리얼로케이션(런타임 동적 `cudaMalloc` 금지) |
| **3. 7대 접촉 소형 두뇌 (`subskill_*.trt`) & Tier 2 로컬 FSM**<br>(`MoveIt2` / `dsr_ros2` 실시간 서보·안전 클램핑) | **`~5.5 GB`** | **`30 ~ 50 Hz` (최우선)**<br>(`SCHED_FIFO` / RT 스레드) | 7개 소형 두뇌 `*.trt` 엔진 상주(또는 작업 시작 전 선로드), 신경망 추론 `≤ 5ms` 보장 |
| **4. 독립 로컬 `vLLM Service` (`modules/vllm_service`)**<br>(공식 표준 **`Qwen3-VL`**: `4B-Instruct FP16` 주력 / `8B-Instruct 4-bit AWQ`) | **`≤ 25.6 GB`**<br>*(`4B-FP16` 구동 시 `< 12GB`)* | **비동기 이벤트 구동**<br>(`0.5 ~ 2.5s / call`) | • **실효 `≤ 25.6GB` 하드 캡** 고정 (`Orin Docker`: `0.40`, `DGX .venv`: `0.21` ≈ `25.4GiB` — `ADR-002`)<br>• `:8000` 게이트웨이 ↔ `:8001` 엔진 2-단 분리 및 `--max-model-len 4096 --max-num-seqs 5 --enforce-eager`로 저울 5장 독립 병렬 추론(`~0.6s`, 확증 편향 차단) 및 그래프 재컴파일 스파이크 봉쇄 |
| **5. 시스템 안전 여유분 (Headroom)** | **`~14.4 ~ 18.4 GB`** | OOM 방어 마진 | 장시간 시연(`Option 4` 연속 멀티 Job 및 `rosbag2` 녹화) 시 스왑(`swap`) 발생 `0%` 보장 |

> [!CAUTION]
> **Tier 1 `vLLM` 비간섭 3대 절대 불변칙 (`Critical-Path Isolation`)**
> 1. **모션 중 동기 블로킹 호출 금지:** 로봇팔이 이동 중이거나 7대 접촉 소형 두뇌(`subskill_*.trt`)가 `30~50Hz` 접촉 제어를 수행하는 도중에는 **절대로 `vLLM` 응답을 기다리는 동기 호출을 걸지 않습니다.**
> 2. **서브-스킬 바통 터치 비개입:** 단일 Task 내부의 전환(예: `Task 1`의 `시작동작 → 1-A 파지 → 1-B 빈 박스 앞 이송 → Anchor D405 리셋 → 1-C Z_stack 적층`)은 `vLLM`을 거치지 않고 **Tier 2 고속 `ROS 2 로컬 FSM`과 물리 `Sub-Verifier`가 수 밀리초 내 직접 전환**합니다.
> 3. **정지 상태 비동기 호출 원칙:** `vLLM`은 오직 ① 작업 시작 전/완료 후 Task 디스패치, ② 비전 이상(`UNKNOWN_OBJECT`, `SCENE_BLOCKED`) 감지로 Tier 2 FSM이 로봇을 이미 안전 정지(`HOLD`)시킨 상태에서의 예외 판정, ③ `Task 3-C` 전자저울 안착·그리퍼 이완 후 정지 대기(`1.5s`) 상태에서의 LCD 다중 프레임 판독, ④ **[`ADR-007` Level 3 확장]** `OBS_* / Anchor Pose` 정착 또는 외력 컷오프 후퇴 정지 시점에서의 **1-Pass `2D 어포던스([0,1000] bbox+point) 지정 & 4축 단방향 제어·안전 파라미터 조율(`POST /v1/ground_and_parameterize`)** 시에만 호출됩니다 *(상세 계약: [`ADR-007`](../../09_결정기록_및_계약/adr/ADR_007_20261230_Level3_vLLM_2D시각어포던스_제어안전파라미터조율_및_이중비전_확정.md) 및 [`C01`](../../09_결정기록_및_계약/contracts/C01_vllm_level3_grounding_and_tuning_v1.md))*.

- **교사 → `Orin vLLM` 전이 4대 지식 카테고리 (`AMP1+` Cross-Model Memory Transfer `19.3% → 45.4%` 원리 적용):**
  1. **Task 디스패치 & `Task Verifier` 전제조건 규칙:** 단일 Task 단독 실행 전 확인 사항(전면 3구역 `Mutex Lock` 해제 여부 등) 및 `Option 4` 연속 큐 실행 시 이전 Task 물리 종료 검증 기준.
  2. **비동기 시각 예외(`UNKNOWN_OBJECT` / `SCENE_BLOCKED`) 판정 규칙:** 커버 개방 각도 부족·강한 반사광으로 슬롯 경계가 모호할 때 무리한 진행 대신 `WAIT` 및 관찰 미세 재촬영(최대 2회) 지시, 위험 이물질 존재 시 `STOP` 발행.
  3. **`Task 4` 협업 급지 보수적 안전 규칙:** `Zone H` 카세트 주변 작업자 손·소지품 잔류 의심 시 무조건 `WAIT` 유지 *(단방향 Fail-Safe: `vLLM`은 진행을 보류시킬 권한만 가지며, 1선 순정 `hand/person` 비전의 `HUMAN_PRESENT` 잠금을 임의로 해제할 권한은 없음)*.
  4. **`Task 3-C` `Zone L` 전자저울 파란색 LCD 판독 보정 규칙:** 백라이트 하이라이트 번짐·소수점/단위(`g`) 구분·안정화 표시자 확인 및 다중 프레임 보팅 불일치 시 재촬영 프로토콜.
- **오프라인 사전 정량 검증:** `ml-amp`가 `OPENAI_BASE_URL` 표준 `vLLM` 엔드포인트를 기본 지원하므로, `Orin` 배포 전 `DGX Spark`의 `vllm_service/.venv`에서 표준 **`Qwen3-VL`(`4B-FP16` / `8B-AWQ`)**을 띄워 **`rules_frozen.md`(+ 핀포인트 LoRA) 적용 전/후 라우팅·예외·LCD OCR 정확도 향상폭(`목표 +15%p↑, 최종 ≥95% / OCR ≥98%`)**을 A/B 벤치마크로 먼저 입증하고 `DGX` 1차 실기(`mode=real`)까지 검증한 뒤 `Orin`으로 이식합니다.

---

### 7.2 `JIKJI Mission Control` 사용자 관제 인터페이스 및 ROS 2 디스패치 JSON 계약

현장 운용자(작업자)가 복잡한 터미널 명령 없이도 시스템을 직관적으로 지휘·감독하고 `Task 4` 협업 급지를 안전하게 수행할 수 있도록 외부 웹 프레임워크 의존성이 없는 표준 단일 프로세스 대시보드(**`JIKJI Mission Control` Web UI**, `ThreadingHTTPServer` REST + `10Hz SSE` + 백그라운드 `rclpy` 스레드 통합 — `ADR-002`)와 동등 기능의 ROS 2 CLI를 제공합니다.

#### (1) 3대 사용자 명령 운용 모드

| 운용 모드 | 위상 및 사용 시나리오 | `Orin vLLM` & Tier 2 FSM 처리 흐름 |
| :--- | :--- | :--- |
| **모드 A: 단일 Core Task 원클릭 단독 실행**<br>*(Single-Task Standalone Dispatch)* | **★ 실전 운용 및 `Gate 2 [W4 말]` 평가 주력 모드**<br>• `TASK_1_EJECT` (배지 수거 → `Zone R` 빈 박스 적층)<br>• `TASK_2_ADF_COPY` (상단 `ADF` 원고 투입 → `Copy` 클릭)<br>• `TASK_3_TONER_WEIGH` (단일 팔 토너 탈착·`Zone L` 계량·재장착, 슬롯 `K\|C\|M\|Y` 지정)<br>• `TASK_4_CASSETTE_COLLAB` (`Zone H` 카세트 인출 → 사람 보충 → 재장착) | UI 원클릭 정형 요청 → 사전 인터락(`Mutex Lock`, 안전 `CLEAR`) 즉시 확인 → Tier 2 `ROS 2 로컬 FSM` Action 서버로 지연 없이 단일 Task 디스패치 |
| **모드 B: 자연어 의도 라우팅**<br>*(Natural-Language Intent Routing)* | 작업자가 자유 발화 텍스트 입력 (예: *"마젠타 토너 꺼내서 무게 재고 기록해줘"*, *"배지함에 출력물 쌓였는데 우측 빈 박스로 옮겨"*, *"용지 비었으니 급지함 빼줘"*) | 로컬 `vLLM`이 `rules_frozen.md` 스키마 제약 디코딩(`Guided JSON Decoding`)으로 정형 디스패치 페이로드로 변환 (미지원 `Option`이나 모호한 지시는 실행 보류 후 UI 재확인 응답) |
| **모드 C: `Option 4` 연속 멀티 Job 시퀀스 큐**<br>*(Multi-Job Sequence Queue)* | `Gate 2` 통과 후 확장 시연 모드 (예: `[TASK_4_CASSETTE_COLLAB -> TASK_1_EJECT -> TASK_2_ADF_COPY -> TASK_1_EJECT]`) | 큐의 각 Task 사이에 물리·비전 **`Task Verifier`** 게이트를 강제 삽입해 이전 Task가 완전 종료(`Printer Ready`, 전면 커버 완전 폐쇄, `Mutex` 해제, 안전 자세 복귀)된 경우에만 다음 Task 디스패치 |

#### (2) ROS 2 통신 토픽 · 액션 매핑 및 정형 JSON 계약

| 인터페이스 경로 (ROS 2) | 통신 타입 | 방향 | 역할 요약 |
| :--- | :---: | :---: | :--- |
| `/jikji/mission_control/command_in` | `Topic (JSON String)` | Web UI/CLI → `Control Tower` | 원클릭 정형 명령, 자연어 지시, 일시정지(`PAUSE`), 작업 취소(`ABORT`) 수신 |
| `/jikji/tier1/dispatch_task` | `Action` (`jikji_interfaces`) | `Control Tower` → Tier 2 FSM | 검증된 단일 Task 실행 지령 발송, 진행 단계(`active_subskill`, `ps_stage`) 피드백 및 최종 `Task Verifier` 결과 수신 |
| `/jikji/tier1/exception_advisory` | `Service` (`jikji_interfaces`) | Tier 2 FSM → `Control Tower` *(↔ HTTP `vLLM`)* | 로봇 안전 정지(`HOLD`) 상태에서 `UNKNOWN_OBJECT` / `SCENE_BLOCKED` 크롭 이미지를 `Control Tower`가 받아 HTTP(`:8000`)로 `vLLM Service` 자문 후 **`PROCEED \| WAIT \| STOP`** 회신 |
| `/jikji/mission_control/operator_confirm` | `Service / Latched Event` (`jikji_interfaces`) | `Control Tower` Web UI → Tier 2 FSM | **`Task 4` 전용 `[용지 보충 완료]` 작업자 명시적 확인 신호** 직결 (시퀀스 토큰 검증 포함) |
| `/jikji/mission_control/status_stream` | `Topic (10Hz JSON)` | `Control Tower`/Tier 2 → Web UI | 현재 Task/서브-스킬, 5대 Zone 상태, 전면 3구역 `Mutex` 점유, 안전 등급(`CLEAR \| HUMAN_PRESENT \| SCENE_BLOCKED \| UNKNOWN_OBJECT`), 최신 4색 토너 무게 DB 요약 송출 |

- **① Tier 1 → Tier 2 Task Dispatch JSON 계약 예시 (`/jikji/tier1/dispatch_task` Goal Payload):**

```json
{
  "contract_version": "JIKJI_DISPATCH_V1.0",
  "dispatch_id": "disp_20261223_153012_004",
  "command_mode": "SINGLE_TASK_STANDALONE",
  "source_utterance": "옐로우 토너 무게 측정해서 이력 DB에 기록하고 다시 끼워줘",
  "target_device": "color_laser_mfp",
  "task_queue": [
    {
      "task_code": "TASK_3_TONER_WEIGH",
      "parameters": {
        "toner_slot": "Y",
        "scale_zone": "Zone_L",
        "require_front_mutex": "FRONT_TONER_BAY",
        "reinsert_after_weighing": true
      },
      "pre_check_requirements": [
        "workcell_safety_state == CLEAR",
        "front_3zone_mutex == UNLOCKED"
      ],
      "post_task_verifier": [
        "toner_weight_db_logged == true",
        "toner_slot_Y_seated == true",
        "front_cover_closed == true",
        "front_3zone_mutex == UNLOCKED"
      ]
    }
  ],
  "subskill_intervention_policy": "STRICT_LOCAL_FSM_ONLY"
}
```

- **② 비동기 시각 예외 판정 JSON 계약 예시 (`/jikji/tier1/exception_advisory` Response Payload):**

```json
{
  "contract_version": "JIKJI_ADVISORY_V1.0",
  "dispatch_id": "disp_20261223_161045_009",
  "active_task": "TASK_4_CASSETTE_COLLAB",
  "trigger_zone": "Zone_H",
  "trigger_reason": "UNKNOWN_OBJECT_NEAR_CASSETTE",
  "camera_source": "cam_d455f",
  "vllm_observation_summary": "보충된 A4 용지 묶음 상단 우측 모서리에 포장 비닐 조각으로 보이는 미등록 물체가 걸쳐 있음",
  "advisory_decision": "STOP",
  "recommended_fsm_action": "RESET_OPERATOR_CONFIRM_AND_ALERT_UI",
  "operator_ui_message": "[안전 보류] Zone H 급지함 위에 미등록 이물질이 감지되었습니다. 이물질 제거 후 [용지 보충 완료] 버튼을 다시 눌러주십시오.",
  "applied_frozen_rule_id": "RULE_T4_03_FOREIGN_OBJECT_ON_TRAY"
}
```

---

### 7.3 `Task 3-C` 외부 전자저울 다중 프레임 보팅 OCR 및 토너 무게 이력 DB 규격 (`Zone L`)

`Task 3`에서는 복합기 개조나 별도 배선 센서 부착 없이, `Zone L`(좌측 보조 테이블의 노란색·파란색 수평 라이저 단상 블록 위)에 고정된 **외부 상용 디지털 전자저울**과 그리퍼 `D405` + `[파트 A]` 비전 + Tier 1 로컬 `vLLM` 결합만으로 순수 카트리지 중량을 정밀 계량·아카이빙합니다.

#### (1) 수평 안착 · 완전 이완 · 다중 프레임 보팅 판독 프로토콜

1. **수평 직선 인출 및 비가림 수평 안착 (`3-B → 3-C`):** `3-B`(소형 두뇌 ⑤)가 우측 전방 `Zone C` 복합기의 목표 슬롯(`K / C / M / Y`) 토너 카트리지 중앙 손잡이(무게중심)를 단일 파지해 `Pitch/Roll 0°` 수평 인출한 뒤, `3-C` 시작동작으로 좌측 `Zone L` 전자저울의 **전방(`+X`) 스테인리스 짐판** 정중앙에 내려놓습니다. 이때 저울의 **파란색 백라이트 LCD 숫자창은 후방(`-X`, 로봇 베이스 방향)**을 향하도록 고정되어 있어 토너 본체나 그리퍼에 절대 가려지지 않습니다 (`Master PRD` 2.3절 `Zone L` 원칙).
2. **그리퍼 완전 이완 및 `1.5초` 정착 대기 (`Zero-Load Interference`):** `RH-P12-RN` 그리퍼를 유격 이상으로 넓게 이완하고 상방 `2~3cm` 미세 이격해 그리퍼 접촉 하중을 `0g`로 완전 분리한 뒤, 저울 내부 댐핑 및 LCD 숫자가 완전히 수렴하도록 **`t_scale_settle = 1.5s` 고정 안정화 대기**를 수행합니다.
3. **`D405` 다중 프레임 촬영 및 하이브리드 보팅 검증 (`Multi-Frame Majority Voting`):**
   - 그리퍼 `D405` 근접 시점으로 전면 파란색 LCD 영역을 `0.15초` 간격 **`N = 5` 프레임(필요 시 최대 `7` 프레임)** 연속 캡처합니다.
   - `[파트 A]` 경량 LCD ROI 검출·1차 숫자 OCR 결과와 Tier 1 로컬 `vLLM`(`rules_frozen.md`의 백라이트 번짐·소수점·단위 `g` 판독 규칙 적용) 판독값을 교차 대조하여, **`5`프레임 중 최소 `≥ 4`프레임의 판독값이 `±1.0 g` 이내로 일치할 때** 중앙값(Median)을 최종 확정 무게(`vision_ocr_weight_g`)로 채택합니다.
   - 만약 조명 반사로 프레임 간 편차가 `> 1.0 g`이거나 신뢰도가 미달이면, 손목을 측방/상방 `1cm` 미세 시프트하여 반사각을 피한 뒤 최대 `2회` 자동 재촬영합니다.
4. **잔량(`%`) 추정 및 교체 권고 의사결정:**
   - 슬롯별 공카트리지 실측 기준 중량 $W_{\text{empty}}$ 및 신품 만충 실측 기준 중량 $W_{\text{full}}$ (`~420 ~ 480 g` 구간 사전 실측 캘리브레이션 상수)을 기준으로 잔량 백분율을 산출합니다:
     $$\text{estimated\_remaining\_pct} = \operatorname{clip}\left(\frac{W_{\text{meas}} - W_{\text{empty}}}{W_{\text{full}} - W_{\text{empty}}} \times 100.0,\ 0.0,\ 100.0\right)$$
   - `estimated_remaining_pct >= 20.0%`이면 **`"REINSERT_OK"`**, `15.0% <= estimated_remaining_pct < 20.0%` 저잔량 주의 구간이면 **`"LOW_TONER_ALERT"`**(황색 알림), `< 15.0%` 교체 임계치 도달 시 **`"REPLACE_RECOMMENDED"`** 결정을 `Control Tower`(`modules/control_tower/toner_db`)에 기록해 `JIKJI Mission Control` 보드에 경보를 띄운 뒤(`전략 01`·`02`·`common.contracts.tier1_schemas` 단일 스키마), `3-D`(소형 두뇌 ⑥)로 원슬롯 `±5mm` 수평 재장착 및 `3-E` 커버 폐쇄를 완수하여 복합기를 즉시 사용 가능 상태로 복구합니다.

#### (2) 토너 무게 이력 DB 표준 스키마 (`SQLite` + `JSONL` + `CSV` 동시 영속화)

- **SQLite 테이블 DDL (`$JIKJI_ARTIFACTS_DIR/toner_db/toner_history.db`, 기본값 `artifacts/toner_db/toner_history.db` — `root` 권한 불필요 `Container-Ready` 경로):**

```sql
CREATE TABLE IF NOT EXISTS toner_weight_history (
    record_id                INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp                TEXT    NOT NULL, -- ISO-8601 KST/UTC
    dispatch_id              TEXT    NOT NULL,
    printer_type             TEXT    NOT NULL DEFAULT 'color_laser_mfp',
    workcell_zone            TEXT    NOT NULL DEFAULT 'Zone_L',
    toner_slot               TEXT    NOT NULL CHECK (toner_slot IN ('K', 'C', 'M', 'Y')),
    single_arm_level_ok      INTEGER NOT NULL CHECK (single_arm_level_ok IN (0, 1)),
    gripper_released_settle_s REAL   NOT NULL DEFAULT 1.5,
    voted_frames_valid       INTEGER NOT NULL,
    vision_ocr_weight_g      REAL    NOT NULL,
    reference_empty_g        REAL    NOT NULL,
    reference_full_g         REAL    NOT NULL,
    estimated_remaining_pct  REAL    NOT NULL,
    decision                 TEXT    NOT NULL CHECK (decision IN ('REINSERT_OK', 'LOW_TONER_ALERT', 'REPLACE_RECOMMENDED'))
);
```

- **단일 계량 레코드 JSON 직렬화 계약 (`JIKJI Mission Control` 대시보드 실시간 전송 포맷):**

```json
{
  "timestamp": "2026-12-26T15:32:08+09:00",
  "dispatch_id": "disp_20261226_153012_004",
  "printer_type": "color_laser_mfp",
  "workcell_zone": "Zone_L",
  "toner_slot": "Y",
  "single_arm_level_ok": true,
  "gripper_released_settle_s": 1.5,
  "voted_frames_valid": 5,
  "vision_ocr_weight_g": 456.0,
  "reference_empty_g": 418.0,
  "reference_full_g": 478.0,
  "estimated_remaining_pct": 63.3,
  "decision": "REINSERT_OK"
}
```

---

### 7.4 `Task 4` `Human-in-the-Loop` 협업 급지 이중 확인 인터락 및 상태전이 규격 (`Zone C ↔ Zone H`)

`Task 4`(하단 분리형 급지함 탈부착 협업)는 작업자가 실제 물리 공간(`Zone H`)에 손을 넣어 A4 용지를 보충하는 사람-로봇 협업 공정입니다. 작업자가 용지를 채우는 도중 로봇이 오판하여 재장착 모션(`4-B`)에 조기 진입하는 사고를 원천 봉쇄하기 위해, **단일 센서가 아닌 `[작업자 UI 명시적 확인 신호] AND [비전 신체 이탈 CLEAR + 용지 적재 확인]` 이중 확인 인터락(`Dual Confirmation Gate`)**을 Tier 2 로컬 FSM 하드웨어 모션 게이트에 직결합니다.

```mermaid
stateDiagram-v2
    state "S0: Paper Empty 감지 & 전면 하부 Mutex Lock 획득" as S0
    state "S1 (4-A 시작동작): Zone C 카세트 수평 인출 -> Zone H 배치 -> 안전 대기 자세 후퇴" as S1
    state "S2 (모션 잠금 WAIT): 작업자 Zone H 용지 보충 대기 (UI 확인 0, HUMAN_PRESENT 감시)" as S2
    state "S3: Mission Control [용지 보충 완료] 신선한 확인 신호 수신 (Latch Token 유효)" as S3
    state "S4: 비전 이중 검증 (HUMAN_PRESENT->CLEAR >=2.0s 유지 & input_tray: has_paper)" as S4
    state "S4_ADV: UNKNOWN_OBJECT 감지 시 Tier 1 Orin vLLM 비동기 자문 (PROCEED / WAIT / STOP)" as S4_ADV
    state "S5 (4-B 소형 두뇌 7): Zone H 파지 -> Zone C 하부 Anchor+D405 리셋 -> 무비틀림 결속 (Printer Ready)" as S5

    [*] --> S0
    S0 --> S1 : "전면 3구역 Mutex(LOWER_CASSETTE) 잠금 성공"
    S1 --> S2 : "안전 대기 자세 도달 & 이전 UI 확인 래치 초기화"
    S2 --> S3 : "작업자 UI [용지 보충 완료] 클릭 (S1 완료 이후 타임스탬프만 유효)"
    S3 --> S4 : "1선 순정 hand/person & 3D 점유 검사 개시"
    S4 --> S2 : "STOP (용지 미적재 empty 감지 -> UI 확인 래치 리셋 및 재보충 알림)"
    S4 --> S3 : "WAIT (사람 손/신체 잔류 HUMAN_PRESENT -> 모션 잠금 유지 및 이탈 대기)"
    S4 --> S4_ADV : "UNKNOWN_OBJECT (카세트 주변 미등록 물체 포착)"
    S4_ADV --> S3 : "vLLM = WAIT (일시 가림/반사광 -> 1.5s 후 재촬영)"
    S4_ADV --> S2 : "vLLM = STOP (위험 이물질 -> UI 확인 래치 리셋 및 제거 요청)"
    S4_ADV --> S5 : "vLLM = PROCEED AND 1선 비전 CLEAR + has_paper 재확인 통과"
    S4 --> S5 : "이중 게이트 PASS (UI 확인 == true AND 연속 2.0s CLEAR AND has_paper)"
    S5 --> [*] : "Task Verifier 통과 (Printer Ready & 전면 Mutex 해제)"
```

#### `Task 4` 이중 확인 인터락 상태전이 및 예외 처리 명세표

| 상태 ID | 활성 구역 / 주체 | 진입 · 유지 조건 | 게이트 통과 조건 (`Next Transition`) | 예외 · 반칙 상황 시 안전 방어 동작 (`Fail-Safe`) |
| :--- | :--- | :--- | :--- | :--- |
| **`S1_EXTRACT_AND_RETREAT`**<br>(`4-A` 시작동작) | `Zone C → Zone H`<br>(고정 시작동작) | `Paper Empty` 발생 및 전면 `Mutex(LOWER_CASSETTE)` 획득 | 하단 카세트 직선 인출 → `Zone H` 가이드 안착 → 그리퍼 이완 → **안전 대기 자세(`SAFE_STANDBY`, `Zone H` 작업자 동선 완전 분리)** 도달 시 **`S2` 전이** | 인출 중 `E0509` 외력 토크 초과 시 즉시 정지 및 UI 경보 / **`S2` 진입 순간 기존 모든 `operator_confirm` 래치를 `false`로 강제 초기화** (사전 오클릭 무효화) |
| **`S2_WAIT_HUMAN_REFILL`** | `Zone H`<br>(모션 하드 잠금) | 로봇 `SAFE_STANDBY` 정지 유지, 손목 `D455f`(1선 순정 `hand/person` + 3D 점유) 및 외부 `D555` 상시 감시 | 작업자가 용지 보충 후 `JIKJI Mission Control`에서 **`[용지 보충 완료]` 버튼 클릭**(`token == current_s2_token`) 시 **`S3` 전이** | 작업자가 카세트에 손을 넣고 있는 동안(`HUMAN_PRESENT`)에는 어떤 외부 토픽이 들어와도 Tier 2 FSM이 `MoveIt2/dsr_ros2` 서보 명령 출력을 하드웨어 레벨에서 차단 |
| **`S3_UI_CONFIRMED_PENDING_VISION`** | `Zone H`<br>(Tier 2 FSM) | 조건 ①(`operator_confirm == true`) 성립 완료, 조건 ②(비전 검증) 대기 | 즉시 `D455f` 중거리 관찰 프레임 기반 **`S4` 비전 이중 검증** 트리거 | 30초 이상 `HUMAN_PRESENT`가 지속되면 UI에 *"작업 구역(`Zone H`)에서 한 걸음 물러나 주십시오"* 음성/시각 안내 표시 |
| **`S4_DUAL_VISION_VERIFY`** | `Zone H`<br>(`[파트 A+B]` + `Control Tower` ↔ `vLLM`) | `D455f` 순정 `hand/person`, 3D 복셀 점유 차집합, 카세트 상태 분류 동시 평가 | **① `HUMAN_PRESENT → CLEAR` 전환 후 연속 `≥ 2.0초` `CLEAR` 유지** **AND** **② `input_tray: has_paper`** **AND** **③ `UNKNOWN_OBJECT == none`** 모두 성립 시 **`S5`(`4-B`) 진입 허가!** | • **`HUMAN_PRESENT` 감지**: 즉시 `WAIT` 유지(`S3` 복귀 대기)<br>• **`input_tray: empty` 감지**: 용지 미보충 오클릭으로 판정해 `operator_confirm` 래치를 `false`로 리셋(`S2` 복귀) 후 UI 재보충 요청<br>• **`UNKNOWN_OBJECT` 감지**: 로봇 정지 유지 채 `Control Tower` 경유 로컬 `vLLM` 비동기 자문 호출(`PROCEED \| WAIT \| STOP`) — **`vLLM`이 `STOP` 반환 시 래치 리셋(`S2` 복귀)** |
| **`S5_REINSERT_CASSETTE`**<br>(`4-B` 소형 두뇌 ⑦) | `Zone H → Zone C`<br>(`subskill_4B_*.trt`) | 이중 확인 게이트 최종 `PASS` | `Zone H` 중량 카세트(`0.42~0.8kg`) 수평 파지 → `Zone C` 하부 슬롯 앞 `Anchor Pose` 정착 + 그리퍼 **`D405` 3D 슬롯 재정렬(오차 `0` 리셋)** → `4-B` 구동해 끝단 완전 결속 → `Printer Ready` 확인 후 `Mutex` 해제 | `Zone H → Zone C` 이송·진입 도중이라도 1선 비전(`D455f`)에 사람 신체 재진입(`HUMAN_PRESENT`) 또는 `E0509` 협동 충돌 토크 감지 시 즉시 모션 정지(`HOLD/E-Stop`) *(추후 `W5~` 외부 `D555` 거리별 사전 감속·정지 정책 연동 예정)* |

---

## 8. 5대 워크셀 Zone · 4대 Core Task 매핑 총괄 및 6주 `3-Gate` 추진 로드맵

### 8.1 5대 워크셀 Zone 연계 4대 Core Task × 「시작동작 vs 세부동작 승부처(교사 LLM) vs 엣지 `vLLM`」 총괄표

| 상위 Core Task (`Tier 1 vLLM` 지령 단위) | 관여 워크셀 Zone | **큰 동작: 사람 고정 시작동작 (`Macro`)**<br>*(결정론적 코드 · LLM 탐색/RL 제외)* | **세부동작 승부처: 7대 접촉 소형 두뇌 (`Micro 5~15cm`)**<br>*(독립 학습 `subskill_*.trt`)* | **오프라인 교사 LLM 코칭 집중 포인트**<br>*(`Phase 1` 안 B → `Phase 2` 안 A `ml-amp`)* | **Tier 1 `Orin vLLM` & `Mission Control` 역할** |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Task 4 · 급지함 탈부착 협업**<br>*(안 B 파일럿 1순위 ★)* | `Zone C` ↔ `Zone H`<br>(+ `Zone G` 조망) | • **`4-A`**: 빈 카세트 직선 인출 · `Zone H` 배치 · 안전 대기 후퇴<br>• 보충 완료 후 `Zone C` 하부 슬롯 앞 `Anchor` 배달 | • **`4-B` [소형 두뇌 ⑦ · `IL + Residual RL`]**: 중량 카세트(`0.42~0.8kg`) 하부 슬롯 무비틀림 완전 결속 (`Printer Ready`) | • **[안 B]** `Gate 1` 1순위 파일럿: 하부 슬롯 `Anchor ±15mm, ±4°` 오프셋 복구 마이크로 시드 생성 → `SkillGen` 증폭<br>• **[안 A / RL 코치]** 용지 중량(`0.42~0.8kg`)·마찰 DR 커리큘럼 및 `RSL-RL` 결속 깊이 보상 튜닝 | • `Mission Control` **`[용지 보충 완료]` 입력 + 비전 `CLEAR & has_paper` 이중 인터락**<br>• `Zone H` `UNKNOWN_OBJECT` 비동기 `PROCEED/WAIT/STOP` 판정 |
| **Task 3 · 단일 팔 토너 & 계량**<br>*(안 B 파일럿 1~2순위 ★)* | `Zone C` ↔ `Zone L`<br>(+ `Zone G` 조망) | • **`3-A / 3-E`**: 전면 커버 `90°` 원호 개방·폐쇄<br>• **`3-C`**: `Zone L` 전자저울 짐판 중앙 수평(`0°`) 비가림 착지·완전 이완 | • **`3-B` [소형 두뇌 ⑤ · `IL`]**: 토너 중앙 손잡이 단일 파지·수평 직선 인출<br>• **`3-D` [소형 두뇌 ⑥ · `IL + Residual RL`]**: `±5mm` 토너 레일 공차 수평 재장착 | • **[안 B]** 손목 `D455f` 외곽 Keep-out 검증 + `3-B/3-D` `roll=0, pitch=0` 잠금 오프셋 복구 시드 생성<br>• **[안 A]** `D455f` `robot_spheres` 기반 좁은 베이 간섭 차단, **`3-D` `2~3°` 기울여 레일 걸기 트릭 탐색**, `rosbag2` 끼임 핀포인트 `DAgger` | • 슬롯 색상(`K\|C\|M\|Y`) 자연어/원클릭 디스패치<br>• **`3-C` `1.5s` 정착 후 파란색 LCD 다중 프레임 보팅 OCR → 토너 무게(`g`)·잔량(`%`) 이력 DB 기록** |
| **Task 2 · 상단 ADF 전용 카피**<br>*(평판·Scan 제외)* | `Zone C`<br>(상단 ADF · 전면 패널) | • 상단 `ADF` 앞 `Anchor` 진입<br>• **`2-B`**: `ADF` → 전면 컨트롤 패널 상부 `Anchor` 이동 | • **`2-A` [소형 두뇌 ③ · `IL + Residual RL`]**: `ADF` 슬롯 `Face-up` 끝단 정렬 삽입<br>• **`2-C` [소형 두뇌 ④ · 순응 제어/RL]**: 패널 `Copy` 물리 버튼 외력 제한 클릭 | • **[안 B]** `2-A` 가이드 진입 오차 복구 마이크로 시드 & `adf: has_paper` `Sub-Verifier` 검증<br>• **[안 A]** `2-A` 롤러 끝단 하향 밀착 투입 트릭 및 `2-C` 버튼 클릭 토크/순응 오차 `rosbag2` 부검 | • 단일 카피 Task 디스패치 및 `adf: has_paper` 사전/사후 `Task Verifier` 상태 표시 |
| **Task 1 · 인바디 배지 & 적층**<br>*(≤50매 선제 수거)* | `Zone C` → `Zone R`<br>(우측 직립 빈 박스) | • 배지부 앞 `Anchor` 진입<br>• **`1-B`**: `Zone C` 배지부 → `Zone R` 전면 개방 `A4 빈 박스` 개구부 앞 최단 수평 직선 이송 | • **`1-A` [소형 두뇌 ① · `IL`]**: 돌출 용지 핀치 파지·인출 *(+ `PaperEdgeAssist`)*<br>• **`1-C` [소형 두뇌 ② · `IL + Residual RL`]**: 빈 박스 `Z_stack`·3면 내벽 무걸림 수평 적층 | • **[안 B]** 백색 용지 `D405` `query_points(source, confidence)` 고대비 테두리 재측정 규칙 + `1-C` 누적 `Z_stack` 높이별 오프셋 복구 시드<br>• **[안 A]** **`1-A` 납작한 용지 눌러 밀어 들뜨게 하기(`PaperEdgeAssist`) 비파지 코드 탐색** + `1-C` 내벽 걸림 `DAgger` | • 배지 적재량 선제 수거 디스패치 및 `Zone R` 빈 박스 누적 적층 상태 모니터링 |

### 8.2 6주 추진 로드맵 및 Master PRD `3-Gate` 마일스톤 정합표

| 단계 (주차) | Master PRD `V1.0` 상위 기준선 | **전략 04 (`교사 LLM 코칭` ∥ `Orin vLLM · Mission Control`) 주차별 핵심 실행 항목** | 단계 종료 `Go / No-Go` 품질 게이트 |
| :--- | :--- | :--- | :--- |
| **Phase 1**<br>**(`W1 ~ W2`)**<br>기반 동결 & 안 B 선행 구축 | • **`W1`**: 5대 워크셀 Zone·브래킷·충돌 구체·`OBS_*/Anchor Pose`·ROS 2 API 최우선 동결<br>• **`W2`**: 시작동작 전 구간 관통, `[파트 A]` 학생 모델 v1, 7대 소형 두뇌 `Base IL` 착수 | • **`W1`**: 고정 시작동작 최초 1회 `D455f` Keep-out 검증 보조 / 안 B 2-Tool 마이크로 하네스(`D405 query_points` + `1~5mm move_eef`) 및 초미세 시드 로거(`2~5mm` + 접촉 `50Hz` 무압축, `motion_active` 트리밍) 구축 / `Orin 64GB` 로컬 `vLLM`(`--gpu-memory-utilization 0.40`) 메모리 격리 기동 및 `Task 3-C` 저울 OCR 스키마 세팅<br>• **`W2`**: **`4-B` / `3-D` 파일럿 오프셋 복구 마이크로 시드**(`Gemini 4 Carbon`) 대량 생성 → `SkillGen` 복제 투입 / `3×5` 롤아웃 1차 `Merge & Freeze`(`rules_frozen.md`) 동결 | **`[Gate 1 · W2 말]`**<br>1) 시작동작 `Anchor Pose` 무충돌 반복 도달(`≤ ±10mm, ±3°` 연속 `5/5회`)<br>2) 안 B 오프셋 복구 시드 파일럿 `4/5회` 성공 & `SkillGen` `20건+` 생성 (`≤ $0.5/ep`)<br>3) `Orin` 실시간 비전/제어와 로컬 `vLLM` 동시 상주 무간섭 확인<br>*(통과 시 `W3` 안 A `ml-amp` 포팅 공식 착수)* |
| **Phase 2**<br>**(`W3 ~ W4`)**<br>RL 코칭 · 관제 통합 & 4대 Core 완주 | • **`W3`**: `ArUco Stub → [파트 A]` 실물 비전 플러그인 합류, `Isaac Lab Residual RL → Isaac Sim` 체이닝 리허설<br>• **`W4`**: 대체 마커 전면 제거, **4대 Core Task 실기 단독 실행 집중 검증** 및 `rosbag2` 수집 | • **`W3`**: 전 접촉 세부동작(`1-A, 1-C, 2-A, 3-B, 3-D, 4-B`) 복구 시드 완비 + `Opus 5.5` / `Gemini 4 Neon` 기반 **`Isaac Lab RSL-RL` 마이크로 보상·커리큘럼 자동 튜닝** / **[안 A 착수]** `embodiment_e0509.py`(`D455f` 충돌 구체) + `Anchor` 즉시 리셋 `isaaclab_link_client.py` 구축<br>• **`W4`**: **`JIKJI Mission Control` Web UI + `Orin vLLM`(동결 `rules_frozen.md` 전이) + `Task 3-C` 토너 무게 SQLite/JSON DB + `Task 4` 이중 확인 인터락 실기 완전 통합** / 안 A `amp practice`로 `1-A` `PaperEdgeAssist`·`3-D` 레일 걸기 트릭 시드 확보 및 실기 `rosbag2` 블랙박스 수집 | **`[Gate 2 · W4 말 ★ 최우선 필수 게이트]`**<br>• **대체 마커 전면 제거 실기 4대 Core Task 개별 단독 시연 성공률 `≥ 85~90%` 달성**<br>• `Task 3-C` 저울 LCD 보팅 기록 및 `Task 4` 이중 확인 인터락 실기 오출발 `0건` 검증<br>*(※ 미달 Core Task 존재 시 모든 `Option` 착수를 전면 보류하고 `W5` 핀포인트 부검·교체에 총력 투입)* |
| **Phase 3**<br>**(`W5 ~ W6`)**<br>핀포인트 부검 고도화 & 최종 검증 | • **`W5`**: 취약 소형 두뇌 단일 핀포인트 교체, `D555` 광역 안전 정책 검토, 여유 시 `Option 4` 확장<br>• **`W6`**: 각 20회 반복 정량 KPI 벤치마크, 최종 시연 및 클라우드 `V1.0` 자산화 | • **`W5`**: `W4` 실기 `rosbag2`(`D405` 클로즈업 + EEF/토크 로그) 교사 LLM 정밀 부검 → **취약 소형 두뇌 1종만 핀포인트 `Orchestrated DAgger`/RL 재학습 핫스왑 교체** / 외부 `Zone G` `D555` 광역 감시 연동 안전 정책(`1.0~1.5m` 감속 / `<1.0m` 예방 정지) 상위 관제 상태 연동 / `Gate 2` 여유 통과 시 `Option 4`(통합 연속 멀티 Job 큐 + `Task Verifier`) 시연 확장<br>• **`W6`**: 오프셋 복구 시드 A/B 기여도, `Merge & Freeze` 전이 전/후 `Orin vLLM` 정확도, `Task 3-C` 저울 OCR(`≥ 98%`) 각 20회 공식 벤치마크 및 차기 과제 공용 `ml-amp` 마이크로 패키지 동결 | **`[Gate 3 · W6 말 · 최종 완주]`**<br>• 4대 Core Task 목표 KPI(`≥ 85~90%`, 저울 `OCR ≥ 98%`) 공식 달성<br>• 무충돌·무간섭 안전 시연 완주 및 Google Drive `team6_real_project/` `V1.0` 산출물 최종 동결 |

---

## 9. 정량 성과 지표(KPI), 확정 LLM 모델 운용안 및 리스크 방어선

### 9.1 전략 04 핵심 정량 성과 지표 (Master PRD `V1.0` KPI 직결)

| 평가 영역 | 핵심 성과 지표 (KPI) | 목표 기준 | 정량 검증 프로토콜 (`W4 ~ W6` 기준) |
| :--- | :--- | :---: | :--- |
| **오프셋 복구 시드 기여도**<br>*(Covariate Shift 해소)* | `Anchor Pose` 초기 오차(`±10~15mm, ±3~5°`) 조건에서 **순수 정중앙 시연 `ACT` 대비 안 B 오프셋 복구 시드 추가 시 세부동작 성공률 향상폭** | **`+20%p ↑`** | 파일럿 접촉 소형 두뇌(`4-B` 또는 `3-D`) 동일 초기 섭동 분포 20회 반복 A/B 비교 (`Master PRD` 기술 입증 지표 연동) |
| **마이크로 시드 비용 · 안전성** | `Anchor Pose` 단축 기준 안 B 에피소드당 평균 API 비용 / 오프라인·실기 기구 충돌 건수 | **`≤ $0.5 / ep` / `0건`** | `Gemini 4 Carbon` 호출 토큰 영수증 집계 및 사전 안전 거부 게이트(`D455f` 충돌 구체 포함) 로그 검증 |
| **핀포인트 부검 · 교체 효율** | `rosbag2` 미세 실패 부검 후 **취약 소형 두뇌 단 1개(`subskill_*.trt`)만 `DAgger`/RL 교체 시 해당 Task 완주율 개선폭** | **`+10%p ↑`** | `W4` 실기 실패 최다 발생 세부동작 1종 핫스왑 교체 전/후 20회 실기 성공률 및 마이크로 `PS` 비교 |
| **교사 → `Orin vLLM` 지식 전이** | `Merge & Freeze`(`rules_frozen.md`) 주입 전/후 로컬 `vLLM` Tier 1 디스패치 · 비동기 예외(`PROCEED/WAIT/STOP`) 판정 정확도 | **`+15%p ↑`<br>(최종 `≥ 95%`)** | 단일/자연어/연속 Task 라우팅, `UNKNOWN_OBJECT`, `HUMAN_PRESENT`, 반사광 예외 벤치마크 셋 평가 |
| **`Task 3-C` 저울 LCD 판독** | `Zone L` 외부 디지털 전자저울(`1.5s` 정착 후 다중 프레임 보팅) 무게(`g`) 판독 및 이력 DB 기록 정확도 | **`≥ 98%`**<br>*(Master PRD 직결)* | 4색 토너(`K/C/M/Y`) 20회 반복 탈착·계량 실기 시험에서 실제 저울 표시값 대비 `±1g` 이내 일치 및 DB 정상 적재율 |
| **`Task 4` 이중 인터락 & 실시간 격리** | 작업자 보충 중 조기 오출발 건수 / `Orin vLLM` 구동 중 `30~50Hz` `subskill_*.trt` 제어 주기 지터 침범 건수 | **`0건` / `0건`** | `Task 4` 20회 협업 시험(의도적 버튼 조기 클릭·손 잔류·이물질 투입 반칙 테스트 포함) 및 `Orin` 제어 루프 레이턴시 프로파일링 |
| **안 A 타 로봇 공용 확장성** | `isaaclab_link_client.py` 무수정 상태에서 신규 로봇(`SO-ARM101` 등) 마이크로 연습 환경 전환 소요 공수 | **`≤ 1일` (`~80줄`)** | `embodiment_<robot>.py` 1개 교체 및 신규 `Anchor Pose` 주입 기동 테스트 |

### 9.2 확정 오프라인 교사 LLM 3종 및 엣지 `Orin vLLM` 역할 분담 · 연동 설정

| 운용 계층 / 용도 | 확정 모델 및 추론 모드 | 전담 역할 및 엔지니어링 선택 근거 |
| :--- | :--- | :--- |
| **안 B (`Phase 1`) 주력 교사**<br>(`Anchor Pose ±오차` 오프셋 복구 시드 대량 생성) | **`Gemini 4 Carbon`** *(1순위 주력)*<br>+ 고난도 구간 **`Gemini 4 Neon`** (`Medium`/`High`) · **`Claude Opus 5.5`** 교차 검증 | `5~15cm` 마이크로 에피소드의 대량 반복 오프셋 복구 시드 생성에서 비용(`≤ $0.5/ep`) 및 응답 속도 효율이 가장 뛰어나며, 공차가 까다로운 구간(`3-D`, `1-A`)만 플래그십 교차 검증 수행 |
| **안 A (`Phase 2`) & RL/부검 수석 코치**<br>(비파지 트릭 코드 탐색 · `Isaac Lab` RL 보상 튜닝 · `rosbag2` 미세 실패 부검) | **`Claude Opus 5.5`** (`opus-5.5`, `--reasoning high`)<br>& **`Gemini 4 Neon`** (`High` / `Extra` thinking)<br>*(반복 검증 롤아웃 시 `Gemini 4 Carbon` 병행)* | • **`Claude Opus 5.5`**: `ml-amp` 공식 기본 모델(`docs/models.md`), 원논문 `AMP1+` 2라운드 코드화(`84.1%`) · 실기(`96.3%`) · 소형 `Qwen` 메모리 전이(`19.3% → 45.4%`) 실증 교사<br>• **`Gemini 4 Neon`**: 플래그십 3D 기하·물리 코드 추론(`High`/`Extra` thinking)으로 비파지 미세 접촉 트릭(`PaperEdgeAssist`, 레일 걸기), `RSL-RL` 보상 수식 설계 및 멀티모달 `rosbag2` 원인 부검 전담 |
| **실전 Tier 1 런타임 (`DGX Spark` & `Jetson AGX Orin 64GB`)**<br>(상위 관제 · 예외 자문 · 저울 LCD 보팅 판독) | **공식 표준 로컬 `vLLM`**: **`Qwen3-VL`**<br>• **`Qwen/Qwen3-VL-4B-Instruct` (순정 FP16 · 파인튜닝 주력)**<br>• **`Qwen/Qwen3-VL-8B-Instruct-AWQ` (4-bit AWQ)**<br>*(※ **[Option · 시간 여유 시 검토]**: 신규 출시된 **`Qwen4` 계열** [`Qwen4-35B-A3B` 오픈웨이트 등] 및 `Cosmos-Reason2` 비교 테스트)* | 양대 호스트(`DGX` & `Orin SM 8.7`) `25.6GB`(`0.40` 캡) 예산과 파인튜닝 생태계가 100% 검증된 **`Qwen3-VL`**을 전 문서 공식 표준으로 고정하고, 최신 `Qwen4` 계열은 Core 일정에 지장이 없는 여유 시점에 Option 벤치마크로 검토 |

```yaml
# DGX Spark 오프라인 교사 및 로컬 vLLM 표준(Qwen3-VL) / 선택 검토(Option: Qwen4 등) 모델 매핑 (jikji_amp_models.yaml)
models:
  opus-5.5:
    provider: anthropic
    model_id: claude-opus-5-5
    reasoning_effort: high
    role: "phase2_ml_amp_primary_and_rl_autopsy_coach"
  gemini-4-neon:
    provider: google_genai
    model_id: gemini-4-neon
    thinking_level: high
    role: "phase2_non_prehensile_code_discovery_and_reward_tuning"
  gemini-4-carbon:
    provider: google_genai
    model_id: gemini-4-carbon
    thinking_level: medium
    role: "phase1_micro_offset_recovery_seed_workhorse"
  local-vllm-qwen3-standard:
    provider: openai_compatible_vllm
    base_url: "http://localhost:8000/v1"
    model_id: "Qwen/Qwen3-VL-4B-Instruct"            # 공식 표준 (대용량 제로샷 비교 시 Qwen/Qwen3-VL-8B-Instruct-AWQ)
    role: "tier1_official_standard_and_lora_finetune_base"
  local-vllm-qwen4-option:
    provider: openai_compatible_vllm
    base_url: "http://localhost:8000/v1"
    model_id: "Qwen/Qwen4-35B-A3B"                   # [Option · 시간 여유 시 검토] 최신 Qwen4 오픈웨이트 멀티모달 MoE (또는 경량 변형 / Cosmos-Reason2)
    role: "tier1_optional_future_benchmark_candidate"
```

---

### 9.3 로컬 `vLLM` 표준 모델(`Qwen3-VL`) 핀포인트 LoRA 파인튜닝 전략 및 최신 `Qwen4` Option 검토 규약 (`DGX Spark → Orin`)

전 문서의 로컬 `vLLM` 공식 표준 모델을 양대 호스트 호환성과 경량 파인튜닝 효율이 검증된 **`Qwen3-VL` 계열(`Qwen3-VL-4B-Instruct 순정 FP16` / `Qwen3-VL-8B-Instruct 4-bit AWQ`)**로 단일화하여 현장 실물 데이터(`전략 05` `Data Pool`)로 `DGX Spark`에서 파인튜닝 후 `Jetson AGX Orin 64GB`로 무손실 이식하는 표준 절차(SOP)를 규정하며, 최근 출시된 **`Qwen4` 계열**은 일정 여유 시 비교하는 **선택 검토(`Option`) 항목**으로 분리 관리합니다.

#### (1) `Qwen3-VL` 공식 표준 확정 근거 & `[Option]` 최신 `Qwen4` 계열 여유 시 검토 가이드

1. **공식 표준 **`Qwen3-VL`** 확정 근거 (`DGX Spark` Blackwell & `Jetson Orin` Ampere `SM 8.7` 100% 검증)**:
   * `Jetson AGX Orin 64GB`는 Ampere(`SM 8.7`) 아키텍처이면서 `vLLM` 할당 상한이 **`25.6 GB`(`--gpu-memory-utilization 0.40`)**로 엄격히 제한됩니다. 표준 Transformer 기반 **`Qwen3-VL-4B/8B-Instruct`**는 `DGX`와 `Orin`(`vLLM >= 0.11`, Jetson AI Lab) 양쪽에서 커널 충돌 없이 즉시 구동되며 파인튜닝(`template: qwen3_vl`) 생태계가 완전히 성숙해 있습니다.
2. **파인튜닝 시 재양자화 단계 완전 생략 (`Qwen3-VL-4B 순정 FP16` `Zero-Quantization Drift` 파이프라인)**:
   * `8B` 모델을 파인튜닝하면 `[LoRA 학습 → 병합 → 4-bit AWQ 재양자화 캘리브레이션]` 3단계를 거쳐야 하며, 재양자화 과정에서 파란색 LCD 소수점(`.`) 판독 정밀도가 떨어지거나 양자화 라이브러리 충돌이 발생하기 쉽습니다.
   * 반면 **`Qwen/Qwen3-VL-4B-Instruct`는 양자화를 전혀 하지 않은 순정 `FP16/BF16` 전체 가중치가 `~8.8 GB`(Vision 인코더 및 `4096` KV 캐시 합산 총 `< 12 GB`)**에 불과하여 `Orin`의 `vLLM` 격리 예산(`25.6 GB`, `0.40` 캡)의 절반 이하로 상주합니다. 덕분에 **`DGX Spark (128GB)`에서 순정 `BF16` LoRA 학습 → 가중치 병합(`merge`) → 양자화 `0단계` 생략 후 순정 `FP16` 그대로 `DGX`·`Orin` `vLLM`에 직결 서빙**하는 가장 단순하고 무결한 파이프라인이 완성됩니다.
3. **`[Option · 시간 여유 시 검토]` 신규 출시 `Qwen4` 계열(`Qwen4-35B-A3B` 등) 기술 검토 지침**:
   * 최근(`2026.12`) 오픈웨이트(`Apache-2.0`)로 공개된 차세대 **`Qwen4-35B-A3B`**는 네이티브 멀티모달 MoE(`총 ~35B / 토큰당 ~3B 활성`) 및 `vLLM` Day-Zero 서빙을 지원하는 강력한 최신 모델입니다.
   * **왜 Core 본 작업 표준이 아닌 `Option`으로 분리하는가 (`ADR-002` 공식 검증 결과)?**: `Qwen4-35B-A3B`는 소형(`4B/8B`) 미출시 상태에서 `35B` 본체 외에 `Per-Layer N-gram Embedding(PLE, ~20B)` 테이블과 `2B MTP`를 포함해 **총 저장 파라미터가 `~56.8B`**에 달하며, `NVFP4` 양자화 시에도 `Orin 64GB`의 `25.6GB`(`0.40` 캡) 예산을 초과하고 `vLLM >= 0.35.0rc1` · `CUDA 13.2+`를 요구해 현 `DGX Spark`(`CUDA 13.0 / Isaac Sim 6.2`) 호스트 환경을 파손할 위험이 있어 실기 주력에서 공식 기각되었습니다.
   * **여유 시 실행 방법**: 4대 Core Task(`Gate 2`)를 `Qwen3-VL-4B-Instruct` 표준 파이프라인으로 안정 완수한 뒤, 향후 `4B~8B`급 경량 `Qwen4` 모델이 추가 공개되거나 여유가 있을 때 `modules/vllm_service/benchmarks/eval_ab_shadow.py`에서 `model_id`만 교체해 비교 검증합니다 *(보조 로보틱스 특화 모델 `Cosmos-Reason2`도 동일 벤치마크 옵션으로 비교 가능)*.

#### (2) 2단계 점진적 파인튜닝 진입 게이트 (Over-Engineering 방지)

```mermaid
flowchart LR
    B0["Step 1: 무학습 기준선 채점\n(Qwen3-VL Base + rules_frozen.md\n+ Guided JSON 벤치마크)"]
    G{"목표 KPI 달성 여부?\n• 저울 LCD OCR >= 98%\n• 한국어 디스패치 >= 95%\n• 시각 예외 자문 >= 95%"}
    B1["Step 2: 핀포인트 Vision-Language LoRA SFT\n(DGX Spark 128GB · BF16 · 15~25분)\n3종 도메인 통합 멀티모달 데이터셋"]
    B2["Step 3: FP16 정적 병합(Merge) & A/B 검증\n(재양자화 생략 -> artifacts/models/ 출하\n-> DGX & Orin vLLM 직결 구동)"]

    B0 --> G
    G -->|"미달 항목 존재 시 (또는 마진 강화)"| B1 --> B2
    G -->|"전 항목 여유 통과 시"| B2
```

* 처음부터 무조건 파인튜닝에 시간을 쓰지 않고, 먼저 `Step 1`(`Base 모델 + rules_frozen.md + Guided JSON`)의 벤치마크 성적을 측정한 뒤 **파란색 백라이트 반사광 오독, 한국어 현장 구어체 변주, `Zone H` 특수 이물질 판정에서 부족한 실패 유형만 타격하여 `Step 2` LoRA 파인튜닝을 집행**합니다.

#### (3) 파인튜닝용 3종 도메인 통합 데이터셋 구축 규약 (`전략 05` `Data Pool` 연계)

어댑터를 여러 개로 쪼개면 런타임 서빙 관리가 복잡해지고 치명적 망각(Catastrophic Forgetting)이 생기므로, 아래 **3개 임무를 단일 `Messages / ShareGPT` 멀티모달 JSONL(`총 1,200 ~ 1,800 샘플`)로 혼합**해 단 1개의 통합 모델로 학습합니다. *(※ `전략 05`의 클립/이벤트 단위 `Test 10%` 평가셋은 파인튜닝 학습에 절대 혼입 금지!)*

| 혼합 비중 | 도메인 태스크 | 입력 (Image + System/User Prompt) | 목표 출력 (Strict JSON Ground-Truth) | 핵심 학습 효과 |
| :---: | :--- | :--- | :--- | :--- |
| **`35%`**<br>(`~500건`) | **① `Task 3-C` 파란색 전자저울 LCD OCR** | `D405` 실촬영 파란색 7-Segment LCD 크롭(`400~500g` `0~9` 균등, 측면 글레어 `30%` 포함) | `{"weight_g": 456.0, "unit": "g", "lcd_stable": true, "glare_retry_needed": false}` | 백라이트 번짐·소수점 오독 교정 및 **심한 반사광 프레임에서 억지 숫자 추측 대신 `"glare_retry_needed": true`(`1cm` 시프트 재촬영) 출력 습득** |
| **`40%`**<br>(`~650건`) | **② 한국어 현장 발화 → Task 디스패치** | 현장 구어체·동의어·모호한 지시·미지원 기능(평판 스캔 등) 발화 텍스트 (`이미지 없음`) | `JIKJI_DISPATCH_V1.0` JSON *(미지원/모호 지시는 `status: "CLARIFICATION_REQUIRED"` 반환)* | 다양한 한국어 작업 지시를 100% 스키마 일치 정형 작업 큐로 변환하고 **범위 외(평판 스캔 등) 명령을 안전 차단** |
| **`25%`**<br>(`~400건`) | **③ 시각 예외 & `Task 4` 안전 자문** | `D455f/D405` 촬영 `Zone H` 급지함·슬롯 주변 이물질(비닐/공구/손 그림자) 및 반사광 이미지 | `JIKJI_ADVISORY_V1.0` JSON (`PROCEED \| WAIT \| STOP` + `applied_frozen_rule_id`) | 작업장 실제 조명·배경에서 위험 이물질(`STOP`)과 일시 반사광(`WAIT`) 분별력 극대화 *(단방향 Fail-Safe 내재화)* |

#### (4) `DGX Spark (128GB)` 표준 LoRA 학습 설정 · 정적 병합 · `vLLM` 서빙 규약

* **동결(Freeze) 및 LoRA 타겟 레이어 설계**:
  1. **`freeze_vision_tower: true` (ViT 시각 인코더 본체 동결)**: 수백~천 장 규모의 도메인 데이터로 ViT 본체까지 풀면 일반 시각 인식 능력이 무너지므로 시각 백본은 동결합니다.
  2. **`freeze_multi_modal_projector: false` + LLM `all-linear` LoRA (`r=16, alpha=32`)**: 파란색 LCD 시각 특징을 숫자 토큰으로 연결하는 **Multimodal Projector(Connector)**와 언어 디코더의 모든 선형 레이어(`q/k/v/o/gate/up/down_proj`)를 함께 학습하여 시각-숫자 매핑과 JSON 출력 정확도를 동시에 끌어올립니다.
* **표준 학습 레시피 예시 (`modules/training/vlm_lora/configs/qwen3_vl_4b_jikji_sft.yaml` — `LLaMA-Factory` / `TRL` 호환)**:

```yaml
# DGX Spark (128GB Unified Memory) Qwen3-VL-4B-Instruct 핀포인트 멀티모달 LoRA 레시피
model_name_or_path: Qwen/Qwen3-VL-4B-Instruct
stage: sft
do_train: true
finetuning_type: lora
lora_rank: 16
lora_alpha: 32
lora_dropout: 0.05
lora_target: all
freeze_vision_tower: true            # 시각 백본 과적합 방지 동결
freeze_multi_modal_projector: false  # 파란색 LCD 시각->숫자 프로젝터 정렬 학습 허용

template: qwen3_vl
dataset: jikji_scale_ocr_train,jikji_ko_dispatch_train,jikji_safety_advisory_train
cutoff_len: 4096
image_max_pixels: 589824             # 768x768 상한 (LCD 디테일 보존 + Orin 시각 토큰 메모리 폭발 방지)

bf16: true                           # QLoRA(4-bit) 불필요: DGX Spark 128GB에서 순정 BF16 고속·고정밀 학습
learning_rate: 1.0e-4
lr_scheduler_type: cosine
warmup_ratio: 0.05
num_train_epochs: 3.0                # 과적합 방지를 위해 3 Epoch 이내 제한 (Val Loss 최저점 채택)
per_device_train_batch_size: 4
gradient_accumulation_steps: 4
output_dir: artifacts/models/vlm_lora_checkpoints/qwen3_vl_4b_jikji_lora
```

* **정적 병합(`Static Merge`) 및 양대 호스트(`DGX` & `Orin`) 동일 `vLLM` 서빙 명령어**:
  `vLLM` 런타임에 동적 비전 LoRA 어댑터를 얹을 때 생길 수 있는 매핑 오버헤드를 완전히 없애기 위해, 학습 직후 **가중치를 Base 모델에 정적 병합(`export_size: 2`, `export_legacy_format: false`)하여 순정 `FP16/BF16` 단일 모델 디렉터리로 출하**합니다.

```bash
# [1] DGX Spark: 학습 완료된 LoRA 어댑터를 Base 모델에 정적 병합하여 출하 번들 생성 (재양자화 생략!)
llamafactory-cli export \
  --model_name_or_path Qwen/Qwen3-VL-4B-Instruct \
  --adapter_name_or_path artifacts/models/vlm_lora_checkpoints/qwen3_vl_4b_jikji_lora \
  --template qwen3_vl \
  --finetuning_type lora \
  --export_dir artifacts/models/releases/jikji-qwen3-vl-4b-instruct-ft-fp16

# [2] 내부 vLLM 엔진(:8001) + 외부 JIKJI 게이트웨이(:8000) 2-단 서빙 기동 (ADR-002)
#     ※ 실효 메모리 <= 25.6GB 통일: Jetson Orin = 0.40 / DGX Spark = 0.21, 저울 5장 독립 병렬 배치를 위해 --max-num-seqs 5
vllm serve artifacts/models/releases/jikji-qwen3-vl-4b-instruct-ft-fp16 \
  --served-model-name jikji-qwen3-vl-4b-instruct-ft-fp16 \
  --dtype float16 \
  --gpu-memory-utilization 0.40 \
  --max-model-len 4096 \
  --max-num-seqs 5 \
  --enforce-eager \
  --port 8001
```

* **출하 승인 게이트**: 병합 모델은 반드시 `eval_ab_shadow.py`에서 **① 파인튜닝 전 대비 `Test` 셋 정확도 향상(`저울 OCR ≥ 98%`, `디스패치/예외 ≥ 95%`), ② `Guided JSON` 파싱 실패 `0건`, ③ `Orin` `50Hz` 제어 루프 동시 부하 시 지터 `0ms` 및 호출당 응답 `≤ 1.5s`**를 통과해야만 실기 배포본으로 최종 승격됩니다.

---

### 9.4 8대 핵심 리스크 및 구조적 방어선

| 핵심 리스크 | 발생 시 시스템 영향 | 전략 04 차원의 구조적 방어선 |
| :--- | :--- | :--- |
| **1. 세부동작 과압축 손실 (`2cm RDP` 오적용)** | `±5mm` 토너 슬롯 삽입·돌출 용지 파지의 미세 정렬 궤적이 삭제되어 `ACT` 학습 품질 급락 | **접근 구간 `2~5mm / 2~3°` 초미세 키포즈 + 접촉 구간 `50Hz` 무압축 원시 궤적(`raw_contact_50hz.parquet`) 보존** 하드 강제 |
| **2. 시작동작 끝점 오차가 학습 포락선 초과** | 실기 시작동작 도착 오차가 소형 두뇌 학습 범위를 벗어나 접촉 진입 실패 | `W1`에 시작동작 실기 반복 정밀도를 실측하고, 안 B 오프셋 복구 시드 및 `Isaac Lab` 초기 섭동 포락선을 **실측 오차의 `1.5배`(예: `±15mm, ±5°`)**로 여유 설계 |
| **3. 안 A(`ml-amp`) 포팅 지연의 본 과제 침범** | 시뮬 어댑터 디버깅에 시간이 끌려 `W4` 4대 Core 실기 일정 압박 | **`Phase 1`(안 B) 선완료 + `W2 말 Gate 1` Go/No-Go 게이트** 엄수 (안 A 없이도 안 B 시드 + RL 코치만으로 6주 Core 완주 100% 가능) |
| **4. 손목 위 `D455f` 외곽 미반영 충돌** | `Zone C` 전면 커버(`90°`) 내부 토너 베이 진입 및 미세 보정 중 상단 하우징과 `D455f` 충돌 | `W1` 동결 브래킷 외곽(`D455f 124×29×26.8mm` + L브래킷 + `D405`)을 **시작동작 Keep-out과 안 A `embodiment_e0509.py` `robot_spheres` 양쪽에 1순위 등록** |
| **5. 경험 규칙 오염 · `ACT` 학습 데이터 오염** | 온라인 규칙 누적으로 `vLLM` 오판 증가, API 대기 `Dead-time` 및 본체 마커 노출로 `ACT` 정책 오염 | `SOLVE`식 **`Merge & Freeze` 동결** 엄수 + 로거 **`motion_active` 자동 트리밍** + 바닥 기준 마커(**`REF_ARUCO_BASE`**) 분리 녹화 |
| **6. `Orin 64GB` 메모리 경합 · 실시간 주기 간섭** | `vLLM` KV 캐시 증가로 `YOLO TensorRT`나 `50Hz` `subskill_*.trt` 제어 지터 발생 | 실효 `≤ 25.6GB` 하드 캡(`Orin 0.40` / `DGX 0.21`), `--max-num-seqs 5` 고정 및 **모션/접촉 루프 중 `vLLM` 동기 호출 절대 금지** 계약 |
| **7. `Zone L` 전자저울 가림 · 백라이트 반사 오독** | 토너가 LCD를 가리거나 파란색 백라이트 번짐으로 무게 오기록 | `Zone L` 비가림 안착 방위 물리 고정 + 그리퍼 완전 이완 후 **`1.5s` 정착 대기** + **`5~7`프레임 다중 보팅(`±1g` 일치 검증) 및 `1cm` 반사 회피 재촬영** |
| **8. `Task 4` 협업 급지(`Zone H`) 조기 오출발** | 작업자 용지 보충 중 버튼 오클릭 또는 비전 일시 사각으로 재장착 모션 조기 진입 | **`S2` 진입 시 기존 확인 래치 강제 초기화 + `[신선한 UI 보충 완료 신호] AND [연속 2.0s 비전 CLEAR + has_paper]` 이중 하드 인터락 + 단방향 Fail-Safe(`vLLM` 잠금 해제 권한 불허)** |

---

## 10. `W1` 즉시 실행 체크리스트 (Kick-off Action Items)

- [ ] **1. 7대 접촉 소형 두뇌 우선순위 및 `Anchor Pose` 실기 오차 실측 (`전략 02·03` 합동):** 5대 워크셀 Zone(`Zone C/R/L/H/G`) 지그 고정 직후, 파일럿 1순위인 `4-B`(하부 카세트 재장착) 및 `3-D`(`±5mm` 토너 재장착)의 고정 시작동작 도착 반복 오차(`dx, dy, dz, drpy`)와 그리퍼 `D405` 클로즈업 시야각(비가림 여부)을 실측 동결
- [ ] **2. 초미세 `Micro Seed Pack` 로거 및 무압축 규격 동결 (`전략 03` 합동):** `2~5mm / 2~3°` 접근 키포즈 추출기 + 접촉 구간 `50Hz` 무압축 `raw_contact_50hz.parquet` 저장기 + `motion_active` Dead-time 자동 트리밍 + `REF_ARUCO_BASE` 클린 녹화 파이프라인 확정
- [ ] **3. 오프라인 교사 LLM 3종 환경 세팅 (`DGX Spark`):** `Gemini 4 Carbon` · `Gemini 4 Neon` · `Claude Opus 5.5` API 키/엔드포인트(`jikji_amp_models.yaml`) 구성 및 주차별 에피소드 예산 상한(`≤ $0.5/ep` 알람) 설정
- [ ] **4. 양대 호스트(`DGX Spark` `.venv` & `Jetson AGX Orin 64GB` Docker) 로컬 `vLLM Service`(`Qwen3-VL`) 2-단 서빙 및 단일 프로세스 `Control Tower` 구축:** `:8000` 게이트웨이 ↔ `:8001` 엔진(`Orin 0.40` / `DGX 0.21`, `--max-num-seqs 5`) 옵션으로 표준 **`Qwen3-VL-4B-Instruct` (`FP16`)** 서버를 띄운 상태에서 `YOLO TensorRT`(`30Hz`) + 더미 `subskill_*.trt`(`50Hz`) 동시 부하 스트레스 테스트로 주기 간섭 `0ms` 검증
- [ ] **5. `Zone L` 전자저울 DB 및 `Task 4` 이중 인터락 ROS 2 인터페이스 동결 (`전략 01·02` 합동):** `toner_weight_history` SQLite 테이블/JSON 스키마 생성, 4색 토너 공카트리지/만충 기준 중량 실측 캘리브레이션, `/jikji/tier1/dispatch_task` · `/jikji/mission_control/operator_confirm` 메시지 타입 확정
