from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def student_menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📚 Актуальное ДЗ")],
        [KeyboardButton(text="🖼 Мои работы"), KeyboardButton(text="📩 Отправить ДЗ")],
    ], resize_keyboard=True)

def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить ДЗ", callback_data="hw:add"),
         InlineKeyboardButton(text="🗑 Удалить ДЗ", callback_data="hw:delete")],
        [InlineKeyboardButton(text="📂 Все работы к ДЗ", callback_data="works:list")],
        [InlineKeyboardButton(text="👤 Добавить администратора", callback_data="role:add_admin"),
         InlineKeyboardButton(text="🚫 Удалить администратора", callback_data="role:remove_admin")],
        [InlineKeyboardButton(text="🧑‍🏫 Добавить проверяющего", callback_data="role:add_evaluator"),
         InlineKeyboardButton(text="➖ Удалить проверяющего", callback_data="role:remove_evaluator")],
        [InlineKeyboardButton(text="📢 Рассылка в лайф-канал", callback_data="broadcast:start")],
    ])

def grade_actions(submission_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Проверить", callback_data=f"review:{submission_id}")]
    ])

def owner_grade_actions(grade_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Одобрить", callback_data=f"grade:approve:{grade_id}"),
         InlineKeyboardButton(text="↩️ Вернуть", callback_data=f"grade:return:{grade_id}")]
    ])

def broadcast_actions():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Опубликовать", callback_data="broadcast:publish"),
         InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast:cancel")]
    ])
