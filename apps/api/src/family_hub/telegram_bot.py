import asyncio
import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from .auth import CurrentMember
from .calendar import SEOUL, query_events
from .db import engine, settings
from .models import Member
from .notifications import send
from .qa import answer_question, schedule_lines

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
    await update.effective_message.reply_text(
        "Family Hub에 연결됐습니다. 개인 대화에서 ‘내 일정 보여줘’처럼 물어볼 수 있습니다. "
        "가족 전체의 향후 7일 일정은 /upcoming으로 확인하세요."
    )


async def upcoming(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with Session(engine) as db:
        if not allowed(db, update):
            return
        now = datetime.now(SEOUL).replace(tzinfo=None)
        events = query_events(db, now, now + timedelta(days=7))
    lines = schedule_lines(events, "향후 7일 가족 일정") if events else ["향후 7일 일정이 없습니다."]
    await send_lines(update.effective_message, lines)


async def send_lines(message, lines):
    parts = []
    buffer = ""
    for line in lines:
        while len(line) > 1800:
            if buffer:
                parts.append(buffer)
                buffer = ""
            parts.append(line[:1800])
            line = line[1800:]
        if buffer and len(buffer) + len(line) >= 1800:
            parts.append(buffer)
            buffer = ""
        buffer = f"{buffer}\n{line}" if buffer else line
    if buffer:
        parts.append(buffer)
    for part in parts:
        await message.reply_text(part, disable_web_page_preview=True)


async def family_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, message = update.effective_chat, update.effective_user, update.effective_message
    if not chat or chat.type != "private" or not user or not message or not message.text:
        return
    with Session(engine) as db:
        member_id = db.scalar(select(Member.id).where(Member.telegram_user_id == user.id))
    if member_id is None:
        return
    try:
        lines = await asyncio.to_thread(answer_question, engine, member_id, message.text)
    except Exception as error:
        log.warning("Family Q&A deferred (%s)", type(error).__name__)
        lines = ["지금 답변을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요."]
    await send_lines(message, lines)


def build_application():
    if not settings.telegram_bot_token or not settings.telegram_bot_token.get_secret_value():
        return None
    app = Application.builder().token(settings.telegram_bot_token.get_secret_value()).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("upcoming", upcoming))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, family_question, block=False))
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
