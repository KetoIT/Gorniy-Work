from typing import List, Optional, Dict, Tuple
import time

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext

from services import UserService, OrderService, ChatService
from states import ChatMode
from keyboards import get_back_to_menu_keyboard, get_main_menu_keyboard, get_chat_exit_inline_keyboard
from utils.chat_cleaner import delete_previous_bot_message, save_bot_message_id, add_to_chat_history, clear_chat_history

router = Router()

# Пользователи, которые сейчас "в чате" по конкретному заказу: (user_id, order_id) -> last_active_ts
_ACTIVE_CHAT_USERS: Dict[Tuple[int, int], float] = {}

# Последнее время, когда отправлялось уведомление о новом сообщении: (user_id, order_id) -> ts
_LAST_CHAT_NOTIFY: Dict[Tuple[int, int], float] = {}

_ACTIVE_TTL_SECONDS = 60.0  # после этого считаем, что пользователь "вышел" из чата
_NOTIFY_COOLDOWN_SECONDS = 60.0  # не чаще одного уведомления в минуту на пару (user, order)


def _format_order_brief(order) -> Tuple[str, str]:
    """
    Краткое описание заказа для уведомлений: (subject, price_text).
    """
    subject = f"{order.works_count} работ"

    price_text = "по договорённости"
    if getattr(order, "original_price_range", None):
        price_text = f"≈ {order.original_price_range} ₽"
    elif getattr(order, "original_price", None):
        price_text = f"от {order.original_price} ₽"
    elif getattr(order, "executor_price", None):
        price_text = f"{order.executor_price} ₽"

    return subject, price_text


@router.callback_query(F.data.startswith("open_chat_"))
async def open_chat(callback: CallbackQuery, state: FSMContext):
    """
    Открытие анонимного чата по заказу заказчиком или исполнителем.
    """
    await state.clear()
    order_id = int(callback.data.split("_")[2])
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    order = await OrderService.get_order_by_id(order_id)

    if not order or not user:
        await callback.answer("Заказ не найден.", show_alert=True)
        return

    # Проверяем, что пользователь — участник заказа
    if user.id not in (order.customer_id, order.executor_id):
        await callback.answer("У вас нет доступа к этому заказу.", show_alert=True)
        return

    # Чат доступен только в работе, при подтверждении или после оплаты
    if order.status not in ("in_progress", "ready_for_review"):
        await callback.answer("Чат доступен только для активных заказов.", show_alert=True)
        return
    
    # Проверяем, что у заказа есть исполнитель
    if not order.executor_id:
        await callback.answer("Исполнитель ещё не выбран, чат пока недоступен.", show_alert=True)
        return

    await state.set_state(ChatMode.active)
    await state.update_data(order_id=order_id)

    # Отмечаем пользователя как активного в чате по этому заказу
    _ACTIVE_CHAT_USERS[(user.id, order_id)] = time.time()

    # Удаляем предыдущее сообщение бота
    await delete_previous_bot_message(callback.bot, callback.message.chat.id, state)

    # Показываем историю чата
    recent_messages = await ChatService.get_recent_messages(order_id, limit=10)
    if recent_messages:
        history_msg = await callback.message.answer("📜 История чата:")
        await add_to_chat_history(history_msg.message_id, state)

        role_map = {
            order.customer_id: "Заказчик",
            order.executor_id: "Исполнитель",
        }

        for msg in recent_messages:
            sender_role = role_map.get(msg.from_user_id, "Участник")
            prefix = f"{sender_role}: "

            if msg.message_type == "text":
                text = f"{prefix}{msg.content}"
            elif msg.message_type == "photo":
                text = f"{prefix}[Фото]"
            elif msg.message_type == "document":
                text = f"{prefix}[Файл]"
            else:
                text = f"{prefix}[Сообщение]"

            sent_msg = await callback.message.answer(text)
            await add_to_chat_history(sent_msg.message_id, state)

    # Основное сообщение чата
    chat_msg = await callback.message.answer(
        f"💬 Чат по заказу #{order.unique_id}\n\n"
        f"Напишите сообщение (текст, фото или файл).\n"
        f"Для выхода нажмите кнопку ниже.",
        reply_markup=get_chat_exit_inline_keyboard(order_id),
    )
    await save_bot_message_id(chat_msg, state)

    await callback.answer()


