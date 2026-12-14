import html
from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db import SessionLocal
from app.models import Homework, Submission, WorkVersion, Grade, User
from app.states import SubmissionFlow
from app.keyboards import grade_actions

router = Router()

@router.message(F.text == "📚 Актуальное ДЗ")
async def current_homework(message: Message):
    async with SessionLocal() as session:
        hw = await session.scalar(select(Homework).where(Homework.is_active.is_(True)).order_by(Homework.id.desc()))
        if not hw:
            return await message.answer("🌷 На данный момент актуальных домашних заданий нет! Ожидай нового задания от преподавателей ♡")
        text = f"📚 <b>{html.escape(hw.title)}</b>\n\n{html.escape(hw.description)}"
        if hw.tutorial:
            text += f"\n\n🎓 Материалы: {html.escape(hw.tutorial)}"
        await message.answer(text, parse_mode="HTML")
        if hw.example_file_id:
            await message.answer_photo(hw.example_file_id, caption="Пример работы")

@router.message(F.text == "🖼 Мои работы")
async def my_works(message: Message):
    async with SessionLocal() as session:
        works = (await session.scalars(select(Submission).options(selectinload(Submission.homework), selectinload(Submission.versions)).where(Submission.student_id == message.from_user.id).order_by(Submission.created_at.desc()))).all()
        if not works:
            return await message.answer("Пока у тебя нет отправленных работ 🌷")
        for work in works:
            grades = (await session.scalars(select(Grade).where(Grade.submission_id == work.id).order_by(Grade.created_at.desc()))).all()
            text = f"📚 <b>{html.escape(work.homework.title)}</b>\nРабота №{work.id}\nСтатус: <b>{html.escape(work.status)}</b>\nВерсий: {len(work.versions)}"
            if grades:
                text += "\n\nИстория оценок:"
                for g in grades:
                    text += f"\n• {g.score}/10 — {'одобрена' if g.status == 'approved' else 'ожидает решения' if g.status == 'pending' else 'возвращена'}"
                    if g.comment:
                        text += f"\n  Комментарий: {html.escape(g.comment)}"
            await message.answer(text, parse_mode="HTML")

@router.message(F.text == "📩 Отправить ДЗ")
async def begin_submission(message: Message, state: FSMContext):
    async with SessionLocal() as session:
        hw = await session.scalar(select(Homework).where(Homework.is_active.is_(True)))
        if not hw:
            return await message.answer("Сейчас нет активного домашнего задания.")
        existing = await session.scalar(select(Submission).where(Submission.homework_id == hw.id, Submission.student_id == message.from_user.id))
        if existing and existing.status != "Возвращено на исправление":
            return await message.answer("Ты уже отправил(а) работу по этому заданию. Повторная отправка станет доступна, если проверяющий вернёт её на исправление.")
        await state.update_data(homework_id=hw.id, submission_id=existing.id if existing else None)
    await state.set_state(SubmissionFlow.photo)
    await message.answer("📩 Отправь фотографию своей работы одним сообщением.")

@router.message(SubmissionFlow.photo, F.photo)
async def receive_submission(message: Message, state: FSMContext):
    data = await state.get_data()
    async with SessionLocal() as session:
        sub = await session.get(Submission, data["submission_id"]) if data.get("submission_id") else None
        if sub:
            sub.status = "Ожидает проверки"
        else:
            sub = Submission(homework_id=data["homework_id"], student_id=message.from_user.id)
            session.add(sub)
            await session.flush()
        session.add(WorkVersion(submission_id=sub.id, file_id=message.photo[-1].file_id))
        evaluators = (await session.scalars(select(User).where(User.is_evaluator.is_(True)))).all()
        evaluator_ids = [u.id for u in evaluators]
        sub_id = sub.id
        await session.commit()
    await state.clear()
    await message.answer(f"🌷 Работа №{sub_id} успешно отправлена! Статус: «Ожидает проверки».")
    for evaluator_id in evaluator_ids:
        try:
            await message.bot.send_message(evaluator_id, f"📩 Новая работа №{sub_id} ожидает проверки.", reply_markup=grade_actions(sub_id))
        except Exception:
            pass
