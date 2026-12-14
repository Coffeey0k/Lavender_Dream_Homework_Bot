from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db import SessionLocal
from app.models import User, Submission, WorkVersion, Grade
from app.states import ReviewFlow
from app.keyboards import owner_grade_actions
from app.config import settings

router = Router()

async def can_evaluate(user_id: int) -> bool:
    if user_id == settings.owner_id:
        return True
    async with SessionLocal() as session:
        u = await session.get(User, user_id)
        return bool(u and (u.is_admin or u.is_evaluator))

@router.callback_query(F.data.startswith("review:"))
async def open_review(call: CallbackQuery, state: FSMContext):
    if not await can_evaluate(call.from_user.id):
        return await call.answer("Нет доступа", show_alert=True)
    sub_id = int(call.data.split(":")[1])
    async with SessionLocal() as session:
        sub = await session.scalar(select(Submission).options(selectinload(Submission.versions), selectinload(Submission.student)).where(Submission.id == sub_id))
        if not sub or not sub.versions:
            return await call.answer("Работа не найдена", show_alert=True)
        version = sub.versions[-1]
        sub.status = "На проверке"
        student = sub.student
        await session.commit()
    await state.update_data(submission_id=sub_id, version_id=version.id)
    await state.set_state(ReviewFlow.score)
    await call.message.answer_photo(version.file_id, caption=f"Работа #{sub_id}\nУченик: {student.full_name} (@{student.username or 'нет username'})\n\nВведи оценку от 1 до 10.")
    await call.answer()

@router.message(ReviewFlow.score)
async def score(message: Message, state: FSMContext):
    if not await can_evaluate(message.from_user.id):
        return
    try:
        value = int(message.text)
        if not 1 <= value <= 10: raise ValueError
    except (ValueError, TypeError):
        return await message.answer("Оценка должна быть целым числом от 1 до 10.")
    await state.update_data(score=value)
    await state.set_state(ReviewFlow.comment)
    await message.answer("Напиши комментарий или отправь «нет».")

@router.message(ReviewFlow.comment)
async def comment(message: Message, state: FSMContext):
    if not await can_evaluate(message.from_user.id):
        return
    data = await state.get_data()
    note = None if (message.text or "").lower() == "нет" else message.text
    async with SessionLocal() as session:
        grade = Grade(submission_id=data["submission_id"], version_id=data["version_id"],
                      evaluator_id=message.from_user.id, score=data["score"], comment=note)
        session.add(grade)
        sub = await session.get(Submission, data["submission_id"])
        sub.status = "Ожидает одобрения владельца"
        await session.flush()
        grade_id = grade.id
        await session.commit()
    await message.bot.send_message(settings.owner_id, f"📝 Новая оценка на одобрение\nРабота #{data['submission_id']}\nОценка: {data['score']}/10\nКомментарий: {note or '—'}", reply_markup=owner_grade_actions(grade_id))
    await state.clear()
    await message.answer("Оценка отправлена владельцу на одобрение.")

@router.callback_query(F.data.startswith("grade:"))
async def owner_decision(call: CallbackQuery):
    if call.from_user.id != settings.owner_id:
        return await call.answer("Только владелец может принять решение.", show_alert=True)
    _, action, grade_id_raw = call.data.split(":")
    grade_id = int(grade_id_raw)
    async with SessionLocal() as session:
        grade = await session.get(Grade, grade_id)
        if not grade or grade.status != "pending":
            return await call.answer("Эта оценка уже обработана.", show_alert=True)
        sub = await session.get(Submission, grade.submission_id)
        student_id = sub.student_id
        if action == "approve":
            grade.status = "approved"
            sub.status = "Одобрено"
            score_value, comment_value = grade.score, grade.comment
        elif action == "return":
            grade.status = "returned"
            sub.status = "Возвращено на исправление"
            score_value, comment_value = grade.score, grade.comment
        else:
            return await call.answer("Неизвестное действие", show_alert=True)
        await session.commit()
    if action == "approve":
        await call.bot.send_message(settings.life_channel_id, f"🌷 Результат домашнего задания\nУченик: {student_id}\nОценка: {score_value}/10\nКомментарий: {comment_value or '—'}\n\nLavender Dream ♡")
        await call.bot.send_message(student_id, f"🌷 Твоя работа одобрена! Оценка: {score_value}/10\n{comment_value or ''}")
        await call.message.edit_text(call.message.text + "\n\n✅ Одобрено и опубликовано.")
    else:
        await call.bot.send_message(student_id, "↩️ Работа возвращена на исправление. Можешь отправить новую версию.")
        await call.message.edit_text(call.message.text + "\n\n↩️ Возвращено на исправление.")
    await call.answer()
