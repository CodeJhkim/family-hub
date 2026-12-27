from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from family_hub import google_sync
from family_hub.google_client import GoogleAPIError
from family_hub.google_events import google_fields, local_fields, read_google
from family_hub.models import Event, EventParticipant, EventReminder, GoogleCalendarConnection, GoogleEventLink, Member
from test_calendar import family


class CalendarStub:
    def __init__(self):
        self.active = {}
        self.calls = []
        self.fail_after_insert = False

    def list_events(self, calendar):
        assert calendar == "test-dedicated"
        return list(self.active.values())

    def insert(self, calendar, remote_id, fields):
        assert calendar == "test-dedicated"
        assert remote_id not in self.active
        self.calls.append("insert")
        self.active[remote_id] = self.event(remote_id, fields)
        if self.fail_after_insert:
            raise GoogleAPIError(503)

    def update(self, calendar, remote, fields):
        assert calendar == "test-dedicated"
        self.calls.append("update")
        self.active[remote["id"]] = self.event(remote["id"], fields)

    def delete(self, calendar, remote):
        assert calendar == "test-dedicated"
        self.calls.append("delete")
        del self.active[remote["id"]]

    @staticmethod
    def event(remote_id, fields):
        return {
            **fields, "id": remote_id, "etag": '"test"',
            "updated": datetime.now(timezone.utc).isoformat(),
        }


FIELDS = {
    "title": "양방향 테스트", "start_at": "2027-01-31T09:00:00", "end_at": "2027-01-31T10:00:00",
    "is_all_day": False, "recurrence_rule": None, "recurrence_until": None,
}


@pytest.fixture()
def connected(family, monkeypatch):
    monkeypatch.setattr(google_sync.settings, "family_hub_google_sync_enabled", True)
    with Session(family) as db:
        dad = db.get(Member, 1)
        dad.username = "dad"
        db.add(GoogleCalendarConnection(id=1, calendar_id="test-dedicated", member_id=dad.id))
        db.commit()
    return family, CalendarStub()


def add_local(engine, eligible=True):
    with Session(engine) as db:
        dad = db.get(Member, 1)
        event = Event(
            **{**FIELDS, "start_at": datetime.fromisoformat(FIELDS["start_at"]),
               "end_at": datetime.fromisoformat(FIELDS["end_at"])},
            created_by=dad.id, description="로컬 메모", location="로컬 장소", notify_channel="dm",
        )
        db.add(event)
        db.flush()
        db.add(EventParticipant(event_id=event.id, member_id=dad.id))
        db.add(EventReminder(event_id=event.id, offset_minutes=10))
        if eligible:
            google_sync.enroll_event(db, event, dad, {dad.id})
        identity = event.id
        db.commit()
    return identity


def test_create_modify_delete_from_family_hub(connected):
    engine, client = connected
    add_local(engine, eligible=False)
    event_id = add_local(engine)
    google_sync.synchronize(engine, client)
    assert client.calls == ["insert"]
    remote = next(iter(client.active.values()))
    assert "location" not in remote
    assert "description" not in remote
    assert "reminders" not in remote
    with Session(engine) as db:
        event = db.get(Event, event_id)
        event.title = "Family Hub에서 수정"
        db.commit()
    google_sync.synchronize(engine, client)
    assert next(iter(client.active.values()))["summary"] == "Family Hub에서 수정"
    with Session(engine) as db:
        # Mirror SQLite foreign key settings in the application engine.
        db.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
        db.delete(db.get(Event, event_id))
        db.commit()
    google_sync.synchronize(engine, client)
    assert client.calls == ["insert", "update", "delete"]
    assert not client.active


def test_create_modify_delete_from_google(connected):
    engine, client = connected
    client.active["remote"] = client.event("remote", google_fields(FIELDS))
    google_sync.synchronize(engine, client)
    with Session(engine) as db:
        event = db.scalar(select(Event))
        assert local_fields(event) == FIELDS
        assert db.scalar(select(EventParticipant)).member_id == 1
        assert db.scalar(select(EventReminder)) is None
        db.add(EventReminder(event_id=event.id, offset_minutes=10))
        event.description = "Hub 메모"
        db.commit()
    client.active["remote"]["summary"] = "Google에서 수정"
    google_sync.synchronize(engine, client)
    with Session(engine) as db:
        event = db.scalar(select(Event))
        assert event.title == "Google에서 수정"
        assert event.description == "Hub 메모"
        assert db.scalar(select(EventReminder)).offset_minutes == 10
    del client.active["remote"]
    google_sync.synchronize(engine, client)
    with Session(engine) as db:
        assert db.scalar(select(Event)) is None
    google_sync.synchronize(engine, client)
    assert not client.calls


