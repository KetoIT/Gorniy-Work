from typing import List

import aiosqlite

from config import DATABASE_PATH
from database.models import ChatMessage


class ChatService:
    """
    Сервис работы с сообщениями анонимного чата.
    """

    @staticmethod
    async def save_message(
        order_id: int,
        from_user_id: int,
        to_user_id: int,
        message_type: str,
        content: str,
    ) -> int:
        """
        Сохранить сообщение чата в базу.
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                INSERT INTO chat_messages (order_id, from_user_id, to_user_id, message_type, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, from_user_id, to_user_id, message_type, content),
            )
            await db.commit()
            return cursor.lastrowid

    @staticmethod
    async def get_recent_messages(order_id: int, limit: int = 10) -> List[ChatMessage]:
        """
        Получить последние сообщения по заказу (для отображения истории при входе в чат).
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: ChatMessage(*r)
            cursor = await db.execute(
                """
                SELECT id, order_id, from_user_id, to_user_id, message_type, content, timestamp
                FROM chat_messages
                WHERE order_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (order_id, limit),
            )
            rows = await cursor.fetchall()
            # Разворачиваем, чтобы старые сообщения шли сверху
            return list(reversed(rows))