@router.callback_query(ChatMode.active, F.data.startswith("exit_chat_"))
async def exit_chat_callback(callback: CallbackQuery, state: FSMContext):
    """
    Выход из режима чата через inline-кнопку.
    """
    data = await state.get_data()
    order_id = data.get("order_id")
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)

    if user and order_id:
        _ACTIVE_CHAT_USERS.pop((user.id, order_id), None)
        _LAST_CHAT_NOTIFY.pop((user.id, order_id), None)

    try:
        await clear_chat_history(callback.bot, callback.message.chat.id, state)
    except Exception:
        pass

    await state.clear()

    # Inline-меню не убирает reply-клавиатуру, поэтому снимаем её явно
    await callback.message.answer("👋 Вы вышли из чата.", reply_markup=ReplyKeyboardRemove())

    if user:
        menu_msg = await callback.message.answer(
            "Главное меню:",
            reply_markup=get_main_menu_keyboard(user.role),
        )
        await save_bot_message_id(menu_msg, state)

    await callback.answer()


# Совместимость: если у пользователя осталась старая reply-кнопка/текст, всё равно выходим.


@router.message(ChatMode.active, F.text == "🚪 Выйти из чата")
async def exit_chat_command(message: Message, state: FSMContext):
    """
    Выход из режима чата по кнопке с очисткой истории.
    """
    data = await state.get_data()
    order_id = data.get("order_id")
    user = await UserService.get_user_by_telegram_id(message.from_user.id)

    # Снимаем признак активности в чате
    if user and order_id:
        _ACTIVE_CHAT_USERS.pop((user.id, order_id), None)
        # Также удаляем из истории уведомлений
        _LAST_CHAT_NOTIFY.pop((user.id, order_id), None)

    # Очищаем историю сообщений бота в этом чате
    try:
        await clear_chat_history(message.bot, message.chat.id, state)
    except Exception:
        # Игнорируем ошибки при очистке истории
        pass

    await state.clear()

    await message.answer("👋 Вы вышли из чата.", reply_markup=ReplyKeyboardRemove())

    if user:
        menu_msg = await message.answer(
            "Главное меню:",
            reply_markup=get_main_menu_keyboard(user.role),
        )
        await save_bot_message_id(menu_msg, state)


