# [아키텍처 기준서 03] 멀티 PC 동기화 · Git 및 대용량 에셋 운영 규약 — V1.0
**`GitHub`(경량 소스코드) · `Google Drive`(V1.0 문서 SSOT & 대용량 에셋) 3원 분리 운영 및 신규 팀원 5분 온보딩 SOP**

| 항목 | 확정 내용 (`V1.0` 저장소 · 데이터 · 온보딩 운영 규약) |
| :--- | :--- |
| **문서 위상 / 버전** | **팀 협업 저장소 거버넌스 · 대용량 파일 정책 · 온보딩 표준 운영 절차(SOP) `V1.0`** ｜ `2026-12-26` |
| **연계 기준 문서** | • Master PRD: [`JIKJI_6주_과제계획서_V1.0.md`](../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md) (`0절` 클라우드 SSOT 거버넌스)<br>• 환경·구조 문서: [`01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`](./01_JIKJI_7대직교모듈_전체큰그림_V1.0.md) · [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](./02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md) |
| **핵심 목표** | 저장소 용량 폭발 및 버전 꼬임 없이 **`DGX Spark` · `Jetson AGX Orin 64GB` · `팀원 개인 PC`** 간 코드·문서·모델·USD 에셋을 일관되게 동기화 |

---

## 1. 3원 저장소 역할 분리 아키텍처 (`Code vs Docs vs Heavy Binaries`)

로보틱스·강화학습 프로젝트에서 소스코드와 수 기가바이트(GB)짜리 `rosbag2`/`MCAP` 영상, `.usd` 3D 메쉬, `.trt`/`.pt` 가중치를 하나의 Git 저장소에 무분별하게 커밋하면 클론 속도가 마비되고 브랜치 병합이 불가능해집니다. `team6_JIKJI`는 자산 성격에 따라 아래 3원 체계로 명확히 분리합니다.

```mermaid
flowchart TB
    subgraph GH["1. GitHub 원격 저장소 (DLKDOG/JIKJI · 경량 코드 & 핵심 명세 마크다운)"]
        G1["modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}/"]
        G2["config/{workcell_common.yaml, hosts/*.yaml, modes/*.yaml} (calib_real 제외)"]
        G3["docs/{00_폴더구조_및_코드아키텍처(ADR 포함), 01_PRD, 02_전략문서}/ + scripts/ · tools/ · tests/"]
    end

    subgraph GD_DOCS["2. Google Drive 문서 SSOT (team6_real_project/00~04)"]
        D1["00_폴더구조_및_코드아키텍처/V1.0/"]
        D2["01_PRD/V1.0/ · 02_전략문서/V1.0/"]
        D3["03_기술검토_및_레퍼런스/V1.0_* · 04_공통에셋_및_발표자료/"]
    end

    subgraph GD_HEAVY["3. Google Drive 데이터풀 · 에셋 · 릴리스 창고 (team6_real_project/05~08 — docs/ 자동 동기화 제외)"]
        H1["05_데이터풀_객체인식_로봇모션/\n(01_객체인식_및_저울OCR · 02_로봇모션_및_주행로그 · 03_공통_물리실측_및_HandEye)"]
        H2["06_시뮬레이션_디지털트윈_USD/ (복합기·E0509 충돌구체·5대Zone .usd — DGX 전용)"]
        H3["07_코드쉐어_및_릴리스패키지/ · 08_학습모델_동결규칙_및_검증리포트/ (.onnx · Qwen3-VL · rules_frozen.md · Gate 리포트)"]
    end

    LOCAL["각 팀원 로컬 PC / DGX Spark / Jetson Orin<br/>~/ros2_ws/projects/team6_JIKJI/"]

    GH <-->|"git pull / push"| LOCAL
    GD_DOCS -->|"tools/sync_gdrive_docs.py<br/>(최신 V1.0* 자동 선별 · 99_temp/초안 제외)"| LOCAL
    GD_HEAVY -.->|"필요한 태스크 에셋만 선택 다운로드<br/>(modules/simulation/usd/, artifacts/models/releases/, ~/datasets/team6_JIKJI/)"| LOCAL
```

---

## 2. 파일 유형별 추적·보관 정책 상세 기준표

