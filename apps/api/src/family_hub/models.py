from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Member(Base):
    __tablename__ = "members"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    role: Mapped[str]
    color_hex: Mapped[str] = mapped_column(String(7))
    password_hash: Mapped[str]
    telegram_user_id: Mapped[int | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    location: Mapped[str] = mapped_column(default="")
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]
    is_all_day: Mapped[bool]
    recurrence_rule: Mapped[str | None]
    recurrence_until: Mapped[str | None]
    notify_channel: Mapped[str]
    created_by: Mapped[int] = mapped_column(ForeignKey("members.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )


class EventParticipant(Base):
    __tablename__ = "event_participants"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), primary_key=True)


class EventReminder(Base):
    __tablename__ = "event_reminders"
    __table_args__ = (UniqueConstraint("event_id", "offset_minutes"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    offset_minutes: Mapped[int]


class ReminderDelivery(Base):
    __tablename__ = "reminder_deliveries"
    __table_args__ = (UniqueConstraint("event_id", "occurrence_at", "offset_minutes", "target_chat_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    occurrence_at: Mapped[datetime]
    offset_minutes: Mapped[int]
    target_chat_id: Mapped[int]
    status: Mapped[str]
    sent_at: Mapped[datetime | None]


class EventChangeDelivery(Base):
    __tablename__ = "event_change_deliveries"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_chat_id: Mapped[int]
    message: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())


class GoogleCalendarConnection(Base):
    __tablename__ = "google_calendar_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    calendar_id: Mapped[str] = mapped_column(unique=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    last_checked_at: Mapped[datetime | None]


class GoogleEventLink(Base):
    __tablename__ = "google_event_links"

    remote_id: Mapped[str] = mapped_column(primary_key=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), unique=True)
    local_snapshot: Mapped[dict | None] = mapped_column(JSON)
    remote_snapshot: Mapped[dict | None] = mapped_column(JSON)
    issue: Mapped[str | None]


class KnowledgeSettings(Base):
    __tablename__ = "knowledge_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    priorities: Mapped[list[str]] = mapped_column(JSON)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    body: Mapped[str]
    summary: Mapped[str]
    category: Mapped[str]
    tags: Mapped[list[str]] = mapped_column(JSON)
    published: Mapped[bool]
    created_by: Mapped[int] = mapped_column(ForeignKey("members.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp(), onupdate=func.current_timestamp())


class KnowledgeAttachment(Base):
    __tablename__ = "knowledge_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str]
    storage_key: Mapped[str] = mapped_column(unique=True)
    mime_type: Mapped[str]
    size_bytes: Mapped[int]
    status: Mapped[str]


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    attachment_id: Mapped[int] = mapped_column(ForeignKey("knowledge_attachments.id", ondelete="CASCADE"), index=True)
    page: Mapped[int | None]
    content: Mapped[str]
