import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher

from app.bot import build_router
from app.config import Config
from app.db import create_pool, ensure_schema
from app.monitor import monitor_loop


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    config = Config.from_env()
    pool = await create_pool(config.database_url)
    await ensure_schema(pool)
    bot = Bot(config.bot_token)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router(pool))
    task = asyncio.create_task(monitor_loop(bot, pool, config.poll_interval_seconds))
    try:
        await dispatcher.start_polling(bot)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await pool.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
