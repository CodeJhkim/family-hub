# 프로젝트 로드맵 및 현재 상태

> 이 문서는 프로젝트의 **단일 진행 현황판(Single Source of Truth)**입니다.
> 세션 시작 시 가장 먼저 확인하고, 의미 있는 진척이나 세션 종료 시 항상 최신화합니다.

---

## 현재 상태 (Current Status)

- **Current Phase**: `Phase 3: MVP 단위 기능 순차 구현 & 검증`
- **Active Feature**: `001-shared-calendar-and-telegram-alerts` (`in-progress` — 구현·로컬 검증 완료, 실봇 검증 대기)
- **Last Updated**: 2026-12-26

### Next Action (다음에 바로 할 일)
1. 개발용 텔레그램 봇과 가족 계정·가족방을 설정하고 실제 변경 알림·사전 알림 및 `/upcoming`을 검증한다. [검증표](../03-features/001-shared-calendar-and-telegram-alerts/verification.md) · [설정 안내](../../infra/mac-mini/README.md)
2. 남은 수신 검증을 기록해 `001`을 마무리한 뒤 `002` 지식 베이스의 스펙을 검토한다.

---

## 전체 마일스톤

현재 계획의 전체 범위는 **Phase 0 → 1 → 2 → 3 → 4**로 진행한다. Phase 3에서 웹으로 일정과 지식을 관리하고 텔레그램으로 알림과 답변을 받는 **1차 MVP**를 완성한다. Phase 4에서 텔레그램 간편 등록과 지식 보강까지 검증하면 **현재 로드맵 범위의 Family Hub**가 완성된다. 아래 완료 기준과 산출물은 단계별 계획이며, 개별 기능의 상세 완료 조건은 해당 스펙에서 합의한다.

| 단계 | 완료 마일스톤 | 완료 시 남길 산출물 |
| --- | --- | --- |
| Phase 0 · 프로젝트 부트스트랩 | 문서 구조와 세션 운영 규칙을 갖춘다. | 문서 디렉터리, 기능·ADR 템플릿, [협업 규칙](../../AGENTS.md), 로드맵 |
| Phase 1 · 요구사항 구체화 | 가족 사용자, 핵심 사용 흐름, MVP 우선순위, 비목표에 합의한다. | [비전](vision.md), [용어 사전](glossary.md), 캘린더·지식 베이스·챗봇 도메인 요구사항 |
| Phase 2 · 아키텍처 및 기술 스택 | 서비스 경계, 저장·검색, 인증·알림, Q&A 기술 방향을 확정한다. | [시스템 개요](../01-architecture/system-overview.md), [데이터 모델 초안](../01-architecture/data-model.md), [승인된 ADR 4건](../02-adr/README.md) |
| Phase 3 · 1차 MVP | `001` → `002` → `003`을 순서대로 검증하고, Mac mini에서 가족 사용 흐름을 통합 확인한다. | 실행 가능한 웹·API·텔레그램 봇, Mac mini 설치·실행 안내, 기능별 완료 조건 및 MVP 통합 검증 기록 |
| Phase 4 · 2차 확장 | `004`를 검증하고, 가족이 텔레그램에서 입력한 내용을 확인해 저장하며 관리자가 미답변 질문을 지식 보강에 활용할 수 있다. | 자연어 등록·확인 흐름, KB 보강 큐, 기능 및 기존 사용 흐름 검증 기록, 업데이트된 사용 안내 |

### Phase 0: 프로젝트 부트스트랩 — `done`
- [x] 문서 골격 및 템플릿 구성 (`docs/00-overview` ~ `docs/artifacts`)
- [x] AI 협업 규칙 및 세션 이어가기 프로토콜 정의 (`AGENTS.md`)

### Phase 1: 요구사항 구체화 — `done`
- [x] 프로젝트 비전, 사용자(가족 구성원), 핵심 시나리오, 비목표 확정 ([`vision.md`](vision.md))
- [x] 도메인별 핵심 요구사항 정리 ([`calendar.md`](../01-architecture/domains/calendar.md), [`kb.md`](../01-architecture/domains/kb.md), [`chatbot.md`](../01-architecture/domains/chatbot.md))
- [x] 용어 사전 1차 정리 ([`glossary.md`](glossary.md))
- [x] 1차 MVP 범위 및 단위 기능(Slice) 우선순위 도출

