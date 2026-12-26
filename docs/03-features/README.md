# 단위 기능 개발 (Vertical Slices)

모든 구현은 **끝까지 동작하고 검증할 수 있는 작은 단위(Slice)**로 나누어 이 폴더에서 관리합니다.

## 새 단위 기능 시작 절차

1. `_template/` 폴더를 복사해 `NNN-feature-name/` 생성 (예: `001-family-auth`, `002-kb-note-crud`)
2. `spec.md` 작성 → 사용자와 범위 및 완료 조건(AC) 합의
3. `plan.md` 작성 → 변경 범위 및 구현 단계 확인
4. 구현 진행 후 `verification.md`에 AC별 검증 결과 기록
5. [`docs/00-overview/roadmap.md`](../00-overview/roadmap.md) 현황표 갱신
