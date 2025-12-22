from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
import json

from services import UserService, OrderService
from states import OrderCreation
from keyboards import (
    get_main_menu_keyboard,
    get_skip_keyboard,
    get_order_confirm_keyboard,
    get_extras_keyboard,
    get_available_order_keyboard,
    get_back_to_menu_keyboard,
    get_estimated_price_keyboard
)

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
    
    estimated_price = data.get("estimated_price")
    if estimated_price:
        preview_text += f"💰 Примерная цена: {estimated_price} руб.\n"
    
    preview_text += "\nℹ️ Фотографии увидят только исполнители, которые возьмут заказ."
    
    order_id = await OrderService.create_order(
        customer_id=user.id,
        works_count=data["works_count"],
        deadline_days=data["deadline_days"],
        comment=data.get("comment"),
        method_files=method_files,
        estimated_price=estimated_price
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


@router.callback_query(F.data.startswith("price_range_"))
async def process_estimated_price(callback: CallbackQuery, state: FSMContext):
    price_range = callback.data.replace("price_range_", "")
    
    if price_range == "5000_plus":
        estimated_price = 5000
    else:
        parts = price_range.split("_")
        estimated_price = int(parts[1])
    
    await state.update_data(estimated_price=estimated_price)
    data = await state.get_data()
    await show_order_preview(callback, state, data, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("price_range_"))
async def process_estimated_price(callback: CallbackQuery, state: FSMContext):
    price_range = callback.data.replace("price_range_", "")
    
    if price_range == "5000_plus":
        estimated_price_text = "5000+"
    else:
        parts = price_range.split("_")
        estimated_price_text = f"{parts[0]}-{parts[1]}"
    
    await state.update_data(estimated_price=estimated_price_text)
    data = await state.get_data()
    await show_order_preview(callback, state, data, callback.from_user.id)
    await callback.answer()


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
    from aiogram import Bot
    import asyncio
    
    order_id = int(callback.data.split("_")[2])
    order = await OrderService.get_order_by_id(order_id)
    
    if not order:
        await callback.answer("Заказ не найден!", show_alert=True)
        return
    
    await OrderService.confirm_order(order_id)
    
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
    
    await callback.message.edit_text(
        f"✅ Заказ #{order.unique_id} подтвержден и отправлен в доску!\n\n"
        f"Все исполнители получили уведомление о новом заказе.",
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
        text += f"Срок: {order.deadline_days} дней\n\n"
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
