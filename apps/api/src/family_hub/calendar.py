from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, select

from .auth import CurrentMember, Db
from .models import Event, EventParticipant, EventReminder, Member

router = APIRouter(prefix="/api/v1/events")
SEOUL = ZoneInfo("Asia/Seoul")
WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


class EventInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=1000)
    location: str = Field("", max_length=200)
    start_at: datetime
    end_at: datetime
    is_all_day: bool = False
    recurrence: Literal["none", "daily", "weekly", "monthly", "month_end", "yearly"] = "none"
    weekdays: set[Literal["MO", "TU", "WE", "TH", "FR", "SA", "SU"]] = Field(default_factory=set)
    recurrence_until: date | None = None
    month_31_confirmed: bool = False
    participant_ids: set[int] = Field(default_factory=set)
    offsets: set[int] = Field(default_factory=set, max_length=20)
    notify_channel: Literal["group", "dm", "both"] = "group"

    @field_validator("start_at", "end_at")
    @classmethod
    def normalize_time(cls, value):
        return value.astimezone(SEOUL).replace(tzinfo=None) if value.tzinfo else value

    @model_validator(mode="after")
    def validate_event(self):
        if not self.title.strip():
            raise ValueError("제목을 입력해 주세요.")
        if self.end_at <= self.start_at:
            raise ValueError("종료 시각은 시작 이후여야 합니다.")
        if self.is_all_day and (self.start_at.time() != time.min or self.end_at.time() != time.min):
            raise ValueError("종일 일정은 날짜 단위로 입력해 주세요.")
        if self.recurrence_until and self.recurrence_until < self.start_at.date():
            raise ValueError("반복 종료일은 시작일 이후여야 합니다.")
        if self.recurrence == "weekly" and not self.weekdays:
            raise ValueError("반복할 요일을 선택해 주세요.")
        if self.recurrence == "monthly" and self.start_at.day == 31 and not self.month_31_confirmed:
            raise ValueError("매월 말일 또는 매월 31일을 선택해 주세요.")
        if any(offset < 0 or offset > 525600 for offset in self.offsets):
            raise ValueError("알림은 일정 시작 0분 전부터 365일 전까지 설정할 수 있습니다.")
        return self

    def rule(self):
        rules = {
            "none": None, "daily": "FREQ=DAILY", "yearly": "FREQ=YEARLY",
            "weekly": "FREQ=WEEKLY;BYDAY=" + ",".join(day for day in WEEKDAYS if day in self.weekdays),
            "monthly": f"FREQ=MONTHLY;BYMONTHDAY={self.start_at.day}",
            "month_end": "FREQ=MONTHLY;BYMONTHDAY=-1",
        }
        return rules[self.recurrence]


def participants(db, event_id):
    return set(db.scalars(select(EventParticipant.member_id).where(EventParticipant.event_id == event_id)))


def offsets_for(db, event_id):
    return set(db.scalars(select(EventReminder.offset_minutes).where(EventReminder.event_id == event_id)))


def may_edit(actor, target_ids):
    return actor.role == "admin" or not target_ids or actor.id in target_ids


def get_event(db, event_id):
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(404, "일정을 찾을 수 없습니다.")
    return event


def serialize(event, targets, offsets, actor, occurrence=None):
    start = occurrence if occurrence is not None else event.start_at
    end = start + (event.end_at - event.start_at)
    return {
        "id": event.id, "title": event.title, "description": event.description,
        "location": event.location, "start_at": start.isoformat(), "end_at": end.isoformat(),
        "is_all_day": event.is_all_day, "participant_ids": sorted(targets),
        "offsets": sorted(offsets), "notify_channel": event.notify_channel,
        "recurrence_rule": event.recurrence_rule, "recurrence_until": event.recurrence_until,
        "can_edit": may_edit(actor, targets) if actor else False,
    }


