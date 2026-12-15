import asyncio
import logging
import os
from contextlib import suppress

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
import uvicorn

from app.config import settings
from app.db import engine, Base, SessionLocal
from app.models import User
from app.handlers.all import router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(settings.bot_token)
dp = Dispatcher()
dp.include_router(router)
app = FastAPI()
_polling_task: asyncio.Task | None = None


async def initialize_database() -> None:
    logger.info("Initializing database...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        for owner_id in settings.owner_ids:
            owner = await session.get(User, owner_id)
            if owner is None:
                owner = User(id=owner_id, full_name="Владелец")
                session.add(owner)
            owner.is_admin = True
            owner.is_evaluator = True
        await session.commit()
    logger.info("Database initialized")


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    return {"status": "ok"}


@app.post("/webhook/{secret}")
async def telegram_webhook(
    request: Request,
    secret: str,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    expected_secret = settings.webhook_secret
    if expected_secret and (
        secret != expected_secret
        or x_telegram_bot_api_secret_token != expected_secret
    ):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    update = Update.model_validate(await request.json(), context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}


@app.on_event("startup")
async def on_startup() -> None:
    global _polling_task

    # Uvicorn binds to 0.0.0.0:$PORT before running startup hooks.
    # Database/network initialization therefore cannot prevent Render
    # from detecting the HTTP port.
    await initialize_database()

    if settings.webhook_base_url:
        webhook_url = (
            f"{settings.webhook_base_url.rstrip('/')}/webhook/{settings.webhook_secret}"
        )
        await bot.set_webhook(
            webhook_url,
            secret_token=settings.webhook_secret or None,
        )
        logger.info("Telegram webhook configured")
    else:
        logger.warning(
            "WEBHOOK_BASE_URL is empty; starting polling as a fallback"
        )
        await bot.delete_webhook(drop_pending_updates=True)
        _polling_task = asyncio.create_task(dp.start_polling(bot))


@app.on_event("shutdown")
async def on_shutdown() -> None:
    if _polling_task is not None:
        _polling_task.cancel()
        with suppress(asyncio.CancelledError):
            await _polling_task
    await bot.session.close()
    await engine.dispose()


async def main() -> None:
    port = int(os.environ.get("PORT", settings.port or 10000))
    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=port,
        log_level="info",
    )
    server = uvicorn.Server(config)
    await server.serve()


if __name__ == "__main__":
    asyncio.run(main())
