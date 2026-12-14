from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db import SessionLocal
from app.models import User, Homework, Submission
from app.states import HomeworkWizard, RoleFlow, BroadcastFlow
from app.keyboards import admin_menu, broadcast_actions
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
    if not await can_admin(message.from_user.id): return
    await state.update_data(title=message.text)
    await state.set_state(HomeworkWizard.description)
    await message.answer("Отправь описание и условия задания.")

@router.message(HomeworkWizard.description)
async def hw_description(message: Message, state: FSMContext):
    if not await can_admin(message.from_user.id): return
    await state.update_data(description=message.text)
    await state.set_state(HomeworkWizard.tutorial)
    await message.answer("Отправь ссылку на урок/материалы или напиши «нет».")

@router.message(HomeworkWizard.tutorial)
async def hw_tutorial(message: Message, state: FSMContext):
    if not await can_admin(message.from_user.id): return
    await state.update_data(tutorial=None if (message.text or "").lower() == "нет" else message.text)
    await state.set_state(HomeworkWizard.example)
    await message.answer("Пришли пример-фото или напиши «нет».")

@router.message(HomeworkWizard.example)
async def hw_example(message: Message, state: FSMContext):
    if not await can_admin(message.from_user.id): return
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
    if not await can_admin(call.from_user.id): return await call.answer("Нет доступа", show_alert=True)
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
    if not await can_admin(call.from_user.id): return await call.answer("Нет доступа", show_alert=True)
    from app.keyboards import grade_actions
    async with SessionLocal() as session:
        rows = (await session.scalars(select(Submission).options(
            selectinload(Submission.versions), selectinload(Submission.student),
            selectinload(Submission.homework)
        ).order_by(Submission.created_at.desc()).limit(30))).all()
        viewer = await session.get(User, call.from_user.id)
        can_review = call.from_user.id == settings.owner_id or bool(viewer and viewer.is_evaluator)
        for sub in rows:
            caption = (f"Работа #{sub.id} · {sub.homework.title}\n"
                       f"Ученик: {sub.student.full_name} (@{sub.student.username or 'нет username'})\n"
                       f"Статус: {sub.status}\nВерсий: {len(sub.versions)}")
            markup = grade_actions(sub.id) if can_review and sub.status in ("Ожидает проверки", "На проверке") else None
            if sub.versions:
                await call.message.answer_photo(sub.versions[-1].file_id, caption=caption, reply_markup=markup)
            else:
                await call.message.answer(caption, reply_markup=markup)
    if not rows: await call.message.answer("Работ пока нет.")
    await call.answer()

async def owner_only(user_id: int) -> bool:
    return user_id == settings.owner_id

@router.callback_query(F.data.startswith("role:"))
async def role_start(call: CallbackQuery, state: FSMContext):
    if not await owner_only(call.from_user.id):
        return await call.answer("Управлять ролями может только владелец.", show_alert=True)
    _, action = call.data.split(":")
    await state.update_data(role_action=action)
    await state.set_state(RoleFlow.user_id)
    await call.message.answer("Отправь Telegram ID или @username пользователя. Он должен хотя бы раз запустить бота.")
    await call.answer()

@router.message(RoleFlow.user_id)
async def role_apply(message: Message, state: FSMContext):
    if not await owner_only(message.from_user.id): return
    raw = (message.text or "").strip().lstrip("@")
    async with SessionLocal() as session:
        if raw.isdigit():
            user = await session.get(User, int(raw))
        else:
            user = await session.scalar(select(User).where(User.username == raw))
        if not user:
            return await message.answer("Пользователь не найден. Он должен открыть бота через /start; проверь ID или username.")
        data = await state.get_data()
        action = data["role_action"]
        field = "is_admin" if action.endswith("admin") else "is_evaluator"
        setattr(user, field, action.startswith("add_"))
        await session.commit()
        name = user.full_name or str(user.id)
    await state.clear()
    await message.answer(f"✅ Роль обновлена для {name}.")

@router.callback_query(F.data == "broadcast:start")
async def broadcast_start(call: CallbackQuery, state: FSMContext):
    if not await can_admin(call.from_user.id): return await call.answer("Нет доступа", show_alert=True)
    await state.set_state(BroadcastFlow.text)
    await call.message.answer("Напиши текст публикации для лайф-канала.")
    await call.answer()

@router.message(BroadcastFlow.text)
async def broadcast_text(message: Message, state: FSMContext):
    if not await can_admin(message.from_user.id): return
    await state.update_data(broadcast_text=message.text or message.caption or "")
    await state.set_state(BroadcastFlow.media)
    await message.answer("Пришли фото/видео к публикации или напиши «нет».")

@router.message(BroadcastFlow.media)
async def broadcast_media(message: Message, state: FSMContext):
    if not await can_admin(message.from_user.id): return
    media = None
    if message.photo: media = {"type": "photo", "file_id": message.photo[-1].file_id}
    elif message.video: media = {"type": "video", "file_id": message.video.file_id}
    elif (message.text or "").lower() != "нет":
        return await message.answer("Пришли фото, видео или напиши «нет».")
    await state.update_data(broadcast_media=media)
    data = await state.get_data()
    if media and media["type"] == "photo":
        await message.answer_photo(media["file_id"], caption=data["broadcast_text"], reply_markup=broadcast_actions())
    elif media:
        await message.answer_video(media["file_id"], caption=data["broadcast_text"], reply_markup=broadcast_actions())
    else:
        await message.answer(data["broadcast_text"], reply_markup=broadcast_actions())
    await state.set_state(None)

@router.callback_query(F.data == "broadcast:cancel")
async def broadcast_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.answer("Рассылка отменена.")
    await call.answer()

@router.callback_query(F.data == "broadcast:publish")
async def broadcast_publish(call: CallbackQuery, state: FSMContext):
    if not await can_admin(call.from_user.id): return await call.answer("Нет доступа", show_alert=True)
    data = await state.get_data()
    media = data.get("broadcast_media")
    text = data.get("broadcast_text", "")
    if media and media["type"] == "photo":
        await call.bot.send_photo(settings.life_channel_id, media["file_id"], caption=text)
    elif media:
        await call.bot.send_video(settings.life_channel_id, media["file_id"], caption=text)
    else:
        await call.bot.send_message(settings.life_channel_id, text)
    await state.clear()
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.answer("✅ Публикация отправлена в лайф-канал.")
    await call.answer()
