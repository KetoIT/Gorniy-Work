from typing import Optional
import aiosqlite
from database.models import User
from config import DATABASE_PATH
import random
import string


class UserService:
    @staticmethod
    async def create_user(telegram_id: int, role: str) -> int:
        nickname = UserService._generate_nickname()
        
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                INSERT INTO users (telegram_id, role, nickname)
                VALUES (?, ?, ?)
                """,
                (telegram_id, role, nickname)
            )
            await db.commit()
            return cursor.lastrowid
    
    @staticmethod
    async def get_user_by_telegram_id(telegram_id: int) -> Optional[User]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: User(*r)
            cursor = await db.execute(
                "SELECT * FROM users WHERE telegram_id = ?",
                (telegram_id,)
            )
            return await cursor.fetchone()
    
    @staticmethod
    async def get_user_by_id(user_id: int) -> Optional[User]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: User(*r)
            cursor = await db.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,)
            )
            return await cursor.fetchone()

    @staticmethod
    async def get_all_telegram_ids() -> list[int]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute("SELECT telegram_id FROM users")
            rows = await cursor.fetchall()
            return [row[0] for row in rows if row and row[0]]
    
    @staticmethod
    async def update_user_role(user_id: int, role: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE users SET role = ? WHERE id = ?",
                (role, user_id)
            )
            await db.commit()
    
    @staticmethod
    async def update_user_rating(user_id: int):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                SELECT AVG(rating) as avg_rating, COUNT(*) as total
                FROM reviews
                WHERE executor_id = ?
                """,
                (user_id,)
            )
            result = await cursor.fetchone()
            
            if result and result[0]:
                avg_rating = round(result[0], 2)
                await db.execute(
                    "UPDATE users SET rating = ? WHERE id = ?",
                    (avg_rating, user_id)
                )
                await db.commit()

    @staticmethod
    async def update_card_number(user_id: int, card_number: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE users SET card_number = ? WHERE id = ?",
                (card_number, user_id)
            )
            await db.commit()

    @staticmethod
    async def get_card_number(user_id: int) -> Optional[str]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                "SELECT card_number FROM users WHERE id = ?",
                (user_id,)
            )
            row = await cursor.fetchone()
            return row[0] if row and row[0] else None

    @staticmethod
    async def update_payment_info(user_id: int, payment_method: str, card_number: Optional[str] = None, bank_name: Optional[str] = None):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE users SET payment_method = ?, card_number = ?, bank_name = ? WHERE id = ?",
                (payment_method, card_number, bank_name, user_id)
            )
            await db.commit()

    @staticmethod
    async def get_payment_info(user_id: int) -> Optional[dict]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                "SELECT payment_method, card_number, bank_name FROM users WHERE id = ?",
                (user_id,)
            )
            row = await cursor.fetchone()
            if row:
                return {
                    "payment_method": row[0],
                    "card_number": row[1],
                    "bank_name": row[2]
                }
            return None
    
    @staticmethod
    async def increment_order_stats(user_id: int, completed: bool = False):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            if completed:
                await db.execute(
                    """
                    UPDATE users 
                    SET total_orders = total_orders + 1,
                        completed_orders = completed_orders + 1
                    WHERE id = ?
                    """,
                    (user_id,)
                )
            else:
                await db.execute(
                    "UPDATE users SET total_orders = total_orders + 1 WHERE id = ?",
                    (user_id,)
                )
            await db.commit()
    
    @staticmethod
    async def decrease_rating_for_refusal(user_id: int, penalty: float = 0.5):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                "SELECT rating FROM users WHERE id = ?",
                (user_id,)
            )
            result = await cursor.fetchone()
            if result:
                current_rating = result[0] or 0.0
                new_rating = max(0.0, current_rating - penalty)
                await db.execute(
                    "UPDATE users SET rating = ? WHERE id = ?",
                    (round(new_rating, 2), user_id)
                )
                await db.commit()
                return penalty
    
    @staticmethod
    async def compensate_rating_for_completion(user_id: int, compensation: float):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                "SELECT rating FROM users WHERE id = ?",
                (user_id,)
            )
            result = await cursor.fetchone()
            if result:
                current_rating = result[0] or 0.0
                new_rating = current_rating + compensation
                await db.execute(
                    "UPDATE users SET rating = ? WHERE id = ?",
                    (round(new_rating, 2), user_id)
                )
                await db.commit()
    
    @staticmethod
    def _generate_nickname() -> str:
        prefix = random.choice(["User", "Client", "Worker", "Master", "Expert"])
        suffix = ''.join(random.choices(string.digits, k=4))
        return f"{prefix}{suffix}"
