from typing import Any, Awaitable, Callable, Dict
from datetime import datetime

import aiosqlite
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from config import DATABASE_PATH


class ActivityMiddleware(BaseMiddleware):
    """
    Middleware для обновления last_active пользователя.

    На каждом апдейте, где есть from_user, мы записываем текущее время
    в поле users.last_active. Это позволяет показывать "был в сети" в профиле.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        from_user = getattr(event, "from_user", None)

        if from_user is not None:
            telegram_id = from_user.id
            # Записываем last_active через SQLite, чтобы не тянуть сюда сервисы
            try:
                async with aiosqlite.connect(DATABASE_PATH) as db:
                    await db.execute(
                        """
                        UPDATE users
                        SET last_active = CURRENT_TIMESTAMP
                        WHERE telegram_id = ?
                        """,
                        (telegram_id,),
                    )
                    await db.commit()
            except Exception:
                # Не мешаем обработке апдейтов, если что-то пошло не так
                pass

        return await handler(event, data)


