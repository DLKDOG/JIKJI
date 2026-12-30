# [세부 실행계획 06] 다중 PC · Google Drive `05_데이터풀` 동기화, 점진적 QC(`Permissive ➔ Strict`) 승격 및 실기 실패 역환류 운영 매뉴얼 — V1.0

* **상위 마스터플랜**: [`00_데이터취득_및_프로세싱_마스터플랜_V1.0.md`](./00_데이터취득_및_프로세싱_마스터플랜_V1.0.md)
* **연계 운영 규약**: [`03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md`](../../../00_폴더구조_및_코드아키텍처/V1.0/03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md)
* **운용 주기**: **수집 기간 매일 마감 `15분` 백업·동기화 & `Step 2/3` 실기 통합 중 상시 환류**

---

## 1. 목적 및 완료 조건 (Exit Criteria)

수 기가바이트에 달하는 원시 이미지·깊이·`50Hz` 로그가 Git 저장소를 오염시키거나 특정 팀원 PC에만 고립되지 않도록 **`~/datasets/team6_JIKJI/` (`$JIKJI_DATA_ROOT`) ↔ Google Drive `05_데이터풀_객체인식_로봇모션` 표준 패키징·동기화 루틴**을 운영하고, 초기 소량 관통(`Permissive`)에서 성숙기 고품질 학습(`Strict`)으로의 단계적 전환 및 실기 실패 로그 재학습(`Closed-Loop DAgger`) 절차를 정의합니다.

- [ ] **1. 코드 저장소 바이너리 오염 `0건`**: `git status` 시 `.png`, `.npz`, `.mcap`, `.tar.gz`가 단 1개도 추적되지 않음을 상시 유지
- [ ] **2. 당일 수집본 Google Drive `05_데이터풀` 백업 완료**: 하드웨어 PC 디스크 장애 시에도 전량 복구 가능하도록 도메인별(`vision` / `motion` / `common_specs`) `.tar.gz` 번들 업로드
- [ ] **3. 점진적 QC 운영**: 초기 파일럿에서는 경고(`WARN`)만 확인하며 전 파이프라인을 즉시 관통시키고, 목표 Quota 달성 후 합의 하에 `--strict` 승격 심사 적용

---

## 2. 시나리오별 데이터 이동 · 동기화 Step-by-Step 매뉴얼

### 시나리오 A: `DGX Spark` 본체에서 직접 수집하고 바로 학습할 때 (복사 `0초` 로컬 직결)
`Step 2`(`DGX Spark`에 로봇 LAN + 카메라 USB 직결) 환경에서는 `RoboPendant V1.4`를 띄울 때 `JIKJI_DATA_ROOT="$HOME/datasets/team6_JIKJI"`를 지정했으므로 **파일 이동 없이 `00_local_staging/`에서 곧바로 `Plan 02 ~ 05`의 프로세싱 명령어를 실행**하면 `02_training_ready/`에 학습셋이 준비됩니다. (단, 하루 작업이 끝나면 아래 시나리오 B의 `push` 명령으로 클라우드 백업본을 올려둡니다.)

---

### 시나리오 B: 팀원 분업 PC / `Jetson Orin`에서 수집 ➔ Google Drive `05_데이터풀` 업로드(`Push`)

하루 촬영이 끝나면 수집한 세션들을 도메인별 묶음(`.tar.gz` + `bundle_manifest.json` 자동 내장)으로 패키징해 Google Drive `05_데이터풀`의 3대 지정 폴더(`vision` = `01_객체인식_및_저울OCR`, `motion` = `02_로봇모션_및_주행로그`, `common_specs` = `03_공통_물리실측_및_HandEye`)에 업로드합니다.

```bash
cd ~/ros2_ws/projects/team6_JIKJI

# 1) 당일 수집 폴더 또는 정제 파일을 bundle_manifest.json 내장 .tar.gz 아카이브로 패키징
/usr/bin/python3 -c '
from pathlib import Path
from modules.data.pool_sync.packager import package_data_pool_bundle

staging = Path.home() / "datasets/team6_JIKJI/00_local_staging"
out_cache = Path.home() / "datasets/team6_JIKJI/01_drive_cache/01_객체인식_및_저울OCR"
# 원하는 파일/압축본 목록을 묶어 단일 번들 생성
archive = package_data_pool_bundle(
    bundle_id="20261228_plan02_toner_4colors_raw",
    pool_domain="01_객체인식_및_저울OCR",
    asset_paths=list(staging.rglob("session_meta.json")),  # 또는 세션 tar 묶음 지정
    out_dir=out_cache,
    qc_stage="raw",
    notes="Plan 02 4색 토너 단품 스윕 촬영분",
)
print("Packaged:", archive)
'

# 2) Google Drive 05_데이터풀 해당 도메인 폴더 목록 확인 (--execute 추가 시 실제 원격 조회)
/usr/bin/python3 -m modules.data.pool_sync.gdrive_pool list --pool vision --execute

# 3) 패키징된 번들 업로드 (먼저 --execute 없이 dry-run 명령 확인 후 --execute 로 실제 업로드!)
/usr/bin/python3 -m modules.data.pool_sync.gdrive_pool push \
  --bundle ~/datasets/team6_JIKJI/01_drive_cache/01_객체인식_및_저울OCR/20261228_plan02_toner_4colors_raw.tar.gz \
  --pool vision --execute
```
*(※ 같은 유선 스위칭 허브 `110.120.1.x`에 물려 있는 `Jetson Orin ↔ DGX Spark` 사이에서는 인터넷을 거치지 않고 `rsync -avP ~/datasets/team6_JIKJI/00_local_staging/ epod@110.120.1.100:~/datasets/team6_JIKJI/00_local_staging/`로 초당 `~110MB/s` 로컬 직송도 가능합니다!)*

