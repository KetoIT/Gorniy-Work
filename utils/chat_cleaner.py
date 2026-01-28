"""
Утилиты для 'чистого однооконного интерфейса' — удаление предыдущих сообщений бота.
"""
from typing import List, Optional
from aiogram import Bot
from aiogram.types import Message
from aiogram.fsm.context import FSMContext


async def delete_previous_bot_message(bot: Bot, chat_id: int, state: FSMContext) -> None:
    """Удаляет предыдущее сообщение бота, если есть."""
    try:
        data = await state.get_data()
        last_msg_id = data.get('last_bot_msg_id')
        if last_msg_id:
            await bot.delete_message(chat_id, last_msg_id)
    except Exception:
        pass  # Игнорируем ошибки удаления


async def save_bot_message_id(message: Message, state: FSMContext) -> None:
    """Сохраняет ID сообщения бота в state."""
    await state.update_data(last_bot_msg_id=message.message_id)


async def add_to_chat_history(message_id: int, state: FSMContext) -> None:
    """Добавляет ID сообщения в историю чата для последующей очистки."""
    data = await state.get_data()
    history = data.get('chat_history_ids', [])
    history.append(message_id)
    # Храним только последние 20 сообщений
    if len(history) > 20:
        history = history[-20:]
    await state.update_data(chat_history_ids=history)


async def clear_chat_history(bot: Bot, chat_id: int, state: FSMContext) -> None:
    """Очищает всю историю сообщений бота в чате."""
    try:
        data = await state.get_data()
        history = data.get('chat_history_ids', [])
        if history:
            await bot.delete_messages(chat_id, message_ids=history)
    except Exception:
        pass
    await state.update_data(chat_history_ids=[])
