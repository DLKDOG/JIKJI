# [ADR 총괄 목차 및 템플릿] JIKJI 아키텍처 의사결정 기록집 (`decisions/`)

본 폴더는 설계 토론 및 `/grill-me` 인터뷰를 거쳐 **최종 합의·확정된 기술 의사결정(ADR: Architecture Decision Record)**만 1~2페이지로 정제하여 보관하는 공식 판례집입니다.

* **날것(Raw)의 진행 중 토론 메모**: 로컬 전용 `notes/drafts/`에만 보관 (Git · Google Drive 미연동 — SSOT 노이즈 차단)
* **확정된 의사결정 요약(ADR)**: 본 폴더(`docs/00_폴더구조_및_코드아키텍처/V1.0/decisions/`)에 박제하여 Git과 Google Drive 양쪽에 동기화 (**특히 "검토했다가 버린 대안과 기각 사유"를 명시하여 팀원이나 새 AI 세션이 이미 폐기된 안을 재제안하는 현상을 원천 방지**)

---

## 1. 누적 의사결정(ADR) 목차

| ADR 번호 | 일자 | 상태 | 의사결정 제목 및 핵심 결론 |
| :---: | :---: | :---: | :--- |
| [`ADR_001`](./ADR_001_20261226_단일루트_3대외부연결_및_문서동기화_거버넌스.md) | `2026-12-26` | **확정 (Accepted)** | `team6_JIKJI` 단일 루트 + 3대 외부 루트 무수정 연결, 최신 `V1.0*` 선별 Drive 동기화 및 `Raw 로컬 / ADR 공유` 2단 토론 거버넌스 확정 |
| [`ADR_002`](./ADR_002_20261227_프로토타입실전화_Qwen3VL서빙_SE3안전수식_및_관제배선_확정.md) | `2026-12-27` | **확정 (Accepted)** | GitHub(`DLKDOG/JIKJI`, 핵심 마크다운 `docs/00~02` 선택 추적) 기준선, `Qwen3-VL-4B` 2-단 서빙·5장 독립 병렬 보팅·`25.6GB` 실효 캡(`DGX 0.21`), 무의존 단일 프로세스 `Control Tower` + `Task 4` 토큰 SSOT, `SE(3)`/`TCP -Z` 안전 수식 교정 및 `E0509` `Macro/Micro` 어댑터 분리 확정 |
| [`ADR_003`](./ADR_003_20261228_로봇자동스윕수집_RoboPendant역할분리_및_3D자동투영데이터프로세싱_확정.md) | `2026-12-28` | **확정 (Accepted)** | 듀얼 카메라 장착 `E0509` 자동 `Look-At` 스윕 수집, `robo_pendant` 역할 분리(`link_6`+표준 광학축·동시 카메라·무왜곡 `50Hz` 파일 계약) 및 사후 대표 1장 클릭 ➔ 다각도 `K=3` 3D 자동 투영·`SAM 2`·소형두뇌 텐서 데이터 프로세싱 확정 |
| [`ADR_004`](./ADR_004_20261228_다회차학습체크포인트_외부창고격리_데이터버전계보_및_우승모델승격규약_확정.md) | `2026-12-28` | **확정 (Accepted)** | 다회차 학습 중간 `.pt` 외부 창고(`~/datasets/team6_JIKJI/03_training_runs/` + `artifacts/training_runs` 링크) 물리 격리(`~/IsaacLab/logs` 무오염), 불변 데이터 버전 폴더 + `run_lineage.json` 자동 계보 기록 및 우승 `best.pt` 1개 + `.onnx` 세트 승격(`Drive 08_`) 확정 |
| [`ADR_004`](./ADR_004_20261228_유선스위치제어망_이중NIC분리_및_카메라직결_연결규약_확정.md) | `2026-12-28` | **확정 (Accepted)** | 중앙 기가비트(PoE+) 유선 스위치 제어 전용망(`E0509`·개발 PC·엣지 PC·`D555`) + 양대 PC Wi-Fi 인터넷 분리(`never-default`·FastDDS 유선 격리) 및 `D405`/`D455f` 본체 독립 USB 3.2 직결 운영 규약 확정 |

---

## 2. 신규 ADR 작성 표준 템플릿 (`ADR_NNN_YYYYMMDD_주제.md`)

새 토론이 마무리되면 아래 템플릿을 복사하여 `ADR_NNN_YYYYMMDD_주제.md` 형태로 생성하고 위 목차 표에 1줄을 추가한 뒤 `/usr/bin/python3 tools/push_adr_to_gdrive.py`로 검증·반영합니다.

```markdown
# [ADR-NNN] 의사결정 제목 요약 (YYYY-MM-DD)

* **상태**: 확정 (Accepted) ｜ 대체됨 (Superseded by ADR-XXX)
* **관련 상위 문서**: [`JIKJI_6주_과제계획서_V1.0.md`](../../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md) 또는 해당 전략문서 링크
* **관련 코드 모듈**: `modules/{common, data, simulation, training, robot_runtime, vllm_service, control_tower}/...`

## 1. 고민 쟁점 및 배경 (Context & Grill-Me Questions)
- 해결하려던 핵심 문제와 제약 조건(하드웨어·시간·안전·용량 등)을 3~5줄로 요약합니다.

## 2. 검토한 대안 및 기각 사유 (Rejected Alternatives ★ 필수)
| 검토 대안 | 기각한 결정적 이유 (Why Rejected) |
| :--- | :--- |
| **대안 A**: ... | • ... (추후 다른 팀원이나 AI가 이 대안을 다시 꺼내지 않도록 구체적 결함 명시) |
| **대안 B**: ... | • ... |

## 3. 최종 결정 사항 (Decision)
- 채택한 구조·수치·규칙을 명확하고 실행 가능한 문장으로 선언합니다.

## 4. 연쇄 반영 내역 (Consequences & Updated Files)
- **업데이트한 문서**: ...
- **업데이트한 코드/설정**: ...
```
