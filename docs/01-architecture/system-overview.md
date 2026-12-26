# 시스템 아키텍처 개요 (System Overview)

> 상태: `confirmed (v1)` — 2026-12-11 Phase 2 아키텍처 확정

## 1. 서비스 구성 및 도메인 경계

Family Hub는 **단일 프로세스 모듈러 모놀리스(FastAPI)** 내부를 도메인별 모듈로 깔끔하게 분리해, 웹 대시보드와 텔레그램 봇이 동일한 비즈니스 로직을 공유하도록 설계합니다.

```text
apps/
├── api/                          # Python 3.12+ (uv) + FastAPI 단일 백엔드
│   └── src/family_hub/
│       ├── core/                 # 설정, SQLite 연결, 인증(세션 쿠키), 구성원(Member) 관리
│       ├── calendar/             # 가족 캘린더 CRUD, 반복 일정 전개, 알림 스케줄러
│       ├── kb/                   # 지식 문서 CRUD, PDF 매뉴얼 텍스트 추출·청킹·하이브리드 색인
│       ├── chatbot/              # LLMClient(LM Studio), 웹 검색(DuckDuckGo/Tavily), Q&A 파이프라인
│       ├── telegram/             # 텔레그램 봇(Long Polling), 4인 화이트리스트, 알림 발송기
│       └── main.py               # FastAPI 앱 진입점 + lifespan(봇/스케줄러) + 웹 정적 서빙
└── web/                          # React + TypeScript + Vite + Tailwind CSS SPA
data/                             # 런타임 로컬 데이터 (Git 추적 제외)
├── family_hub.db                 # SQLite (WAL 모드)
└── uploads/                      # 가전 매뉴얼(PDF) 등 원본 첨부 파일
```

## 2. 배포 및 실행 토폴로지 (Mac mini 16GB)

- **호스팅**: Mac mini (RAM 16GB) 네이티브 실행 (`uv` + `launchd` LaunchAgent 1개, `--workers 1`)
- **네트워크 접근**:
  - **웹 대시보드**: 집 내부망 또는 **Tailscale 사설망**에서만 접속 (공용 인터넷 포트 개방 없음).
  - **텔레그램 봇**: 아웃바운드 Long Polling으로 Telegram Bot API에 연결 → 집 밖 모바일에서도 별도 포트포워딩 없이 이용.
- **LM Studio 공존**: 동일 Mac mini에서 LM Studio 서버(`http://localhost:1234/v1`)로 로컬 Qwen(9B~12B) 구동. 앱 자체 메모리 사용을 수백 MB 이하로 유지.

## 3. 시스템 다이어그램

```mermaid
flowchart LR
    subgraph Family["가족 구성원 (4인)"]
        PC["아빠·아들 (PC/모바일 웹)"]
        TGApp["온 가족 (텔레그램 앱: 가족방 / 1:1 봇)"]
    end

    subgraph External["외부 서비스 (아웃바운드 연결)"]
        TGAPI["Telegram Bot API"]
        WebSearch["웹 검색 (DuckDuckGo / Tavily)"]
    end

    subgraph MacMini["Mac mini (RAM 16GB, 네이티브 실행)"]
        subgraph App["Family Hub 단일 프로세스 (FastAPI, --workers 1)"]
            WebStatic["React/Vite 정적 UI 서빙"]
            CoreAPI["Core / Auth (4인 로그인 · 30일 쿠키)"]
            CalSvc["Calendar Service + 알림 스케줄러"]
            KBSvc["KB Service (메모 · PDF 추출 · 색인)"]
            ChatSvc["Chatbot Pipeline (라우팅 · 출처 구분)"]
            TGBot["Telegram Bot (Long Polling · 화이트리스트)"]
        end

        DB[("SQLite WAL + FTS5 + 벡터")]
        Files[("로컬 파일 (data/uploads)")]
        LMStudio["LM Studio 로컬 서버 (Qwen 9B~12B)"]
    end

    PC -- "집 내부망 / Tailscale" --> WebStatic
    PC -- "REST API" --> CoreAPI
    CoreAPI --> CalSvc
    CoreAPI --> KBSvc
    CoreAPI --> ChatSvc

    TGApp <--> TGAPI
    TGBot <-- "Long Polling" --> TGAPI
    CalSvc -- "사전 알림 발송" --> TGBot
    TGBot -- "Q&A 질의 (2차: 자연어 등록)" --> ChatSvc

    CalSvc --> DB
    KBSvc --> DB
    KBSvc --> Files
    ChatSvc --> CalSvc
    ChatSvc --> KBSvc
    ChatSvc -- "OpenAI 호환 API" --> LMStudio
    ChatSvc -- "KB 부족 시 보완" --> WebSearch
```

## 4. 단계별 도메인 활성화 계획

| 단계 | 활성화 모듈 | 비고 |
| --- | --- | --- |
| `001` (1차 MVP 1순위) | `core` + `calendar` + `telegram`(알림·화이트리스트) + `web`(로그인·캘린더 UI) | 가족이 텔레그램 알림의 유용함을 가장 먼저 체감 |
| `002` (1차 MVP 2순위) | `kb` + `web`(지식 문서·가전 매뉴얼 업로드/검색 UI) | PDF 텍스트 추출 및 FTS5/벡터 색인 |
| `003` (1차 MVP 2순위) | `chatbot` + `telegram`(Q&A 핸들러) | LM Studio Qwen + KB/캘린더/웹 검색 출처 구분 답변 |
| `004` (2차 확장) | `telegram`(자연어 등록) + `web`(KB 보강 큐) | 확인 버튼(Inline Keyboard) 기반 안전한 쓰기 액션 |

## 5. 관련 ADR

- [ADR-001: 기술 스택 및 단일 프로세스 모듈러 모놀리스 구조](../02-adr/001-tech-stack-and-modular-monolith.md)
- [ADR-002: 데이터 저장소 및 RAG 검색 전략](../02-adr/002-storage-and-rag-strategy.md)
- [ADR-003: 텔레그램 봇 연동, 일정 알림 스케줄러 및 최소 보안 정책](../02-adr/003-telegram-bot-notifications-and-security.md)
- [ADR-004: 로컬 LLM(LM Studio Qwen) 및 웹 검색 결합 Q&A 파이프라인](../02-adr/004-local-llm-and-web-search-qa-pipeline.md)
