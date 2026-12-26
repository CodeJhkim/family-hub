import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes

from .auth import CurrentMember
from .calendar import SEOUL, query_events
from .db import engine, settings
from .models import Member
from .notifications import send

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/telegram")


def allowed(db, update):
    user, chat = update.effective_user, update.effective_chat
    if not user or not chat or update.effective_message is None:
        return False
    if chat.type != "private" and chat.id != settings.family_hub_telegram_group_id:
        return False
    return db.scalar(select(Member.id).where(Member.telegram_user_id == user.id)) is not None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with Session(engine) as db:
        if not allowed(db, update):
            return
    await update.effective_message.reply_text("Family Hub에 연결됐습니다. /upcoming으로 향후 7일 일정을 확인하세요.")


async def upcoming(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with Session(engine) as db:
        if not allowed(db, update):
            return
        now = datetime.now(SEOUL).replace(tzinfo=None)
        events = query_events(db, now, now + timedelta(days=7))
    if not events:
        await update.effective_message.reply_text("향후 7일 일정이 없습니다.")
        return
    message = "향후 7일 가족 일정"
    for event in events:
        start_at = datetime.fromisoformat(event["start_at"])
        stamp = start_at.strftime("%m/%d") + (" 종일" if event["is_all_day"] else start_at.strftime(" %H:%M"))
        line = f"\n• {stamp} {event['title']}"
        if len(message) + len(line) > 1800:
            await update.effective_message.reply_text(message)
            message = line.lstrip()
        else:
            message += line
    if message:
        await update.effective_message.reply_text(message)


def build_application():
    if not settings.telegram_bot_token or not settings.telegram_bot_token.get_secret_value():
        return None
    app = Application.builder().token(settings.telegram_bot_token.get_secret_value()).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("upcoming", upcoming))
    return app


@router.get("/status")
def status(request: Request, _: CurrentMember):
    return {
        "enabled": request.app.state.bot is not None,
        "group_configured": settings.family_hub_telegram_group_id is not None,
    }


class TestDelivery(BaseModel):
    group: bool = False


@router.post("/test")
async def test_delivery(body: TestDelivery, request: Request, actor: CurrentMember):
    if actor.role != "admin":
        raise HTTPException(403, "관리자만 테스트 알림을 보낼 수 있습니다.")
    chat_id = settings.family_hub_telegram_group_id if body.group else actor.telegram_user_id
    if not chat_id:
        raise HTTPException(422, "먼저 텔레그램 수신 대상을 설정해 주세요.")
    try:
        return {"status": await send(request.app.state.bot, chat_id, "Family Hub 테스트 알림입니다.")}
    except TelegramError:
        log.warning("Telegram test delivery failed", exc_info=True)
        raise HTTPException(502, "텔레그램 테스트 알림을 보낼 수 없습니다.") from None