### Phase 2: 아키텍처 및 기술 스택 확정 — `done`
- [x] 전체 시스템 구조 및 도메인 경계 정리 ([`system-overview.md`](../01-architecture/system-overview.md))
- [x] 핵심 데이터 모델 초안 ([`data-model.md`](../01-architecture/data-model.md))
- [x] 주요 기술 의사결정 ADR 4건 작성 ([`docs/02-adr/README.md`](../02-adr/README.md)):
  - [ADR-001: 기술 스택 및 단일 프로세스 모듈러 모놀리스](../02-adr/001-tech-stack-and-modular-monolith.md)
  - [ADR-002: 데이터 저장소 및 RAG 검색 전략](../02-adr/002-storage-and-rag-strategy.md)
  - [ADR-003: 텔레그램 봇 연동, 알림 스케줄러 및 최소 보안 정책](../02-adr/003-telegram-bot-notifications-and-security.md)
  - [ADR-004: 로컬 LLM(LM Studio Qwen) 및 웹 검색 결합 Q&A 파이프라인](../02-adr/004-local-llm-and-web-search-qa-pipeline.md)

### Phase 3: MVP 단위 기능 순차 구현 & 검증 — `in_progress`
- [ ] `001` 공유 캘린더 + 텔레그램 사전 알림 + 최소 보안 기반
- [ ] `002` 지식 베이스(생활 메모 + 가전 매뉴얼 PDF 업로드·색인)
- [ ] `003` Q&A 챗봇(텔레그램 봇 + LM Studio Qwen RAG + 일정 조회 + 웹 검색 출처 구분)
- [ ] Mac mini에서 가족이 웹으로 일정을 등록하고 텔레그램에서 알림을 받는 흐름, 매뉴얼을 올리고 텔레그램에서 출처가 표시된 답변을 받는 흐름을 확인한다.

### Phase 4: 2차 확장 및 가족 사용 검증 — `planned`
- [ ] `004` 텔레그램 자연어 일정·지식 간편 등록 및 KB 보강 큐
- [ ] 텔레그램에서 확인 후 등록한 일정과 메모가 웹에 반영되고, 관리자가 미답변 질문에서 지식 보강까지 진행할 수 있는지 확인한다. 기존 캘린더·알림·Q&A 흐름도 다시 확인한다.

---

## 단위 기능별 완료 기준과 산출물 계획

각 기능은 합의된 `spec.md`·`plan.md`, 실행 가능한 구현, 완료 조건별 결과를 담은 `verification.md`를 남긴다.

| 기능 | 가족이 직접 확인할 마일스톤 | 주요 산출물 |
| --- | --- | --- |
| `001` 공유 캘린더 | 가족 계정으로 로그인해 단건·종일·반복 일정을 관리하고, 가족방 및 대상자 DM 알림과 `/upcoming` 조회를 확인한다. | 로그인·캘린더·가족 설정 화면, 일정 API·초기 DB 마이그레이션·알림 스케줄러, 텔레그램 봇, Mac mini 실행·봇 설정 안내 |
| `002` 지식 베이스 | 웹에서 생활 메모와 매뉴얼 PDF를 등록하고 제품명·모델명·에러 코드로 관련 내용을 찾는다. | 메모 관리·PDF 업로드·검색 화면과 API, 파일 저장·텍스트 추출·색인, 검색 검증 기록 |
| `003` 가족 Q&A | 텔레그램에서 일정과 매뉴얼을 질문하고, 답변이 일정·가족 문서·웹 중 어디에 근거하는지 확인한다. | 텔레그램 Q&A, LM Studio Qwen 연동, 일정·KB·웹 검색을 연결하는 답변 흐름, 출처 표시 및 대표 질문 검증 기록 |
| `004` 양방향 등록 | 텔레그램에서 일정·생활 메모 초안을 확인해 저장하고, 관리자가 미답변 질문을 검토해 지식 베이스를 보강한다. | 텔레그램 등록·확인 기능, 웹 KB 보강 큐, 저장 및 지식 보강 흐름 검증 기록 |

---

## 단위 기능(Slice) 현황표

| ID | 기능명 | 도메인 | 단계 | 상태 | 문서 |
| --- | --- | --- | --- | --- | --- |
| `001` | 가족 전용 공유 캘린더(웹 CRUD·반복일정) + 텔레그램 사전 알림 + 최소 보안 기반 | Calendar / Core | 1차 MVP (1순위) | `in-progress` | [spec](../03-features/001-shared-calendar-and-telegram-alerts/spec.md) · [plan](../03-features/001-shared-calendar-and-telegram-alerts/plan.md) |
| `002` | 가족 지식 베이스(생활 메모 CRUD + 가전 매뉴얼 PDF 업로드·색인) | Knowledge Base | 1차 MVP (2순위) | `planned` | *(001 완료 후 생성)* |
| `003` | 가족 Q&A 챗봇(텔레그램 봇 + 로컬 Qwen RAG + 일정 조회 + 웹 검색 출처 구분) | Chatbot | 1차 MVP (2순위) | `planned` | *(002 완료 후 생성)* |
| `004` | 텔레그램 자연어 일정·지식 간편 등록 및 KB 보강 큐 | Calendar / KB / Chatbot | 2차 확장 | `planned` | *(MVP 검증 후 생성)* |

> 상태 값: `planned` · `spec-review` · `in-progress` · `verified` · `hold`
