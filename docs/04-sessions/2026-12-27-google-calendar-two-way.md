# 2026-12-27 — 전용 Google 캘린더 양방향 연동

- 사용자와 합의해 `005`를 명시적으로 연결한 보조 캘린더만 양방향 동기화하는 범위로 변경했다.
- 1차 검증은 dad 한 명과 전용 테스트 캘린더 한 개로 진행한다.
- 가족 전체 연동과 실제 공유는 별도 선택 마일스톤이다. 사용자가 공유할 때 함께 테스트하며 날짜는 미정이다.
- 충돌·삭제 정책, 알림 기본값, 필드 범위와 초기 동기화 정책은 스펙 검토에서 결정한다.
- [로드맵](../00-overview/roadmap.md) · [005 스펙](../03-features/005-google-calendar-sync/spec.md) · [검증 계획](../03-features/005-google-calendar-sync/verification.md)
- Family Hub 사전 알림은 텔레그램에서만 발송하고 Google Calendar로 복제하지 않기로 합의했다. Google에서 가져온 일정의 기본 사전 알림 여부는 결정 대기다.
- 사용자가 나머지 기본안도 승인했다. 최신 변경 우선, 삭제와 수정 충돌 보류, 제목·시간·종일·반복 동기화, 소급 반영 제외, 신규 Google 일정 사전 알림 없음으로 정했다.
- [ADR-005](../02-adr/005-google-calendar-dedicated-sync.md)에 앱 생성 캘린더 전용 OAuth, 이벤트 ID 매핑과 재시도를 기록했다.
- 양방향 구현과 자동 검증을 완료했다. 실제 OAuth 승인과 dad의 전용 캘린더 검증은 [README](../../README.md#005-google-calendar-단독-테스트)부터 이어간다.
