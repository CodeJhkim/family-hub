# ADR-001: 기술 스택 및 단일 프로세스 모듈러 모놀리스 구조

- **상태**: `accepted`
- **날짜**: 2026-12-11
- **관련 문서**: [`vision.md`](../00-overview/vision.md), [`system-overview.md`](../01-architecture/system-overview.md)

## 1. 배경 (Context)

- Family Hub는 **4인 가족 전용**으로 집 **Mac mini (RAM 16GB)**에 셀프호스팅한다.
- 동일 머신에서 **LM Studio + 로컬 Qwen (9B~12B급)**이 6~9GB 메모리를 점유하므로, 애플리케이션 자체의 메모리 오버헤드와 운영 복잡도를 최소화해야 한다.
- 1차 MVP는 웹 대시보드(관리) + 텔레그램 봇(알림·Q&A)으로 시작하고, 2차에서 텔레그램 자연어 등록까지 확장한다. 웹과 봇이 동일한 도메인 로직을 공유해야 한다.
- 가전 매뉴얼(PDF) 텍스트 추출, RAG 임베딩, LLM 파이프라인 구현 편의성이 중요하다.

## 2. 검토한 선택지 (Options Considered)

### 선택지 A: Python(FastAPI) 백엔드 + React/Vite SPA + Mac 네이티브 단일 프로세스
- **장점**:
  - PDF 파싱(`pypdf`/`pymupdf`), RAG/검색, OpenAI 호환 LLM 호출, `python-telegram-bot` 등 AI/문서 생태계가 가장 성숙함.
  - 프로덕션에서 Vite 빌드 정적 파일을 FastAPI가 직접 서빙하므로 **단일 프로세스·단일 포트**로 웹·API·텔레그램 봇·알림 스케줄러를 모두 운영 가능 (Node 런타임 불필요).
  - Docker Desktop VM(2~4GB RAM) 없이 Mac 네이티브(`uv` + `launchd`)로 구동해 LM Studio 메모리 확보에 유리.
- **단점**:
  - 프론트엔드(TypeScript)와 백엔드(Python) 두 언어를 함께 다뤄야 함.
  - 로컬 머신 환경 의존성이 생김(단, `uv`와 `pyproject.toml`로 재현성 확보).

### 선택지 B: TypeScript 풀스택 (Next.js + Node.js) + Docker Compose
- **장점**:
  - 단일 언어로 프론트·백엔드 타입 공유가 편리함.
  - Docker 컨테이너 격리로 배포 재현성이 높음.
- **단점**:
  - Mac에서 Docker Desktop VM 메모리 오버헤드가 16GB 환경에 부담.
  - PDF 파싱·로컬 임베딩·문서 RAG 생태계가 Python 대비 상대적으로 제한적.

## 3. 결정 (Decision)

**선택지 A**를 채택한다.
- **저장소 구조**:
  - `apps/api`: Python 3.12+ (`uv`), **FastAPI**, SQLAlchemy 2.0 + Alembic. 도메인별 모듈러 모놀리스(`core`, `calendar`, `kb`, `chatbot`, `telegram`).
  - `apps/web`: **React + TypeScript + Vite + Tailwind CSS**. 개발 시 Vite dev server(API 프록시), 프로덕션 시 `apps/web/dist`를 FastAPI가 정적 서빙.
  - `data/`: 런타임 데이터 디렉토리 (`family_hub.db`, `uploads/` 등, Git 추적 제외).
- **백그라운드 실행**: FastAPI `lifespan` 내에서 텔레그램 봇(Long Polling)과 일정 알림 스케줄러 루프를 함께 기동한다.
- **Mac mini 상시 구동**: `launchd` LaunchAgent 1개로 자동 시작·재시작을 관리한다.

## 4. 결과 및 트레이드오프 (Consequences)

- **긍정적 영향**:
  - 전체 앱 메모리 점유를 수백 MB 이하로 억제해 LM Studio Qwen(9B~12B)과 안정적으로 공존.
  - 2차 확장(텔레그램 자연어 등록) 시 웹 API와 동일한 도메인 서비스 계층을 그대로 호출 가능.
- **감수하는 비용/리스크**:
  - API 스키마 변경 시 프론트엔드 TypeScript 타입과 동기화가 필요함 (OpenAPI 스펙 기반 타입 검증으로 완화).
  - FastAPI 멀티워커(예: `uvicorn --workers 4`)로 띄우면 봇 폴링·스케줄러가 중복 실행되므로 **반드시 단일 워커(`--workers 1`)**로 실행해야 함 (4인 가족 트래픽에 충분).
- **추후 재검토 조건**:
  - 동시 사용자가 수십 명 이상으로 늘거나, 별도 전용 서버(Linux)로 이전할 때 워커 프로세스 분리 및 컨테이너화를 재검토한다.
