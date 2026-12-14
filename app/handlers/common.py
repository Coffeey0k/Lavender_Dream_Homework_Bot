from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User
from app.keyboards import student_menu
from app.config import settings

router = Router()

@router.message(CommandStart())
async def start(message: Message):
    async with SessionLocal() as session:
        user = await session.get(User, message.from_user.id)
        if not user:
            user = User(id=message.from_user.id)
            session.add(user)
        user.username = message.from_user.username
        user.full_name = message.from_user.full_name
        if message.from_user.id == settings.owner_id:
            user.is_admin = True
            user.is_evaluator = True
        await session.commit()
    await message.answer("🌷 Добро пожаловать в Lavender Dream!\nВыбери нужный раздел в меню ♡", reply_markup=student_menu())
