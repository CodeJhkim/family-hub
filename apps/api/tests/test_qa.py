import asyncio
import json
from datetime import datetime
from unittest.mock import AsyncMock

import httpx
from sqlalchemy.orm import Session

from family_hub import qa, telegram_bot
from family_hub.knowledge_extract import ExtractionError
from family_hub.models import Event, EventParticipant, KnowledgeDocument
from family_hub.qa_web import WebHit, duckduckgo
from test_calendar import family, telegram_update


def seed_records(engine):
    with Session(engine) as db:
        db.connection().exec_driver_sql("CREATE VIRTUAL TABLE knowledge_fts USING fts5(document_id UNINDEXED, content)")
        documents = [
            KnowledgeDocument(title="우리 집 분리수거", body="종이류는 화요일 저녁에 배출합니다.",
                              summary="", tags=[], category="생활", published=True, created_by=1),
            KnowledgeDocument(title="비공개 초안", body="비공개 문구 ABC77", summary="", tags=[],
                              category="생활", published=False, created_by=3),
        ]
        db.add_all(documents)
        db.flush()
        for document in documents:
            # Include an indexed draft to verify the Q&A publication check independently.
            db.connection().exec_driver_sql(
                "INSERT INTO knowledge_fts (document_id, content) VALUES (?, ?)", (document.id, document.body)
            )
        for title, targets in [("본인 약속", [3]), ("공통 외식", []), ("다른 구성원 일정", [4])]:
            event = Event(title=title, created_by=1, is_all_day=False, notify_channel="dm",
                          start_at=datetime(2027, 1, 31, 12), end_at=datetime(2027, 1, 31, 13))
            db.add(event)
            db.flush()
            db.add_all(EventParticipant(event_id=event.id, member_id=target) for target in targets)
        db.commit()


def test_natural_calendar_filters_owner_and_family_without_models(family, monkeypatch):
    seed_records(family)
    def fail(*args, **kwargs):
        raise AssertionError("Calendar queries must use neither Ollama nor web")
    monkeypatch.setattr(qa, "ask_local", fail)
    monkeypatch.setattr(qa, "search_public", fail)
    now = datetime(2027, 1, 30, 10)
    own = "\n".join(qa.answer_question(family, 3, "내 일정 보여줘", now=now))
    assert "본인 약속" in own and "공통 외식" in own
    assert "다른 구성원 일정" not in own
    family_schedule = "\n".join(qa.answer_question(family, 3, "내일 가족 일정 보여줘", now=now))
    assert "다른 구성원 일정" in family_schedule
    assert "내일" in family_schedule


def test_knowledge_sources_and_model_failure(family, monkeypatch):
    seed_records(family)
    def local(provider, instruction, content, **options):
        assert provider == "ollama"
        assert options["think"] is False
        assert len(json.loads(content)["sources"]) == 1
        return '{"answer":"종이류는 화요일 저녁에 배출합니다.","source_ids":[1]}'
    monkeypatch.setattr(qa, "ask_local", local)
    reply = "\n".join(qa.answer_question(family, 3, "종이류는 언제 버려?"))
    assert "화요일" in reply and "근거: 우리 집 분리수거" in reply
    assert "일치하는 공유 기록을 찾지 못했습니다" in qa.answer_question(family, 3, "ABC77")[0]

    def offline(*args, **kwargs):
        raise ExtractionError("test")
    monkeypatch.setattr(qa, "ask_local", offline)
    reply = "\n".join(qa.answer_question(family, 3, "종이류는 언제 버려?"))
    assert "우리 집 분리수거" in reply and "화요일" in reply


def test_explicit_web_search_only_sends_public_search_terms(family, monkeypatch):
    seed_records(family)
    calls = []
    def search(query):
        calls.append(query)
        return [WebHit("공개 안내", "https://example.org/recycling", "공개 정보")]
    monkeypatch.setattr(qa, "search_public", search)
    qa.answer_question(family, 3, "없는 정보")
    assert not calls
    assert "공개 정보만" in qa.answer_question(family, 3, "웹에서 찾아줘 우리 집 비밀번호")[0]
    assert not calls
    reply = "\n".join(qa.answer_question(family, 3, "서울시 재활용 기준을 웹에서 찾아줘"))
    assert calls == ["서울시 재활용 기준을"]
    assert "[웹 검색]" in reply and "https://example.org/recycling" in reply
    assert "우리 집 분리수거" not in reply


def test_private_handler_checks_chat_and_authorized_member(family, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr("telegram.Message.reply_text", reply)
    forwarded = []
    def answer(_db, member_id, question):
        forwarded.append((member_id, question))
        return ["[가족 캘린더]", "테스트"]
    monkeypatch.setattr(telegram_bot, "answer_question", answer)
    asyncio.run(telegram_bot.family_question(telegram_update(103, -100123, "supergroup"), None))
    asyncio.run(telegram_bot.family_question(telegram_update(777, 777, "private"), None))
    assert not forwarded
    asyncio.run(telegram_bot.family_question(telegram_update(103, 103, "private"), None))
    assert forwarded == [(3, "/upcoming")]
    assert "[가족 캘린더]" in reply.await_args.args[0]


def test_duckduckgo_extracts_public_links_and_snippets():
    def response(request):
        assert request.url.host == "html.duckduckgo.com"
        return httpx.Response(200, text="""<div class="result__body">
          <a class="result__a" href="/l/?uddg=https%3A%2F%2Fexample.org%2Fdetail">Public result</a>
          <a class="result__snippet">Test description</a></div>""")
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        assert duckduckgo(client, "public info") == [
            WebHit("Public result", "https://example.org/detail", "Test description")
        ]


def test_unsupported_model_answer_is_replaced_with_original_excerpt(family, monkeypatch):
    seed_records(family)
    monkeypatch.setattr(
        qa, "ask_local",
        lambda *args, **kwargs: '{"answer":"종이류는 금요일에 배출합니다.","source_ids":[1]}',
    )
    reply = "\n".join(qa.answer_question(family, 3, "종이류는 언제 버려?"))
    assert "금요일" not in reply
    assert "화요일" in reply