def occurrences(event, start, end):
    duration = event.end_at - event.start_at
    if not event.recurrence_rule:
        if event.start_at < end and event.end_at > start:
            yield event.start_at
        return
    if event.recurrence_until:
        end = min(end, datetime.combine(date.fromisoformat(event.recurrence_until) + timedelta(days=1), time.min))
    if end <= start - duration:
        return
    rule = rrulestr(event.recurrence_rule, dtstart=event.start_at)
    for occurrence in rule.between(start - duration, end, inc=True):
        if occurrence < end and occurrence + duration > start:
            yield occurrence


def query_events(db, start, end, actor=None, member_id=None):
    results = []
    for event in db.scalars(select(Event).where(Event.start_at < end)):
        target_ids = participants(db, event.id)
        if member_id and target_ids and member_id not in target_ids:
            continue
        event_offsets = offsets_for(db, event.id)
        for occurrence in occurrences(event, start, end):
            results.append(serialize(event, target_ids, event_offsets, actor, occurrence))
    return sorted(results, key=lambda item: (item["start_at"], item["id"]))


@router.get("")
def events(start: date, end: date, actor: CurrentMember, db: Db, member_id: int | None = None):
    if not 0 < (end - start).days <= 366:
        raise HTTPException(422, "종료일은 시작일 이후이며 조회 기간은 최대 366일입니다.")
    return query_events(db, datetime.combine(start, time.min), datetime.combine(end, time.min), actor, member_id)


@router.get("/upcoming")
def upcoming(actor: CurrentMember, db: Db, days: int = Query(14, ge=1, le=90), member_id: int | None = None):
    now = datetime.now(SEOUL).replace(tzinfo=None)
    return query_events(db, now, now + timedelta(days=days), actor, member_id)


@router.get("/{event_id}")
def detail(event_id: int, actor: CurrentMember, db: Db):
    event = get_event(db, event_id)
    return serialize(event, participants(db, event.id), offsets_for(db, event.id), actor)


def apply_event(db, event, data):
    existing = set(db.scalars(select(Member.id).where(Member.id.in_(data.participant_ids))))
    if existing != data.participant_ids:
        raise HTTPException(422, "등록되지 않은 가족 구성원이 포함돼 있습니다.")
    for key in ("title", "description", "location", "start_at", "end_at", "is_all_day", "notify_channel"):
        setattr(event, key, getattr(data, key))
    event.updated_at = datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)
    event.recurrence_rule = data.rule()
    event.recurrence_until = data.recurrence_until.isoformat() if data.recurrence_until and event.recurrence_rule else None
    db.add(event)
    db.flush()
    db.execute(delete(EventParticipant).where(EventParticipant.event_id == event.id))
    db.execute(delete(EventReminder).where(EventReminder.event_id == event.id))
    db.add_all(EventParticipant(event_id=event.id, member_id=member_id) for member_id in data.participant_ids)
    db.add_all(EventReminder(event_id=event.id, offset_minutes=offset) for offset in data.offsets)


@router.post("", status_code=201)
async def create(data: EventInput, actor: CurrentMember, db: Db):
    from .google_sync import enroll_event
    from .notifications import queue_change
    event = Event(created_by=actor.id)
    apply_event(db, event, data)
    enroll_event(db, event, actor, data.participant_ids)
    queue_change(db, event, actor, "등록", data.participant_ids)
    db.commit()
    return serialize(event, data.participant_ids, data.offsets, actor)


@router.patch("/{event_id}")
async def update(event_id: int, data: EventInput, actor: CurrentMember, db: Db):
    from .notifications import queue_change
    event = get_event(db, event_id)
    old_targets = participants(db, event_id)
    if not may_edit(actor, old_targets):
        raise HTTPException(403, "일정을 수정할 권한이 없습니다.")
    apply_event(db, event, data)
    queue_change(db, event, actor, "수정", old_targets, data.participant_ids)
    db.commit()
    return serialize(event, data.participant_ids, data.offsets, actor)


@router.delete("/{event_id}", status_code=204)
async def remove(event_id: int, actor: CurrentMember, db: Db):
    from .notifications import queue_change
    event = get_event(db, event_id)
    targets = participants(db, event_id)
    if not may_edit(actor, targets):
        raise HTTPException(403, "일정을 삭제할 권한이 없습니다.")
    queue_change(db, event, actor, "삭제", targets)
    db.delete(event)
    db.commit()
