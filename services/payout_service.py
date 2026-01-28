from __future__ import annotations

from typing import List, Optional

import aiosqlite

from config import DATABASE_PATH


class PayoutService:
    """
    Сервис для работы с заявками на вывод средств исполнителем.

    Денег на балансе в боте НЕТ — заказчик оплатил, а здесь только
    фиксируем, куда админ должен отправить оплату исполнителю.
    """

    @staticmethod
    async def create_request(
        order_id: int,
        executor_id: int,
        amount: int,
        destination: str,
        bank_name: Optional[str],
        recipient_name: Optional[str],
        recipient_last_initial: Optional[str],
    ) -> int:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                INSERT INTO payout_requests (
                    order_id,
                    executor_id,
                    amount,
                    destination,
                    bank_name,
                    recipient_name,
                    recipient_last_initial
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    executor_id,
                    amount,
                    destination,
                    bank_name,
                    recipient_name,
                    recipient_last_initial,
                ),
            )
            await db.commit()
            return cursor.lastrowid

    @staticmethod
    async def get_requests_for_executor(executor_id: int) -> List[tuple]:
        """
        На будущее (например, показать историю заявок исполнителю).
        Сейчас не используется в хендлерах.
        """
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                SELECT
                    id,
                    order_id,
                    amount,
                    destination,
                    bank_name,
                    recipient_name,
                    recipient_last_initial,
                    status,
                    created_at,
                    processed_at
                FROM payout_requests
                WHERE executor_id = ?
                ORDER BY created_at DESC
                """,
                (executor_id,),
            )
            return await cursor.fetchall()


