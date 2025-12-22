from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from services import UserService, OrderService
from states import OrderProgress, OrderCompletion
from keyboards import (
    get_main_menu_keyboard,
    get_order_management_keyboard,
    get_order_detail_keyboard,
    get_back_to_menu_keyboard
)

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
        "cancellation_requested": "Запрос на отмену"
    }
    
    text = f"📋 Заказ #{order.unique_id}\n\n"
    text += f"Статус: {status_names.get(order.status, order.status)}\n"
    text += f"Работ: {order.works_count}\n"
    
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
    
    if order.status == "ready_for_review" and user.role == "customer":
        if order.completion_comment:
            text += f"\n💬 Комментарий: {order.completion_comment}\n"
        if order.completion_location:
            text += f"📍 Где передать: {order.completion_location}\n"
        if order.payment_details:
            text += f"💳 Реквизиты: {order.payment_details}\n"
    
    await callback.message.edit_text(
        text,
        reply_markup=get_order_management_keyboard(order_id, user.role, order.status)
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
        "💬 Напишите комментарий (где и кто передаст работы):",
        reply_markup=get_back_to_menu_keyboard()
    )
    await callback.answer()


@router.message(OrderCompletion.completion_comment)
async def process_completion_comment(message: Message, state: FSMContext):
    await state.update_data(completion_comment=message.text)
    await state.set_state(OrderCompletion.completion_location)
    await message.answer(
        "📍 Укажите где передать работы:",
        reply_markup=get_back_to_menu_keyboard()
    )


@router.message(OrderCompletion.completion_location)
async def process_completion_location(message: Message, state: FSMContext):
    await state.update_data(completion_location=message.text)
    await state.set_state(OrderCompletion.payment_details)
    await message.answer(
        "💳 Укажите номер карты или СБП для перевода:",
        reply_markup=get_back_to_menu_keyboard()
    )


@router.message(OrderCompletion.payment_details)
async def process_payment_details(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data["order_id"]
    order = await OrderService.get_order_by_id(order_id)
    user = await UserService.get_user_by_telegram_id(message.from_user.id)
    
    await OrderService.mark_ready_for_review(
        order_id,
        data["completion_comment"],
        data["completion_location"],
        message.text
    )
    
    customer = await UserService.get_user_by_id(order.customer_id)
    from aiogram import Bot
    bot: Bot = message.bot
    
    try:
        await bot.send_message(
            customer.telegram_id,
            f"✅ Заказ #{order.unique_id} готов!\n\n"
            f"💬 Комментарий: {data['completion_comment']}\n"
            f"📍 Где передать: {data['completion_location']}\n"
            f"💳 Реквизиты: {message.text}\n\n"
            f"Подтвердите завершение в 'Мои заказы'",
            reply_markup=get_main_menu_keyboard("customer")
        )
    except:
        pass
    
    await message.answer(
        f"✅ Заказ #{order.unique_id} отмечен как готов!\n\n"
        f"Заказчик получил уведомление и должен подтвердить завершение.",
        reply_markup=get_main_menu_keyboard(user.role)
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
    
    await OrderService.complete_order(order_id)
    await UserService.increment_order_stats(user.id, completed=True)
    
    if order.executor_id:
        executor = await UserService.get_user_by_id(order.executor_id)
        await UserService.increment_order_stats(executor.id, completed=True)
    
    await callback.message.edit_text(
        f"✅ Заказ #{order.unique_id} завершен!\n\n"
        f"Заказ удален из активных и отмечен как выполненный.",
        reply_markup=get_main_menu_keyboard(user.role)
    )
    await callback.answer()
    await state.clear()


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

