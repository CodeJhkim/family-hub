import asyncio
import logging
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session
from telegram import Bot
from telegram.error import TelegramError

from .calendar import SEOUL, occurrences, offsets_for, participants
from .db import engine, settings
from .models import Event, EventChangeDelivery, Member, ReminderDelivery

log = logging.getLogger(__name__)


def queue_change(db, event, actor, action, *target_sets):
    members = db.scalars(select(Member)).all()
    targets = set().union(*target_sets) if all(target_sets) else {member.id for member in members}
    chats = {
        member.telegram_user_id for member in members
        if member.telegram_user_id and (member.id in targets or member.role == "admin")
    }
    if settings.family_hub_telegram_group_id:
        chats.add(settings.family_hub_telegram_group_id)
    message = (
        f"일정 {action} · {event.title}\n"
        f"{event.start_at:%Y-%m-%d} "
        f"{'종일' if event.is_all_day else event.start_at.strftime('%H:%M')}\n"
        f"변경한 사람: {actor.display_name}"
    )
    db.add_all(EventChangeDelivery(target_chat_id=chat, message=message) for chat in chats)


async def send(bot: Bot | None, chat_id: int, message: str):
    if bot is None:
        log.info("dry_run: Telegram delivery to chat %s", chat_id)
        return "dry_run"
    await bot.send_message(chat_id=chat_id, text=message)
    return "sent"


def reminder_anchor(event, occurrence):
    return datetime.combine(occurrence.date(), time(8)) if event.is_all_day else occurrence


def reminder_chats(event, target_ids, members):
    chats = set()
    if event.notify_channel in {"group", "both"} and settings.family_hub_telegram_group_id:
        chats.add(settings.family_hub_telegram_group_id)
    if event.notify_channel in {"dm", "both"}:
        for member in members:
            if not target_ids or member.id in target_ids:
                if member.telegram_user_id:
                    chats.add(member.telegram_user_id)
                else:
                    log.warning("Skipping DM reminder for unlinked member %s", member.id)
    return chats


async def dispatch(bot, now):
    with Session(engine) as db:
        for row in db.scalars(select(EventChangeDelivery).order_by(EventChangeDelivery.id)).all():
            try:
                await send(bot, row.target_chat_id, row.message)
            except TelegramError:
                log.warning("Telegram schedule-change delivery %s failed", row.id, exc_info=True)
                continue
            db.delete(row)
            db.commit()
        members = db.scalars(select(Member)).all()
        floor = now - timedelta(minutes=15)
        for event in db.scalars(select(Event)).all():
            for offset in offsets_for(db, event.id):
                delta = timedelta(minutes=offset)
                for occurrence in occurrences(event, floor + delta - timedelta(days=1), now + delta + timedelta(days=1)):
                    start = reminder_anchor(event, occurrence)
                    if not floor <= start - delta <= now:
                        continue
                    target_ids = participants(db, event.id)
                    names = ", ".join(member.display_name for member in members if not target_ids or member.id in target_ids)
                    for chat in reminder_chats(event, target_ids, members):
                        delivered = db.scalar(select(ReminderDelivery).where(
                            ReminderDelivery.event_id == event.id,
                            ReminderDelivery.occurrence_at == start,
                            ReminderDelivery.offset_minutes == offset,
                            ReminderDelivery.target_chat_id == chat,
                        ))
                        if delivered and (delivered.status == "sent" or bot is None):
                            continue
                        message = (
                            f"일정 알림 · {event.title}\n대상: {names}\n"
                            f"{start:%Y-%m-%d} {'종일' if event.is_all_day else start.strftime('%H:%M')}\n"
                            f"{event.location}\n{event.description}"
                        ).strip()
                        try:
                            status = await send(bot, chat, message)
                        except TelegramError:
                            log.warning("Telegram reminder for event %s failed", event.id, exc_info=True)
                            continue
                        if delivered is None:
                            delivered = ReminderDelivery(
                                event_id=event.id, occurrence_at=start, offset_minutes=offset, target_chat_id=chat,
                            )
                            db.add(delivered)
                        delivered.status = status
                        delivered.sent_at = now
                        db.commit()


async def run_scheduler(bot):
    while True:
        try:
            await dispatch(bot, datetime.now(SEOUL).replace(tzinfo=None))
        except Exception:
            log.exception("Reminder scheduler tick failed")
        await asyncio.sleep(30)
