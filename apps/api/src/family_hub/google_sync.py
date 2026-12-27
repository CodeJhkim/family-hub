import argparse
import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .calendar import participants
from .db import engine, settings
from .google_client import CREDENTIALS, SCOPE, GoogleAPIError, GoogleCalendarClient, calendar_session
from .google_events import google_fields, local_fields, read_google
from .models import Event, EventParticipant, GoogleCalendarConnection, GoogleEventLink, Member
from .notifications import queue_change

log = logging.getLogger(__name__)
CONFLICTS = {"delete_vs_edit", "same_update_time", "target_changed"}


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def enroll_event(db, event, actor, target_ids):
    if not settings.family_hub_google_sync_enabled or actor.username != "dad" or target_ids != {actor.id}:
        return
    connection = db.get(GoogleCalendarConnection, 1)
    if connection and connection.member_id == actor.id:
        db.add(GoogleEventLink(remote_id=uuid4().hex, event_id=event.id))


def set_snapshots(link, local, remote):
    link.local_snapshot = local
    link.remote_snapshot = remote
    link.issue = None


def save_google_event(db, link, actor, event, fields):
    if fields is None:
        if event is not None:
            queue_change(db, event, actor, "삭제", {actor.id})
            db.delete(event)
        set_snapshots(link, None, None)
        return

    is_new = event is None
    if is_new:
        event = Event(created_by=actor.id, notify_channel="dm")
        db.add(event)
    for name, value in fields.items():
        if name in {"start_at", "end_at"}:
            value = datetime.fromisoformat(value)
        setattr(event, name, value)
    event.updated_at = now_utc()
    db.flush()
    if is_new:
        link.event_id = event.id
        db.add(EventParticipant(event_id=event.id, member_id=actor.id))
    queue_change(db, event, actor, "등록" if is_new else "수정", {actor.id})
    set_snapshots(link, fields, fields)


def resolve_direction(link, event, local, remote, fields):
    if local == fields:
        return "equal"
    if link.issue in CONFLICTS:
        return link.issue
    if link.remote_snapshot is None:
        # A create may have succeeded even if the transport failed before returning.
        if fields is None:
            if local is None:
                return "equal"
            return "insert"
        if fields != link.local_snapshot:
            return "delete_vs_edit" if local is None else "same_update_time"
        return "delete" if local is None else "update"

    local_changed = local != link.local_snapshot
    remote_changed = fields != link.remote_snapshot
    if not local_changed and not remote_changed:
        return "unchanged"
    if local_changed and remote_changed:
        if local is None or fields is None:
            return "delete_vs_edit"
        google_time = datetime.fromisoformat(remote["updated"]).astimezone(timezone.utc).replace(tzinfo=None)
        if google_time == event.updated_at:
            return "same_update_time"
        return "update" if event.updated_at > google_time else "import"
    if remote_changed:
        return "import"
    return "delete" if local is None else "update"


def reconcile(db_engine, client, calendar_id, member_id, remote_id, remote, has_exceptions):
    with Session(db_engine) as db:
        # Reserve the write transaction only while checking or applying local state.
        db.execute(text("BEGIN IMMEDIATE"))
        actor = db.get(Member, member_id)
        link = db.get(GoogleEventLink, remote_id)
        if link is None:
            if remote is None:
                return
            link = GoogleEventLink(remote_id=remote_id)
            db.add(link)
            new_link = True
        else:
            new_link = False
        event = db.get(Event, link.event_id) if link.event_id is not None else None
        if event and participants(db, event.id) != {member_id}:
            link.issue = "target_changed"
            db.commit()
            return
        local = local_fields(event) if event else None
        try:
            if has_exceptions:
                raise ValueError("recurring_exceptions")
            fields = read_google(remote) if remote else None
        except (KeyError, TypeError, ValueError):
            link.issue = "unsupported_google_event"
            db.commit()
            return
        if new_link or (link.issue == "unsupported_google_event" and event is None and link.local_snapshot is None):
            if fields is not None:
                save_google_event(db, link, actor, None, fields)
            else:
                set_snapshots(link, None, None)
            db.commit()
            return
        action = resolve_direction(link, event, local, remote, fields)
        if action == "equal":
            set_snapshots(link, local, fields)
        elif action == "import":
            save_google_event(db, link, actor, event, fields)
        elif action in CONFLICTS:
            link.issue = action
        elif action == "insert":
            # Persist the payload used with this ID before making the remote request.
            link.local_snapshot = local
        db.commit()

    if action not in {"insert", "update", "delete"}:
        return
    if action == "delete":
        client.delete(calendar_id, remote)
    elif action == "update":
        client.update(calendar_id, remote, google_fields(local))
    else:
        client.insert(calendar_id, remote_id, google_fields(local))
    with Session(db_engine) as db:
        link = db.get(GoogleEventLink, remote_id)
        set_snapshots(link, local, local)
        db.commit()


