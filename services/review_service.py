from typing import Optional, List
import aiosqlite
from database.models import Review
from config import DATABASE_PATH


class ReviewService:
    @staticmethod
    async def create_review(
        order_id: int,
        customer_id: int,
        executor_id: int,
        rating: int,
        comment: Optional[str] = None
    ) -> int:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                INSERT INTO reviews (order_id, customer_id, executor_id, rating, comment)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, customer_id, executor_id, rating, comment)
            )
            await db.commit()
            return cursor.lastrowid
    
    @staticmethod
    async def get_review_by_order(order_id: int) -> Optional[Review]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Review(*r)
            cursor = await db.execute(
                "SELECT * FROM reviews WHERE order_id = ?",
                (order_id,)
            )
            return await cursor.fetchone()
    
    @staticmethod
    async def get_executor_reviews(executor_id: int) -> List[Review]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Review(*r)
            cursor = await db.execute(
                "SELECT * FROM reviews WHERE executor_id = ? ORDER BY created_at DESC",
                (executor_id,)
            )
            return await cursor.fetchall()

