from typing import Any, Awaitable, Callable, Dict, Tuple
import time

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject


class ThrottlingMiddleware(BaseMiddleware):
    """
    Простейший анти-спам middleware.

    Ограничивает частоту апдейтов от одного пользователя.
    Можно расширить по типам событий и командам.
    """

    def __init__(self, rate_limit: float = 0.5) -> None:
        """
        :param rate_limit: минимальный интервал между апдейтами (в секундах)
        """
        super().__init__()
        self.rate_limit = rate_limit
        self._last_time: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        from_user = getattr(event, "from_user", None)
        if from_user is None:
            return await handler(event, data)

        user_id = from_user.id
        now = time.time()
        last = self._last_time.get(user_id, 0.0)

        if now - last < self.rate_limit:
            # Игнорируем апдейт как спамный
            return

        self._last_time[user_id] = now
        return await handler(event, data)


