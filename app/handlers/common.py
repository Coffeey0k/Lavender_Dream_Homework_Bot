from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardRemove
from app.db import SessionLocal
from app.models import User
from app.keyboards import student_menu, admin_menu
from app.config import settings

router = Router()


@router.message(CommandStart())
async def start(message: Message):
    is_owner = message.from_user.id == settings.owner_id
    is_admin = False

    async with SessionLocal() as session:
        user = await session.get(User, message.from_user.id)
        if not user:
            user = User(id=message.from_user.id)
            session.add(user)

        user.username = message.from_user.username
        user.full_name = message.from_user.full_name

        if is_owner:
            user.is_admin = True
            user.is_evaluator = True

        is_admin = bool(user.is_admin)
        await session.commit()

    if is_owner or is_admin:
        role = "владелец" if is_owner else "администратор"
        await message.answer(
            f"🌷 Добро пожаловать в Lavender Dream!\n"
            f"Твоя роль: {role}.\nОткрой нужный раздел в панели управления ♡",
            reply_markup=ReplyKeyboardRemove(),
        )
        await message.answer("⚙️ Панель управления", reply_markup=admin_menu())
        return

    await message.answer(
        "🌷 Добро пожаловать в Lavender Dream!\nВыбери нужный раздел в меню ♡",
        reply_markup=student_menu(),
    )
