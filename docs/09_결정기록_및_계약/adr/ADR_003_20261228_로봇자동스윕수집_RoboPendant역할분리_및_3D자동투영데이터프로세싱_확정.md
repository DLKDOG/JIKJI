# [ADR-003] 듀얼 카메라 장착 로봇 자동 스윕 수집, `robo_pendant` 역할 분리 계약 및 3D 자동 투영 데이터 프로세싱 확정 (2026-12-28)

* **상태**: 확정 (Accepted)
* **관련 상위 문서**:
  * [`JIKJI_6주_과제계획서_V1.0.md`](../../01_PRD/V1.0/JIKJI_6주_과제계획서_V1.0.md)
  * [`01_객체인식_비전_전략_V1.0.md`](../../02_전략문서/V1.0/01_객체인식_비전_전략_V1.0.md) · [`03_모듈형_소형두뇌_학습_전략_V1.0.md`](../../02_전략문서/V1.0/03_모듈형_소형두뇌_학습_전략_V1.0.md) · [`05_데이터_취득_및_구축_전략_V1.0.md`](../../02_전략문서/V1.0/05_데이터_취득_및_구축_전략_V1.0.md)
  * [`01_JIKJI_7대직교모듈_전체큰그림_V1.0.md`](../../00_폴더구조_및_코드아키텍처/V1.0/01_JIKJI_7대직교모듈_전체큰그림_V1.0.md) · [`02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md`](../../00_폴더구조_및_코드아키텍처/V1.0/02_JIKJI_7대모듈_상세폴더_및_내부구조_V1.0.md) · [`03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md`](../../00_폴더구조_및_코드아키텍처/V1.0/03_멀티PC_동기화_Git_및_대용량에셋_운영규약_V1.0.md)
  * [`ADR_001`](./ADR_001_20261226_단일루트_3대외부연결_및_문서동기화_거버넌스.md) · [`ADR_002`](./ADR_002_20261227_프로토타입실전화_Qwen3VL서빙_SE3안전수식_및_관제배선_확정.md)
* **관련 코드 모듈**: `modules/common/{contracts,math3d}/`, `modules/data/{processors,pool_sync}/`, `modules/training/{vision_distill,vlm_lora}/`, `tests/unit/`

---

## 1. 고민 쟁점 및 배경 (Context & Grill-Me Questions)

1. **로봇 장착 듀얼 카메라(`D405` + `D455f`) 즉시 활용**: 기존 `전략 05` 1단계는 로봇 배선 대기 시간을 피하기 위해 수동 가짜 손목 리그 촬영을 가정했으나, 현 시점에 실물 `두산 E0509`에 그리퍼 `D405`와 손목 `D455f`가 모두 장착 완료되어 **고정 물체/복합기 상대 로봇 자동 다각도 스윕 촬영(정밀 기구학 포즈 동시 저장)**이 즉시 가능해짐.
2. **범용 티칭 스튜디오(`robo_pendant`)와 과제 데이터 프로세싱(`team6_JIKJI`)의 경계 설정**: `robo_pendant`는 `100%` 로봇·작업물 중립(`Ghost-First` & `150ms` 데드맨 워치독) 가상 펜던트이므로, 어디까지를 `robo_pendant` 범용 기능 수정·추가로 위임하고 어느 지점부터 `team6_JIKJI` 전용 데이터 프로세싱 모듈에서 독자 개발할지 명확한 분리 기준과 단일 파일 계약이 필요함.
3. **고유 조작점(`K=3` 키포인트) 수동 라벨링 병목 및 접촉 시연 외력(`F_ext`) 오염 해소**: 수천 장의 스윕 이미지에 비대칭 `K=3` 조작점을 일일이 수동 라벨링하는 공수를 제거하고, 7대 접촉 소형 두뇌(`50Hz`) 시연 수집 시 사람 손힘 혼입과 등속 리타이밍으로 인한 접촉 물리 파형 왜곡을 차단해야 함.

---

