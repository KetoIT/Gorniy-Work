from typing import Optional, List
import aiosqlite
import json
import uuid
from database.models import Order
from config import DATABASE_PATH
from datetime import datetime, timedelta


# Статусы оплаты заказа через внешнюю платёжную систему (Paritypay)
PAYMENT_STATUS_PENDING = "pending"   # счёт выставлен / ожидает оплаты
PAYMENT_STATUS_PAID = "paid"         # заказ оплачен заказчиком
PAYMENT_STATUS_REFUNDED = "refunded" # деньги возвращены (на будущее)


class OrderService:
    @staticmethod
    async def create_order(
        customer_id: int,
        works_count: int,
        deadline_days: int,
        comment: Optional[str],
        method_files: List[str],
        extras: List[str] = None,
        estimated_price: Optional[str] = None,
        original_price_range: Optional[str] = None,
        original_price: Optional[int] = None,
    ) -> int:
        unique_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
        method_files_json = json.dumps(method_files)
        extras_json = json.dumps(extras or [])
        
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                INSERT INTO orders (
                    unique_id, customer_id, status, works_count, deadline_days,
                    comment, method_files, extras, estimated_price,
                    original_price_range, original_price
                )
                VALUES (?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    unique_id,
                    customer_id,
                    works_count,
                    deadline_days,
                    comment,
                    method_files_json,
                    extras_json,
                    estimated_price,
                    original_price_range,
                    original_price,
                )
            )
            await db.commit()
            return cursor.lastrowid
    
    @staticmethod
    async def get_order_by_id(order_id: int) -> Optional[Order]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            def row_factory(cursor, row):
                row_list = list(row)

                def _try_parse_dt(idx: int) -> None:
                    if idx >= len(row_list):
                        return
                    value = row_list[idx]
                    if not value or not isinstance(value, str):
                        return
                    try:
                        row_list[idx] = datetime.fromisoformat(value.replace('Z', '+00:00'))
                    except Exception:
                        pass

                # deadline
                _try_parse_dt(15)
                # created_at / updated_at (по схеме таблицы orders)
                _try_parse_dt(23)
                _try_parse_dt(24)

                return Order(*row_list)
            
            db.row_factory = row_factory
            cursor = await db.execute(
                "SELECT * FROM orders WHERE id = ?",
                (order_id,)
            )
            return await cursor.fetchone()
    
    @staticmethod
    async def get_order_by_unique_id(unique_id: str) -> Optional[Order]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Order(*r)
            cursor = await db.execute(
                "SELECT * FROM orders WHERE unique_id = ?",
                (unique_id,)
            )
            return await cursor.fetchone()
    
    @staticmethod
    async def get_available_orders() -> List[Order]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Order(*r)
            cursor = await db.execute(
                "SELECT * FROM orders WHERE status = 'pending' ORDER BY created_at DESC"
            )
            return await cursor.fetchall()
    
    @staticmethod
    async def get_user_orders(user_id: int, role: str) -> List[Order]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Order(*r)
            
            if role == "customer":
                cursor = await db.execute(
                    "SELECT * FROM orders WHERE customer_id = ? ORDER BY created_at DESC",
                    (user_id,)
                )
            else:
                cursor = await db.execute(
                    "SELECT * FROM orders WHERE executor_id = ? ORDER BY created_at DESC",
                    (user_id,)
                )
            
            return await cursor.fetchall()
    
    @staticmethod
    async def confirm_order(order_id: int):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE orders SET status = 'pending', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (order_id,)
            )
            await db.commit()
    
    @staticmethod
    async def assign_executor(order_id: int, executor_id: int, executor_price: int, price_comment: Optional[str] = None):
        order = await OrderService.get_order_by_id(order_id)
        if not order:
            return
        
        deadline = datetime.now() + timedelta(days=order.deadline_days)
        
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                """
                UPDATE orders 
                SET executor_id = ?, status = 'in_progress', 
                    executor_price = ?, price_comment = ?,
                    deadline = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (executor_id, executor_price, price_comment, deadline, order_id)
            )
            await db.commit()
    
    @staticmethod
    async def update_order_status(order_id: int, status: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE orders SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (status, order_id)
            )
            await db.commit()

    @staticmethod
    async def cancel_order(order_id: int):
        """Отменить заказ (админский сценарий)."""
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                """
                UPDATE orders
                SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (order_id,),
            )
            await db.commit()
    
    @staticmethod
    async def update_order_extras(order_id: int, extras: List[str]):
        extras_json = json.dumps(extras)
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE orders SET extras = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (extras_json, order_id)
            )
            await db.commit()
    
    @staticmethod
    async def update_order_data(
        order_id: int,
        works_count: Optional[int] = None,
        deadline_days: Optional[int] = None,
        comment: Optional[str] = None,
        method_files: Optional[List[str]] = None
    ):
        updates = []
        params = []
        
        if works_count is not None:
            updates.append("works_count = ?")
            params.append(works_count)
        
        if deadline_days is not None:
            updates.append("deadline_days = ?")
            params.append(deadline_days)
        
        if comment is not None:
            updates.append("comment = ?")
            params.append(comment)
        
        if method_files is not None:
            updates.append("method_files = ?")
            params.append(json.dumps(method_files))
        
        if not updates:
            return
        
        updates.append("updated_at = CURRENT_TIMESTAMP")
        params.append(order_id)
        
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                f"UPDATE orders SET {', '.join(updates)} WHERE id = ?",
                params
            )
            await db.commit()
    
    @staticmethod
    async def upload_result(order_id: int, result_file_id: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                """
                UPDATE orders 
                SET result_file_id = ?, status = 'completed', updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
                """,
                (result_file_id, order_id)
            )
            await db.commit()
    
    @staticmethod
    async def delete_order(order_id: int):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute("DELETE FROM orders WHERE id = ?", (order_id,))
            await db.commit()
    
    @staticmethod
    async def refuse_order(order_id: int, executor_id: int, reason: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                """
                UPDATE orders 
                SET status = 'pending', executor_id = NULL, 
                    refusal_reason = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND executor_id = ?
                """,
                (reason, order_id, executor_id)
            )
            await db.commit()
    
    @staticmethod
    async def get_all_orders() -> List[Order]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Order(*r)
            cursor = await db.execute(
                "SELECT * FROM orders ORDER BY created_at DESC"
            )
            return await cursor.fetchall()

    @staticmethod
    async def get_orders_page(limit: int = 10, offset: int = 0) -> List[Order]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            db.row_factory = lambda c, r: Order(*r)
            cursor = await db.execute(
                "SELECT * FROM orders ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
            return await cursor.fetchall()

    @staticmethod
    async def count_orders() -> int:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM orders")
            row = await cursor.fetchone()
            return int(row[0] or 0)
    
    @staticmethod
    async def get_all_executors() -> List[int]:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                "SELECT telegram_id FROM users WHERE role = 'executor'"
            )
            rows = await cursor.fetchall()
            return [row[0] for row in rows]
    
    @staticmethod
    async def update_progress(order_id: int, completed_works: int):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE orders SET completed_works = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (completed_works, order_id)
            )
            await db.commit()
    
    @staticmethod
    async def mark_ready_for_review(order_id: int, completion_comment: str, completion_location: str, payment_details: str):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                """
                UPDATE orders 
                SET status = 'ready_for_review', 
                    completion_comment = ?, 
                    completion_location = ?,
                    payment_details = ?,
                    updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
                """,
                (completion_comment, completion_location, payment_details, order_id)
            )
            await db.commit()
    
    @staticmethod
    async def complete_order(order_id: int):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE orders SET status = 'completed', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (order_id,)
            )
            await db.commit()
    
    @staticmethod
    async def request_cancellation(order_id: int, executor_id: int):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                """
                UPDATE orders 
                SET status = 'cancellation_requested', 
                    cancellation_requested = ?,
                    updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
                """,
                (executor_id, order_id)
            )
            await db.commit()
