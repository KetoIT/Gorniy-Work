from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
import json
from datetime import datetime
from typing import Optional

from services import UserService, OrderService, BidService
from states import ExecutorPrice, UploadResult, BidForm
from keyboards import (
    get_main_menu_keyboard,
    get_order_view_keyboard,
    get_price_setup_keyboard,
    get_skip_keyboard,
    get_executor_order_actions_keyboard,
    get_refusal_reasons_keyboard,
    get_back_to_menu_keyboard,
    get_available_order_keyboard,
)

router = Router()


@router.callback_query(F.data == "menu_available_orders")
async def show_available_orders(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not user or user.role != "executor":
        await callback.answer("Эта функция доступна только для исполнителей.", show_alert=True)
        return
    
    orders = await OrderService.get_available_orders()
    
    if not orders:
        await callback.message.edit_text(
            "Нет доступных заказов.",
            reply_markup=get_main_menu_keyboard(user.role)
        )
        await callback.answer()
        return
    
    await callback.message.edit_text("📋 Доступные заказы:", reply_markup=get_main_menu_keyboard(user.role))
    
    for order in orders[:10]:
        extras = json.loads(order.extras) if order.extras else []
        extras_text = ""
        if extras:
            extras_names = {
                "stamp": "Заполнить штамп",
                "urgent": "Очень срочно",
                "check": "Дополнительная проверка",
                "gost": "Оформление по ГОСТ",
            }
            extras_text = f" | {', '.join([extras_names.get(e, e) for e in extras])}"
        
        # Отображение исходной цены/диапазона от заказчика
        price_text = ""
        if getattr(order, "original_price_range", None):
            price_text = f" | Цена: ≈ {order.original_price_range} ₽"
        elif getattr(order, "original_price", None):
            price_text = f" | Цена: от {order.original_price} ₽"
        else:
            price_text = " | Цена: по договорённости"

        order_text = (
            f"Заказ #{order.unique_id}\n"
            f"Работ: {order.works_count} | Срок: {order.deadline_days} дней"
            f"{extras_text}{price_text}"
        )
        
        await callback.message.answer(
            order_text,
            reply_markup=get_available_order_keyboard(order.id)
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("view_order_"))
async def view_order(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    
    if not order:
        await callback.answer("Заказ не найден!", show_alert=True)
        return
    
    method_files = json.loads(order.method_files) if order.method_files else []
    
    order_text = (
        f"📋 Заказ #{order.unique_id}\n\n"
        f"📝 Количество работ: {order.works_count}\n"
        f"⏰ Срок выполнения: {order.deadline_days} дней\n"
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
    
    order_text += f"\n🆔 ID: {order.unique_id}"
    
    await callback.message.answer(order_text)
    
    if method_files:
        await callback.message.answer("📎 Фотографии методичек:")
        for file_id in method_files:
            try:
                await callback.message.answer_photo(file_id)
            except:
                try:
                    await callback.message.answer_document(file_id)
                except:
                    pass
    
    await callback.message.answer(
        "Выберите действие:",
        reply_markup=get_order_view_keyboard(order_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("take_order_"))
async def take_order(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    
    if not order:
        await callback.answer("Заказ не найден!", show_alert=True)
        return
    
    # Прямое "взять заказ" больше не используется, так как включена система откликов.
    await callback.answer("Теперь нужно откликнуться на заказ через кнопку 'Откликнуться'.", show_alert=True)


@router.callback_query(F.data.startswith("set_price_"))
async def set_price_start(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    # Старая логика установки цены напрямую не используется при системе откликов.
    await callback.answer("Используйте форму отклика, чтобы предложить свою цену.", show_alert=True)


@router.callback_query(F.data.startswith("bid_start_"))
async def bid_start(callback: CallbackQuery, state: FSMContext):
    """
    Старт оформления отклика (BidForm) исполнителем.
    """
    await state.clear()
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)

    if not user or user.role != "executor":
        await callback.answer("Эта функция доступна только для исполнителей.", show_alert=True)
        return

    if not order or order.status != "pending":
        await callback.answer("Этот заказ уже недоступен.", show_alert=True)
        return

    # Защита от самозаказа: исполнитель не может откликаться на свой заказ
    if order.customer_id == user.id:
        await callback.answer("Нельзя откликаться на собственный заказ.", show_alert=True)
        return

    await state.set_state(BidForm.price)
    await state.update_data(order_id=order_id)

    text = (
        f"💬 Отклик на заказ #{order.unique_id}\n\n"
        f"📝 Работ: {order.works_count}\n"
        f"⏰ Срок: {order.deadline_days} дней\n\n"
        f"Введите вашу цену в рублях (100–15000):"
    )
    await callback.message.answer(text, reply_markup=get_back_to_menu_keyboard())
    await callback.answer()


@router.message(BidForm.price)
async def bid_price(message: Message, state: FSMContext):
    """
    Первый шаг отклика: цена исполнителя.
    """
    try:
        value_str = "".join(ch for ch in (message.text or "") if ch.isdigit())
        price = int(value_str)
        if price < 100 or price > 15000:
            raise ValueError
    except (TypeError, ValueError):
        await message.answer(
            "⚠️ Неверная цена.\n"
            "Введите число от 100 до 15000 ₽ без лишних символов.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    await state.update_data(proposed_price=price)
    await state.set_state(BidForm.deadline)
    await message.answer(
        "⏰ Укажите срок в свободной форме (например, \"3 дня\" или \"до 15.02.2026\").",
        reply_markup=get_back_to_menu_keyboard(),
    )


@router.message(BidForm.deadline)
async def bid_deadline(message: Message, state: FSMContext):
    """
    Второй шаг отклика: срок выполнения в человекочитаемом виде.
    """
    deadline_str = (message.text or "").strip()
    if not deadline_str or len(deadline_str) > 100:
        await message.answer(
            "⚠️ Срок должен быть указан и не длиннее 100 символов.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    await state.update_data(deadline_str=deadline_str)
    await state.set_state(BidForm.comment)
    await message.answer(
        "💬 Напишите комментарий к отклику (пожелания, детали, опыт и т.п., до 1000 символов).\n"
        "Если комментарий не нужен — отправьте тире \"-\".",
        reply_markup=get_back_to_menu_keyboard(),
    )


@router.message(BidForm.comment)
async def bid_comment(message: Message, state: FSMContext):
    """
    Третий шаг отклика: опциональный комментарий и создание отклика.
    """
    from aiogram import Bot

    raw_comment = (message.text or "").strip()
    comment: Optional[str]
    if raw_comment == "-" or not raw_comment:
        comment = None
    else:
        if len(raw_comment) > 1000:
            await message.answer(
                "⚠️ Комментарий слишком длинный. Максимум 1000 символов.",
                reply_markup=get_back_to_menu_keyboard(),
            )
            return
        comment = raw_comment

    data = await state.get_data()
    if "order_id" not in data or "proposed_price" not in data or "deadline_str" not in data:
        await message.answer(
            "⚠️ Ошибка состояния. Попробуйте откликнуться ещё раз.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        await state.clear()
        return

    order_id = data["order_id"]
    proposed_price = data["proposed_price"]
    deadline_str = data["deadline_str"]

    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(message.from_user.id)

    if not order or not user:
        await message.answer(
            "⚠️ Заказ или пользователь не найдены. Попробуйте ещё раз.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        await state.clear()
        return

    # Создаём отклик
    try:
        bid_id = await BidService.create_bid(
            order_id=order_id,
            executor_id=user.id,
            proposed_price=proposed_price,
            deadline_str=deadline_str,
            comment=comment,
        )
    except RuntimeError as e:
        if str(e) == "DAILY_BIDS_LIMIT_EXCEEDED":
            await message.answer(
                "⚠️ Вы достигли дневного лимита откликов.\n"
                "Попробуйте снова завтра.",
                reply_markup=get_back_to_menu_keyboard(),
            )
            await state.clear()
            return
        else:
            await message.answer(
                "⚠️ Не удалось создать отклик. Попробуйте ещё раз позже.",
                reply_markup=get_back_to_menu_keyboard(),
            )
            await state.clear()
            return

    # Уведомляем исполнителя
    await message.answer(
        f"✅ Ваш отклик на заказ #{order.unique_id} отправлен заказчику.\n\n"
        f"💰 Цена: {proposed_price} ₽\n"
        f"⏰ Срок: {deadline_str}\n"
        f"{'💬 Комментарий: ' + comment if comment else ''}",
        reply_markup=get_main_menu_keyboard(user.role),
    )

    # Уведомляем заказчика о новом отклике
    bot: Bot = message.bot
    customer = await UserService.get_user_by_id(order.customer_id)
    if customer:
        try:
            rating_text = f"{user.rating:.1f}" if user.rating is not None else "—"
            await bot.send_message(
                customer.telegram_id,
                f"📩 Новый отклик на заказ #{order.unique_id}\n\n"
                f"Исполнитель: {user.nickname} (рейтинг {rating_text})\n"
                f"💰 Цена: {proposed_price} ₽\n"
                f"⏰ Срок: {deadline_str}\n"
                f"{'💬 Комментарий: ' + comment if comment else ''}\n\n"
                f"Откройте заказ в 'Мои заказы' и нажмите 'Посмотреть отклики', чтобы выбрать исполнителя.",
                reply_markup=get_main_menu_keyboard("customer"),
            )
        except Exception:
            # Ошибки уведомления заказчика не должны ломать основной сценарий
            pass

    await state.clear()


@router.message(ExecutorPrice.price)
async def process_price(message: Message, state: FSMContext):
    """
    Обработка ввода цены исполнителем при отклике/взятии заказа.
    """
    try:
        value_str = "".join(ch for ch in (message.text or "") if ch.isdigit())
        price = int(value_str)
        if price < 100 or price > 15000:
            raise ValueError
    except (TypeError, ValueError):
        await message.answer(
            "⚠️ Неверная цена.\n"
            "Введите число от 100 до 15000 ₽ без лишних символов.",
            reply_markup=get_back_to_menu_keyboard(),
        )
        return
    
    await state.update_data(executor_price=price)
    await state.set_state(ExecutorPrice.price_comment)
    await message.answer(
        "💬 Напишите комментарий к цене (почему подняли или опустили, скидки и т.д.):\n"
        "Или нажмите 'Пропустить'",
        reply_markup=get_skip_keyboard()
    )




@router.message(ExecutorPrice.price_comment)
async def process_price_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    if "executor_price" not in data:
        await message.answer("⚠️ Сначала укажите цену.", reply_markup=get_back_to_menu_keyboard())
        return
    await process_price_confirmation(message, state, message.text, message.from_user.id)


async def process_price_confirmation(message_or_callback, state: FSMContext, price_comment: str, telegram_id: int):
    data = await state.get_data()
    if "order_id" not in data or "executor_price" not in data:
        if isinstance(message_or_callback, CallbackQuery):
            await message_or_callback.answer("⚠️ Ошибка. Попробуйте снова.", show_alert=True)
        else:
            await message_or_callback.answer("⚠️ Ошибка. Попробуйте снова.", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    order_id = data["order_id"]
    executor_price = data["executor_price"]
    user = await UserService.get_user_by_telegram_id(telegram_id)
    
    if not user:
        if isinstance(message_or_callback, CallbackQuery):
            await message_or_callback.answer("Ошибка: пользователь не найден. Используйте /start", show_alert=True)
        else:
            await message_or_callback.answer("Ошибка: пользователь не найден. Используйте /start", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    await OrderService.assign_executor(order_id, user.id, executor_price, price_comment)
    await UserService.increment_order_stats(user.id)
    
    order = await OrderService.get_order_by_id(order_id)
    
    deadline_text = "Не установлен"
    if order.deadline:
        if isinstance(order.deadline, str):
            from datetime import datetime
            try:
                deadline_dt = datetime.fromisoformat(order.deadline.replace('Z', '+00:00'))
                deadline_text = deadline_dt.strftime('%d.%m.%Y %H:%M')
            except:
                deadline_text = str(order.deadline)
        else:
            deadline_text = order.deadline.strftime('%d.%m.%Y %H:%M')
    
    response_text = (
        f"✅ Вы взяли заказ #{order.unique_id}!\n\n"
        f"💰 Ваша цена: {executor_price} руб.\n"
        f"⏰ Срок: {order.deadline_days} дней\n"
        f"📅 Дедлайн: {deadline_text}\n\n"
        f"⏱️ Отсчет времени начался!\n"
        f"Заказ появился в 'Мои заказы'"
    )
    
    if isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.answer(
            response_text,
            reply_markup=get_main_menu_keyboard(user.role)
        )
    else:
        await message_or_callback.answer(
            response_text,
            reply_markup=get_main_menu_keyboard(user.role)
        )
    await state.clear()


@router.callback_query(F.data.startswith("refuse_order_"))
async def refuse_order(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[2])
    await callback.message.answer(
        "❌ Выберите причину отказа:",
        reply_markup=get_refusal_reasons_keyboard(order_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("refuse_taken_order_"))
async def refuse_taken_order(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[3])
    await callback.message.answer(
        "❌ Выберите причину отказа от взятого заказа:",
        reply_markup=get_refusal_reasons_keyboard(order_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("refuse_reason_"))
async def process_refusal_reason(callback: CallbackQuery):
    parts = callback.data.split("_")
    order_id = int(parts[2])
    reason_key = parts[3]
    
    reason_names = {
        "time": "⏰ Не успеваю",
        "cant": "🚫 Не могу выполнить",
        "changed": "🔄 Передумал",
        "force": "⚠️ Форс-мажор"
    }
    
    reason_text = reason_names.get(reason_key, reason_key)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    order = await OrderService.get_order_by_id(order_id)
    
    if not order:
        await callback.answer("Заказ не найден!", show_alert=True)
        return
    
    if order.status == "in_progress" and order.executor_id == user.id:
        penalty = await UserService.decrease_rating_for_refusal(user.id, 0.5)
        await OrderService.refuse_order(order_id, user.id, reason_text)
        await callback.message.edit_text(
            f"❌ Вы отказались от заказа #{order.unique_id}\n\n"
            f"Причина: {reason_text}\n"
            f"📉 Рейтинг снижен на {penalty:.1f}\n\n"
            f"При успешном выполнении заказа рейтинг будет компенсирован.",
            reply_markup=get_main_menu_keyboard(user.role)
        )
    else:
        await callback.message.edit_text(
            f"❌ Вы отказались от заказа #{order.unique_id}\n\n"
            f"Причина: {reason_text}",
            reply_markup=get_main_menu_keyboard(user.role)
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("upload_result_"))
async def start_upload_result(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.executor_id != user.id:
        await callback.answer("Заказ не найден или вы не назначены исполнителем!", show_alert=True)
        return
    
    if order.status != "in_progress":
        await callback.answer("Этот заказ не в работе!", show_alert=True)
        return
    
    await state.set_state(UploadResult.result_file)
    await state.update_data(order_id=order_id)
    await callback.message.answer("📤 Загрузите результат выполнения заказа (фото или документ):", reply_markup=get_back_to_menu_keyboard())
    await callback.answer()


@router.message(UploadResult.result_file)
async def process_result_upload(message: Message, state: FSMContext):
    file_id = None
    
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document:
        file_id = message.document.file_id
    
    if not file_id:
        await message.answer("⚠️ Пожалуйста, отправьте файл.", reply_markup=get_back_to_menu_keyboard())
        return
    
    data = await state.get_data()
    order_id = data["order_id"]
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(message.from_user.id)
    
    await OrderService.upload_result(order_id, file_id)
    await UserService.increment_order_stats(user.id, completed=True)
    
    if order.refusal_reason:
        compensation = 0.5 * 2
        await UserService.compensate_rating_for_completion(user.id, compensation)
        await message.answer(
            f"✅ Заказ #{order.unique_id} завершен!\n\n"
            f"📈 Рейтинг компенсирован на {compensation:.1f} за успешное выполнение.\n"
            f"Ожидайте отзыва от заказчика.",
            reply_markup=get_main_menu_keyboard(user.role)
        )
    else:
        await message.answer(
            f"✅ Заказ #{order.unique_id} завершен!\n\n"
            f"Ожидайте отзыва от заказчика.",
            reply_markup=get_main_menu_keyboard(user.role)
        )
    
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
    
    from keyboards import get_order_detail_keyboard
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    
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
        
        if order.executor_price:
            text += f"💰 Цена: {order.executor_price} руб.\n"
        
        if order.deadline:
            deadline_text = "Не установлен"
            if isinstance(order.deadline, str):
                from datetime import datetime
                try:
                    deadline_dt = datetime.fromisoformat(order.deadline.replace('Z', '+00:00'))
                    deadline_text = deadline_dt.strftime('%d.%m.%Y %H:%M')
                except:
                    deadline_text = str(order.deadline)
            else:
                deadline_text = order.deadline.strftime('%d.%m.%Y %H:%M')
            text += f"📅 Дедлайн: {deadline_text}\n"
        
        # Показываем время последнего посещения заказчика для заказов в работе
        if order.status == "in_progress" and order.customer_id:
            customer = await UserService.get_user_by_id(order.customer_id)
            if customer and getattr(customer, "last_active", None):
                try:
                    from utils.helpers import humanize_time
                    last_online = humanize_time(customer.last_active)
                    text += f"🕒 Заказчик был в сети: {last_online}\n"
                except Exception:
                    pass
        
        text += "\n"

        row = [
            InlineKeyboardButton(
                text=f"📋 {order.unique_id}",
                callback_data=f"manage_order_{order.id}"
            )
        ]

        # Для заказов в работе добавляем быстрые действия: открыть чат и запросить отмену
        if order.status == "in_progress":
            row.append(
                InlineKeyboardButton(
                    text="💬 Чат",
                    callback_data=f"open_chat_{order.id}"
                )
            )
            row.append(
                InlineKeyboardButton(
                    text="❌ Отказаться",
                    callback_data=f"request_cancel_{order.id}"
                )
            )
        # Для заказов готовых к подтверждению также добавляем кнопку чата
        elif order.status == "ready_for_review":
            row.append(
                InlineKeyboardButton(
                    text="💬 Чат",
                    callback_data=f"open_chat_{order.id}"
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


@router.message(F.text.startswith("/manage_"))
async def manage_order(message: Message):
    try:
        order_id = int(message.text.split("_")[1])
    except (IndexError, ValueError):
        await message.answer("⚠️ Неверный формат команды.", reply_markup=get_back_to_menu_keyboard())
        return
    
    user = await UserService.get_user_by_telegram_id(message.from_user.id)
    order = await OrderService.get_order_by_id(order_id)
    
    if not order or order.executor_id != user.id:
        await message.answer("Заказ не найден или вы не назначены исполнителем.", reply_markup=get_back_to_menu_keyboard())
        return
    
    if order.status != "in_progress":
        await message.answer("Этот заказ не в работе.", reply_markup=get_back_to_menu_keyboard())
        return
    
    order_text = (
        f"📋 Управление заказом #{order.unique_id}\n\n"
        f"📝 Работ: {order.works_count}\n"
        f"⏰ Срок: {order.deadline_days} дней\n"
        f"💰 Цена: {order.executor_price} руб.\n"
        f"📅 Дедлайн: {order.deadline.strftime('%d.%m.%Y %H:%M') if order.deadline else 'Не установлен'}\n"
    )
    
    if order.price_comment:
        order_text += f"💬 Комментарий к цене: {order.price_comment}\n"
    
    await message.answer(
        order_text,
        reply_markup=get_executor_order_actions_keyboard(order_id)
    )