## 2. 검토한 대안 및 기각 사유 (Rejected Alternatives)

| 검토 대안 | 기각한 결정적 이유 (Why Rejected) |
| :--- | :--- |
| **대안 A-1**: 듀얼 카메라 장착 완료 후에도 수동 가짜 손목 촬영을 주력으로 진행 | • 프레임별 카메라 6D 월드 좌표(`T_base_cam`)가 없어 수천 장의 비대칭 `K=3` 조작점을 전부 수동 라벨링해야 하며, 작업자 손떨림 블러와 색상별 시점 편차가 발생함. |
| **대안 A-2**: `robo_pendant`의 기존 `640×360` 웹 HUD JPEG/MP4 및 내부 툴 정렬축(`-Y, -X, +Z`), 그리퍼 TCP(`145mm`) 기준 포즈를 학습 데이터로 직접 사용 | • 손실 압축·해상도 축소로 `±5mm` 토너 슬롯 레일과 전자저울 LCD 세그먼트가 뭉개지며 `16-bit Depth(mm)`가 유실됨.<br>• `robo_pendant` TCP(`145mm`)와 `JIKJI` TCP(`198mm`) 간 `53mm` 오차 및 비전 표준 광학축(`+X 우, +Y 하, +Z 정면`) 대비 `90°` 회전 불일치가 발생함. |
| **대안 A-3**: 현장 촬영 시 `robo_pendant` UI에서 매번 `K=3` 조작점 3곳을 정밀 클릭한 뒤 스윕을 시작하고 `컬러 레이저 복합기` 클래스를 `robo_pendant`에 내장 | • `robo_pendant`의 과제 중립성(`Task-Neutral`)을 훼손하며, 현장에서 클릭 실수 시 로봇 재촬영이 필요해 수집 속도가 급감함 (원본 RGB-D+포즈만 저장하면 사후 PC에서 대표 프레임 1장 클릭으로 무한 재생성 가능). |
| **대안 A-4**: `50Hz` 접촉 시연을 손으로 로봇을 잡고 미는 직접교시(`Freedrive`)로 녹화하고 `30mm/s` 등속 호길이 재보간(`retime`)을 일괄 적용 | • `Freedrive` 시 내장 토크 센서 추정 외력(`F_ext_6d`)에 슬롯 접촉 반력과 작업자 손힘이 합산되어 힘 학습 데이터가 오염되며, 등속 재보간 시 슬롯 안착·버튼 클릭 순간의 실제 힘-시간 파형이 왜곡됨. |

---

## 3. 최종 결정 사항 (Decision)

1. **`robo_pendant` 위임 범위(기본 수정 4건 + 범용 추가 2건) 및 단일 원시 세션 폴더 계약**:
   * **기본 수정 4건**: ① 웹 HUD(`640×360`)와 분리된 오버레이 없는 원본 해상도 RGB + `16-bit` Depth(`mm`) + 원본 `CameraInfo` 보존, ② 파일 저장 시 불변 **`6번 손목 플랜지(link_6)` 원천 포즈(`T_base_link6`) + OpenCV/ROS 표준 카메라 광학축(`+X 우, +Y 하, +Z 광축`)** 통일 및 실물 `RH-P12-RN-A` 부하 전류(`effort`) 수신 추가, ③ 8~24 Pose 누적 `AX=XB` 다중 포즈 `Hand-Eye` 보정 지원, ④ 앞뒤 정지 대기시간만 잘라내고 접촉 구간 원본 `50Hz` 시간·외력 파형을 원형 보존하는 `Dead-Time Trim Only` 옵션 추가.
   * **신규 범용 기능 2건**: ⑤ 카메라 1회 클릭 3D 응시점(`P_target`) 기준 `Look-At` 돔/원뿔 스윕 매크로 생성기(3D 고스트 사전 검증 + 데드맨 홀드 실행), ⑥ 수집 시작 시 **수동 WB(`~4700K`) · 노출 상한(`≤9000μs`) · `D455f Emitter ON` 자동 잠금** 및 **감지된 활성 카메라 전체 동시 저장 기본(`ALL`, 단일 카메라 선택 옵션 제공)** 원시 세션 레코더.
   * **단일 연결 계약**: 두 프로젝트는 코드 `import` 없이 `<session_dir>/{session_meta.json, poses.jsonl, raw_contact_50hz.jsonl, cameras/<cam_id>/{camera_info.json, rgb/*.png, depth_mm/*.png}}` 파일 규격으로만 연결한다.
