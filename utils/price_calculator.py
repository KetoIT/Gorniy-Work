from typing import Optional, Tuple

from config import PRICES


def calculate_order_price(
    practicals_count: int,
    sheets_count: int,
    large_stamps_count: int,
    small_stamps_count: int,
    complexity: str = "base",
    urgency: str = "normal",
) -> int:
    """
    Базовый калькулятор стоимости заказа.

    Используется для подсказки ориентировочной цены (но не фиксирует её).
    """
    price_key = f"practical_{complexity}"
    practical_price = PRICES.get(price_key, PRICES["practical_base"])

    total_practicals = practicals_count * practical_price
    total_sheets = sheets_count * PRICES["sheet"]
    total_large_stamps = large_stamps_count * PRICES["stamp_large"]
    total_small_stamps = small_stamps_count * PRICES["stamp_small"]

    total = total_practicals + total_sheets + total_large_stamps + total_small_stamps

    if urgency == "urgent":
        total = int(total * 1.5)

    return total


def suggest_price_range(
    works_count: int,
    deadline_days: int,
    urgency: str = "normal",
) -> Tuple[int, int]:
    """
    Предлагает ориентировочный диапазон цены на основе количества работ и срока.

    Диапазон НЕ обязателен к использованию — это просто подсказка для заказчика.
    """
    # Примитивная эвристика: базовая цена за работу + поправка на срок
    base_per_work = PRICES.get("practical_base", 150)
    urgency_coeff = 1.0
    if urgency == "urgent" or deadline_days <= 2:
        urgency_coeff = 1.5
    elif deadline_days <= 5:
        urgency_coeff = 1.2

    approx = int(works_count * base_per_work * urgency_coeff)

    low = max(100, int(approx * 0.8))
    high = min(15000, int(approx * 1.2))
    return low, high

