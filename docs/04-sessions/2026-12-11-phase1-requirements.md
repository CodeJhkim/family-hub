# 2026-12-11 — Phase 1 요구사항 구체화 완료 (비전 · 도메인 · MVP 순서 확정)

## 1. 이번 세션에서 완료한 일
- Grill-me 인터뷰를 통해 4인 가족의 사용 환경, 현재 불편함, 핵심 시나리오, 인프라/보안 기준을 확정
- Phase 1 기획 문서 전체 작성 및 확정:
  - [`docs/00-overview/vision.md`](../00-overview/vision.md)
  - [`docs/00-overview/glossary.md`](../00-overview/glossary.md)
  - [`docs/01-architecture/domains/calendar.md`](../01-architecture/domains/calendar.md)
  - [`docs/01-architecture/domains/kb.md`](../01-architecture/domains/kb.md)
  - [`docs/01-architecture/domains/chatbot.md`](../01-architecture/domains/chatbot.md)
- [`docs/00-overview/roadmap.md`](../00-overview/roadmap.md)를 `Phase 2: 아키텍처 및 기술 스택 확정` 단계로 갱신하고 단위 기능(Slice) 초안 등록

## 2. 핵심 결정 사항
1. **사용자 및 채널 이원화**:
   - 4인 가족(부부 2명 + 고등학생 아들·딸). 본인(주 관리자) & 아들은 PC 친숙, 아내 & 딸은 스마트폰 위주.
   - 관리/입력은 **웹 대시보드**, 온 가족의 알림 수신 및 Q&A 접점은 **텔레그램(Telegram) 봇**으로 이원화.
2. **단계적 범위 (MVP → 확장)**:
   - **1차 MVP**: `① 가족 전용 공유 캘린더 + 텔레그램 사전 알림`을 최우선 구현해 가족의 유용성 체감을 먼저 확보 → 이어서 `② 지식 베이스(생활 메모 + 가전 매뉴얼) + Q&A 챗봇` 구현.
   - **2차 확장**: 텔레그램에서 자연어로 일정·지식을 간편 등록하는 양방향 통합 솔루션으로 발전.
3. **캘린더 & 알림 정책**:
   - 네이버 캘린더와 분리된 자체 가족 전용 캘린더 운영 (반복 일정, 단건 일정, `xx시간 전` 알림).
   - 알림 대상은 일정별 옵션으로 **가족 단톡방 / 대상자 1:1 DM / 둘 다** 선택 가능.
4. **지식 베이스 & 챗봇 답변 원칙**:
   - 생활 지식 + 가전제품 매뉴얼(PDF 등)을 축적하고, 챗봇이 **가족 지식 + 캘린더 일정 + 웹 검색**을 결합해 답변.
   - 답변 시 **`가족 기록/매뉴얼 출처`**와 **`웹 검색 보완 결과`**를 명확히 구분해 표기하여, 관리자가 부족한 내용을 KB에 추가할 수 있도록 함.
5. **인프라 · LLM · 보안**:
   - **Mac mini (RAM 16GB)** 셀프호스팅 + **LM Studio 로컬 Qwen 모델(9B~12B급)** 우선 사용 (향후 상용 소형 API 교체 가능 구조).
   - 웹 대시보드는 집 내부망 또는 **Tailscale 사설망** 내에서만 접근 + 기본 로그인 보안.
   - 초고민감 정보는 저장 지양, Wi-Fi 비밀번호 등 생활 정보 보호를 위해 텔레그램 봇 **가족 4인 User ID 및 가족방 ID 화이트리스트** 적용.

## 3. 다음 세션(Phase 2)에서 다룰 미결 질문 (Open Questions)
1. **개발 기술 스택 선호도**: 백엔드/프론트엔드에 선호하거나 익숙한 언어·프레임워크가 있는지? (예: Python FastAPI + React/Next.js vs TypeScript 풀스택 등 — 특히 PDF 파싱·RAG·LLM 파이프라인 편의성 고려)
2. **데이터베이스 & 검색 저장소**: Mac mini 16GB에서 관리 부담을 최소화하는 SQLite(FTS5 + 벡터) vs PostgreSQL(pgvector) 선택
3. **웹 검색 연동 방식**: 무료/저비용 웹 검색 옵션 선택 (예: DuckDuckGo/SearXNG 로컬 컨테이너 vs Tavily/Brave 무료 티어 API)
4. **Mac mini 실행·운영 방식**: Docker Compose 기반 vs Mac 네이티브(`launchd` + 로컬 가상환경) 선호도
