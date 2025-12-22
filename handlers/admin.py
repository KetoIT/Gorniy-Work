from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
import aiosqlite

from services import UserService, OrderService
from keyboards import get_main_menu_keyboard, get_back_to_menu_keyboard
from config import ADMIN_IDS, DATABASE_PATH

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
