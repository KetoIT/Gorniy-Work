from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
import json
from datetime import datetime

from services import UserService, OrderService
from states import ExecutorPrice, UploadResult
from keyboards import (
    get_main_menu_keyboard,
    get_order_view_keyboard,
    get_price_setup_keyboard,
    get_skip_keyboard,
    get_executor_order_actions_keyboard,
    get_refusal_reasons_keyboard,
    get_back_to_menu_keyboard,
    get_available_order_keyboard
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
                "gost": "Оформление по ГОСТ"
            }
            extras_text = f" | {', '.join([extras_names.get(e, e) for e in extras])}"
        
        order_text = (
            f"Заказ #{order.unique_id}\n"
            f"Работ: {order.works_count} | Срок: {order.deadline_days} дней{extras_text}"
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
    
    if order.status != "pending":
        await callback.answer("Этот заказ уже недоступен!", show_alert=True)
        return
    
    await state.set_state(ExecutorPrice.price)
    await state.update_data(order_id=order_id)
    
    await callback.message.answer(
        f"💰 Укажите вашу цену за выполнение заказа #{order.unique_id}:\n\n"
        f"Работ: {order.works_count}\n"
        f"Срок: {order.deadline_days} дней",
        reply_markup=get_price_setup_keyboard(order_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("set_price_"))
async def set_price_start(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split("_")[2])
    await state.set_state(ExecutorPrice.price)
    await state.update_data(order_id=order_id)
    await callback.message.answer("💰 Введите цену в рублях:", reply_markup=get_back_to_menu_keyboard())
    await callback.answer()


@router.message(ExecutorPrice.price)
async def process_price(message: Message, state: FSMContext):
    try:
        price = int(message.text)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Пожалуйста, введите корректную цену (положительное число).", reply_markup=get_back_to_menu_keyboard())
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
        await callback.message.edit_text(
            "У вас пока нет заказов.",
            reply_markup=get_main_menu_keyboard(user.role)
        )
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
        
        text += "\n"
        buttons.append([
            InlineKeyboardButton(
                text=f"📋 {order.unique_id}",
                callback_data=f"manage_order_{order.id}"
            )
        ])
    
    buttons.append([
        InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    
    await callback.message.edit_text(text, reply_markup=keyboard)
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
