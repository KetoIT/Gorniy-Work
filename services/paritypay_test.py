import asyncio
import hashlib
import hmac
import logging
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, Optional, Tuple
import os
import aiohttp
import aiosqlite
from aiogram import Bot

from config import (
    DATABASE_PATH,
    PARITYPAY_API_BASE_URL,
    PARITYPAY_API_KEY,
    PARITYPAY_MERCHANT_ID,
    PARITYPAY_CUSTOMER_COMMISSION_PERCENT,
)

TEST_MODE = os.getenv("PARITYPAY_TEST_MODE", "false").lower() == "true"

_logger = logging.getLogger("paritypay")
if not _logger.handlers:
    _logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        filename="paritypay.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    handler.setFormatter(formatter)
    _logger.addHandler(handler)


def generate_signature(params: Dict[str, Any], secret: str) -> str:
    sorted_items = sorted(params.items(), key=lambda kv: kv[0])
    concatenated = "".join(str(v) for _, v in sorted_items)
    return hmac.new(
        secret.encode("utf-8"),
        concatenated.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def calculate_customer_amount_for_payment(executor_price: int) -> int:
    """
    Рассчитывает сумму к оплате заказчиком.
    Теперь оплачивается только комиссия (15%), а не вся сумма с комиссией.
    """
    if TEST_MODE:
        return 1 
    base = int(executor_price)
    # Оплачиваем только комиссию (15%)
    return int(round(base * PARITYPAY_CUSTOMER_COMMISSION_PERCENT / 100.0))


async def _post_json(path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if not PARITYPAY_API_KEY or not PARITYPAY_MERCHANT_ID:
        raise RuntimeError("PARITYPAY_NOT_CONFIGURED")

    signature = generate_signature(payload, PARITYPAY_API_KEY)
    headers = {
        "Content-Type": "application/json",
        "X-SIGNATURE": signature,
    }

    url = f"{PARITYPAY_API_BASE_URL}{path}"
    timeout = aiohttp.ClientTimeout(total=30)

    safe_payload = dict(payload)
    _logger.info("HTTP POST %s payload=%s", url, safe_payload)

    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                text = await resp.text()
                _logger.info("HTTP %s status=%s body=%s", url, resp.status, text)

                if resp.status != 200:
                    raise RuntimeError(f"PARITYPAY_HTTP_{resp.status}")

                return await resp.json()
    except asyncio.TimeoutError:
        _logger.exception("Paritypay timeout url=%s", url)
        raise RuntimeError("PARITYPAY_TIMEOUT")
    except aiohttp.ClientError as e:
        _logger.exception("Paritypay network error url=%s", url)
        raise RuntimeError(f"PARITYPAY_NETWORK_ERROR: {e}")


async def create_invoice(amount_rub: int, order_unique_id: str, service: str = "sbp") -> Dict[str, Any]:
    payload = {
        "shop_id": PARITYPAY_MERCHANT_ID,
        "amount": f"{float(amount_rub):.2f}",
        "order_id": order_unique_id,
        "service": service,
    }
    data = await _post_json("/invoice/create", payload)

    # Paritypay возвращает flat JSON без обёртки success/data
    invoice_data = data
    if not isinstance(invoice_data, dict):
        raise RuntimeError("PARITYPAY_CREATE_FAILED: invalid response")

    invoice_id = invoice_data.get("id")
    if not invoice_id:
        raise RuntimeError("PARITYPAY_NO_INVOICE_ID")

    payment_url = invoice_data.get("link") or f"https://t.me/gorniyseller_bot/{invoice_id}"
    amount_value = int(float(invoice_data.get("amount") or amount_rub))

    return {
        "invoice_id": invoice_id,
        "payment_url": payment_url,
        "amount": amount_value,
        "order_id": invoice_data.get("order_id") or order_unique_id,
        "status": invoice_data.get("status") or "NEW",
    }


async def check_invoice_status(invoice_id: str) -> str:
    payload = {
        "shop_id": PARITYPAY_MERCHANT_ID,
        "id": invoice_id,
    }
    data = await _post_json("/invoice/status", payload)

    # Paritypay возвращает flat JSON без обёртки success/data
    invoice_data = data
    if not isinstance(invoice_data, dict):
        raise RuntimeError("PARITYPAY_STATUS_FAILED: invalid response")

    return str(invoice_data.get("status") or "UNKNOWN")


async def create_invoice_for_order(order_id: int) -> Tuple[str, int, str]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            """
            SELECT id, unique_id, executor_price, status, customer_id,
                   paritypay_invoice_id, paritypay_invoice_status
            FROM orders
            WHERE id = ?
            """,
            (order_id,),
        )
        row = await cursor.fetchone()
        if not row:
            raise RuntimeError("ORDER_NOT_FOUND")

        (_, unique_id, executor_price, status, _customer_id, invoice_id, invoice_status) = row

        if status != "ready_for_review":
            raise RuntimeError("ORDER_NOT_READY_FOR_PAYMENT")
        if not executor_price:
            raise RuntimeError("ORDER_NO_EXECUTOR_PRICE")

        if invoice_id and str(invoice_status or "").upper() in ("NEW", "PAID"):
            cursor = await db.execute(
                "SELECT paritypay_invoice_url, paritypay_invoice_amount FROM orders WHERE id = ?",
                (order_id,),
            )
            invoice_row = await cursor.fetchone()
            if invoice_row and invoice_row[0]:
                return str(invoice_row[0]), int(invoice_row[1] or 0), str(invoice_id)

        amount = calculate_customer_amount_for_payment(int(executor_price))
        invoice = await create_invoice(amount_rub=amount, order_unique_id=str(unique_id), service="sbp")

        await db.execute(
            """
            UPDATE orders
            SET paritypay_invoice_id = ?,
                paritypay_invoice_url = ?,
                paritypay_invoice_status = ?,
                paritypay_invoice_amount = ?,
                payment_status = 'pending',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                invoice["invoice_id"],
                invoice["payment_url"],
                invoice.get("status") or "NEW",
                int(invoice.get("amount") or amount),
                order_id,
            ),
        )
        await db.commit()

        return str(invoice["payment_url"]), int(invoice.get("amount") or amount), str(invoice["invoice_id"])


async def start_payment_watcher(bot: Bot, interval_seconds: float = 20.0) -> None:
    while True:
        try:
            await _payment_watch_cycle(bot)
        except Exception:
            _logger.exception("payment watcher cycle failed")
        await asyncio.sleep(interval_seconds)


async def _payment_watch_cycle(bot: Bot) -> None:
    try:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            cursor = await db.execute(
                """
                SELECT id, unique_id, customer_id, executor_id,
                       paritypay_invoice_id, paritypay_invoice_status
                FROM orders
                WHERE status = 'ready_for_review'
                  AND payment_status = 'pending'
                  AND paritypay_invoice_id IS NOT NULL
                  AND paritypay_invoice_id != ''
                """
            )
            rows = await cursor.fetchall()
    except Exception as e:
        if "no such table" in str(e).lower():
            _logger.warning("Database schema not ready yet (orders table missing), skipping cycle")
            return
        raise

    for (order_id, unique_id, customer_id, executor_id, invoice_id, stored_status) in rows:
        try:
            status = await check_invoice_status(str(invoice_id))
        except Exception:
            _logger.exception("watch status check failed order_id=%s invoice_id=%s", order_id, invoice_id)
            continue

        normalized = status.upper()
        prev = str(stored_status or "").upper()
        if normalized == prev:
            continue

        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE orders SET paritypay_invoice_status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (normalized, order_id),
            )

            if normalized == "PAID":
                await db.execute(
                    "UPDATE orders SET payment_status = 'paid', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (order_id,),
                )

            await db.commit()

        if normalized == "PAID":
            customer_telegram_id = None
            executor_telegram_id = None
            try:
                async with aiosqlite.connect(DATABASE_PATH) as db:
                    cursor = await db.execute("SELECT telegram_id FROM users WHERE id = ?", (customer_id,))
                    row = await cursor.fetchone()
                    if row:
                        customer_telegram_id = int(row[0])

                    if executor_id:
                        cursor = await db.execute("SELECT telegram_id FROM users WHERE id = ?", (executor_id,))
                        row = await cursor.fetchone()
                        if row:
                            executor_telegram_id = int(row[0])
            except Exception:
                _logger.exception("Failed to resolve telegram ids for order_id=%s", order_id)

            # Получаем информацию о месте и времени передачи работ
            completion_location = None
            completion_time = None
            completion_comment = None
            try:
                async with aiosqlite.connect(DATABASE_PATH) as db:
                    cursor = await db.execute(
                        "SELECT completion_location, payment_details, completion_comment FROM orders WHERE id = ?",
                        (order_id,)
                    )
                    row = await cursor.fetchone()
                    if row:
                        completion_location = row[0]
                        completion_time = row[1]  # время хранится в payment_details
                        completion_comment = row[2]
            except Exception:
                _logger.exception("Failed to get completion info for order_id=%s", order_id)

            try:
                # Формируем сообщение для заказчика с информацией о месте и времени
                payment_confirmed_msg = (
                    f"✅ Оплата комиссии по заказу #{unique_id} подтверждена!\n\n"
                )
                
                if completion_comment:
                    payment_confirmed_msg += f"💬 Комментарий исполнителя: {completion_comment}\n\n"
                
                if completion_location:
                    payment_confirmed_msg += f"📍 Где забрать работы: {completion_location}\n"
                
                if completion_time:
                    payment_confirmed_msg += f"⏰ Время передачи: {completion_time}\n\n"
                
                payment_confirmed_msg += (
                    "Теперь вы можете забрать работы. После получения подтвердите завершение заказа."
                )
                
                await bot.send_message(
                    customer_telegram_id or customer_id,
                    payment_confirmed_msg,
                )
            except Exception:
                _logger.exception("Failed to send payment confirmation to customer for order_id=%s", order_id)

            if executor_telegram_id:
                try:
                    # Проверяем, есть ли у исполнителя карта
                    async with aiosqlite.connect(DATABASE_PATH) as db:
                        cursor = await db.execute("SELECT card_number FROM users WHERE id = ?", (executor_id,))
                        row = await cursor.fetchone()
                        card_number = row[0] if row and row[0] else None
                    
                    message_text = (
                        f"✅ Заказчик оплатил комиссию по заказу #{unique_id}.\n"
                        f"Информация о месте и времени передачи работ отправлена заказчику.\n"
                        f"Ожидайте подтверждения завершения заказа."
                    )
                    
                    if not card_number:
                        message_text += "\n\n⚠️ Важно: для вывода средств укажите номер карты в профиле (👤 Профиль → ✏️ Изменить реквизиты)."
                    
                    message_text += f"\n\n💰 Вывод средств на карту будет доступен в течение 48 часов после подтверждения завершения заказа."
                    
                    await bot.send_message(executor_telegram_id, message_text)
                except Exception:
                    _logger.exception("Failed to send payment notification to executor for order_id=%s", order_id)

        elif normalized in ("EXPIRED", "CANCELLED"):
            customer_telegram_id = None
            try:
                async with aiosqlite.connect(DATABASE_PATH) as db:
                    cursor = await db.execute("SELECT telegram_id FROM users WHERE id = ?", (customer_id,))
                    row = await cursor.fetchone()
                    if row:
                        customer_telegram_id = int(row[0])
            except Exception:
                _logger.exception("Failed to resolve customer telegram id for order_id=%s", order_id)

            try:
                await bot.send_message(
                    customer_telegram_id or customer_id,
                    f"⚠️ Счёт на оплату по заказу #{unique_id} имеет статус {normalized}. Нажмите '💳 Оплатить заказ' ещё раз, чтобы создать новый счёт.",
                )
            except Exception:
                pass