def synchronize(db_engine, client):
    with Session(db_engine) as db:
        connection = db.get(GoogleCalendarConnection, 1)
        if connection is None:
            return
        calendar_id, member_id = connection.calendar_id, connection.member_id
        known = set(db.scalars(select(GoogleEventLink.remote_id)))
    rows = client.list_events(calendar_id)
    exceptions = {row["recurringEventId"] for row in rows if row.get("recurringEventId")}
    active = {row["id"]: row for row in rows if not row.get("recurringEventId") and row.get("status") != "cancelled"}
    failed = False
    for remote_id in sorted(known | active.keys()):
        try:
            reconcile(db_engine, client, calendar_id, member_id, remote_id, active.get(remote_id), remote_id in exceptions)
        except GoogleAPIError as error:
            failed = True
            log.warning("Google event sync deferred (HTTP %s)", error.status)
            if error.status == 429 or error.status >= 500 or error.status in {401, 403}:
                break
    if not failed:
        with Session(db_engine) as db:
            db.get(GoogleCalendarConnection, 1).last_checked_at = now_utc()
            db.commit()


def sync_tick():
    from google.oauth2.credentials import Credentials

    if not CREDENTIALS.is_file():
        return
    credentials = Credentials.from_authorized_user_file(str(CREDENTIALS), scopes=[SCOPE])
    with calendar_session(credentials) as http:
        synchronize(engine, GoogleCalendarClient(http))


async def run_google_sync():
    while True:
        try:
            await asyncio.to_thread(sync_tick)
        except Exception as error:
            log.warning("Google Calendar sync deferred (%s)", type(error).__name__)
        await asyncio.sleep(30)


def connect(client_file):
    from google_auth_oauthlib.flow import InstalledAppFlow

    with Session(engine) as db:
        actor = db.scalar(select(Member).where(Member.username == "dad"))
        if not actor:
            raise SystemExit("먼저 dad 계정을 초기 생성하세요.")
        actor_id = actor.id

    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), [SCOPE], autogenerate_code_verifier=True)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, open_browser=False, prompt="consent")
    with Session(engine) as db:
        connection = db.get(GoogleCalendarConnection, 1)
        if connection is None:
            with calendar_session(credentials) as http:
                calendar_id = GoogleCalendarClient(http).create_calendar()
            db.add(GoogleCalendarConnection(id=1, calendar_id=calendar_id, member_id=actor_id))
            db.commit()
        else:
            with calendar_session(credentials) as http:
                GoogleCalendarClient(http).list_events(connection.calendar_id)
    with NamedTemporaryFile(mode="w", dir=CREDENTIALS.parent, delete=False) as output:
        temporary_path = Path(output.name)
        output.write(credentials.to_json())
    temporary_path.replace(CREDENTIALS)
    print("Google Calendar 연결 완료. Family Hub · Dad 테스트 캘린더를 확인하세요.")


def status():
    with Session(engine) as db:
        connection = db.get(GoogleCalendarConnection, 1)
        if not connection:
            print("연결된 Google 캘린더가 없습니다.")
            return
        print(f"동기화 활성: {settings.family_hub_google_sync_enabled}")
        print(f"마지막 성공 확인(UTC): {connection.last_checked_at or '아직 없음'}")
        for link in db.scalars(select(GoogleEventLink).where(GoogleEventLink.issue.is_not(None))):
            print(f"검토 필요: Family Hub ID {link.event_id or '-'}, Google ID {link.remote_id}, 상태 {link.issue}")


def main():
    parser = argparse.ArgumentParser(description="Family Hub dad Google Calendar 연동")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    connect_command = commands.add_parser("connect")
    connect_command.add_argument("client_file", type=Path)
    args = parser.parse_args()
    if args.command == "status":
        status()
    else:
        try:
            connect(args.client_file)
        except Exception as error:
            raise SystemExit(f"Google Calendar 연결 실패 ({type(error).__name__})") from None


if __name__ == "__main__":
    main()
