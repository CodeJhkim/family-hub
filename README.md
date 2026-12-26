# Family Hub

가족 구성원끼리 함께 사용하는 **공유 지식 베이스 · 공유 캘린더 · 간단한 Q&A 챗봇** 복합 서비스 프로젝트입니다.

## 핵심 서비스 영역

1. **지식 베이스 (Knowledge Base)**: 가족 간 공유할 생활 정보, 메모, 매뉴얼, 기록 정리
2. **공유 캘린더 (Shared Calendar)**: 가족 일정 공유 및 관리
3. **Q&A 챗봇 (Family Chatbot)**: 저장된 지식과 일정을 바탕으로 한 간단한 질의응답

## 문서 지도

| 경로 | 역할 |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | AI 협업 규칙, 세션 시작 프로토콜, 4단계 진행 워크플로우 |
| [`docs/00-overview/roadmap.md`](docs/00-overview/roadmap.md) | 현재 진행 상태, 마일스톤, 다음 할 일(Next Action) |
| [`docs/00-overview/vision.md`](docs/00-overview/vision.md) | 프로젝트 비전, 사용자(가족 구성원), 핵심 시나리오, 비목표 |
| [`docs/00-overview/glossary.md`](docs/00-overview/glossary.md) | 도메인 공통 용어 정의 |
| [`docs/01-architecture/`](docs/01-architecture/) | 전체 시스템 구조, 데이터 모델, 도메인별 규칙 |
| [`docs/02-adr/`](docs/02-adr/) | 주요 설계 결정 기록 (Architecture Decision Records) |
| [`docs/03-features/`](docs/03-features/) | 작은 단위 기능(Vertical Slice)별 스펙 · 계획 · 검증 기록 |
| [`docs/04-sessions/`](docs/04-sessions/) | 기획/회고 대화 요약 및 미결 질문 로그 |
| [`docs/artifacts/`](docs/artifacts/) | 다이어그램, 와이어프레임, API 스펙, 샘플 데이터 등 산출물 |

## 001 로컬 실행

Python 3.12 이상, `uv`, Node.js 22.12 이상을 사용한다. 아래 명령은 프로젝트 루트에서 실행한다.

```sh
cp -n .env.example .env
uv sync --project apps/api --python 3.12
uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head
PYTHONPATH=apps/api/src uv run --project apps/api python -m family_hub.seed
npm --prefix apps/web ci
npm --prefix apps/web run build
PYTHONPATH=apps/api/src uv run --project apps/api uvicorn family_hub.main:app --workers 1 --log-level info
```

서버 시작 전 `.env`의 `FAMILY_HUB_SESSION_SECRET`에 `openssl rand -hex 32`로 생성한 값을 넣는다. 브라우저에서 `http://127.0.0.1:8000`을 열고 시드 명령으로 만든 가족 계정으로 로그인한다. 프론트 개발 중에는 별도 터미널에서 `npm --prefix apps/web run dev`를 실행하면 Vite가 API 요청을 포트 8000으로 전달한다. 텔레그램 토큰이 비어 있으면 봇 연결 없이 알림을 Dry-run으로 검증할 수 있다.

Mac mini 운영과 텔레그램 연결 절차는 [운영 가이드](infra/mac-mini/README.md)를 참고한다.
