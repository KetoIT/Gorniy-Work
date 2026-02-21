from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from typing import List

from services import UserService, OrderService, BidService
from database.models import Bid
from states import OrderProgress, OrderCompletion
from keyboards import (
    get_order_management_keyboard,
    get_available_order_keyboard,
    get_main_menu_keyboard,
    get_review_keyboard,
    get_rating_keyboard,
    get_skip_keyboard,
    get_order_detail_keyboard,
    get_back_to_menu_keyboard,
)
from services.order_service import PAYMENT_STATUS_PAID
from services.paritypay_test import create_invoice_for_order

router = Router()


@router.callback_query(F.data.startswith("manage_order_"))
async def manage_order_detail(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    order_id = int(callback.data.split("_")[2])
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    order = await OrderService.get_order_by_id(order_id)
    
    if not order or (user.role == "customer" and order.customer_id != user.id) or (user.role == "executor" and order.executor_id != user.id):
        await callback.answer("Заказ не найден или у вас нет доступа.", show_alert=True)
        return
    
    status_names = {
        "draft": "Черновик",
        "pending": "Ожидает исполнителя",
        "in_progress": "В работе",
        "completed": "Завершен",
        "cancelled": "Отменен",
        "ready_for_review": "Готов к подтверждению",
        "cancellation_requested": "Запрос на отмену",
    }

    payment_status_names = {
        "pending": "Ожидает оплаты",
        "paid": "Оплачен",
        "refunded": "Возврат средств",
        None: "Не указан",
    }

    text = f"📋 Заказ #{order.unique_id}\n\n"
    text += f"Статус: {status_names.get(order.status, order.status)}\n"
    text += f"Работ: {order.works_count}\n"
    
    if order.completed_works:
        text += f"Выполнено: {order.completed_works}/{order.works_count}\n"
    
    if order.executor_price:
        text += f"💰 Цена исполнителя: {order.executor_price} руб.\n"

        # Для заказчика в статусе ready_for_review показываем сумму к оплате (с комиссией)
        if user.role == "customer" and order.status == "ready_for_review":
            pay_amount = getattr(order, "paritypay_invoice_amount", None)
            if pay_amount:
                text += f"💳 К оплате: {pay_amount} руб.\n"
    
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
    # Статус оплаты
    text += (
        f"💰 Статус оплаты: "
        f"{payment_status_names.get(getattr(order, 'payment_status', None), 'Неизвестно')}\n"
    )

    if order.status == "ready_for_review" and user.role == "customer":
        payment_status = getattr(order, "payment_status", None)
        
        # Показываем комментарий всегда
        if order.completion_comment:
            text += f"\n💬 Комментарий исполнителя: {order.completion_comment}\n"
        
        # Место и время показываем только после оплаты комиссии
        if payment_status == PAYMENT_STATUS_PAID:
            if order.completion_location:
                text += f"📍 Где забрать работы: {order.completion_location}\n"
            if order.payment_details:  # здесь хранится время передачи
                text += f"⏰ Время передачи: {order.payment_details}\n"
        else:
            text += f"\n💡 После оплаты комиссии вам будет доступна информация о месте и времени передачи работ.\n"

    await callback.message.edit_text(
        text,
        reply_markup=get_order_management_keyboard(
            order_id, user.role, order.status, getattr(order, "payment_status", None)
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("view_bids_"))
async def view_bids(callback: CallbackQuery, state: FSMContext):
    """
    Просмотр откликов на заказ заказчиком и выбор исполнителя.
    """
    await state.clear()
    order_id = int(callback.data.split("_")[2])
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    order = await OrderService.get_order_by_id(order_id)

    if not order or not user or order.customer_id != user.id:
        await callback.answer("Заказ не найден или у вас нет доступа.", show_alert=True)
        return

    bids: List[Bid] = await BidService.get_bids_for_order(order_id)
    if not bids:
        await callback.message.edit_text(
            "Пока нет откликов на этот заказ.",
            reply_markup=get_order_management_keyboard(
                order_id, user.role, order.status, getattr(order, "payment_status", None)
            ),
        )
        await callback.answer()
        return

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

    text_lines: List[str] = ["💬 Отклики на заказ #{uid}:".format(uid=order.unique_id), ""]
    buttons: List[List[InlineKeyboardButton]] = []

    for bid in bids[:10]:
        executor = await UserService.get_user_by_id(bid.executor_id)
        if not executor:
            continue

        rating_text = f"{executor.rating:.1f}" if executor.rating is not None else "—"
        
        # Форматируем время последнего посещения
        last_online = "нет данных"
        if getattr(executor, "last_active", None):
            try:
                from utils.helpers import humanize_time
                last_online = humanize_time(executor.last_active)
            except Exception:
                last_online = "нет данных"

        line = (
            f"Исполнитель: {executor.nickname} (рейтинг {rating_text})\n"
            f"💰 Цена: {bid.proposed_price} ₽\n"
            f"⏰ Срок: {bid.deadline_str}\n"
            f"🕒 Был в сети: {last_online}"
        )
        if bid.comment:
            preview_comment = bid.comment
            if len(preview_comment) > 120:
                preview_comment = preview_comment[:117] + "..."
            line += f"\n💬 {preview_comment}"
        line += "\n"
        text_lines.append(line)

        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"✅ Выбрать ({bid.proposed_price} ₽, {executor.nickname})",
                    callback_data=f"accept_bid_{bid.id}",
                )
            ]
        )

    buttons.append(
        [
            InlineKeyboardButton(
                text="⬅️ Назад к заказу", callback_data=f"manage_order_{order_id}"
            )
        ]
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback.message.edit_text("\n".join(text_lines), reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("accept_bid_"))
async def accept_bid(callback: CallbackQuery, state: FSMContext):
    """
    Подтверждение выбора отклика: назначаем исполнителя и уведомляем всех.
    """
    await state.clear()
    from aiogram import Bot

    bid_id = int(callback.data.split("_")[2])
    bid = await BidService.get_bid_by_id(bid_id)
    if not bid:
        await callback.answer("Отклик не найден.", show_alert=True)
        return

    order = await OrderService.get_order_by_id(bid.order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)

    if not order or not user or order.customer_id != user.id or order.status != "pending":
        await callback.answer("Заказ недоступен для выбора исполнителя.", show_alert=True)
        return

    # Отмечаем отклик как принятый и остальные как отклонённые
    order_id, accepted_executor_id, rejected_executor_ids = await BidService.accept_bid(bid_id)
    if not order_id or not accepted_executor_id:
        await callback.answer("Не удалось подтвердить отклик. Попробуйте ещё раз.", show_alert=True)
        return

    # Назначаем исполнителя по заказу и переводим заказ в работу (in_progress)
    await OrderService.assign_executor(order_id, accepted_executor_id, bid.proposed_price, bid.comment)

    bot: Bot = callback.bot

    # Уведомляем выбранного исполнителя
    accepted_executor = await UserService.get_user_by_id(accepted_executor_id)
    if accepted_executor:
        try:
            await bot.send_message(
                accepted_executor.telegram_id,
                f"✅ Ваш отклик на заказ #{order.unique_id} принят!\n\n"
                f"💰 Цена: {bid.proposed_price} ₽\n"
                f"⏰ Срок: {bid.deadline_str}\n"
                f"{'💬 Комментарий: ' + bid.comment if bid.comment else ''}\n\n"
                f"Заказ переведён в работу и появился в разделе 'Мои заказы'.",
                reply_markup=get_main_menu_keyboard("executor"),
            )
        except Exception:
            pass

    # Уведомляем остальных исполнителей, что их отклики не выбраны
    for executor_id in rejected_executor_ids:
        other_exec = await UserService.get_user_by_id(executor_id)
        if not other_exec:
            continue
        try:
            await bot.send_message(
                other_exec.telegram_id,
                f"⚠️ Ваш отклик на заказ #{order.unique_id} не был выбран.",
                reply_markup=get_main_menu_keyboard("executor"),
            )
        except Exception:
            pass

    await callback.message.edit_text(
        f"✅ Исполнитель по заказу #{order.unique_id} выбран.\n\n"
        f"Заказ переведён в работу. Исполнитель получил уведомление.",
        reply_markup=get_main_menu_keyboard(user.role),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("set_progress_"))
async def set_progress_start(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.executor_id != user.id or order.status != "in_progress":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return
    
    await state.set_state(OrderProgress.completed_works)
    await state.update_data(order_id=order_id)
    await callback.message.edit_text(
        f"📊 Укажите сколько работ выполнено из {order.works_count}:",
        reply_markup=get_back_to_menu_keyboard()
    )
    await callback.answer()


@router.message(OrderProgress.completed_works)
async def process_progress(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data["order_id"]
    order = await OrderService.get_order_by_id(order_id)
    
    try:
        completed = int(message.text)
        if completed < 0 or completed > order.works_count:
            await message.answer(f"⚠️ Введите число от 0 до {order.works_count}.", reply_markup=get_back_to_menu_keyboard())
            return
    except ValueError:
        await message.answer("⚠️ Введите корректное число.", reply_markup=get_back_to_menu_keyboard())
        return
    
    await OrderService.update_progress(order_id, completed)
    await message.answer(
        f"✅ Прогресс обновлен: {completed}/{order.works_count}",
        reply_markup=get_main_menu_keyboard("executor")
    )
    await state.clear()


@router.callback_query(F.data.startswith("complete_order_"))
async def complete_order_start(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.executor_id != user.id or order.status != "in_progress":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return
    
    await state.set_state(OrderCompletion.completion_comment)
    await state.update_data(order_id=order_id)
    await callback.message.edit_text(
        "💬 Напишите комментарий к выполненной работе:",
        reply_markup=get_back_to_menu_keyboard()
    )
    await callback.answer()


@router.message(OrderCompletion.completion_comment)
async def process_completion_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data.get("order_id")
    completion_comment = message.text.strip()
    
    if not order_id:
        await message.answer("Ошибка: заказ не найден.", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    if not completion_comment or len(completion_comment) > 500:
        await message.answer("⚠️ Комментарий обязателен и не должен превышать 500 символов.", reply_markup=get_back_to_menu_keyboard())
        return
    
    order = await OrderService.get_order_by_id(order_id)
    if not order:
        await message.answer("Ошибка: заказ не найден.", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    await state.update_data(completion_comment=completion_comment)
    await state.set_state(OrderCompletion.completion_location)
    await message.answer(
        "📍 Укажите место, где можно забрать работы (адрес или описание места):",
        reply_markup=get_back_to_menu_keyboard()
    )


@router.message(OrderCompletion.completion_location)
async def process_completion_location(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data.get("order_id")
    completion_location = message.text.strip()
    
    if not order_id:
        await message.answer("Ошибка: заказ не найден.", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    if not completion_location or len(completion_location) > 200:
        await message.answer("⚠️ Место обязательно и не должно превышать 200 символов.", reply_markup=get_back_to_menu_keyboard())
        return
    
    await state.update_data(completion_location=completion_location)
    await state.set_state(OrderCompletion.payment_details)
    await message.answer(
        "⏰ Укажите время, когда можно забрать работы (например, 'сегодня с 18:00 до 20:00' или 'завтра в 15:00'):",
        reply_markup=get_back_to_menu_keyboard()
    )


@router.message(OrderCompletion.payment_details)
async def process_completion_time(message: Message, state: FSMContext):
    """
    Обработка времени передачи работ. 
    Название состояния payment_details используется для совместимости с БД, но здесь хранится время.
    """
    data = await state.get_data()
    order_id = data.get("order_id")
    completion_comment = data.get("completion_comment")
    completion_location = data.get("completion_location")
    completion_time = message.text.strip()
    
    if not order_id or not completion_comment or not completion_location:
        await message.answer("Ошибка: данные не найдены. Начните заново.", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    if not completion_time or len(completion_time) > 200:
        await message.answer("⚠️ Время обязательно и не должно превышать 200 символов.", reply_markup=get_back_to_menu_keyboard())
        return
    
    order = await OrderService.get_order_by_id(order_id)
    if not order:
        await message.answer("Ошибка: заказ не найден.", reply_markup=get_back_to_menu_keyboard())
        await state.clear()
        return
    
    # Сохраняем все данные и отмечаем заказ готовым к проверке
    # payment_details используется для хранения времени передачи
    await OrderService.mark_ready_for_review(
        order_id, 
        completion_comment, 
        completion_location, 
        completion_time  # время хранится в payment_details
    )
    
    # Уведомляем заказчика
    customer = await UserService.get_user_by_id(order.customer_id)
    try:
        from aiogram import Bot
        bot: Bot = message.bot
        await bot.send_message(
            customer.telegram_id,
            f"✅ Исполнитель завершил работу по заказу #{order.unique_id}.\n\n"
            f"💬 Комментарий: {completion_comment}\n\n"
            f"Для получения информации о месте и времени передачи работ оплатите комиссию через 'Мои заказы'.",
            reply_markup=get_main_menu_keyboard("customer")
        )
    except Exception:
        pass
    
    await message.answer(
        f"✅ Заказ #{order.unique_id} отмечен как готов!\n\n"
        f"💬 Комментарий: {completion_comment}\n"
        f"📍 Место: {completion_location}\n"
        f"⏰ Время: {completion_time}\n\n"
        f"Заказчик получил уведомление. После оплаты комиссии ему будет доступна информация о месте и времени.",
        reply_markup=get_main_menu_keyboard("executor")
    )
    await state.clear()


@router.callback_query(F.data.startswith("confirm_completion_"))
async def confirm_completion(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.customer_id != user.id or order.status != "ready_for_review":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return

    # Требуем предварительную оплату заказа
    if getattr(order, "payment_status", None) != PAYMENT_STATUS_PAID:
        await callback.answer("Сначала оплатите заказ через кнопку 💳 Оплатить заказ.", show_alert=True)
        return

    await OrderService.complete_order(order_id)
    await UserService.increment_order_stats(user.id, completed=True)
    
    if order.executor_id:
        executor = await UserService.get_user_by_id(order.executor_id)
        await UserService.increment_order_stats(executor.id, completed=True)
    
    # Предлагаем оставить отзыв после успешного завершения
    from keyboards.inline import get_review_keyboard
    await callback.message.edit_text(
        f"✅ Заказ #{order.unique_id} завершен!\n\n"
        f"Заказ удален из активных и отмечен как выполненный.\n\n"
        f"Хотите оставить отзыв об исполнителе?",
        reply_markup=get_review_keyboard(order_id, order.executor_id)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("pay_order_"))
async def pay_order(callback: CallbackQuery, state: FSMContext):
    """
    Реальный сценарий оплаты заказа через Paritypay:
    - создаёт инвойс через API (или переиспользует существующий NEW),
    - отправляет заказчику ссылку на оплату,
    - статус оплаты подтянется фоновым watcher-ом (PAID/EXPIRED).
    """
    await state.clear()
    order_id = int(callback.data.split("_")[2])
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    order = await OrderService.get_order_by_id(order_id)

    if not order or not user or order.customer_id != user.id:
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return

    if order.status != "ready_for_review":
        await callback.answer("Оплатить можно только заказ, готовый к подтверждению.", show_alert=True)
        return

    if getattr(order, "payment_status", None) == PAYMENT_STATUS_PAID:
        await callback.answer("Заказ уже отмечен как оплаченный.", show_alert=True)
        return

    if not order.executor_price:
        await callback.answer("Для заказа не указана цена исполнителя.", show_alert=True)
        return

    try:
        payment_url, amount, _invoice_id = await create_invoice_for_order(order_id)
    except Exception as e:
        code = str(e) or e.__class__.__name__
        if code == "PARITYPAY_NOT_CONFIGURED":
            await callback.answer(
                "Paritypay не настроен: проверьте PARITYPAY_API_KEY и PARITYPAY_MERCHANT_ID в .env",
                show_alert=True,
            )
            return
        await callback.answer(
            f"Не удалось создать счёт: {code}. Подробности в paritypay.log",
            show_alert=True,
        )
        return

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

    base_kb = get_order_management_keyboard(
        order_id, "customer", order.status, getattr(order, "payment_status", None)
    )
    payment_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Перейти к оплате", url=payment_url)],
            *base_kb.inline_keyboard,
        ]
    )

    await callback.message.edit_text(
        f"💳 Оплата комиссии по заказу #{order.unique_id}\n\n"
        f"💰 Сумма к оплате (комиссия): {amount} руб.\n"
        f"💵 Цена исполнителя: {order.executor_price} руб.\n\n"
        f"После оплаты комиссии вам будет доступна информация о месте и времени передачи работ.\n\n"
        f"Нажмите кнопку ниже, чтобы открыть страницу оплаты.",
        reply_markup=payment_kb,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("reject_completion_"))
async def reject_completion(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.customer_id != user.id:
        await callback.answer("Заказ не найден.", show_alert=True)
        return
    
    await OrderService.update_order_status(order_id, "in_progress")
    
    if order.executor_id:
        executor = await UserService.get_user_by_id(order.executor_id)
        from aiogram import Bot
        bot: Bot = callback.bot
        try:
            await bot.send_message(
                executor.telegram_id,
                f"⚠️ Заказчик отклонил завершение заказа #{order.unique_id}.\n"
                f"Заказ вернулся в работу.",
                reply_markup=get_main_menu_keyboard("executor")
            )
        except:
            pass
    
    await callback.message.edit_text(
        f"❌ Завершение заказа #{order.unique_id} отклонено.\n"
        f"Заказ вернулся в работу.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("request_cancel_"))
async def request_cancel(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.executor_id != user.id or order.status != "in_progress":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return
    
    await OrderService.request_cancellation(order_id, user.id)
    
    customer = await UserService.get_user_by_id(order.customer_id)
    from aiogram import Bot
    bot: Bot = callback.bot
    
    try:
        await bot.send_message(
            customer.telegram_id,
            f"⚠️ Исполнитель запросил отмену заказа #{order.unique_id}.\n\n"
            f"Подтвердите или отклоните отмену в 'Мои заказы'",
            reply_markup=get_main_menu_keyboard("customer")
        )
    except:
        pass
    
    await callback.message.edit_text(
        f"⚠️ Запрос на отмену заказа #{order.unique_id} отправлен заказчику.\n"
        f"Ожидайте подтверждения.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("customer_request_cancel_"))
async def customer_request_cancel(callback: CallbackQuery, state: FSMContext):
    """
    Инициатива отмены заказа от заказчика (для заказов в работе).
    """
    await state.clear()
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)

    if not order or not user or order.customer_id != user.id or order.status != "in_progress":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return

    if not order.executor_id:
        await callback.answer("У заказа ещё нет исполнителя.", show_alert=True)
        return

    # Переводим заказ в статус "запрос на отмену" и уведомляем исполнителя
    await OrderService.request_cancellation(order_id, user.id)

    executor = await UserService.get_user_by_id(order.executor_id)
    from aiogram import Bot
    bot: Bot = callback.bot

    try:
        await bot.send_message(
            executor.telegram_id,
            f"⚠️ Заказчик хочет отменить заказ #{order.unique_id}.\n\n"
            f"Подтвердите или отклоните отмену в разделе 'Мои заказы'.",
            reply_markup=get_main_menu_keyboard("executor"),
        )
    except Exception:
        pass

    await callback.message.edit_text(
        f"⚠️ Запрос на отмену заказа #{order.unique_id} отправлен исполнителю.\n"
        f"Ожидайте решения.",
        reply_markup=get_main_menu_keyboard(user.role),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cancel_order_"))
async def cancel_order_simple(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.executor_id != user.id or order.status != "pending":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return
    
    await OrderService.update_order_status(order_id, "pending")
    await OrderService.refuse_order(order_id, user.id, "Отменен исполнителем")
    
    await callback.message.edit_text(
        f"❌ Заказ #{order.unique_id} отменен.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("confirm_cancel_"))
async def confirm_cancel(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.customer_id != user.id or order.status != "cancellation_requested":
        await callback.answer("Заказ не найден или недоступен.", show_alert=True)
        return
    
    await OrderService.update_order_status(order_id, "cancelled")
    
    if order.executor_id:
        executor = await UserService.get_user_by_id(order.executor_id)
        from aiogram import Bot
        bot: Bot = callback.bot
        try:
            await bot.send_message(
                executor.telegram_id,
                f"✅ Заказчик подтвердил отмену заказа #{order.unique_id}.",
                reply_markup=get_main_menu_keyboard("executor")
            )
        except:
            pass
    
    await callback.message.edit_text(
        f"✅ Отмена заказа #{order.unique_id} подтверждена.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("reject_cancel_"))
async def reject_cancel(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order or order.customer_id != user.id:
        await callback.answer("Заказ не найден.", show_alert=True)
        return
    
    await OrderService.update_order_status(order_id, "in_progress")
    
    if order.executor_id:
        executor = await UserService.get_user_by_id(order.executor_id)
        from aiogram import Bot
        bot: Bot = callback.bot
        try:
            await bot.send_message(
                executor.telegram_id,
                f"❌ Заказчик отклонил отмену заказа #{order.unique_id}.\n\n"
                f"Заказ продолжает выполняться. Можете написать отзыв исполнителю.",
                reply_markup=get_main_menu_keyboard("executor")
            )
        except:
            pass
    
    await callback.message.edit_text(
        f"❌ Отмена заказа #{order.unique_id} отклонена.\n"
        f"Заказ продолжает выполняться.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("review_order_"))
async def start_review(callback: CallbackQuery, state: FSMContext):
    """Начать процесс оставления отзыва."""
    parts = callback.data.split("_")
    order_id = int(parts[2])
    executor_id = int(parts[3])
    
    await state.update_data(order_id=order_id, executor_id=executor_id)
    await callback.message.edit_text(
        "⭐ Оцените работу исполнителя от 1 до 10:",
        reply_markup=get_rating_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("rating_"))
async def select_rating(callback: CallbackQuery, state: FSMContext):
    """Выбор оценки отзыва и сразу сохранение."""
    rating = int(callback.data.split("_")[1])
    data = await state.get_data()
    
    order_id = data.get("order_id")
    executor_id = data.get("executor_id")
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    if not order_id or not executor_id or not user:
        await callback.answer("Ошибка: данные не найдены.", show_alert=True)
        await state.clear()
        return
    
    # Сохраняем отзыв без текста
    from services import ReviewService
    await ReviewService.create_review(
        order_id=order_id,
        customer_id=user.id,
        executor_id=executor_id,
        rating=rating,
        comment=""
    )
    
    # Обновляем рейтинг исполнителя
    await UserService.update_user_rating(executor_id)
    
    await callback.message.edit_text(
        f"✅ Спасибо за ваш отзыв!\n\n"
        f"Оценка: {rating}/10\n\n"
        f"Ваш отзыв поможет другим пользователям.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


@router.callback_query(F.data.startswith("skip_review_"))
async def skip_review(callback: CallbackQuery, state: FSMContext):
    """Пропустить оставление отзыва."""
    order_id = int(callback.data.split("_")[2])
    user = await UserService.get_user_by_telegram_id(callback.from_user.id)
    
    await callback.message.edit_text(
        f"✅ Заказ #{order_id} завершён.\n\n"
        f"Вы можете оставить отзыв позже в разделе 'Мои заказы'.",
        reply_markup=get_main_menu_keyboard(user.role if user else "customer")
    )
    await callback.answer()
    await state.clear()