| 자산 분류 | 파일 확장자 / 경로 예시 | Git 추적 여부 | 공식 기준 저장소 (SSOT) | 운영 규칙 |
| :--- | :--- | :---: | :--- | :--- |
| **소스코드 · 런치 · 스크립트** | `*.py`, `*.sh`, `CMakeLists.txt`, `package.xml`, `pyproject.toml` | **O (필수)** | **GitHub (`team6_JIKJI`)** | PR / 커밋 전 `pytest` 통과 및 `/home/<계정명>` 하드코딩 `0건` 유지 |
| **공통 설정 · 치수 SSOT** | `config/workcell_common.yaml`, `config/hosts/*.yaml`, `config/modes/{sim,real}.yaml` | **O (필수)** | **GitHub (`team6_JIKJI`)** | `blackbox_logger`가 매 실행 시 파일 `SHA-256` 해시를 자동 박제하여 실험 재현성 보장 |
| **장비별 로컬 캘리브레이션** | `config/calib_real.yaml` | **X (`.gitignore`)** | 실기 머신(`Orin` / `DGX`) 로컬 + Drive `05/03_공통_물리실측_및_HandEye/` | 카메라 시리얼·브래킷 재장착 시마다 갱신되므로 Git 충돌 방지를 위해 로컬 분리 |
| **아키텍처(ADR) · PRD · 전략 문서** | `docs/00_폴더구조_및_코드아키텍처/`, `docs/01_PRD/`, `docs/02_전략문서/` (`*.md`) | **O (필수)** | **GitHub (`DLKDOG/JIKJI`) & Google Drive (`00`~`02`) 동시 유지** | 코드와 핵심 아키텍처·ADR·전략 명세의 버전 정합성을 위해 3대 경량 마크다운 폴더는 Git 추적 및 Drive 동시 백업 |
| **레퍼런스 · 공통 이미지/발표 에셋** | `docs/03_기술검토_및_레퍼런스/`, `docs/04_공통에셋_및_발표자료/` (`*.png`, `*.pptx` 등) | **X (`.gitignore`)** | **Google Drive (`03`~`04`)** | 이미지·발표자료 용량 분리를 위해 `.gitignore` 제외 후 `python3 tools/sync_gdrive_docs.py`로 최신 `V1.0*`만 로컬 동기화 |
| **3D 디지털 트윈 시뮬 에셋** | 대용량 `*.usd` / 메쉬 (`> 10MB`) | **X (원칙 차단)** | **Google Drive (`06_시뮬레이션_디지털트윈_USD/`)** | `DGX Spark` 시뮬/강화학습 전용 다운로드 (`Jetson Orin` 다운로드 불필요) |
| **다회차 학습 중간 체크포인트** | `model_*.pt`, `last.pt`, `.safetensors`, TensorBoard, RL 검증 영상, `run_lineage.json` | **X (절대 금지)** | 로컬 외부 **`~/datasets/team6_JIKJI/03_training_runs/`** *(내부 `artifacts/training_runs` 심볼릭 링크)* | `ADR-005` 확정: `~/IsaacLab/logs` 무오염 및 `git clean`/재클론 증발 방지 (`DGX Spark` 전용 보관, `Orin`/Drive 미전송) |
| **승격 출하 모델 & 동결 규칙** | `*.onnx`, 재학습 시드용 우승 `*_best.pt` 1개, `run_lineage.json`, `Qwen3-VL` 병합본, `rules_frozen.md`, `skill_spec.json` | **X (가중치 바이너리)**<br>**O (코드 내 규격)** | **Google Drive (`08_학습모델_동결규칙_및_검증리포트/01_배포용_...`)** & `artifacts/models/releases/` | Drive `08_`에는 차기 `--resume` 재학습용 우승 `*_best.pt` 1개 + `.onnx` 세트로 백업하되, **`Jetson Orin` 실기 보드에는 경량 `.onnx`만 배포** (`.trt`는 호스트별 로컬 컴파일) |
| **분업 수집 데이터 · 로봇 모션 · 주행 로그** | `*.mcap`, `*.jsonl`/`*.parquet`, `16-bit` PNG, 티칭 위치 `YAML`, 실험 모션 `.py`, 아카이브(`.tar.gz`/`.tar.zst`) | **X (절대 금지)** | **Google Drive (`05_데이터풀_객체인식_로봇모션/`)** & 로컬 **`~/datasets/team6_JIKJI/`** *(내부 `artifacts/data_pool` 심볼릭 링크)* | 초기 무의존 `manifest.json` + `.jsonl` + `.tar.gz` 기본(`parquet/zst` 호환); 외부 NVMe(`01_drive_cache` ➔ `02_training_ready`)에 격리 보관 |
| **공식 평가 성적표 · 시연 영상** | `Gate 1~3` KPI 리포트, `vLLM` A/B 결과표, `*.mp4` | **X (`.gitignore`)** | **Google Drive (`08_학습모델_동결규칙_및_검증리포트/02_Gate평가_...`)** | 마일스톤별 정량 벤치마크 및 최종 완주 증빙 아카이빙 |

