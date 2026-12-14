import asyncio
from aiogram import Bot, Dispatcher
from app.config import settings
from app.db import engine, Base, SessionLocal
from app.models import User
from app.handlers.all import router

async def main():
    bot = Bot(settings.bot_token)
    dp = Dispatcher()
    dp.include_router(router)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        owner = await session.get(User, settings.owner_id)
        if owner is None:
            owner = User(id=settings.owner_id, full_name="Владелец")
            session.add(owner)
        owner.is_admin = True
        owner.is_evaluator = True
        await session.commit()
    if settings.webhook_base_url:
        from fastapi import FastAPI, Request, Header, HTTPException
        import uvicorn
        from aiogram.types import Update
        app = FastAPI()
        secret = settings.webhook_secret
        @app.get("/health")
        async def health():
            return {"status": "ok"}
        @app.post(f"/webhook/{secret}")
        async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
            if secret and x_telegram_bot_api_secret_token != secret:
                raise HTTPException(status_code=403, detail="Invalid webhook secret")
            update = Update.model_validate(await request.json(), context={"bot": bot})
            await dp.feed_update(bot, update)
            return {"ok": True}
        await bot.set_webhook(f"{settings.webhook_base_url.rstrip('/')}/webhook/{secret}", secret_token=secret or None)
        config = uvicorn.Config(app, host="0.0.0.0", port=settings.port)
        await uvicorn.Server(config).serve()
    else:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
