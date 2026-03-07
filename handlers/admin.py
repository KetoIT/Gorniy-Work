from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.fsm.context import FSMContext
import aiosqlite
from pathlib import Path

from services import UserService, OrderService
from keyboards import get_main_menu_keyboard, get_back_to_menu_keyboard
from config import ADMIN_IDS, DATABASE_PATH
from states import AdminBroadcast

router = Router()


async def is_admin(telegram_id: int) -> bool:
    return telegram_id in ADMIN_IDS


@router.message(Command("admin"))
async def admin_panel(message: Message):
    if not await is_admin(message.from_user.id):
        await message.answer("У вас нет прав администратора.")
        return
    
    await message.answer(
        "🔧 Панель администратора",
        reply_markup=get_main_menu_keyboard("admin")
    )


@router.callback_query(F.data == "admin_menu")
async def admin_menu_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    await callback.message.edit_text(
        "🔧 Панель администратора",
        reply_markup=get_main_menu_keyboard("admin"),
    )
    await callback.answer()


def _admin_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ В админ-меню", callback_data="admin_menu")],
        ]
    )


@router.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    await state.set_state(AdminBroadcast.waiting_message)
    await callback.message.edit_text(
        "📢 Рассылка\n\n"
        "Отправьте сообщение, которое нужно разослать всем пользователям (текст/фото/файл).\n"
        "Чтобы выйти — нажмите кнопку ниже.",
        reply_markup=_admin_back_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "admin_download_db")
async def admin_download_db(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    db_path = Path(DATABASE_PATH)
    if not db_path.exists():
        await callback.answer("Файл БД не найден.", show_alert=True)
        return

    await callback.message.answer_document(
        FSInputFile(str(db_path), filename=db_path.name),
        caption="💾 База данных",
        reply_markup=_admin_back_keyboard(),
    )
    await callback.answer()


@router.message(AdminBroadcast.waiting_message)
async def admin_broadcast_process(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("У вас нет прав администратора.")
        await state.clear()
        return

    telegram_ids = await UserService.get_all_telegram_ids()
    if not telegram_ids:
        await state.clear()
        await message.answer("Пользователей пока нет.", reply_markup=get_main_menu_keyboard("admin"))
        return

    sent = 0
    failed = 0

    for chat_id in telegram_ids:
        if chat_id == message.from_user.id:
            continue
        try:
            await message.bot.copy_message(
                chat_id=chat_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            sent += 1
        except Exception:
            failed += 1

    await state.clear()
    await message.answer(
        "✅ Рассылка завершена.\n\n"
        f"Отправлено: {sent}\n"
        f"Ошибок: {failed}",
        reply_markup=get_main_menu_keyboard("admin"),
    )


def _admin_delete_orders_keyboard(orders, offset: int, total: int) -> InlineKeyboardMarkup:
    buttons = []
    for order in orders:
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"🗑️ {order.unique_id} ({order.status})",
                    callback_data=f"admin_del_pick_{order.id}_{offset}",
                )
            ]
        )

    nav_row = []
    if offset > 0:
        prev_offset = max(0, offset - 10)
        nav_row.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"admin_del_list_{prev_offset}"))
    if offset + 10 < total:
        next_offset = offset + 10
        nav_row.append(InlineKeyboardButton(text="➡️ Далее", callback_data=f"admin_del_list_{next_offset}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="⬅️ В админ-меню", callback_data="admin_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _admin_delete_confirm_keyboard(order_id: int, offset: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Удалить", callback_data=f"admin_del_confirm_{order_id}_{offset}"),
            ],
            [
                InlineKeyboardButton(text="⬅️ Назад к списку", callback_data=f"admin_del_list_{offset}"),
            ],
            [
                InlineKeyboardButton(text="⬅️ В админ-меню", callback_data="admin_menu"),
            ],
        ]
    )


