from aiogram.fsm.state import State, StatesGroup

class HomeworkWizard(StatesGroup):
    title = State()
    description = State()
    tutorial = State()
    example = State()

class SubmissionFlow(StatesGroup):
    photo = State()

class ReviewFlow(StatesGroup):
    score = State()
    comment = State()

class RoleFlow(StatesGroup):
    user_id = State()

class BroadcastFlow(StatesGroup):
    text = State()
    media = State()
