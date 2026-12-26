# 2026-12-26 — 001 공유 캘린더 구현 및 로컬 검증

## 결정과 구현

- 사용자 승인 후 현재 PC에서 Python 3.12, uv, FastAPI 및 React/Vite를 구성했다.
- 가족 인증, 일정 조회·관리·반복, 대상자와 관리자의 변경 권한, 개인 DM·가족방 변경 알림, 사전 알림 및 텔레그램 `/upcoming`을 구현했다.
- 관리자와 대상자가 겹치면 DM 수신자에서 중복을 제거한다. 대상자 교체는 변경 전·후 대상자를 수신자로 포함한다. 가족방 설정이 없으면 변경 알림은 DM만 보낸다.

## 검증과 재개 지점

- 자동 테스트 14건, 프론트 타입 검사·빌드, DB 마이그레이션 및 390px Chromium 사용 흐름이 통과했다. [검증표](../03-features/001-shared-calendar-and-telegram-alerts/verification.md)
- 현재 작업 폴더에서 실제 Telegram 설정을 확인할 수 없어 실봇 수신 검증을 남겨 뒀다. 개발용 봇과 가족 계정 및 가족방 연결부터 이어간다. [운영 안내](../../infra/mac-mini/README.md)
- Mac mini에서의 자동 기동과 가족 기기 접속은 Phase 3 운영 환경 검증에 포함한다. [로드맵](../00-overview/roadmap.md)
