import html
from datetime import datetime
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db import SessionLocal
from app.models import User, Submission, Grade, WorkVersion
from app.states import ReviewFlow
from app.keyboards import owner_grade_actions
from app.config import settings

router = Router()

async def can_evaluate(user_id: int) -> bool:
    if settings.is_owner(user_id):
        return True
    async with SessionLocal() as session:
        u = await session.get(User, user_id)
        return bool(u and u.is_evaluator)

@router.callback_query(F.data.startswith("review:"))
async def open_review(call: CallbackQuery, state: FSMContext):
    if not await can_evaluate(call.from_user.id):
        return await call.answer("Нет доступа", show_alert=True)
    sub_id = int(call.data.split(":")[1])
    async with SessionLocal() as session:
        sub = await session.scalar(select(Submission).options(
            selectinload(Submission.versions), selectinload(Submission.student),
            selectinload(Submission.homework)
        ).where(Submission.id == sub_id))
        if not sub or not sub.versions:
            return await call.answer("Работа не найдена", show_alert=True)
        version = sub.versions[-1]
        sub.status = "На проверке"
        student_name = sub.student.full_name
        student_username = sub.student.username
        homework_title = sub.homework.title
        await session.commit()
    await state.update_data(submission_id=sub_id, version_id=version.id)
    await state.set_state(ReviewFlow.score)
    await call.message.answer_photo(version.file_id, caption=f"Работа #{sub_id}\nЗадание: {homework_title}\nУченик: {student_name} (@{student_username or 'нет username'})\n\nВведи оценку от 1 до 10.")
    await call.answer()

@router.message(ReviewFlow.score)
async def score(message: Message, state: FSMContext):
    if not await can_evaluate(message.from_user.id):
        return
    try:
        value = int(message.text)
        if not 1 <= value <= 10:
            raise ValueError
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
        sub = await session.scalar(select(Submission).options(
            selectinload(Submission.student), selectinload(Submission.homework)
        ).where(Submission.id == data["submission_id"]))
        sub.status = "Ожидает одобрения владельца"
        await session.flush()
        grade_id = grade.id
        version = await session.get(WorkVersion, data["version_id"])
        student_name = sub.student.full_name
        student_username = sub.student.username
        homework_title = sub.homework.title
        evaluator = await session.get(User, message.from_user.id)
        evaluator_name = evaluator.full_name if evaluator else str(message.from_user.id)
        evaluator_username = evaluator.username if evaluator else None
        await session.commit()
    caption = (f"📝 Оценка ожидает одобрения владельца\nРабота #{data['submission_id']}\n"
               f"Задание: {homework_title}\nУченик: {student_name} (@{student_username or 'нет username'})\n"
               f"Проверяющий: {evaluator_name} (@{evaluator_username or 'нет username'})\n"
               f"Оценка: {data['score']}/10\nКомментарий: {note or '—'}")
    for owner_id in settings.owner_ids:
        try:
            await message.bot.send_photo(
                owner_id,
                version.file_id,
                caption=caption,
                reply_markup=owner_grade_actions(grade_id),
            )
        except Exception:
            # Continue notifying the remaining owners if one account is unreachable.
            continue
    await state.clear()
    await message.answer("Оценка отправлена владельцу на одобрение.")

@router.callback_query(F.data.startswith("grade:"))
async def owner_decision(call: CallbackQuery):
    if not settings.is_owner(call.from_user.id):
        return await call.answer("Только владелец может принять решение.", show_alert=True)
    _, action, grade_id_raw = call.data.split(":")
    grade_id = int(grade_id_raw)
    async with SessionLocal() as session:
        grade = await session.get(Grade, grade_id)
        if not grade or grade.status != "pending":
            return await call.answer("Эта оценка уже обработана.", show_alert=True)
        sub = await session.scalar(select(Submission).options(
            selectinload(Submission.student), selectinload(Submission.homework)
        ).where(Submission.id == grade.submission_id))
        evaluator = await session.get(User, grade.evaluator_id)
        version = await session.get(WorkVersion, grade.version_id)
        student_id = sub.student_id
        student_name = sub.student.full_name
        student_username = sub.student.username
        homework_title = sub.homework.title
        evaluator_name = evaluator.full_name if evaluator else str(grade.evaluator_id)
        evaluator_username = evaluator.username if evaluator else None
        score_value, comment_value = grade.score, grade.comment
        if action == "approve":
            grade.status = "approved"
            grade.approved_at = datetime.utcnow()
            sub.status = "Одобрено"
        elif action == "return":
            grade.status = "returned"
            sub.status = "Возвращено на исправление"
        else:
            return await call.answer("Неизвестное действие", show_alert=True)
        await session.commit()
    if action == "approve":
        public_text = (f"🌷 <b>Результат домашнего задания</b>\n"
                       f"Ученик: {html.escape(student_name)} (@{html.escape(student_username or 'нет username')})\n"
                       f"Задание: {html.escape(homework_title)}\nОценка: <b>{score_value}/10</b>\n"
                       f"Проверяющий: {html.escape(evaluator_name)} (@{html.escape(evaluator_username or 'нет username')})\n"
                       f"Комментарий: {html.escape(comment_value or '—')}\n\nLavender Dream ♡")
        await call.bot.send_photo(settings.life_channel_id, version.file_id, caption=public_text, parse_mode="HTML")
        await call.bot.send_message(student_id, f"🌷 Твоя работа одобрена!\nЗадание: {homework_title}\nОценка: {score_value}/10\n{comment_value or ''}")
        await call.message.edit_caption((call.message.caption or "") + "\n\n✅ Одобрено и опубликовано.", reply_markup=None)
    else:
        await call.bot.send_message(student_id, "↩️ Работа возвращена на исправление. Можешь отправить новую версию.")
        await call.message.edit_caption((call.message.caption or "") + "\n\n↩️ Возвращено на исправление.", reply_markup=None)
    await call.answer()
