from typing import List, Optional, Tuple
from datetime import datetime, date

import aiosqlite

from config import DATABASE_PATH
from database.models import Bid


class BidService:
    """
    Сервис для работы с откликами (bids) исполнителей на заказы.
    """

    @staticmethod
    async def create_bid(
        order_id: int,
        executor_id: int,
        proposed_price: int,
        deadline_str: str,
        comment: Optional[str],
    ) -> int:
        """
        Создать новый отклик на заказ.
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            # Проверяем дневной лимит откликов исполнителя
            await BidService._check_and_increment_daily_bids(db, executor_id)

            cursor = await db.execute(
                """
                INSERT INTO bids (order_id, executor_id, proposed_price, deadline_str, comment)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, executor_id, proposed_price, deadline_str, comment),
            )
            await db.commit()
            return cursor.lastrowid

    @staticmethod
    async def get_bids_for_order(order_id: int) -> List[Bid]:
        """
        Получить список откликов для заказа, новые сверху.
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Bid(*r)
            cursor = await db.execute(
                """
                SELECT id, order_id, executor_id, proposed_price, deadline_str,
                       comment, created_at, status
                FROM bids
                WHERE order_id = ?
                ORDER BY created_at DESC
                """,
                (order_id,),
            )
            return await cursor.fetchall()

    @staticmethod
    async def get_bid_by_id(bid_id: int) -> Optional[Bid]:
        """
        Получить один отклик по его ID.
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Bid(*r)
            cursor = await db.execute(
                """
                SELECT id, order_id, executor_id, proposed_price, deadline_str,
                       comment, created_at, status
                FROM bids
                WHERE id = ?
                """,
                (bid_id,),
            )
            return await cursor.fetchone()

    @staticmethod
    async def accept_bid(bid_id: int) -> Tuple[Optional[int], Optional[int], List[int]]:
        """
        Отметить отклик как принятый и отклонить остальные отклики по этому заказу.

        Возвращает кортеж:
        (order_id, accepted_executor_id, rejected_executor_ids).
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Bid(*r)

            # Получаем принятый отклик
            cursor = await db.execute(
                """
                SELECT id, order_id, executor_id, proposed_price, deadline_str,
                       comment, created_at, status
                FROM bids
                WHERE id = ?
                """,
                (bid_id,),
            )
            bid = await cursor.fetchone()
            if not bid:
                return None, None, []

            order_id = bid.order_id
            executor_id = bid.executor_id

            # Ставим статус accepted выбранному отклику
            await db.execute(
                "UPDATE bids SET status = 'accepted' WHERE id = ?",
                (bid_id,),
            )

            # Собираем исполнителей остальных откликов, чтобы уведомить их об отказе
            cursor = await db.execute(
                """
                SELECT DISTINCT executor_id
                FROM bids
                WHERE order_id = ? AND id != ?
                """,
                (order_id, bid_id),
            )
            rows = await cursor.fetchall()
            rejected_executor_ids = [row[0] for row in rows]

            # Помечаем остальные отклики как rejected
            await db.execute(
                "UPDATE bids SET status = 'rejected' WHERE order_id = ? AND id != ?",
                (order_id, bid_id),
            )

            await db.commit()
            return order_id, executor_id, rejected_executor_ids

    @staticmethod
    async def get_executor_ids_for_order(order_id: int) -> List[int]:
        """
        Получить список Telegram-ID исполнителей, откликнувшихся на заказ.
        Используется, чтобы уведомить их при удалении заказа заказчиком.
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                SELECT DISTINCT u.telegram_id
                FROM bids b
                JOIN users u ON u.id = b.executor_id
                WHERE b.order_id = ?
                """,
                (order_id,),
            )
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    @staticmethod
    async def delete_bids_for_order(order_id: int) -> None:
        """
        Удалить все отклики по заказу (например, при полном удалении заказа).
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute("DELETE FROM bids WHERE order_id = ?", (order_id,))
            await db.commit()

    @staticmethod
    async def _check_and_increment_daily_bids(db: aiosqlite.Connection, executor_id: int, daily_limit: int = 15) -> None:
        """
        Проверка и увеличение дневного лимита откликов для исполнителя.

        Если исполнитель превысил лимит, поднимаем исключение.
        """
        today = date.today().isoformat()

        cursor = await db.execute(
            "SELECT id, daily_bids_count, daily_bids_date FROM users WHERE id = ?",
            (executor_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return

        _, count, stored_date = row
        if stored_date != today:
            # Новый день — сбрасываем счётчик
            count = 0

        if count >= daily_limit:
            raise RuntimeError("DAILY_BIDS_LIMIT_EXCEEDED")

        count += 1
        await db.execute(
            """
            UPDATE users
            SET daily_bids_count = ?, daily_bids_date = ?
            WHERE id = ?
            """,
            (count, today, executor_id),
        )



