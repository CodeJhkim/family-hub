# [001] 가족 전용 공유 캘린더 + 텔레그램 사전 알림 + 최소 보안 기반 — Implementation Plan

- **기준 Spec**: [`spec.md`](spec.md)
- **관련 ADR**: [ADR-001](../../02-adr/001-tech-stack-and-modular-monolith.md), [ADR-002](../../02-adr/002-storage-and-rag-strategy.md), [ADR-003](../../02-adr/003-telegram-bot-notifications-and-security.md)

## 1. 변경 범위 (Affected Areas)

- **데이터/스키마 (`apps/api`)**:
  - Alembic 초기 마이그레이션: `members`, `events`, `event_participants`, `event_reminders`, `reminder_deliveries`
  - SQLite WAL 모드 + `foreign_keys = ON` 활성화
- **백엔드/API (`apps/api`)**:
  - `core`: 환경 설정(`pydantic-settings`), DB 세션, 비밀번호 해싱(`pwdlib[argon2]` 또는 `bcrypt`), 서명 세션 쿠키(`itsdangerous`), 4인 초기 시드 CLI
  - `calendar`: 일정 CRUD API, `dateutil.rrule` 기반 기간별 반복 일정 전개 서비스, 사전 알림 계산 및 발송 스케줄러
  - `telegram`: `python-telegram-bot` (v21+ async) Long Polling 봇, 화이트리스트 가드, `/start` · `/upcoming` 핸들러, 알림 발송 추상화(`TelegramNotifier` + 테스트/로컬용 `MockNotifier`)
  - `main.py`: FastAPI `lifespan`(스케줄러 + 봇 시작/종료), `apps/web/dist` 존재 시 SPA 정적 서빙
- **프론트엔드/UI (`apps/web`)**:
  - React + TypeScript + Vite + Tailwind CSS 초기 구성
  - 로그인 페이지, 상단 네비게이션(향후 KB/챗봇 탭 확장 자리 확보), 월간 캘린더 뷰 + 다가오는 일정 사이드/하단 목록
  - 일정 등록/수정 모달(단건/종일/반복/대상자/사전 알림 오프셋/알림 채널 선택). 월간 반복을 31일로 설정하면 폼에서 `매월 말일` 또는 `매월 31일`을 선택한 뒤 저장한다.
  - 가족 설정 화면(관리자: 구성원 이름·색상·Telegram User ID 편집, 비밀번호 변경, 텔레그램 테스트 알림 발송)
- **인프라/설정**:
  - `.env.example`, `.gitignore` (`data/`, `.env`, `node_modules/`, `.venv/` 등)
  - `infra/mac-mini/README.md` + `launchd` plist 템플릿 + 텔레그램 `@BotFather` 3분 설정 가이드

## 2. 상세 설계 메모

### API 엔드포인트 초안 (`/api/v1`)
- **Auth & Members**:
  - `POST /api/v1/auth/login` — 아이디/비밀번호 검증 후 30일 HttpOnly 세션 쿠키 발급
  - `POST /api/v1/auth/logout` — 세션 쿠키 삭제
  - `GET /api/v1/auth/me` — 현재 로그인한 구성원 정보
  - `GET /api/v1/members` — 가족 구성원 목록 (캘린더 필터/선택용)
  - `PATCH /api/v1/members/{id}` — (관리자 또는 본인) 표시 이름·색상·Telegram User ID·비밀번호 수정
- **Calendar Events**:
  - 인증된 가족 구성원은 등록된 일정을 모두 조회할 수 있다. `member_id`는 조회 목록을 좁히는 필터다. 텔레그램 `/upcoming`은 요청자의 구성원 필터를 적용하지 않는다.
  - `GET /api/v1/events?start=YYYY-MM-DD&end=YYYY-MM-DD&member_id=...` — 기간 내 단건 + 반복 일정 전개된 인스턴스 목록 반환
  - `GET /api/v1/events/upcoming?days=14&member_id=...` — 다가오는 일정 인스턴스 목록 반환
  - `POST /api/v1/events` — 일정 생성 (대상자, 반복 규칙, 알림 오프셋, 알림 채널 포함)
  - `GET /api/v1/events/{id}` — 원본 일정 상세 조회 (수정 폼용)
  - `PATCH /api/v1/events/{id}` — 일정 수정 (반복 일정은 전체 수정)
  - `DELETE /api/v1/events/{id}` — 일정 삭제
- **Telegram / Settings**:
  - `GET /api/v1/telegram/status` — 봇 연결 상태(활성화 여부, 가족방 설정 여부)
  - `POST /api/v1/telegram/test` — (관리자) 가족방 또는 본인 DM으로 테스트 알림 발송

### 일정 변경 권한과 알림

