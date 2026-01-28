from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Dict, Optional

from config import (
    PARITYPAY_API_BASE_URL,
    PARITYPAY_API_KEY,
    PARITYPAY_CALLBACK_SECRET,
    PARITYPAY_MERCHANT_ID,
    PARITYPAY_CUSTOMER_COMMISSION_PERCENT,
    PARITYPAY_TEST_FIXED_FEE,
)


def _generate_signature_from_params(params: Dict[str, Any], secret: str) -> str:
    """
    Универсальная генерация сигнатуры по правилам Paritypay.

    Алгоритм (см. document.txt):
    1. Сортируем параметры по ключам в алфавитном порядке (ksort).
    2. Берём значения в этом порядке.
    3. Склеиваем значения в одну строку.
    4. Считаем HMAC-SHA256 по этой строке с секретным ключом.
    """
    filtered = {k: v for k, v in params.items() if v is not None}
    sorted_items = sorted(filtered.items(), key=lambda kv: kv[0])
    concatenated = "".join(str(v) for _, v in sorted_items)

    return hmac.new(
        key=secret.encode("utf-8"),
        msg=concatenated.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()


def generate_api_signature(params: Dict[str, Any]) -> str:
    """
    Генерация заголовка X-SIGNATURE для запросов к API Paritypay
    (/invoice/create, /invoice/status, /shop/balance).

    Сейчас используется как каркас, без реальной отправки HTTP-запросов.
    """
    if not PARITYPAY_API_KEY:
        # TODO: Paritypay integration later — добавить строгую проверку и логирование.
        return ""
    return _generate_signature_from_params(params, PARITYPAY_API_KEY)


def verify_webhook_signature(raw_body: str, header_signature: Optional[str]) -> bool:
    """
    Проверка сигнатуры webhook-а Paritypay.

    1. Парсим JSON тела.
    2. Сортируем поля и склеиваем значения.
    3. Считаем HMAC-SHA256 с секретным ключом №2.
    4. Сравниваем с заголовком X-SIGNATURE.
    """
    if not PARITYPAY_CALLBACK_SECRET or not header_signature:
        # TODO: Paritypay integration later — логировать неправильную конфигурацию.
        return False

    try:
        data = json.loads(raw_body)
    except Exception:
        return False

    expected = _generate_signature_from_params(data, PARITYPAY_CALLBACK_SECRET)
    return hmac.compare_digest(expected, header_signature)


def calculate_customer_amount_for_payment(executor_price: int, test_mode: bool = True) -> int:
    """
    Сколько фактически платит заказчик за заказ.

    Сейчас по ТЗ:
    - ТЕСТОВО: сумма = цена исполнителя + 1 ₽ (PARITYPAY_TEST_FIXED_FEE).

    В будущем (когда уйдём от тестового режима):
    - сумма = executor_price * (1 + commission/100), где commission берём из БД
      или PARITYPAY_CUSTOMER_COMMISSION_PERCENT (15%).
    """
    base = int(executor_price)

    if test_mode:
        return base + PARITYPAY_TEST_FIXED_FEE

    return int(round(base * (1 + PARITYPAY_CUSTOMER_COMMISSION_PERCENT / 100.0)))


# ---------------- TODO: настоящая интеграция Paritypay ниже ----------------
# НЕ писать сейчас реальные хендлеры webhook / create_payment — только заглушки.


async def create_invoice_stub(
    order_unique_id: str,
    amount: int,
    user_hash: Optional[str] = None,
) -> None:
    """
    Заглушка под будущий вызов POST /invoice/create.

    План на будущее:
    - сформировать JSON: shop_id, amount, order_id, callback_url, custom_fields и т.д.;
    - посчитать X-SIGNATURE через generate_api_signature;
    - отправить запрос на PARITYPAY_API_BASE_URL + '/invoice/create';
    - сохранить id инвойса и payment_status='pending' для заказа.
    """
    # TODO: Paritypay integration later
    return


async def handle_webhook_stub(raw_body: str, header_signature: Optional[str]) -> None:
    """
    Заглушка под будущий обработчик webhook-а Paritypay.

    План:
    - проверить сигнатуру через verify_webhook_signature;
    - по order_id/id инвойса найти заказ;
    - по статусу (PAID/EXPIRED/NEW) обновить payment_status ('paid', 'pending', 'refunded');
    - при PAID уведомить заказчика и исполнителя, показать исполнителю кнопку "Вывести".
    """
    # TODO: Paritypay integration later
    return


