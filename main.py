import asyncio
import logging
import sys
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import BOT_TOKEN
from database import init_database
from handlers import routers
from middlewares.activity import ActivityMiddleware
from middlewares.throttling import ThrottlingMiddleware
from services.paritypay_test import start_payment_watcher


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    
    logger = logging.getLogger(__name__)
    
    try:
        await init_database()
        logger.info("Database initialized")
        
        bot = Bot(
            token=BOT_TOKEN, # type: ignore
            default=DefaultBotProperties(parse_mode=ParseMode.HTML)
        )
        storage = MemoryStorage()
        dp = Dispatcher(storage=storage)

        # Anti-spam и активность пользователей
        dp.update.middleware(ThrottlingMiddleware(rate_limit=0.5))
        dp.update.middleware(ActivityMiddleware())

        for router in routers:
            dp.include_router(router)

        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Bot started, polling...")
        
        asyncio.create_task(start_payment_watcher(bot))
        
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            close_bot_session=True
        )
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    finally:
        logger.info("Bot stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Bot stopped by user")