2. **비전 데이터 프로세싱 — 「사후 대표 사진 1장 클릭 ➔ 다각도 `K=3` 3D 자동 투영 + `SAM 2` 점 프롬프트 증류」 (`안건 2`)**:
   * 현장에서는 중심 응시점만 잡아 빠르게 스윕 촬영·원본 저장만 완료하고, `team6_JIKJI` 오프라인 프로세서에서 클립별 대표 프레임 1장에 `K=3` 조작점(`kp0~kp2`)을 지정해 베이스 3D 좌표를 산출한 뒤 전 프레임에 자동 투영한다.
   * 투영 깊이와 실측 `16-bit Depth`를 대조하는 **Z-Buffer 가림 검사**로 `visible(v=2)` / `occluded(v=1)` / `out-of-frame(v=0)`을 자동 판정하고, 투영된 2D 점을 `SAM 2` 양성 점 프롬프트로 전달해 마스크·BBox를 병합(`fliplr=0.0` 강제)하며 육안 검수용 `preview/*.png` 오버레이를 자동 생성한다.
3. **`50Hz` 접촉 시연 원격 조종 원칙 및 7대 소형 두뇌 전용 텐서 컴파일러 분리 (`안건 3`)**:
   * 접촉 시연은 부품 위 마커를 제거한 상태에서 `robo_pendant` 원격 미세 조종(`Teleop`, 사람 손 비접촉)으로 순수 접촉 반력만 녹화하며, `team6_JIKJI/modules/data/processors/subskill_compiler.py`가 원시 `50Hz` 로그로부터 `seam_delta_6d`, `Z_stack`, `d_clear`(충돌 구체 여유거리), `jam_flag`, `a_prev`를 계산해 7대 소형 두뇌별 `26D~38D` 관측·행동 학습셋을 조립한다.
4. **저울 LCD(`축 2`) · 기구 저항력(`축 3`) 통합 추출 및 Data Pool 양방향 동기화 (`안건 4`)**:
   * 세션 메타의 `gt_weight_g`와 미세 스윕(`±1~2cm`) 버스트를 자동 매칭해 저울 채점 CSV 및 `Qwen3-VL` SFT/평가 JSONL을 빌드하고, 저속(`5%`) `50Hz` 접촉 로그에서 피크 저항력·슬라이드 마찰력(`N`)을 자동 추출해 설정/USD YAML로 내보내며, 로컬 직결 및 Google Drive `05_데이터풀` `push/pull/unpack` CLI를 완비한다.

---

## 4. 연쇄 반영 내역 (Consequences & Updated Files)

* **업데이트한 문서**: `docs/00_폴더구조_및_코드아키텍처/V1.0/decisions/00_ADR_목차_및_작성템플릿.md`, 본 `ADR_003` 문서
* **업데이트한 코드**:
  * `modules/common/contracts/data_manifest.py` (원시 수집 세션 스키마 계약), `modules/common/math3d/pinhole_projection.py` (표준 광학축 핀홀 역투영·재투영·Depth Z-Buffer 가시성 수식)
  * `modules/data/processors/{png_io.py, vision_extractor.py, contact_trimmer.py, subskill_compiler.py, dataset_exporter.py}`
  * `modules/data/pool_sync/gdrive_pool.py` (양방향 `list / push / pull / unpack` CLI)
  * `modules/training/vision_distill/keypoint_merger/auto_project_k3.py`, `modules/training/vlm_lora/build_sft_jsonl.py`
  * `tests/unit/test_data_processing_pipeline.py`
