# Local Discussion & `/grill-me` Scratchpad (`notes/`)

이 폴더는 설계 토론 및 `/grill-me` 압박 문답 과정의 **날것(Raw) 메모와 확정 전 초안**을 클라우드(Google Drive)나 Git 오염 없이 자유롭게 기록하는 로컬 샌드박스입니다.

## 2단 운용 규칙
1. **토론 중 (`notes/drafts/` — 로컬 전용)**:
   - `notes/drafts/` 아래의 모든 파일은 `.gitignore`로 Git 추적에서 제외되며 Google Drive와도 동기화하지 않습니다.
   - 폐기될 가설, 수식 스케치, `/grill-me` 중간 문답을 부담 없이 작성·삭제합니다.
2. **결정 확정 후 (`docs/00_폴더구조_및_코드아키텍처/V1.0/decisions/` — 공식 ADR 박제)**:
   - 토론이 끝나 결론이 확정되면 핵심 4요소(**① 쟁점 · ② 버린 대안과 기각 사유 · ③ 최종 결정 · ④ 반영 문서/코드**)만 1~2페이지로 압축하여 `ADR_NNN_YYYYMMDD_주제.md`로 승격합니다.
   - 승격 후 `/usr/bin/python3 tools/push_adr_to_gdrive.py`를 실행하면 링크 무결성 검증(`check_doc_links.py`) 통과 후 Google Drive `00_폴더구조_및_코드아키텍처/V1.0/decisions/`에 자동 반영됩니다.
