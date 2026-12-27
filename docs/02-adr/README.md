# Architecture Decision Records (ADR)

프로젝트의 주요 기술·설계 결정을 시간순으로 기록합니다.
결정이 바뀌더라도 기존 문서를 삭제하지 않고 새 ADR을 작성해 상태를 `superseded`로 변경합니다.

## 작성 규칙
1. [`000-template.md`](000-template.md)를 복사해 `NNN-kebab-case-title.md` 형식으로 생성합니다.
2. 생성 후 아래 인덱스 표에 등록합니다.

## ADR 인덱스

| 번호 | 제목 | 상태 | 날짜 | 비고 |
| --- | --- | --- | --- | --- |
| 000 | [ADR 템플릿](000-template.md) | `template` | 2026-12-10 | 표준 양식 |
| 001 | [기술 스택 및 단일 프로세스 모듈러 모놀리스 구조](001-tech-stack-and-modular-monolith.md) | `accepted` | 2026-12-11 | FastAPI + React/Vite + Mac 네이티브 |
| 002 | [데이터 저장소 및 RAG 검색 전략](002-storage-and-rag-strategy.md) | `accepted` | 2026-12-11 | SQLite(WAL) + FTS5 + 벡터 하이브리드 |
| 003 | [텔레그램 봇 연동, 일정 알림 스케줄러 및 최소 보안 정책](003-telegram-bot-notifications-and-security.md) | `accepted` | 2026-12-11 | Long Polling, 4인 화이트리스트, 구성원 로그인 |
| 004 | [로컬 LLM(LM Studio Qwen) 및 웹 검색 결합 Q&A 파이프라인](004-local-llm-and-web-search-qa-pipeline.md) | `accepted` | 2026-12-11 | LM Studio OpenAI 호환 + DuckDuckGo/Tavily |
| 005 | [전용 Google Calendar 양방향 동기화](005-google-calendar-dedicated-sync.md) | `accepted` | 2026-12-27 | 앱 생성 캘린더, dad 단독 시험 |
| 006 | [지식 추출 처리 우선순위](006-local-knowledge-extraction.md) | `accepted` | 2026-12-27 | Ollama·LM Studio·Markdown |
| 007 | [첫 가족 Q&A의 검색과 답변 방식](007-family-qa-first-release.md) | `accepted` | 2026-12-27 | Ollama·FTS5·개인 DM |

> 상태 값: `proposed` · `accepted` · `deprecated` · `superseded`
