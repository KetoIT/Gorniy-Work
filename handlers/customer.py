from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
import json
from typing import Optional, Tuple

from services import UserService, OrderService, BidService
from states import OrderCreation
from keyboards import (
    get_main_menu_keyboard,
    get_skip_keyboard,
    get_order_confirm_keyboard,
    get_extras_keyboard,
    get_available_order_keyboard,
    get_back_to_menu_keyboard,
)
from utils.price_calculator import suggest_price_range

router = Router()


@router.callback_query(F.data == "menu_create_order")
async def start_order_creation(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user or user.role != "customer":
        await callback.answer("Эта функция доступна только для заказчиков.", show_alert=True)
        return
    
    await state.set_state(OrderCreation.works_count)
    await state.update_data(method_files=[])
    await callback.message.edit_text(
        "📝 Введите количество работ, которые нужно сделать:",
        reply_markup=get_back_to_menu_keyboard()
    )
    await callback.answer()


@router.message(OrderCreation.works_count)
async def process_works_count(message: Message, state: FSMContext):
    try:
        count = int(message.text)
        if count <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Пожалуйста, введите корректное число больше нуля.", reply_markup=get_back_to_menu_keyboard())
        return
    
    await state.update_data(works_count=count)
    await state.set_state(OrderCreation.deadline_days)
    await message.answer("⏰ Введите срок выполнения в днях:", reply_markup=get_back_to_menu_keyboard())


@router.message(OrderCreation.deadline_days)
async def process_deadline_days(message: Message, state: FSMContext):
    try:
        days = int(message.text)
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Пожалуйста, введите корректное количество дней.", reply_markup=get_back_to_menu_keyboard())
        return
    
    await state.update_data(deadline_days=days)
    await state.set_state(OrderCreation.comment)
    await message.answer(
        "💬 Введите комментарий для исполнителя (что-то индивидуальное, что нужно объяснить):",
        reply_markup=get_skip_keyboard()
    )




@router.message(OrderCreation.comment)
async def process_comment(message: Message, state: FSMContext):
    await state.update_data(comment=message.text)
    await state.set_state(OrderCreation.method_files)
    await message.answer(
        "📎 Загрузите все фотографии методичек (откуда списывать работы).\n"
        "Можно отправить несколько фото подряд:",
        reply_markup=get_skip_keyboard()
    )




@router.message(OrderCreation.method_files, F.photo)
async def process_method_file(message: Message, state: FSMContext):
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    method_files = data.get("method_files", [])
    method_files.append(file_id)
    await state.update_data(method_files=method_files)
    
    await message.answer(
        f"✅ Фото добавлено ({len(method_files)} шт.)\n"
        f"Отправьте ещё фото или нажмите 'Пропустить' для выбора цены:",
        reply_markup=get_skip_keyboard()
    )


@router.message(OrderCreation.method_files, F.document)
async def process_method_document(message: Message, state: FSMContext):
    file_id = message.document.file_id
    data = await state.get_data()
    method_files = data.get("method_files", [])
    method_files.append(file_id)
    await state.update_data(method_files=method_files)
    
    await message.answer(
        f"✅ Файл добавлен ({len(method_files)} шт.)\n"
        f"Отправьте ещё файлы или нажмите 'Пропустить' для выбора цены:",
        reply_markup=get_skip_keyboard()
    )


async def show_order_preview(message_or_callback, state: FSMContext, data: dict, telegram_id: int):
    user = await UserService.get_user_by_telegram_id(telegram_id)
    
    if not user:
        if isinstance(message_or_callback, CallbackQuery):
            await message_or_callback.answer("Ошибка: пользователь не найден. Используйте /start", show_alert=True)
        else:
            await message_or_callback.answer("Ошибка: пользователь не найден. Используйте /start", reply_markup=get_back_to_menu_keyboard())
        return
    
    preview_text = (
        f"📋 Ваш заказ:\n\n"
        f"📝 Количество работ: {data['works_count']}\n"
        f"⏰ Срок выполнения: {data['deadline_days']} дней\n"
    )
    
    if data.get("comment"):
        preview_text += f"💬 Комментарий: {data['comment']}\n"
    
    method_files = data.get("method_files", [])
    preview_text += f"📎 Фотографий методичек: {len(method_files)}\n"
    
    # Оригинальная цена/диапазон от заказчика
    original_price: Optional[int] = data.get("original_price")
    original_price_range: Optional[str] = data.get("original_price_range")

    if original_price is not None:
        preview_text += f"💰 Ваша цена: от {original_price} ₽\n"
    elif original_price_range:
        preview_text += f"💰 Ваш диапазон: ≈ {original_price_range} ₽\n"

    # Подсказка по ориентировочной цене (не обязательна к использованию)
    try:
        suggested_low, suggested_high = suggest_price_range(
            works_count=data["works_count"],
            deadline_days=data["deadline_days"],
        )
        preview_text += (
            f"\n📎 Ориентир по рынку: примерно {suggested_low}-{suggested_high} ₽ "
            f"(это только рекомендация, вы сами задаёте цену).\n"
        )
    except Exception:
        # Если что-то пойдет не так при подсчете, просто не показываем подсказку
        pass
    
    preview_text += "\nℹ️ Фотографии увидят только исполнители, которые возьмут заказ."
    
    order_id = await OrderService.create_order(
        customer_id=user.id,
        works_count=data["works_count"],
        deadline_days=data["deadline_days"],
        comment=data.get("comment"),
        method_files=method_files,
        estimated_price=None,
        original_price_range=original_price_range,
        original_price=original_price,
    )
    
    await state.update_data(order_id=order_id)
    await state.set_state(OrderCreation.confirm)
    
    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text(
            preview_text,
            reply_markup=get_order_confirm_keyboard(order_id)
        )
    else:
        await message_or_callback.answer(
            preview_text,
            reply_markup=get_order_confirm_keyboard(order_id)
        )


def _parse_price_input(text: str) -> Tuple[Optional[int], Optional[str]]:
    """
    Парсинг ввода цены от заказчика.

    Возвращает кортеж (original_price, original_price_range).
    - original_price: точная цена, если введено одно число.
    - original_price_range: строка диапазона, если введён коридор.
    """
    sanitized = text.lower().replace("руб", "").replace("₽", "").strip()

    # Попытка распарсить диапазон вида "от 500 до 1200" или "500-1200"
    if "до" in sanitized or "-" in sanitized:
        for sep in ["от", "до", "-", "—", " ", ","]:
            sanitized = sanitized.replace(sep, " ")
        parts = [p for p in sanitized.split() if p.isdigit()]
        if len(parts) >= 2:
            try:
                low = int(parts[0])
                high = int(parts[1])
                if low > high:
                    low, high = high, low
                if 100 <= low <= 15000 and 100 <= high <= 15000:
                    return None, f"{low}-{high}"
            except ValueError:
                pass

    # Попытка интерпретировать как одно число
    try:
        value_str = "".join(ch for ch in sanitized if ch.isdigit())
        if not value_str:
            return None, None
        value = int(value_str)
        if 100 <= value <= 15000:
            return value, None
    except ValueError:
        return None, None

    return None, None


@router.message(OrderCreation.price_input)
async def process_price_input(message: Message, state: FSMContext):
    """
    Обработка ввода желаемой цены или диапазона заказчиком.
    """
    try:
        original_price, original_price_range = _parse_price_input(message.text or "")

        if original_price is None and not original_price_range:
            await message.answer(
                "⚠️ Неверная цена.\n"
                "Введите число от 100 до 15000 ₽ или диапазон, например: 700-1200 или \"от 500 до 1200\".",
                reply_markup=get_back_to_menu_keyboard(),
            )
            return
    
        await state.update_data(
            original_price=original_price,
            original_price_range=original_price_range,
        )

        data = await state.get_data()
        await show_order_preview(message, state, data, message.from_user.id)
    except Exception:
        await message.answer(
            "⚠️ Произошла ошибка при обработке цены. Попробуйте ещё раз.",
            reply_markup=get_back_to_menu_keyboard(),
        )


@router.callback_query(F.data.startswith("order_extras_"))
async def show_extras(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    data = await state.get_data()
    selected_extras = data.get("selected_extras", [])
    
    await callback.message.edit_reply_markup(
        reply_markup=get_extras_keyboard(order_id, selected_extras)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("extra_toggle_"))
async def toggle_extra(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    order_id = int(parts[2])
    extra_key = parts[3]
    
    data = await state.get_data()
    selected_extras = data.get("selected_extras", [])
    
    if extra_key in selected_extras:
        selected_extras.remove(extra_key)
    else:
        selected_extras.append(extra_key)
    
    await state.update_data(selected_extras=selected_extras)
    
    await callback.message.edit_reply_markup(
        reply_markup=get_extras_keyboard(order_id, selected_extras)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("extras_done_"))
async def extras_done(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    data = await state.get_data()
    selected_extras = data.get("selected_extras", [])
    
    await OrderService.update_order_extras(order_id, selected_extras)
    
    await callback.message.edit_reply_markup(
        reply_markup=get_order_confirm_keyboard(order_id)
    )
    await callback.answer("Дополнительные услуги сохранены!")


@router.callback_query(F.data.startswith("order_confirm_"))
async def confirm_order(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)

    if not order:
        await callback.answer("Заказ не найден!", show_alert=True)
        return

    await OrderService.confirm_order(order_id)

    # Рассылка уведомлений исполнителям о новом заказе
    from aiogram import Bot
    import asyncio
    
    executors = await OrderService.get_all_executors()
    bot: Bot = callback.bot
    
    order_text = (
        f"📢 Новый заказ #{order.unique_id}\n\n"
        f"📝 Количество работ: {order.works_count}\n"
        f"⏰ Срок: {order.deadline_days} дней\n"
    )
    
    if order.comment:
        order_text += f"💬 Комментарий: {order.comment}\n"
    
    extras = json.loads(order.extras) if order.extras else []
    if extras:
        extras_names = {
            "stamp": "Заполнить штамп",
            "urgent": "Очень срочно",
            "check": "Дополнительная проверка",
            "gost": "Оформление по ГОСТ"
        }
        order_text += f"➕ Дополнительно: {', '.join([extras_names.get(e, e) for e in extras])}\n"
    
    order_text += f"\n🆔 ID заказа: {order.unique_id}\n(для споров и обжалований)"
    
    async def send_to_executor(executor_id: int):
        try:
            await bot.send_message(
                executor_id,
                order_text,
                reply_markup=get_available_order_keyboard(order_id)
            )
        except Exception:
            pass
    
    if executors:
        await asyncio.gather(*[send_to_executor(eid) for eid in executors], return_exceptions=True)

    # Показываем заказчику только комментарий (если есть)
    msg_parts = []
    if order.comment:
        msg_parts.append(f"💬 Комментарий: {order.comment}")

    await callback.message.edit_text(
        "\n".join(msg_parts) if msg_parts else "✅ Заказ подтверждён.",
        reply_markup=get_main_menu_keyboard("customer")
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("order_edit_"))
async def edit_order(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    await state.set_state(OrderCreation.works_count)
    await state.update_data(order_id=order_id, method_files=[])
    await callback.message.edit_text("📝 Введите новое количество работ:", reply_markup=get_back_to_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("order_delete_"))
async def delete_order(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    await OrderService.delete_order(order_id)
    await callback.message.edit_text("🗑️ Заказ удален.", reply_markup=get_main_menu_keyboard("customer"))
    await callback.answer()
    await state.clear()


@router.callback_query(F.data == "menu_my_orders")
async def show_my_orders(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user:
        await callback.answer("Сначала выберите роль.", show_alert=True)
        return
    
    orders = await OrderService.get_user_orders(user.id, user.role)
    
    if not orders:
        try:
            await callback.message.edit_text(
                "У вас пока нет заказов.",
                reply_markup=get_main_menu_keyboard(user.role)
            )
        except TelegramBadRequest as e:
            if "message is not modified" not in str(e).lower():
                raise
        await callback.answer()
        return
    
    status_names = {
        "draft": "Черновик",
        "pending": "Ожидает исполнителя",
        "in_progress": "В работе",
        "completed": "Завершен",
        "cancelled": "Отменен",
        "ready_for_review": "Готов к подтверждению",
        "cancellation_requested": "Запрос на отмену"
    }
    
    text = "📦 Ваши заказы:\n\n"
    buttons = []
    for order in orders:
        text += (
            f"Заказ #{order.unique_id}\n"
            f"Статус: {status_names.get(order.status, order.status)}\n"
            f"Работ: {order.works_count}\n"
        )
        if order.completed_works:
            text += f"Выполнено: {order.completed_works}/{order.works_count}\n"
        text += f"Срок: {order.deadline_days} дней\n"
        
        # Показываем время последнего посещения исполнителя для заказов в работе
        if order.status == "in_progress" and order.executor_id:
            executor = await UserService.get_user_by_id(order.executor_id)
            if executor and getattr(executor, "last_active", None):
                try:
                    from utils.helpers import humanize_time
                    last_online = humanize_time(executor.last_active)
                    text += f"🕒 Исполнитель был в сети: {last_online}\n"
                except Exception:
                    pass

        # Базовая кнопка управления заказом
        row = [
            InlineKeyboardButton(
                text=f"📋 {order.unique_id}",
                callback_data=f"manage_order_{order.id}"
            )
        ]

        # Если заказ ещё открыт (никто не выбран), даём возможность удалить его
        if order.status == "pending" and not order.executor_id:
            row.append(
                InlineKeyboardButton(
                    text="🗑 Удалить",
                    callback_data=f"delete_order_full_{order.id}"
                )
            )

        buttons.append(row)
    
    buttons.append([
        InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e).lower():
            raise
    await callback.answer()


@router.callback_query(F.data.startswith("delete_order_full_"))
async def delete_order_full(callback: CallbackQuery, state: FSMContext):
    """
    Подтверждение удаления открытого заказа заказчиком из меню 'Мои заказы'.
    """
    order_id = int(callback.data.split("_")[3])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)

    if not order or not user or order.customer_id != user.id:
        await callback.answer("Заказ не найден или у вас нет прав для его удаления.", show_alert=True)
        return

    if not (order.status == "pending" and not order.executor_id):
        await callback.answer("Этот заказ уже нельзя удалить (он в работе или завершён).", show_alert=True)
        return

    confirm_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Да, удалить",
                    callback_data=f"confirm_delete_order_{order_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Отмена",
                    callback_data="back_to_menu",
                ),
            ]
        ]
    )

    await callback.message.edit_text(
        f"❗ Точно удалить заказ #{order.unique_id}?\n\n"
        f"Все откликнувшиеся исполнители получат уведомление об удалении заказа.",
        reply_markup=confirm_keyboard,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_order_"))
async def confirm_delete_order(callback: CallbackQuery, state: FSMContext):
    """
    Полное удаление заказа: заказ + все отклики + уведомление исполнителям.
    """
    from aiogram import Bot

    order_id = int(callback.data.split("_")[3])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)

    if not order or not user or order.customer_id != user.id:
        await callback.answer("Заказ не найден или у вас нет прав для его удаления.", show_alert=True)
        return

    # Собираем всех исполнителей, которые откликались на заказ, до удаления откликов
    executors_telegram_ids = await BidService.get_executor_ids_for_order(order_id)

    # Удаляем отклики и сам заказ
    await BidService.delete_bids_for_order(order_id)
    await OrderService.delete_order(order_id)

    bot: Bot = callback.bot
    notify_text = f"⚠️ Заказ #{order.unique_id} был удалён создателем."

    for executor_telegram_id in executors_telegram_ids:
        try:
            await bot.send_message(executor_telegram_id, notify_text)
        except Exception:
            # Не останавливаем процесс из-за ошибок доставки
            pass

    await callback.message.edit_text(
        f"🗑 Заказ #{order.unique_id} и все отклики по нему удалены.",
        reply_markup=get_main_menu_keyboard("customer"),
    )
    await callback.answer()
    await state.clear()
