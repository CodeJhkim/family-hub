# 2026-12-27 — Markdown 사용 전환 및 003 스펙 검토

- 사용자 요청에 따라 002 자동 추출은 시간 초과로 실사용 검증을 보류했다. 기존 코드는 유지하고 준비한 Markdown을 가져와 사용한다.
- 003의 dad 개인 DM 기준 자연어 일정 조회 및 지식 답변 스펙·계획·검증표를 작성했다.
- 현재 Ollama 사용, 내 일정 조회 범위, 웹 보완 조건의 합의를 기다린다.
- [로드맵](../00-overview/roadmap.md) · [003 스펙](../03-features/003-family-qa/spec.md)
- 승인 후 개인 DM 자연어 일정 조회, 공유 FTS 검색·Ollama 원문 인용과 명시적 공개 웹 검색을 구현했다. [ADR-007](../02-adr/007-family-qa-first-release.md)
- 백엔드 33건과 실제 Ollama의 합성 문서 답변을 확인했다. 다음은 dad 개인 DM 실수신 확인이다. DuckDuckGo HTTP 202 및 Tavily 미설정으로 실제 웹 결과는 별도 확인이 필요하다. [검증표](../03-features/003-family-qa/verification.md)
- dad가 실제 개인 DM에서 자연어 일정 조회와 공유 지식 답변 두 가지를 확인했다. 실제 웹 검색은 제공자 연결 후 확인하며 다음 구현은 004로 진행한다.