---

## 3. Google Drive ↔ 로컬 `docs/` 동기화 표준 절차 (SOP)

1. **최신 V1.0 문서 일괄 내려받기 (`Drive → Local`)**:
   ```bash
   cd ~/ros2_ws/projects/team6_JIKJI
   /usr/bin/python3 tools/sync_gdrive_docs.py
   /usr/bin/python3 tools/check_doc_links.py
   ```
   * `sync_gdrive_docs.py`는 **읽기 전용(`gdrive readonly`)**으로만 동작하므로 실수로 Drive 원본을 덮어쓰거나 삭제할 위험이 전혀 없습니다.
   * 파일 크기가 동일한 파일은 `[CACHED]`로 즉시 건너뛰어 수 초 내에 변경분만 반영하며, 모든 파일명을 Linux 표준 **UTF-8 NFC**로 정규화합니다.
2. **문서 버전업 · 폴더 고정 원칙 및 Drive 원본 반영 (`Local → Drive`)**:
   * **평시 버전업 표준 (`V1.0/` 폴더 · 파일명 고정 + 내부 버전만 갱신)**: 버전 폴더를 여러 개 생성하면 최신본 식별 혼선과 상대경로·공유 링크 단절이 발생하므로, **현재 `V1.0/` 폴더와 파일명(`*_V1.0.md`)은 고유 문서 주소로 계속 유지**하고 문서 내부 상단 메타표와 `📝 문서 개정 이력` 표에서만 버전 번호(`V1.1`, `V1.2` 등)를 올려 기록합니다 (과거 본은 Google Drive 자체 버전 기록 및 Git 커밋 이력으로 자동 보존).
   * **신규 폴더 생성 시 사용자 사전 허락 필수 (`임의 폴더 생성 금지`)**: `V2.0/` 등 새 버전 폴더나 신규 문서 하위 폴더를 새로 만들어 분리 저장하는 것은 **사용자의 명시적인 지시 또는 사전 허락이 있을 때만** 예외적으로 수행하며, AI 에이전트가 임의로 새 폴더를 생성하는 것을 엄격히 금지합니다.
   * 로컬에서 문서를 수정한 뒤에는 반드시 **`/usr/bin/python3 tools/check_doc_links.py`로 깨진 상대경로 링크 `0건`을 먼저 검증**한 후, 기존 공유 링크와 파일 ID가 유지되도록 `gdrive mutate update <FILE_ID> <LOCAL_PATH> --mime-type text/markdown`(또는 웹 UI 버전 업로드)으로 Drive SSOT를 인플레이스 갱신합니다.

---

## 4. 신규 팀원 & 새 작업 PC 5분 온보딩 체크리스트

새 팀원이 합류하거나 새 PC(`DGX Spark`, `Jetson AGX Orin`, 개인 Ubuntu 24.04 PC)를 세팅할 때 아래 **4단계 명령어**만 순서대로 실행하면 모든 환경 구축과 검증이 완료됩니다.

```bash
# [Step 1] 워크스페이스 projects 폴더에 team6_JIKJI 배치 (ros2_ws/src 가 아님에 주의!)
mkdir -p ~/ros2_ws/projects
cd ~/ros2_ws/projects
# git clone <GITHUB_REPO_URL> team6_JIKJI
cd ~/ros2_ws/projects/team6_JIKJI

# [Step 2] 외부 3대 루트 자동 연결 (상대경로 심볼릭 링크 + colcon build + IsaacLab 등록)
# ※ Isaac Sim/Lab이 없는 Jetson Orin 또는 일반 노트북에서는 --skip-isaac 옵션 추가
bash scripts/setup_env.sh

# [Step 3] (선택) Google Drive 최신 V1.0 문서 동기화 및 링크 무결성 확인
/usr/bin/python3 tools/sync_gdrive_docs.py
/usr/bin/python3 tools/check_doc_links.py

# [Step 4] 무하드웨어 코어·아키텍처·데이터 파이프라인 단위 테스트 통과 확인 (28/28 PASSED 확인)
/usr/bin/python3 -m pytest -v
```