@router.message(ChatMode.active)
async def chat_message(message: Message, state: FSMContext):
    """
    Обработка сообщений в режиме анонимного чата.

    Поддерживаются типы: текст, фото, документ.
    Сообщения сохраняются в БД и пересылаются второй стороне с префиксом роли.
    """
    from aiogram import Bot

    data = await state.get_data()
    order_id = data.get("order_id")
    if not order_id:
        await message.answer(
            "⚠️ Не удалось определить заказ для этого чата. Откройте чат снова из 'Мои заказы'.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        await state.clear()
        return

    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(message.from_user.id)

    if not order or not user:
        await message.answer(
            "⚠️ Заказ или пользователь не найдены. Попробуйте открыть чат заново.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        await state.clear()
        return

    # Разрешаем чат только между заказчиком и исполнителем
    if user.id not in (order.customer_id, order.executor_id):
        await message.answer(
            "⚠️ Вы не участвуете в этом заказе и не можете писать в этот чат.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        await state.clear()
        return

    # Отмечаем отправителя как активного в чате по этому заказу
    _ACTIVE_CHAT_USERS[(user.id, order_id)] = time.time()
    
    # Добавляем сообщение отправителя в историю для очистки при выходе
    await add_to_chat_history(message.message_id, state)

    # Определяем получателя
    if user.id == order.customer_id:
        recipient_id = order.executor_id
        sender_role = "Заказчик"
    else:
        recipient_id = order.customer_id
        sender_role = "Исполнитель"

    if not recipient_id:
        await message.answer(
            "⚠️ Исполнитель ещё не выбран, чат пока недоступен.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        await state.clear()
        return

    # Определяем тип сообщения и содержимое
    message_type: str
    content: str

    if message.photo:
        message_type = "photo"
        content = message.photo[-1].file_id
    elif message.document:
        message_type = "document"
        content = message.document.file_id
    else:
        # Текст по умолчанию
        text = (message.text or "").strip()
        if not text:
            await message.answer(
                "⚠️ Пожалуйста, отправьте текст, фото или файл.",
                reply_markup=get_chat_exit_inline_keyboard(order_id),
            )
            return
        if len(text) > 1000:
            await message.answer(
                "⚠️ Сообщение слишком длинное. Максимум 1000 символов.",
                reply_markup=get_chat_exit_inline_keyboard(order_id),
            )
            return
        message_type = "text"
        content = text

    # Сохраняем сообщение в БД
    await ChatService.save_message(
        order_id=order_id,
        from_user_id=user.id,
        to_user_id=recipient_id,
        message_type=message_type,
        content=content,
    )

    bot: Bot = message.bot
    recipient = await UserService.get_user_by_id(recipient_id)
    if not recipient:
        await message.answer(
            "⚠️ Получатель не найден.",
            reply_markup=get_chat_exit_inline_keyboard(order_id),
        )
        return

    # Проверяем, активен ли получатель в чате по этому заказу
    now = time.time()
    recipient_active_ts = _ACTIVE_CHAT_USERS.get((recipient.id, order_id))
    is_recipient_active = recipient_active_ts is not None and now - recipient_active_ts <= _ACTIVE_TTL_SECONDS

    if is_recipient_active:
        # Получатель сейчас в чате: отправляем сообщение напрямую с префиксом роли
        prefix = f"{sender_role}: "

        try:
            if message_type == "text":
                await bot.send_message(
                    recipient.telegram_id,
                    f"{prefix}{content}",
                )
            elif message_type == "photo":
                await bot.send_photo(
                    recipient.telegram_id,
                    content,
                    caption=prefix + (message.caption or "") if message.caption else None,
                )
            else:
                await bot.send_document(
                    recipient.telegram_id,
                    content,
                    caption=prefix + (message.caption or "") if message.caption else None,
                )
        except Exception as e:
            # Ошибка доставки не должна ломать чат для отправителя
            error_msg = "⚠️ Не удалось доставить сообщение получателю."
            # Логируем ошибку для отладки
            import logging
            logging.getLogger("chat").warning(f"Failed to deliver message: {e}")
            await message.answer(
                error_msg,
                reply_markup=get_chat_exit_inline_keyboard(order_id),
            )
            return
    else:
        # Получатель вышел из чата: не шлём само сообщение, только редкое уведомление с кнопкой
        last_notify_ts = _LAST_CHAT_NOTIFY.get((recipient.id, order_id))
        if last_notify_ts is None or now - last_notify_ts >= _NOTIFY_COOLDOWN_SECONDS:
            subject, price_text = _format_order_brief(order)

            if message_type == "text":
                preview = content[:80] + ("..." if len(content) > 80 else "")
            elif message_type == "photo":
                preview = (message.caption or "[фото]")
            else:
                preview = (message.caption or "[файл]")
            
            # Добавляем время последнего посещения отправителя
            sender_last_online = ""
            if getattr(user, "last_active", None):
                try:
                    from utils.helpers import humanize_time
                    sender_last_online = f"\n🕒 {sender_role} был в сети: {humanize_time(user.last_active)}"
                except Exception:
                    pass

            notify_text = (
                f"Вам написал {sender_role} по заказу #{order.unique_id} "
                f"({subject}, {price_text}):\n"
                f"{preview}"
                f"{sender_last_online}"
            )

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Открыть чат",
                            callback_data=f"open_chat_{order_id}",
                        )
                    ]
                ]
            )

            try:
                await bot.send_message(
                    recipient.telegram_id,
                    notify_text,
                    reply_markup=keyboard,
                )
                _LAST_CHAT_NOTIFY[(recipient.id, order_id)] = now
            except Exception:
                # Не мешаем основному сценарию, если уведомление не удалось доставить
                pass

    # Отправителю ничего дополнительно не пишем — он уже видит своё сообщение в чате Telegram.