---

### 시나리오 C: 학습 서버(`DGX Spark`)에서 Drive 번들 내려받기(`Pull`) & 안전 압축 해제(`Unpack`)

```bash
cd ~/ros2_ws/projects/team6_JIKJI

# 1) Drive 파일 ID를 지정해 01_drive_cache/<도메인>/ 으로 다운로드
/usr/bin/python3 -m modules.data.pool_sync.gdrive_pool pull \
  --file-id <GDRIVE_FILE_ID> --pool vision --execute

# 2) 경로 이탈(Path Traversal) 보안 검사를 거쳐 00_local_staging/ (또는 지정 경로)에 안전 압축 해제
/usr/bin/python3 -m modules.data.pool_sync.gdrive_pool unpack \
  --archive ~/datasets/team6_JIKJI/01_drive_cache/01_객체인식_및_저울OCR/<번들파일명>.tar.gz
```

---

## 3. 점진적 데이터 품질 게이트 운영 규약 (`Permissive First ➔ Strict Later`)

`AGENTS.md` 제6조 헌법에 따라 데이터 품질 검사는 프로젝트 성숙도에 맞춰 **2단계**로만 전환합니다.

| 운영 단계 | 활성화 옵션 | 동작 방식 | 전환 조건 |
| :--- | :--- | :--- | :--- |
| **1단계: 초기·중기 관통기 (`기본값`)** | **`Permissive` (`strict=False`)**<br>별도 플래그 없이 기본 실행 | • 샘플 수 부족, 일부 메타 필드 누락, 미세 선명도 미달이 있어도 **절대 에러로 멈추지 않고 `"warnings": [...]` 리스트만 출력한 뒤 전량 학습셋으로 통과**시킴<br>• 소량 파일럿 데이터만으로 수집~학습~추론 전체 배선을 당일 검증 가능 | 현재 기본 적용 상태 |
| **2단계: 양산·최종 배포기** | **`Strict` (`--strict` / `--strict-qc`)** | • 광학 잠금 미적용(`optical_lock_applied=false`), `50Hz` 미만 샘플링, `motion_active` 미절단, 부품 위 ArUco 마커 노출(`true`), `gt_weight_g` 누락 시 **즉시 승격 거부(Exception)** 하여 골든 학습셋 오염을 원천 차단 | `Plan 02 ~ 05` 본 수량 수집 완료 후 **팀/사용자 명시적 합의 시점에만** 활성화 |

---

## 4. 실기 실패 블랙박스 로그 ➔ 핀포인트 재수집 역환류(Closed-Loop) SOP

`Step 2`(`DGX` 실기) 또는 `Step 3`(`Orin` 실기) 통합 주행 중 특정 구간에서 실패가 발생했을 때 전체 데이터를 다시 모으지 않고 **실패한 부품/소형 두뇌 단 1개만 정밀 타격 보강**합니다.

1. **블랙박스 부검 (`artifacts/logs/runs/<타임스탬프>_<run_id>/`)**:
   * `events.jsonl`과 `env_info.json`(`workcell_common_sha256`)을 열어 **① 비전 이음매 측정 오차(`[파트 A/B]` 문제)** 인지, **② 특정 접촉 소형 두뇌(`subskill_*`)의 레일 걸림·힘 초과 문제**인지 원인을 분리합니다.
2. **원인별 핀포인트 `15분` 처방**:
   * **비전 오검출/키포인트 지터가 원인인 경우**: 해당 조명·각도 조건에서 `Plan 03` 절차로 **`2~3 스윕 세션`(`~40장`)만 추가 촬영** ➔ `auto_project_k3.py` 1장 클릭 라벨링 ➔ 기존 골든 데이터셋(`70% Replay` 유지)과 합쳐 학생 YOLO만 빠르게 재학습합니다.
   * **특정 소형 두뇌(예: `3-D` 시안 슬롯 우측 편향 걸림)가 원인인 경우**: 다른 6개 소형 두뇌는 건드리지 않고, `Plan 05` 절차로 **`OBS_TONER_CLOSE`에서 우측 `+8~12mm` 오프셋 출발 복구 시연 `10~15 에피소드`(`약 10분 소요`)만 추가 녹화** ➔ `subskill_compiler.py --subskill 3-D` ➔ `subskill_3D_toner_insert.onnx` 1개만 재출하하여 교체합니다.

---

## 5. 일일 마감 3분 체크리스트

- [ ] 오늘 촬영한 `00_local_staging/` 세션들이 `vision_extractor` / `dataset_exporter` / `subskill_compiler`를 통해 `02_training_ready/`로 에러 없이 변환되었는가?
- [ ] `git status -s` 실행 시 코드 저장소 안에 대용량 이미지/데이터 파일이 섞여 들어가지 않았는가?
- [ ] 중요 원시 번들 및 갱신된 `calib_real.yaml` / `obs_anchor_poses_v1.yaml`을 Google Drive `05_데이터풀`에 백업했는가?
