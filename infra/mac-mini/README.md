# Mac mini에서 운영하기

저장소를 Mac mini에 복사한 뒤 [로컬 실행 순서](../../README.md#001-로컬-실행)에 따라 의존성 설치, 마이그레이션, 가족 계정 초기 생성, 프론트 빌드를 진행한다. PC에서 사용한 데이터를 옮길 때는 SQLite 백업을 사용하거나 서버를 종료한 상태에서 `data/`를 복사한 뒤 마이그레이션을 실행한다.

## 텔레그램 연결

1. 텔레그램 `@BotFather`에서 `/newbot`으로 봇을 만들고 토큰을 Mac mini의 `.env`에 있는 `TELEGRAM_BOT_TOKEN`에 저장한다.
2. 웹의 가족 설정에서 구성원별 Telegram User ID를 입력한다. 각 가족 구성원은 해당 봇의 개인 대화를 열어 시작 버튼 또는 `/start`를 누른다.
3. 가족방에도 알림을 보내려면 봇을 가족방에 초대하고 가족방 Chat ID를 `.env`의 `FAMILY_HUB_TELEGRAM_GROUP_ID`에 넣는다. ID 확인은 계정이나 봇 관리자가 신뢰하는 관리 도구에서 진행한다. 같은 토큰을 대상으로 다른 Long Polling 프로세스가 실행 중이라면 먼저 종료한다.
4. 서버를 다시 실행한 뒤 관리자 계정의 가족 설정에서 내 DM과 가족방 테스트 알림을 보낸다. 가족 계정의 텔레그램에서 `/upcoming`으로 향후 7일 일정이 보이는지 확인한다.

## launchd

1. [LaunchAgent 템플릿](com.familyhub.app.plist)을 `~/Library/LaunchAgents/com.familyhub.app.plist`에 복사하고 파일에 있는 `/ABSOLUTE/PATH/family-hub`를 실제 프로젝트 절대 경로로 바꾼다.
2. 기본 주소는 Mac mini의 `127.0.0.1:8000`이다. 가족 기기에서는 사설망 HTTPS 프록시를 통해 연결하고 그때 `FAMILY_HUB_SECURE_COOKIE=true`를 설정한다. 서버는 워커 하나로 실행한다.
3. 로그인한 Mac 사용자로 아래 명령을 실행한다.

```sh
plutil -lint "$HOME/Library/LaunchAgents/com.familyhub.app.plist"
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.familyhub.app.plist"
launchctl print "gui/$(id -u)/com.familyhub.app"
curl -fsS http://127.0.0.1:8000/api/v1/health
```

환경 설정을 변경한 뒤 `launchctl kickstart -k "gui/$(id -u)/com.familyhub.app"`로 프로세스를 다시 시작한다. 실행 로그는 프로젝트의 `data/` 아래에 기록된다.
