from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def get_role_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="👤 Заказчик"), KeyboardButton(text="⚙️ Исполнитель")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True, one_time_keyboard=True)


def get_main_menu_keyboard(role: str) -> ReplyKeyboardMarkup:
    if role == "customer":
        buttons = [
            [KeyboardButton(text="📝 Создать заказ"), KeyboardButton(text="📦 Мои заказы")],
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🔄 Сменить роль")],
        ]
    elif role == "executor":
        buttons = [
            [KeyboardButton(text="📋 Доступные заказы"), KeyboardButton(text="📦 Мои заказы")],
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🔄 Сменить роль")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="📦 Все заказы"), KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="🔄 Сменить роль")],
        ]
    
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_complexity_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="Базовая"), KeyboardButton(text="Сложная")],
        [KeyboardButton(text="Срочная")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_urgency_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="Обычная"), KeyboardButton(text="Срочная")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_confirm_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="✅ Подтвердить"), KeyboardButton(text="❌ Отменить")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_payment_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="💳 Оплатить")],
        [KeyboardButton(text="❌ Отменить заказ")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_order_actions_keyboard(status: str) -> ReplyKeyboardMarkup:
    if status == "completed":
        buttons = [
            [KeyboardButton(text="⭐ Оставить отзыв")],
            [KeyboardButton(text="⬅️ Назад")],
        ]
    elif status == "in_progress":
        buttons = [
            [KeyboardButton(text="❌ Отменить заказ")],
            [KeyboardButton(text="⬅️ Назад")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="⬅️ Назад")],
        ]
    
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_executor_actions_keyboard(has_draft: bool = False) -> ReplyKeyboardMarkup:
    if has_draft:
        buttons = [
            [KeyboardButton(text="📄 Загрузить финальную версию")],
            [KeyboardButton(text="⬅️ Назад")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="📝 Загрузить черновик")],
            [KeyboardButton(text="❌ Отменить заказ")],
            [KeyboardButton(text="⬅️ Назад")],
        ]
    
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_admin_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="📦 Все заказы"), KeyboardButton(text="📊 Статистика")],
        [KeyboardButton(text="⬅️ Назад")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_skip_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="⏭️ Пропустить")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


def get_chat_exit_keyboard() -> ReplyKeyboardMarkup:
    """
    Клавиатура для выхода из режима чата.
    """
    buttons = [
        [KeyboardButton(text="🚪 Выйти из чата")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)