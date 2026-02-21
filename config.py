from os import getenv
from pathlib import Path
from dotenv import load_dotenv

# Загружаем .env из папки проекта, а не из текущей директории (важно для Docker/разных cwd)
_PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(_PROJECT_ROOT / ".env")

BOT_TOKEN = getenv("BOT_TOKEN")
ADMIN_IDS = [int(admin_id) for admin_id in getenv("ADMIN_IDS", "").split(",") if admin_id]

# Абсолютный путь к БД: рядом с папкой config (корень проекта)
DATABASE_PATH = str(_PROJECT_ROOT / "bot.db")

PRICES = {
    "practical_base": 150,
    "practical_complex": 250,
    "practical_urgent": 350,
    "sheet": 50,
    "stamp_large": 30,
    "stamp_small": 20,
}

# ---------------- Paritypay payment settings (scaffold) ----------------
# Фактическая интеграция Paritypay (создание инвойсов, webhook и т.д.) будет
# реализована позже. Сейчас только конфигурация и расчёт комиссии.

# Базовый домен API
PARITYPAY_API_BASE_URL = "https://api.paritypay.ru"

# Секретный ключ №1 для генерации сигнатур исходящих запросов к API
PARITYPAY_API_KEY = getenv("PARITYPAY_API_KEY")  # sk_...

# Секретный ключ №2 для проверки webhook-сигнатур
PARITYPAY_CALLBACK_SECRET = getenv("PARITYPAY_CALLBACK_SECRET")  # cb_...

# Идентификатор магазина / кассы в Paritypay
PARITYPAY_MERCHANT_ID = getenv("PARITYPAY_MERCHANT_ID")  # mid_...

# Планируемая комиссия сервиса с заказчика (15%)
PARITYPAY_CUSTOMER_COMMISSION_PERCENT = 15

# Текущее ТЕСТОВОЕ поведение: фиксированная комиссия 1 ₽ поверх цены исполнителя
PARITYPAY_TEST_FIXED_FEE = 1