@router.callback_query(F.data == "admin_delete_orders")
async def admin_delete_orders_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    total = await OrderService.count_orders()
    orders = await OrderService.get_orders_page(limit=10, offset=0)
    if not orders:
        await callback.message.edit_text("Заказов пока нет.", reply_markup=get_main_menu_keyboard("admin"))
        await callback.answer()
        return

    await callback.message.edit_text(
        "🗑️ Удаление заказов\n\nВыберите заказ для удаления:",
        reply_markup=_admin_delete_orders_keyboard(orders, offset=0, total=total),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_del_list_"))
async def admin_delete_orders_list(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    try:
        offset = int(callback.data.split("_")[-1])
    except Exception:
        offset = 0

    total = await OrderService.count_orders()
    orders = await OrderService.get_orders_page(limit=10, offset=offset)
    if not orders:
        await callback.message.edit_text("Заказов пока нет.", reply_markup=get_main_menu_keyboard("admin"))
        await callback.answer()
        return

    await callback.message.edit_text(
        "🗑️ Удаление заказов\n\nВыберите заказ для удаления:",
        reply_markup=_admin_delete_orders_keyboard(orders, offset=offset, total=total),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_del_pick_"))
async def admin_delete_order_pick(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    parts = callback.data.split("_")
    try:
        order_id = int(parts[3])
        offset = int(parts[4])
    except Exception:
        await callback.answer("Некорректные данные.", show_alert=True)
        return

    order = await OrderService.get_order_by_id(order_id)
    if not order:
        await callback.answer("Заказ не найден.", show_alert=True)
        return

    text = (
        "⚠️ Подтвердите удаление заказа\n\n"
        f"Заказ: {order.unique_id}\n"
        f"Статус: {order.status}\n"
        f"Заказчик: {order.customer_id}\n"
        f"Исполнитель: {order.executor_id or '—'}\n"
    )

    await callback.message.edit_text(
        text,
        reply_markup=_admin_delete_confirm_keyboard(order_id, offset),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_del_confirm_"))
async def admin_delete_order_confirm(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    parts = callback.data.split("_")
    try:
        order_id = int(parts[3])
        offset = int(parts[4])
    except Exception:
        await callback.answer("Некорректные данные.", show_alert=True)
        return

    await OrderService.delete_order(order_id)

    total = await OrderService.count_orders()
    offset = min(offset, max(0, total - (total % 10 or 10)))
    orders = await OrderService.get_orders_page(limit=10, offset=offset)

    if not orders:
        await callback.message.edit_text("✅ Заказ удалён.\n\nЗаказов больше нет.", reply_markup=get_main_menu_keyboard("admin"))
        await callback.answer()
        return

    await callback.message.edit_text(
        "✅ Заказ удалён.\n\nВыберите следующий заказ для удаления:",
        reply_markup=_admin_delete_orders_keyboard(orders, offset=offset, total=total),
    )
    await callback.answer()


@router.callback_query(F.data == "menu_all_orders")
async def show_all_orders(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return
    
    orders = await OrderService.get_all_orders()
    
    if not orders:
        await callback.message.edit_text("Заказов пока нет.", reply_markup=get_main_menu_keyboard("admin"))
        await callback.answer()
        return
    
    status_names = {
        "pending": "Ожидает исполнителя",
        "in_progress": "В работе",
        "completed": "Завершен",
        "cancelled": "Отменен"
    }
    
    text = "📦 Все заказы:\n\n"
    for order in orders[:20]:
        executor_info = f"Исполнитель: {order.executor_id}" if order.executor_id else "Без исполнителя"
        text += (
            f"Заказ #{order.unique_id}\n"
            f"Заказчик: {order.customer_id}\n"
            f"{executor_info}\n"
            f"Статус: {status_names.get(order.status, order.status)}\n"
            f"Работ: {order.works_count}\n"
            f"Срок: {order.deadline_days} дней\n"
            f"Создан: {order.created_at}\n"
            f"/cancel_{order.id} - отменить\n\n"
        )
    
    await callback.message.edit_text(text, reply_markup=get_main_menu_keyboard("admin"))
    await callback.answer()


@router.callback_query(F.data == "menu_statistics")
async def show_statistics(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return
    
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE role = 'customer'")
        customers = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE role = 'executor'")
        executors = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM orders")
        total_orders = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM orders WHERE status = 'pending'")
        pending_orders = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM orders WHERE status = 'in_progress'")
        in_progress_orders = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM orders WHERE status = 'completed'")
        completed_orders = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM orders WHERE status = 'cancelled'")
        cancelled_orders = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT SUM(executor_price) FROM orders WHERE status = 'completed'")
        total_revenue = (await cursor.fetchone())[0] or 0
    
    text = (
        f"📊 Статистика системы\n\n"
        f"👥 Пользователи:\n"
        f"Всего: {total_users}\n"
        f"Заказчиков: {customers}\n"
        f"Исполнителей: {executors}\n\n"
        f"📦 Заказы:\n"
        f"Всего: {total_orders}\n"
        f"Ожидают: {pending_orders}\n"
        f"В работе: {in_progress_orders}\n"
        f"Завершено: {completed_orders}\n"
        f"Отменено: {cancelled_orders}\n\n"
        f"💰 Оборот: {total_revenue} руб."
    )
    
    await callback.message.edit_text(text, reply_markup=get_main_menu_keyboard("admin"))
    await callback.answer()


@router.message(F.text.startswith("/cancel_"))
async def cancel_order_admin(message: Message):
    if not await is_admin(message.from_user.id):
        await message.answer("У вас нет прав администратора.")
        return
    
    try:
        order_id = int(message.text.split("_")[1])
    except (IndexError, ValueError):
        await message.answer("Неверный формат команды.")
        return
    
    order = await OrderService.get_order_by_id(order_id)
    
    if not order:
        await message.answer("Заказ не найден.")
        return
    
    await OrderService.cancel_order(order_id)
    
    await message.answer(
        f"✅ Заказ #{order.unique_id} отменен администратором.",
        reply_markup=get_back_to_menu_keyboard()
    )
