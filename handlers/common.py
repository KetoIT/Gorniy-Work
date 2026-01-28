from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from services import UserService
from states import OrderCreation, ExecutorPrice
from keyboards import (
    get_role_selection_keyboard,
    get_main_menu_keyboard,
    get_back_to_menu_keyboard,
    get_skip_keyboard,
)
from utils.helpers import humanize_time
from utils.chat_cleaner import delete_previous_bot_message, save_bot_message_id

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    
    await message.answer_sticker("CAACAgIAAxkBAAEQBxNpQwHQn0ZO7BEdF73o-8jhPINZAAMrDgACIJNgSMg_qhqrs3w-NgQ")
    
    welcome_msg = await message.answer(
        "👋 Добро пожаловать!\n\n"
        "Этот бот для горного колледжа.\n"
        "Здесь люди пишут практические работы за деньги.\n\n"
        "Выберите свою роль:",
        reply_markup=get_role_selection_keyboard()
    )
    await save_bot_message_id(welcome_msg, state)


@router.callback_query(F.data == "role_customer")
async def set_role_customer(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user:
        user_id = await UserService.create_user(callback.from_user.id, "customer")
        user = await UserService.get_user_by_id(user_id)
    else:
        await UserService.update_user_role(user.id, "customer")
        user = await UserService.get_user_by_id(user.id)
    
    role_names = {
        "customer": "Заказчик",
        "executor": "Исполнитель",
        "admin": "Администратор"
    }
    
    await callback.message.edit_text(
        f"✅ Вы выбрали роль: Заказчик\n\n"
        f"🆔 Ваш ID: {user.nickname}\n"
        f"⭐ Рейтинг: {user.rating:.2f}\n"
        f"📊 Заказов: {user.completed_orders}/{user.total_orders}",
        reply_markup=get_main_menu_keyboard("customer")
    )
    await callback.answer()


@router.callback_query(F.data == "role_executor")
async def set_role_executor(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user:
        user_id = await UserService.create_user(callback.from_user.id, "executor")
        user = await UserService.get_user_by_id(user_id)
    else:
        await UserService.update_user_role(user.id, "executor")
        user = await UserService.get_user_by_id(user.id)
    
    await callback.message.edit_text(
        f"✅ Вы выбрали роль: Исполнитель\n\n"
        f"🆔 Ваш ID: {user.nickname}\n"
        f"⭐ Рейтинг: {user.rating:.2f}\n"
        f"📊 Заказов: {user.completed_orders}/{user.total_orders}",
        reply_markup=get_main_menu_keyboard("executor")
    )
    await callback.answer()


@router.callback_query(F.data == "menu_change_role")
async def change_role(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "Выберите новую роль:",
        reply_markup=get_role_selection_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "menu_profile")
async def show_profile(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user:
        await callback.answer("Сначала выберите роль.", show_alert=True)
        return
    
    role_names = {
        "customer": "Заказчик",
        "executor": "Исполнитель",
        "admin": "Администратор"
    }
    
    last_online = "нет данных"
    if getattr(user, "last_active", None):
        try:
            last_online = humanize_time(user.last_active)
        except Exception:
            last_online = "нет данных"

    profile_text = (
        f"👤 Ваш профиль\n\n"
        f"🎭 Роль: {role_names.get(user.role, user.role)}\n"
        f"🆔 ID: {user.nickname}\n"
        f"⭐ Рейтинг: {user.rating:.2f}\n"
        f"📊 Всего заказов: {user.total_orders}\n"
        f"✅ Завершено: {user.completed_orders}\n"
        f"🕒 Был в сети: {last_online}"
    )

    # Показываем реквизиты только исполнителям
    if user.role == "executor":
        payment_info = await UserService.get_payment_info(user.id)
        if payment_info:
            if payment_info["payment_method"] == "sbp":
                profile_text += f"\n\n💳 Способ вывода: СБП"
                if payment_info["bank_name"]:
                    profile_text += f"\n🏦 Банк: {payment_info['bank_name']}"
            elif payment_info["payment_method"] == "card":
                profile_text += f"\n\n💳 Способ вывода: Карта"
                if payment_info["card_number"]:
                    profile_text += f"\n💳 Номер карты: {payment_info['card_number']}"
                if payment_info["bank_name"]:
                    profile_text += f"\n🏦 Банк: {payment_info['bank_name']}"
        else:
            profile_text += "\n\n💳 Реквизиты: не указаны"

    from keyboards.inline import get_profile_keyboard
    try:
        await callback.message.edit_text(
            profile_text,
            reply_markup=get_profile_keyboard(user.role)
        )
    except Exception:
        # Если сообщение не изменилось, просто отвечаем на callback
        await callback.answer()
        return
    
    await callback.answer()


@router.callback_query(F.data == "profile_edit_payment")
async def edit_payment_info(callback: CallbackQuery, state: FSMContext):
    """Обработчик кнопки редактирования реквизитов."""
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user or user.role != "executor":
        await callback.answer("Эта функция доступна только исполнителям.", show_alert=True)
        return
    
    # Показываем выбор способа вывода
    from keyboards.inline import get_payment_method_keyboard
    await callback.message.edit_text(
        "💳 Выберите способ вывода средств:",
        reply_markup=get_payment_method_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("payment_method_"))
async def select_payment_method(callback: CallbackQuery, state: FSMContext):
    """Обработка выбора способа вывода."""
    payment_method = callback.data.split("_")[2]  # sbp или card
    
    if payment_method == "sbp":
        await state.update_data(payment_method="sbp")
        await callback.message.edit_text(
            "🏦 Введите название банка для СБП:",
            reply_markup=get_back_to_menu_keyboard()
        )
        await state.set_state("edit_bank_name")
    elif payment_method == "card":
        await state.update_data(payment_method="card")
        await callback.message.edit_text(
            "💳 Введите номер карты (16 цифр):",
            reply_markup=get_back_to_menu_keyboard()
        )
        await state.set_state("edit_card_number")
    
    await callback.answer()


@router.message(F.state == "edit_bank_name")
async def process_bank_name(message: Message, state: FSMContext):
    """Обработка ввода названия банка."""
    bank_name = message.text.strip()
    
    if not bank_name:
        await message.answer(
            "⚠️ Название банка не может быть пустым.\nПопробуйте ещё раз:",
            reply_markup=get_back_to_menu_keyboard()
        )
        return
    
    data = await state.get_data()
    user = await UserService.get_user_by_telegram_id(message.from_user.id)
    
    if user:
        await UserService.update_payment_info(
            user.id, 
            payment_method=data["payment_method"], 
            bank_name=bank_name
        )
    
    await message.answer(
        f"✅ Реквизиты обновлены:\n"
        f"💳 Способ вывода: СБП\n"
        f"🏦 Банк: {bank_name}",
        reply_markup=get_main_menu_keyboard("executor")
    )
    await state.clear()


@router.message(F.state == "edit_card_number")
async def process_card_number(message: Message, state: FSMContext):
    """Обработка ввода номера карты."""
    user = await UserService.get_user_by_telegram_id(message.from_user.id)
    
    if not user or user.role != "executor":
        await message.answer("Эта функция доступна только исполнителям.")
        await state.clear()
        return
    
    card_text = message.text.strip().replace(" ", "").replace("-", "")
    
    if not card_text.isdigit() or len(card_text) != 16:
        await message.answer(
            "⚠️ Номер карты должен содержать 16 цифр.\n"
            "Попробуйте ещё раз:",
            reply_markup=get_back_to_menu_keyboard()
        )
        return
    
    # Форматируем номер карты для отображения
    formatted_card = f"{card_text[:4]} {card_text[4:8]} {card_text[8:12]} {card_text[12:]}"
    
    await state.update_data(card_number=formatted_card)
    
    # Запрашиваем название банка
    await message.answer(
        "🏦 Введите название банка, выпустившего карту:",
        reply_markup=get_back_to_menu_keyboard()
    )
    await state.set_state("edit_card_bank")


@router.message(F.state == "edit_card_bank")
async def process_card_bank(message: Message, state: FSMContext):
    """Обработка ввода банка для карты."""
    bank_name = message.text.strip()
    
    if not bank_name:
        await message.answer(
            "⚠️ Название банка не может быть пустым.\nПопробуйте ещё раз:",
            reply_markup=get_back_to_menu_keyboard()
        )
        return
    
    data = await state.get_data()
    user = await UserService.get_user_by_telegram_id(message.from_user.id)
    
    if user:
        await UserService.update_payment_info(
            user.id,
            payment_method=data["payment_method"],
            card_number=data.get("card_number"),
            bank_name=bank_name
        )
    
    await message.answer(
        f"✅ Реквизиты обновлены:\n"
        f"💳 Способ вывода: Карта\n"
        f"💳 Номер карты: {data.get('card_number')}\n"
        f"🏦 Банк: {bank_name}",
        reply_markup=get_main_menu_keyboard("executor")
    )
    await state.clear()


@router.callback_query(F.data == "skip_action")
async def skip_action_handler(callback: CallbackQuery, state: FSMContext):
    current_state = await state.get_state()
    
    if current_state == OrderCreation.comment:
        await state.update_data(comment=None)
        await state.set_state(OrderCreation.method_files)
        try:
            await callback.message.edit_text(
                "📎 Загрузите все фотографии методичек (откуда списывать работы).\n"
                "Можно отправить несколько фото подряд:",
                reply_markup=get_skip_keyboard()
            )
        except:
            await callback.message.answer(
                "📎 Загрузите все фотографии методичек (откуда списывать работы).\n"
                "Можно отправить несколько фото подряд:",
                reply_markup=get_skip_keyboard()
            )
        await callback.answer()
    elif current_state == OrderCreation.method_files:
        # Переход к вводу желаемой цены/диапазона вместо фиксированных кнопок
        await state.set_state(OrderCreation.price_input)
        prompt_text = (
            "💰 Сколько вы готовы заплатить за заказ?\n\n"
            "Можно ввести одно число (например, 800) или диапазон (например, 700-1200 или \"от 500 до 1200\").\n"
            "Минимальная цена: 100 ₽, максимальная: 15000 ₽.\n\n"
            "Если затрудняетесь, укажите примерный коридор — это только ориентир для исполнителей."
        )
        try:
            await callback.message.edit_text(
                prompt_text,
                reply_markup=get_back_to_menu_keyboard(),
            )
        except Exception:
            await callback.message.answer(
                prompt_text,
                reply_markup=get_back_to_menu_keyboard(),
            )
        await callback.answer()
    elif current_state == ExecutorPrice.price_comment:
        import handlers.executor as executor_module
        data = await state.get_data()
        if "executor_price" not in data:
            await callback.answer("⚠️ Сначала укажите цену.", show_alert=True)
            return
        await executor_module.process_price_confirmation(callback, state, None, callback.from_user.id)
        await callback.answer()
    else:
        await callback.answer("⚠️ Эта кнопка недоступна в текущем состоянии.", show_alert=True)


@router.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user:
        try:
            await callback.message.edit_text(
                "👋 Добро пожаловать!\n\n"
                "Этот бот для горного колледжа.\n"
                "Здесь люди пишут практические работы за деньги.\n\n"
                "Выберите свою роль:",
                reply_markup=get_role_selection_keyboard()
            )
        except:
            await callback.message.answer(
                "👋 Добро пожаловать!\n\n"
                "Этот бот для горного колледжа.\n"
                "Здесь люди пишут практические работы за деньги.\n\n"
                "Выберите свою роль:",
                reply_markup=get_role_selection_keyboard()
            )
    else:
        role_names = {
            "customer": "Заказчик",
            "executor": "Исполнитель",
            "admin": "Администратор"
        }
        try:
            await callback.message.edit_text(
                f"👋 Главное меню\n\n"
                f"🎭 Роль: {role_names.get(user.role, user.role)}\n"
                f"⭐ Рейтинг: {user.rating:.2f}\n"
                f"📊 Заказов: {user.completed_orders}/{user.total_orders}",
                reply_markup=get_main_menu_keyboard(user.role)
            )
        except:
            await callback.message.answer(
                f"👋 Главное меню\n\n"
                f"🎭 Роль: {role_names.get(user.role, user.role)}\n"
                f"⭐ Рейтинг: {user.rating:.2f}\n"
                f"📊 Заказов: {user.completed_orders}/{user.total_orders}",
                reply_markup=get_main_menu_keyboard(user.role)
            )
    await callback.answer()
