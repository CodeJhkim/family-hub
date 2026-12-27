import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import auth, calendar, knowledge, telegram_bot
from .db import ROOT, settings
from .google_sync import run_google_sync
from .notifications import run_scheduler

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    telegram = telegram_bot.build_application()
    app.state.bot = None
    if telegram is not None:
        await telegram.initialize()
        try:
            await telegram.start()
            await telegram.updater.start_polling(bootstrap_retries=0)
            app.state.bot = telegram.bot
        except BaseException:
            if telegram.running:
                await telegram.stop()
            await telegram.shutdown()
            raise
    else:
        log.info("Telegram token is unset. Notifications use dry-run mode.")
    tasks = [asyncio.create_task(run_scheduler(app.state.bot))]
    if settings.family_hub_google_sync_enabled:
        tasks.append(asyncio.create_task(run_google_sync()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task
        if telegram is not None:
            await telegram.updater.stop()
            await telegram.stop()
            await telegram.shutdown()


app = FastAPI(title="Family Hub", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(calendar.router)
app.include_router(knowledge.router)
app.include_router(telegram_bot.router)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


dist = ROOT / "apps/web/dist"
if (dist / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(dist / "index.html")
