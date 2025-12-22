from os import getenv
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = getenv("BOT_TOKEN")
ADMIN_IDS = [int(admin_id) for admin_id in getenv("ADMIN_IDS", "").split(",") if admin_id]

DATABASE_PATH = "bot.db"

PRICES = {
    "practical_base": 150,
    "practical_complex": 250,
    "practical_urgent": 350,
    "sheet": 50,
    "stamp_large": 30,
    "stamp_small": 20,
}

