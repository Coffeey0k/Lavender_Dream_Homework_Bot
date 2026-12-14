from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User, Homework, Submission
from app.states import HomeworkWizard
from app.keyboards import admin_menu
from app.config import settings

router = Router()

async def can_admin(user_id: int) -> bool:
    if user_id == settings.owner_id:
        return True
    async with SessionLocal() as session:
        user = await session.get(User, user_id)
        return bool(user and user.is_admin)

@router.message(F.text == "/admin")
async def admin_panel(message: Message):
    if await can_admin(message.from_user.id):
        await message.answer("⚙️ Панель управления", reply_markup=admin_menu())

@router.callback_query(F.data == "hw:add")
async def add_homework(call: CallbackQuery, state: FSMContext):
    if not await can_admin(call.from_user.id):
        return await call.answer("Нет доступа", show_alert=True)
    await state.set_state(HomeworkWizard.title)
    await call.message.answer("Введи название нового домашнего задания.")
    await call.answer()

@router.message(HomeworkWizard.title)
async def hw_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(HomeworkWizard.description)
    await message.answer("Отправь описание и условия задания.")

@router.message(HomeworkWizard.description)
async def hw_description(message: Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(HomeworkWizard.tutorial)
    await message.answer("Отправь ссылку на урок/материалы или напиши «нет».")

@router.message(HomeworkWizard.tutorial)
async def hw_tutorial(message: Message, state: FSMContext):
    await state.update_data(tutorial=None if message.text.lower() == "нет" else message.text)
    await state.set_state(HomeworkWizard.example)
    await message.answer("Пришли пример-фото или напиши «нет».")

@router.message(HomeworkWizard.example)
async def hw_example(message: Message, state: FSMContext):
    data = await state.get_data()
    photo_id = message.photo[-1].file_id if message.photo else None
    if not photo_id and (message.text or "").lower() != "нет":
        return await message.answer("Нужно прислать фото или написать «нет».")
    async with SessionLocal() as session:
        for old in (await session.scalars(select(Homework).where(Homework.is_active.is_(True)))).all():
            old.is_active = False
        session.add(Homework(title=data["title"], description=data["description"], tutorial=data.get("tutorial"), example_file_id=photo_id))
        await session.commit()
    await state.clear()
    await message.answer("✅ Домашнее задание опубликовано. Предыдущее задание перенесено в архив.")

@router.callback_query(F.data == "hw:delete")
async def delete_prompt(call: CallbackQuery):
    if not await can_admin(call.from_user.id):
        return await call.answer("Нет доступа", show_alert=True)
    async with SessionLocal() as session:
        hw = await session.scalar(select(Homework).where(Homework.is_active.is_(True)))
        if hw:
            hw.is_active = False
            await session.commit()
            await call.message.answer("🗑 Задание снято с публикации. История работ и оценок сохранена.")
        else:
            await call.message.answer("Активного задания нет.")
    await call.answer()

@router.callback_query(F.data == "works:list")
async def list_works(call: CallbackQuery):
    if not await can_admin(call.from_user.id):
        return await call.answer("Нет доступа", show_alert=True)
    async with SessionLocal() as session:
        rows = (await session.scalars(select(Submission).order_by(Submission.created_at.desc()).limit(30))).all()
        if not rows:
            text = "Работ пока нет."
        else:
            text = "\n".join(f"#{s.id} · ученик {s.student_id} · {s.status}" for s in rows)
    await call.message.answer(text)
    await call.answer()
