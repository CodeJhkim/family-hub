# 핵심 데이터 모델 초안 (Data Model)

> 상태: `confirmed (v1)` — SQLite(WAL) 기준 개념 모델 (각 슬라이스 구현 시 Alembic 마이그레이션으로 구체화)

## 1. 엔티티 관계도 (ER Diagram)

```mermaid
erDiagram
    members ||--o{ events : "creates"
    events ||--o{ event_participants : "assigns"
    members ||--o{ event_participants : "participates"
    events ||--o{ event_reminders : "has"
    events ||--o{ reminder_deliveries : "tracks"

    members ||--o{ documents : "creates_updates"
    documents ||--o{ document_chunks : "splits_into"

    members ||--o{ chat_logs : "asks"

    members {
        int id PK
        string username UK
        string display_name
        string role
        string color_hex
        string password_hash
        bigint telegram_user_id UK
        datetime created_at
    }

    events {
        int id PK
        string title
        text description
        string location
        datetime start_at
        datetime end_at
        bool is_all_day
        string recurrence_rule
        date recurrence_until
        string notify_channel
        int created_by FK
        datetime created_at
        datetime updated_at
    }

    event_participants {
        int event_id PK
        int member_id PK
    }

    event_reminders {
        int id PK
        int event_id FK
        int offset_minutes
    }

    reminder_deliveries {
        int id PK
        int event_id FK
        datetime occurrence_at
        int offset_minutes
        string target_type
        string target_chat_id
        string status
        datetime sent_at
    }

    documents {
        int id PK
        string title
        string doc_type
        string category
        string tags_json
        text content
        string appliance_model
        string file_path
        string original_filename
        string index_status
        int created_by FK
        datetime created_at
        datetime updated_at
    }

    document_chunks {
        int id PK
        int document_id FK
        int chunk_index
        int page_number
        text chunk_text
        blob embedding_vector
    }

    chat_logs {
        int id PK
        int member_id FK
        string channel
        text question
        text answer
        string sources_json
        bool used_web_search
        datetime created_at
    }
```

## 2. 주요 테이블 설계 원칙

### A. Core (`members`) — Slice `001`
- 4인 가족 고정 계정 (`admin` / `member` 단순 역할 구분).
- `color_hex`: 캘린더에서 구성원별 일정을 시각적으로 구분하기 위한 색상.
- `telegram_user_id`: 텔레그램 봇 화이트리스트 인증 및 1:1 DM 알림 발송 대상 매핑에 사용.

### B. Shared Calendar (`events`, `event_participants`, `event_reminders`, `reminder_deliveries`) — Slice `001`
- **타임존**: 모든 일정 기준 타임존은 `Asia/Seoul`로 통일.
- **대상자**: `event_participants`가 비어 있으면 **"가족 전체"** 일정으로 간주(또는 전원 매핑). UI에서 `[전체]`, `[아빠]`, `[딸]` 배지로 명확히 표시.
- **일정 조회 범위**: 인증된 가족 구성원은 모든 가족 일정을 조회할 수 있다. `event_participants`는 구성원 필터 및 DM 수신자 지정에 사용한다.
- **반복 일정 (`recurrence_rule`)**: 표준 iCalendar RRULE 문자열(예: `FREQ=WEEKLY;BYDAY=TU,FR`, `FREQ=MONTHLY;BYMONTHDAY=15`, `FREQ=YEARLY`)을 저장하고, Python `dateutil.rrule`로 기간 내 인스턴스를 전개한다. UI에서는 사용자가 복잡한 RRULE을 몰라도 간편한 반복 옵션(매주/매월/매년 등)으로 선택.
- **월간 반복**: `매월 31일`은 `FREQ=MONTHLY;BYMONTHDAY=31`, `매월 말일`은 `FREQ=MONTHLY;BYMONTHDAY=-1`로 저장한다.
- **사전 알림 (`event_reminders`)**: 일정당 0개 이상의 `offset_minutes`(예: `30`, `60`, `120`, `1440`)를 지원한다. 종일 일정은 해당 날짜 오전 8시(`Asia/Seoul`)를 기준으로 알림 시각을 계산한다. [001 스펙](../03-features/001-shared-calendar-and-telegram-alerts/spec.md)
- **알림 채널 (`notify_channel`)**: `group`(가족 단톡방) / `dm`(대상자 1:1 DM) / `both`(둘 다) 중 일정별 선택.
- **중복 발송 방지 (`reminder_deliveries`)**: `(event_id, occurrence_at, offset_minutes, target_chat_id)` 복합 유니크 제약으로 Mac mini 재부팅·재시작 시에도 중복 알림을 원천 차단.

### C. Knowledge Base (`documents`, `document_chunks`, `document_chunks_fts`) — Slice `002`
- `doc_type`: `note`(일반 생활 지식 메모) / `manual`(가전제품 PDF 매뉴얼 등 파일 기반).
- **원본 파일**: `data/uploads/{document_id}/{filename}`에 보관하고, 추출 텍스트와 청크를 DB에 저장해 임베딩 모델 변경 시 언제든 재색인 가능.
- **전문 검색(FTS5)**: `document_chunks_fts` 가상 테이블을 동기화해 가전 모델명·에러코드 등 정확한 키워드 매칭을 보장.
- **벡터 검색**: `document_chunks.embedding_vector`에 임베딩 벡터를 저장해 자연어 의미 검색과 FTS5 점수를 결합(하이브리드 RAG).

### D. Chatbot (`chat_logs`) — Slice `003` (및 `004` 확장 기반)
- `sources_json`: 답변에 사용된 출처 목록 (`kb` 문서 ID/페이지, `calendar` 일정 ID, `web` URL).
- `used_web_search`: 가족 KB에 정보가 없어 웹 검색으로 보완했는지 기록 → 추후 `004` 슬라이스에서 **"웹 검색으로 답한 질문 모아보기 → 가족 KB에 바로 추가"** 기능의 데이터 소스로 활용.

## 3. 백업 및 데이터 관리

- 모든 영속 데이터는 프로젝트 루트의 `data/` 디렉토리(`family_hub.db` + `uploads/`)에만 위치한다.
- SQLite `VACUUM INTO` 또는 단순 파일 복사 스크립트로 손쉽게 정기 백업이 가능하다.
