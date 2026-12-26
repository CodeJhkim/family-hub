import asyncio
from datetime import datetime
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from telegram import Update

from family_hub import auth, notifications, telegram_bot
from family_hub.calendar import occurrences
from family_hub.db import Base, settings
from family_hub.main import app
from family_hub.models import Event, EventChangeDelivery, Member, ReminderDelivery


@pytest.fixture()
def family(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'family.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(notifications, "engine", engine)
    monkeypatch.setattr(telegram_bot, "engine", engine)
    monkeypatch.setattr(settings, "family_hub_session_secret", SecretStr("test-session-key-" * 4))
    monkeypatch.setattr(settings, "telegram_bot_token", None)
    monkeypatch.setattr(settings, "family_hub_telegram_group_id", None)

    def override_db():
        with Session(engine) as db:
            yield db

    password = auth.password_hash.hash("test-password")
    with Session(engine) as db:
        db.add_all([
            Member(id=index, username=f"user{index}", display_name=f"가족 {index}",
                   role="admin" if index < 3 else "member", color_hex="#126c62",
                   password_hash=password, telegram_user_id=100 + index)
            for index in range(1, 5)
        ])
        db.commit()
    app.dependency_overrides[auth.get_db] = override_db
    app.state.bot = None
    try:
        yield engine
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def login(client, member_id):
    response = client.post("/api/v1/auth/login", json={"username": f"user{member_id}", "password": "test-password"})
    assert response.status_code == 200
    return response


def event_data(**overrides):
    return {
        "title": "가족 일정", "start_at": "2027-01-31T12:00", "end_at": "2027-01-31T13:00",
        "participant_ids": [3], **overrides,
    }


def test_login_and_calendar_access(family):
    client = TestClient(app)
    assert client.get("/api/v1/events/upcoming").status_code == 401
    response = login(client, 3)
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Max-Age=2592000" in response.headers["set-cookie"]
    assert client.get("/api/v1/events/upcoming").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_permission_and_change_recipients(family, monkeypatch):
    monkeypatch.setattr(settings, "family_hub_telegram_group_id", -100123)
    client = TestClient(app)
    login(client, 1)
    response = client.post("/api/v1/events", json=event_data())
    assert response.status_code == 201, response.text
    event_id = response.json()["id"]
    with Session(family) as db:
        assert set(db.scalars(select(EventChangeDelivery.target_chat_id))) == {-100123, 101, 102, 103}
    login(client, 4)
    assert client.get(f"/api/v1/events/{event_id}").json()["can_edit"] is False
    calendar = client.get("/api/v1/events?start=2027-01-01&end=2027-02-01").json()
    assert [event["id"] for event in calendar] == [event_id]
    assert client.get("/api/v1/events?start=2027-01-01&end=2027-02-01&member_id=4").json() == []
    assert client.patch(f"/api/v1/events/{event_id}", json=event_data()).status_code == 403
    login(client, 3)
    assert client.patch(f"/api/v1/events/{event_id}", json=event_data(participant_ids=[4])).status_code == 200
    with Session(family) as db:
        rows = db.scalars(select(EventChangeDelivery)).all()
        assert sorted(row.target_chat_id for row in rows if "일정 수정" in row.message) == [-100123, 101, 102, 103, 104]
    assert client.delete(f"/api/v1/events/{event_id}").status_code == 403
    monkeypatch.setattr(settings, "family_hub_telegram_group_id", None)
    login(client, 4)
    assert client.delete(f"/api/v1/events/{event_id}").status_code == 204
    with Session(family) as db:
        rows = db.scalars(select(EventChangeDelivery)).all()
        assert sorted(row.target_chat_id for row in rows if "일정 삭제" in row.message) == [101, 102, 104]


def test_family_wide_schedule_can_be_edited_by_every_member(family):
    client = TestClient(app)
    login(client, 1)
    response = client.post("/api/v1/events", json=event_data(participant_ids=[]))
    assert response.status_code == 201
    event_id = response.json()["id"]
    login(client, 4)
    assert client.patch(f"/api/v1/events/{event_id}", json=event_data(participant_ids=[])).status_code == 200
    assert client.delete(f"/api/v1/events/{event_id}").status_code == 204


@pytest.mark.parametrize(
    ("rule", "dates"),
    [
        ("FREQ=DAILY", ["01-31", "02-01", "02-02", "02-03", "02-04", "02-05", "02-06", "02-07"]),
        ("FREQ=WEEKLY;BYDAY=SU", ["01-31", "02-07"]),
        ("FREQ=MONTHLY;BYMONTHDAY=31", ["01-31"]),
        ("FREQ=MONTHLY;BYMONTHDAY=-1", ["01-31", "02-28"]),
        ("FREQ=YEARLY", ["01-31"]),
    ],
)
def test_occurrence_rules(rule, dates):
    event = Event(
        start_at=datetime(2027, 1, 31, 12), end_at=datetime(2027, 1, 31, 13),
        recurrence_rule=rule, recurrence_until="2027-02-07" if "DAILY" in rule or "WEEKLY" in rule else None,
    )
    assert [day.strftime("%m-%d") for day in occurrences(event, datetime(2027, 1, 1), datetime(2027, 3, 1))] == dates


def test_all_day_reminders_and_restart_deduplication(family, monkeypatch):
    monkeypatch.setattr(settings, "family_hub_telegram_group_id", -100123)
    client = TestClient(app)
    login(client, 1)
    response = client.post("/api/v1/events", json=event_data(
        start_at="2027-01-31T00:00", end_at="2027-02-01T00:00",
        is_all_day=True, notify_channel="both", offsets=[0, 720, 1440],
    ))
    assert response.status_code == 201, response.text
    bot = AsyncMock()
    for now in (datetime(2027, 1, 30, 8), datetime(2027, 1, 30, 20), datetime(2027, 1, 31, 8)):
        asyncio.run(notifications.dispatch(bot, now))
    sent = bot.send_message.await_count
    assert sent == 10  # Four change notifications and three reminder slots with two recipients each.
    asyncio.run(notifications.dispatch(bot, datetime(2027, 1, 31, 8, 1)))
    assert bot.send_message.await_count == sent
    with Session(family) as db:
        deliveries = db.scalars(select(ReminderDelivery)).all()
        assert {row.offset_minutes for row in deliveries} == {0, 720, 1440}
        assert {row.target_chat_id for row in deliveries} == {103, -100123}
        assert {row.occurrence_at for row in deliveries} == {datetime(2027, 1, 31, 8)}


def telegram_update(user_id, chat_id, chat_type):
    return Update.de_json({
        "update_id": 1,
        "message": {"message_id": 1, "date": 1, "text": "/upcoming",
                    "from": {"id": user_id, "is_bot": False, "first_name": "Test"},
                    "chat": {"id": chat_id, "type": chat_type}},
    }, None)


def test_telegram_whitelist_and_upcoming(family, monkeypatch):
    monkeypatch.setattr(settings, "family_hub_telegram_group_id", -100123)
    with Session(family) as db:
        assert telegram_bot.allowed(db, telegram_update(101, 101, "private"))
        assert not telegram_bot.allowed(db, telegram_update(200, 200, "private"))
        assert telegram_bot.allowed(db, telegram_update(101, -100123, "supergroup"))
        assert not telegram_bot.allowed(db, telegram_update(101, -100999, "supergroup"))
        assert not telegram_bot.allowed(db, telegram_update(200, -100123, "supergroup"))
    from datetime import timedelta
    from family_hub.calendar import SEOUL
    client = TestClient(app)
    login(client, 1)
    start = datetime.now(SEOUL).replace(tzinfo=None) + timedelta(days=1)
    response = client.post("/api/v1/events", json=event_data(
        start_at=start.isoformat(), end_at=(start + timedelta(hours=1)).isoformat(),
    ))
    assert response.status_code == 201
    reply = AsyncMock()
    monkeypatch.setattr("telegram.Message.reply_text", reply)
    asyncio.run(telegram_bot.upcoming(telegram_update(104, 104, "private"), None))
    assert "가족 일정" in reply.await_args.args[0]


@pytest.mark.parametrize(("channel", "expected"), [
    ("group", {-100123}), ("dm", {103}), ("both", {-100123, 103}),
])
def test_reminder_channel_selection(family, monkeypatch, channel, expected):
    monkeypatch.setattr(settings, "family_hub_telegram_group_id", -100123)
    client = TestClient(app)
    login(client, 1)
    response = client.post("/api/v1/events", json=event_data(notify_channel=channel, offsets=[0]))
    assert response.status_code == 201
    asyncio.run(notifications.dispatch(AsyncMock(), datetime(2027, 1, 31, 12)))
    with Session(family) as db:
        assert set(db.scalars(select(ReminderDelivery.target_chat_id))) == expected


def test_missing_month_has_no_event_or_reminder(family):
    client = TestClient(app)
    login(client, 1)
    assert client.post("/api/v1/events", json=event_data(recurrence="monthly")).status_code == 422
    response = client.post("/api/v1/events", json=event_data(
        recurrence="monthly", month_31_confirmed=True, notify_channel="dm", offsets=[0],
    ))
    assert response.status_code == 201
    assert client.get("/api/v1/events?start=2027-02-01&end=2027-03-01").json() == []
    asyncio.run(notifications.dispatch(AsyncMock(), datetime(2027, 2, 28, 12)))
    with Session(family) as db:
        assert db.scalars(select(ReminderDelivery)).all() == []
