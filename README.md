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

### uv 설치

Linux·WSL·macOS 터미널에 `uv`가 없다면 공식 설치 스크립트를 실행한다.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

macOS에서 Homebrew를 사용 중이라면 `brew install uv`로 설치할 수도 있다. 설치 후 새 터미널을 열고 `uv --version`으로 확인한다. 여전히 `command not found`가 표시되면 설치 스크립트가 안내한 경로 설정 명령을 실행한다. [uv 공식 설치 안내](https://docs.astral.sh/uv/getting-started/installation/)

### 프로젝트 초기 설정 및 실행

Node.js 22.12 이상을 사용한다. 필요한 Python 3.12는 아래 `uv sync` 명령이 준비한다. 명령은 프로젝트 루트에서 실행한다.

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

## 005 Google Calendar 단독 테스트

### Google 계정에서 한 번 설정

1. [Google Cloud 콘솔](https://console.cloud.google.com/)에서 이 테스트에 사용할 프로젝트를 만들거나 선택한다. [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com)를 사용 설정한다.
2. **Google Auth Platform**에서 앱을 설정한다. 개인 Google 계정을 쓴다면 **대상 → 외부 → 테스트 사용자**에 캘린더를 사용할 본인 Google 계정을 추가한다.
3. **클라이언트 → 클라이언트 만들기 → 데스크톱 앱**으로 OAuth 클라이언트를 만든다. JSON을 내려받아 프로젝트의 `data/google-oauth-client.json`에 두고 Git이나 대화에 올리지 않는다.

[Google 데스크톱 OAuth 안내](https://developers.google.com/identity/protocols/oauth2/native-app) · [Google Calendar 권한 범위](https://developers.google.com/workspace/calendar/api/auth)

### 현재 PC에서 연결

Family Hub가 실행 중이면 종료한다. 저장소 루트 터미널에서 아래를 실행한다.

```sh
uv sync --project apps/api --python 3.12
uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head
PYTHONPATH=apps/api/src uv run --project apps/api python -m family_hub.google_sync connect data/google-oauth-client.json
```

마지막 명령이 출력한 URL을 현재 PC 브라우저에서 열고, 테스트 사용자로 추가한 Google 계정으로 권한을 승인한다. 성공하면 Google Calendar에 **Family Hub · Dad 테스트**가 만들어진다. 로컬 인증 파일과 다운로드한 JSON은 `data/`에 두면 Git에서 제외된다.

연결 성공 후 `.env`에 `FAMILY_HUB_GOOGLE_SYNC_ENABLED=true`를 추가하거나 수정한 뒤 기존 Uvicorn 명령으로 서버를 다시 시작한다. 동기화는 약 30초 간격으로 확인한다.

### 확인 방법

- Family Hub에 **dad로 로그인**해 **아빠만 대상자**로 새 일정을 등록한다. Google의 전용 캘린더에 표시되는지 확인한다.
- Google에서 일정을 하나 만들 때 캘린더로 **Family Hub · Dad 테스트**를 선택한다. Family Hub에 가져와지는지 확인한다. 양쪽에서 수정과 삭제를 각각 시험하고, Google 기본 캘린더가 그대로인지 확인한다.
- 충돌과 지원하지 않는 반복 일정은 아래 명령으로 확인한다. 양쪽의 내용을 직접 일치시키거나, 삭제 충돌이라면 양쪽에서 삭제하기로 한 경우 남은 일정을 직접 삭제하면 다음 주기에 상태가 정리된다.

```sh
PYTHONPATH=apps/api/src uv run --project apps/api python -m family_hub.google_sync status
```

외부 테스트 상태의 Google OAuth 토큰은 7일 후 만료될 수 있다. 만료된 경우 서버를 끄고 같은 계정으로 연결 명령을 다시 실행한다. [Google OAuth 토큰 만료 조건](https://developers.google.com/identity/protocols/oauth2#expiration)

## 002 지식 베이스

기존 설치에서 업데이트할 때는 프로젝트 루트에서 `uv sync --project apps/api`, `uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head`, `npm --prefix apps/web run build`를 실행하고 서버를 재시작한다.

1. 관리자 계정의 **가족 설정 → 정보 추출 우선순위**에서 Ollama, LM Studio, Markdown 입력, 미사용을 세 슬롯에 배치한다. 로컬 모델이 아직 없다면 **Markdown 입력 → 미사용 → 미사용**으로 먼저 사용할 수 있다.
2. **지식 베이스 → 정보 추가**에서 텍스트를 직접 작성하거나 **원본 이미지·파일 → 첨부 저장**을 사용한다. JPG·PNG·WebP, PDF, TXT·Markdown·DOCX를 지원한다.
3. **내용 추출 및 요약**을 누른 후 결과를 확인하거나, 별도로 준비한 UTF-8 Markdown을 **Markdown 본문 가져오기**에 올린다. 문서는 초안으로 저장하거나 가족과 공유할 수 있다.

### 로컬 추출 모델 연결

Family Hub 서버의 `.env`에서 `FAMILY_HUB_KB_OLLAMA_MODEL` 또는 `FAMILY_HUB_KB_LM_STUDIO_MODEL`에 로컬 모델 식별자를 설정하고 서버를 재시작한다. 기본 주소는 같은 머신의 Ollama `http://127.0.0.1:11434`, LM Studio `http://127.0.0.1:1234`다. Mac mini의 사설 연결에 사용할 주소는 각각 `FAMILY_HUB_KB_OLLAMA_URL` 또는 `FAMILY_HUB_KB_LM_STUDIO_URL`에서 지정한다.

이미지와 스캔 PDF를 처리하려면 선택한 모델이 이미지 입력을 지원해야 한다. Ollama에서 가족 파일을 처리할 때는 Ollama 서버에 `OLLAMA_NO_CLOUD=1`을 적용하고 재시작한다. LM Studio는 로컬 서버에 로드한 모델을 지정한다. [Ollama 로컬 모드](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) · [LM Studio Chat Completions](https://lmstudio.ai/docs/developer/openai-compat/chat-completions)

## 003 텔레그램 개인 DM Q&A

연결된 Family Hub 봇의 개인 대화에서 다음과 같이 질문한다.

- **내 일정 보여줘**는 향후 7일의 본인 대상·가족 공통 일정을 표시한다. **내일 가족 일정 보여줘**는 내일의 가족 전체 일정이다. 기존 `/upcoming`도 계속 사용할 수 있다.
- **종이류는 언제 버려?**처럼 질문하면 공유한 지식에서 근거를 찾는다. Ollama 모델은 지식 베이스의 로컬 모델 설정을 사용한다. 모델이 응답하지 않으면 관련 기록의 발췌를 확인할 수 있다.
- **서울시 재활용 기준을 웹에서 찾아줘**처럼 공개 정보의 웹 검색을 요청할 수 있다. 기본 DuckDuckGo가 응답을 제한하는 환경이라면 `.env`에 `TAVILY_API_KEY`를 설정하고 서버를 재시작한다. 가족 정보와 비밀값은 공개 검색 질문에 넣지 않는다.
