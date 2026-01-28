from __future__ import annotations

from datetime import datetime, timedelta
from typing import Union


def _ensure_datetime(value: Union[datetime, str]) -> datetime:
    """
    Преобразует значение из БД (datetime или строка) в datetime.
    """
    if isinstance(value, datetime):
        return value

    text = str(value)
    try:
        # Попытка распарсить ISO-формат SQLite
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        # Fallback: считаем, что это уже локальное время
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def humanize_time(dt_value: Union[datetime, str]) -> str:
    """
    Возвращает человекочитаемую строчку "когда был онлайн".

    Примеры:
    - "только что"
    - "5 мин назад"
    - "30 мин назад"
    - "Вчера в 14:32"
    - "12.03.2025 14:32"
    """
    try:
        dt = _ensure_datetime(dt_value)
    except Exception:
        return "давно"

    now = datetime.utcnow()
    # Предполагаем, что last_active тоже в UTC или близко к тому
    delta: timedelta = now - dt
    seconds = int(delta.total_seconds())

    if seconds < 60:
        return "только что"
    if seconds < 60 * 5:
        return "5 мин назад"
    if seconds < 60 * 60:
        minutes = seconds // 60
        return f"{minutes} мин назад"
    if seconds < 60 * 60 * 24:
        hours = seconds // 3600
        return f"{hours} ч назад"

    # Вчера или раньше
    if (now.date() - dt.date()).days == 1:
        return dt.strftime("Вчера в %H:%M")

    return dt.strftime("%d.%m.%Y %H:%M")


