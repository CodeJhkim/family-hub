# 2026-12-11 — Phase 2 아키텍처 및 기술 스택 확정 (ADR-001 ~ 004)

## 1. 이번 세션에서 완료한 일
- Mac mini (RAM 16GB, LM Studio 로컬 Qwen 9B~12B 공존) 환경에 최적화된 기술 스택·저장소·보안·RAG 파이프라인 아키텍처 확정
- ADR 4건 작성 및 인덱스 갱신:
  - [`docs/02-adr/001-tech-stack-and-modular-monolith.md`](../02-adr/001-tech-stack-and-modular-monolith.md)
  - [`docs/02-adr/002-storage-and-rag-strategy.md`](../02-adr/002-storage-and-rag-strategy.md)
  - [`docs/02-adr/003-telegram-bot-notifications-and-security.md`](../02-adr/003-telegram-bot-notifications-and-security.md)
  - [`docs/02-adr/004-local-llm-and-web-search-qa-pipeline.md`](../02-adr/004-local-llm-and-web-search-qa-pipeline.md)
  - [`docs/02-adr/README.md`](../02-adr/README.md)
- 시스템 아키텍처 개요 및 데이터 모델 초안 작성:
  - [`docs/01-architecture/system-overview.md`](../01-architecture/system-overview.md)
  - [`docs/01-architecture/data-model.md`](../01-architecture/data-model.md)
- [`docs/00-overview/roadmap.md`](../00-overview/roadmap.md)를 `Phase 3: MVP 단위 기능 순차 구현 & 검증`으로 전환
- 첫 번째 단위 기능 `001-shared-calendar-and-telegram-alerts` 초안 문서 작성 (`spec-review` 상태):
  - [`docs/03-features/001-shared-calendar-and-telegram-alerts/spec.md`](../03-features/001-shared-calendar-and-telegram-alerts/spec.md)
  - [`docs/03-features/001-shared-calendar-and-telegram-alerts/plan.md`](../03-features/001-shared-calendar-and-telegram-alerts/plan.md)
  - [`docs/03-features/001-shared-calendar-and-telegram-alerts/verification.md`](../03-features/001-shared-calendar-and-telegram-alerts/verification.md)

## 2. 핵심 아키텍처 결정 요약
1. **단일 프로세스 모듈러 모놀리스**: Python(FastAPI, `uv`) + React/TypeScript/Vite SPA 정적 서빙, Mac 네이티브 `launchd` 단일 서비스(`--workers 1`)로 운영.
2. **경량 저장소 & RAG**: SQLite(WAL 모드) + `data/uploads/` 로컬 파일 저장 + FTS5 키워드 & 벡터 하이브리드 검색.
3. **텔레그램 & 보안**: Long Polling(포트 개방 없음) + 가족 4인 User ID/가족방 Chat ID 화이트리스트 + 웹 4인 계정 로그인(30일 세션 쿠키) + 사설망(내부망/Tailscale) 격리 + `reminder_deliveries` 중복 발송 방지.
4. **로컬 LLM & 웹 검색**: OpenAI 호환 SDK로 LM Studio Qwen(9B~12B) 호출 + DuckDuckGo(무료 기본) / Tavily(API 키 시 자동 업그레이드) + `[가족 기록/매뉴얼]` · `[가족 캘린더]` · `[웹 검색 보완]` 출처 구분 답변.
5. **`001` 캘린더 세부 정책 확정**:
   - 종일 일정 알림 기준 시각: **`08:00 (Asia/Seoul)`**
   - 반복 일정 1차 범위: `매일 / 매주(요일 선택) / 매월(특정일) / 매년` + 선택적 종료일, 수정 시 전체 반복 일정 수정 기준.

## 3. 다음 세션에서 바로 할 일 (Next Action & Open Questions)
1. [`001-shared-calendar-and-telegram-alerts/spec.md`](../03-features/001-shared-calendar-and-telegram-alerts/spec.md)와 [`plan.md`](../03-features/001-shared-calendar-and-telegram-alerts/plan.md) 최종 승인(또는 수정 사항 반영)
2. 승인 후 `001` 상태를 `in-progress`로 바꾸고 `apps/api` · `apps/web` 프로젝트 골격 생성부터 구현·테스트 착수
3. *(선택 확인)* 실제 텔레그램 발송 테스트용 `@BotFather` 봇 토큰 보유 여부 확인 (없으면 가이드 제공, Dry-run/Mock 테스트로 먼저 검증 가능)