def test_lost_insert_response_does_not_create_duplicate(connected):
    engine, client = connected
    add_local(engine)
    client.fail_after_insert = True
    google_sync.synchronize(engine, client)
    client.fail_after_insert = False
    google_sync.synchronize(engine, client)
    assert client.calls == ["insert"]
    with Session(engine) as db:
        link = db.scalar(select(GoogleEventLink))
        assert link.local_snapshot == link.remote_snapshot == FIELDS


def test_remote_delete_and_local_edit_remains_conflict(connected):
    engine, client = connected
    event_id = add_local(engine)
    google_sync.synchronize(engine, client)
    client.active.clear()
    with Session(engine) as db:
        db.get(Event, event_id).title = "남겨 둘 수정"
        db.commit()
    google_sync.synchronize(engine, client)
    with Session(engine) as db:
        assert db.get(Event, event_id).title == "남겨 둘 수정"
        assert db.scalar(select(GoogleEventLink)).issue == "delete_vs_edit"
    assert client.calls == ["insert"]


@pytest.mark.parametrize("remote_wins", [True, False])
def test_two_changes_compare_modified_times(connected, remote_wins):
    engine, client = connected
    event_id = add_local(engine)
    google_sync.synchronize(engine, client)
    remote = next(iter(client.active.values()))
    remote["summary"] = "Google"
    remote["updated"] = "2027-01-31T01:00:00Z"
    with Session(engine) as db:
        event = db.get(Event, event_id)
        event.title = "Family Hub"
        event.updated_at = datetime(2027, 1, 31, 0 if remote_wins else 2)
        db.commit()
    google_sync.synchronize(engine, client)
    expected = "Google" if remote_wins else "Family Hub"
    with Session(engine) as db:
        assert db.get(Event, event_id).title == expected
    assert next(iter(client.active.values()))["summary"] == expected


@pytest.mark.parametrize("all_day", [True, False])
def test_end_of_month_recurrence_round_trip(all_day):
    fields = {**FIELDS, "recurrence_rule": "FREQ=MONTHLY;BYMONTHDAY=-1", "recurrence_until": "2027-04-30"}
    if all_day:
        fields.update(is_all_day=True, start_at="2027-01-31T00:00:00", end_at="2027-02-01T00:00:00")
    assert read_google(google_fields(fields)) == fields


def test_http_client_uses_only_dedicated_calendar_and_does_not_copy_alerts():
    import json

    import httpx

    from family_hub.google_client import GoogleCalendarClient

    calls = []

    def handle(request):
        assert request.url.path == "/calendar/v3/calendars/dad@group.calendar.google.com/events" or (
            request.url.path == "/calendar/v3/calendars/dad@group.calendar.google.com/events/event123"
        )
        calls.append(request.method)
        if request.method == "GET":
            if request.url.params.get("pageToken"):
                return httpx.Response(200, json={"items": [{"id": "two"}]})
            return httpx.Response(200, json={"items": [{"id": "one"}], "nextPageToken": "next"})
        if request.method == "POST":
            body = json.loads(request.content)
            assert body["id"] == "event123"
            assert body["reminders"] == {"useDefault": False, "overrides": []}
            assert body["start"] == {"dateTime": "2027-01-31T09:00:00+09:00", "timeZone": "Asia/Seoul"}
        else:
            assert request.headers["If-Match"] == '"version"'
            assert "reminders" not in json.loads(request.content)
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = GoogleCalendarClient(http)
        calendar = "dad@group.calendar.google.com"
        assert [row["id"] for row in client.list_events(calendar)] == ["one", "two"]
        client.insert(calendar, "event123", google_fields(FIELDS))
        client.update(calendar, {"id": "event123", "etag": '"version"'}, google_fields(FIELDS))
    assert calls == ["GET", "GET", "POST", "PATCH"]