- 수정·삭제 API는 변경 전 일정의 대상자 또는 관리자 권한을 확인한다. 웹은 같은 권한 기준으로 수정·삭제 동작을 표시한다. 아빠·엄마 계정을 초기 관리자에 포함한다.
- 등록·수정·삭제가 성공하면 변경 알림을 보낸다. 수신자는 관리자와 일정 대상자를 합쳐 중복을 제거한다. 삭제 시 알림에 필요한 일정과 대상자 정보는 삭제 전에 확보한다. 변경 알림은 일정 시작 시각을 기준으로 발송하는 사전 알림과 별도로 검증한다.
- `가족 전체` 일정은 권한 확인과 알림 수신자 계산 시 전체 구성원으로 전개한다. 수정으로 대상자가 바뀌면 변경 전·후 대상자와 관리자를 합쳐 개인 DM 수신자를 계산한다. 설정된 가족방에는 한 건을 추가 발송한다. 가족방 미설정 시 개인 DM만 발송한다.

### 주요 예외/엣지 케이스 처리
1. **타임존 및 종일 일정**:
   - 모든 날짜·시각 연산은 `ZoneInfo("Asia/Seoul")` 기준으로 일관되게 처리.
   - `is_all_day = True`인 경우, 발생일 `YYYY-MM-DD 08:00:00+09:00`을 `occurrence_at`으로 삼아 `reminder_at = occurrence_at - timedelta(minutes=offset_minutes)`로 계산.
2. **반복 일정 월말 처리 (예: 매월 31일)**:
   - 사용자가 고른 `매월 말일`은 `FREQ=MONTHLY;BYMONTHDAY=-1`, `매월 31일`은 `FREQ=MONTHLY;BYMONTHDAY=31`로 저장한다.
   - API 조회와 알림 스케줄러는 같은 반복 일정 전개 서비스를 사용한다. 매월 31일 일정의 2월·4월 발생 건과 해당 알림이 생기지 않는지 검증한다.
3. **알림 스케줄러 지연/중복 방지**:
   - 스케줄러는 30초~1분 주기로 `[now - 15분, now]` 윈도우에 `reminder_at`이 포함되는 모든 알림 대상을 계산.
   - `reminder_deliveries`에 `(event_id, occurrence_at, offset_minutes, target_chat_id)` 유니크 키를 확인해 이미 발송(`sent`)된 건은 스킵.
   - `notify_channel = dm`인데 대상자의 `telegram_user_id`가 미등록된 경우: 크래시 없이 경고 로그 기록 후 `skipped` 처리.
   - `notify_channel = dm`이고 대상자가 `가족 전체`(참여자 미지정)인 경우: `telegram_user_id`가 등록된 모든 가족 구성원에게 개별 DM 발송.
4. **텔레그램 토큰 미설정 시 동작**:
   - `TELEGRAM_BOT_TOKEN`이 비어 있으면 앱 기동은 정상 진행하고, 봇 폴링은 비활성화(로그 안내), 알림 발송은 `dry_run` 로그로 기록해 로컬 개발/테스트를 방해하지 않음.

## 3. 구현 단계 (Checklist)

- [x] **Step 1**: 프로젝트 골격 생성 (`apps/api` `uv` 세팅, `apps/web` Vite+React+Tailwind 세팅, `.gitignore`, `.env.example`)
- [x] **Step 2**: DB 모델 및 Alembic 초기 마이그레이션 + `core` 인증(4인 시드 CLI, 로그인/로그아웃, 세션 미들웨어) 구현
- [x] **Step 3**: `calendar` 도메인 서비스(일정 CRUD, `rrule` 반복 전개, 종일 `08:00` 알림 계산, `reminder_deliveries` 스케줄러) 구현
- [x] **Step 4**: `telegram` 모듈(Long Polling 봇, 화이트리스트, `/start`, `/upcoming`, `TelegramNotifier` + 테스트 발송 API) 구현
- [x] **Step 5**: `apps/web` UI 구현(로그인, 월간 캘린더 + 다가오는 일정, 일정 등록/수정 모달, 가족/텔레그램 설정 페이지) + FastAPI 정적 서빙 연동
- [x] **Step 6**: 자동화 테스트(`pytest`: 인증, CRUD, 반복 전개, 종일 `08:00` 알림, 채널 분기·중복 방지, 화이트리스트) 및 `apps/web` 프로덕션 빌드·단일 프로세스 실행 검증
- [x] **Step 7**: `verification.md` 결과 기록, Mac mini `launchd` & `@BotFather` 가이드 작성, `roadmap.md` 갱신

실제 텔레그램 수신과 Mac mini 구동 확인은 [검증표](verification.md)에 남긴다.

## 4. 리스크 및 주의사항

- **단일 워커 필수**: FastAPI를 멀티워커로 실행하면 텔레그램 Long Polling 충돌(`Conflict`) 및 스케줄러 중복 실행이 발생하므로 반드시 `--workers 1`을 사용한다.
- **기존 로컬 환경 점검**: 구현 착수 시 현재 개발 머신의 `python3`, `uv`, `node`, `npm` 설치 여부를 먼저 확인한다.
