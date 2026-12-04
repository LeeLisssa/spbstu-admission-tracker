import os

import asyncpg

from app.db import ensure_schema
from app.monitor import apply_position, handle_page
from app.rating import Position

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://app:app@localhost:5432/admission",
)
TELEGRAM_ID = 900000001

HTML_V1 = """
<table>
  <tr><th>Событие</th><th>Дата</th></tr>
  <tr><td>Публикация конкурсных списков</td><td>27 июля</td></tr>
</table>
"""

HTML_V2 = """
<table>
  <tr><th>Событие</th><th>Дата</th></tr>
  <tr><td>Публикация конкурсных списков</td><td>28 июля</td></tr>
</table>
"""


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))


async def _cleanup(pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM sources WHERE code = 'test-calendar'")
        await conn.execute("DELETE FROM users WHERE telegram_id = $1", TELEGRAM_ID)


async def _snapshot_count(pool, source_id: int) -> int:
    return await pool.fetchval(
        "SELECT count(*) FROM snapshots WHERE source_id = $1",
        source_id,
    )


async def test_subscriber_is_notified_when_deadline_changes():
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=2)
    try:
        await _cleanup(pool)
        source_id = await pool.fetchval(
            """
            INSERT INTO sources (code, title, url, kind)
            VALUES ('test-calendar', 'Сроки теста', 'http://example.test/calendar', 'calendar')
            RETURNING id
            """,
        )
        user_id = await pool.fetchval(
            "INSERT INTO users (telegram_id) VALUES ($1) RETURNING id",
            TELEGRAM_ID,
        )
        await pool.execute(
            "INSERT INTO subscriptions (user_id, source_id) VALUES ($1, $2)",
            user_id,
            source_id,
        )
        source = {
            "id": source_id,
            "title": "Сроки теста",
            "url": "http://example.test/calendar",
            "kind": "calendar",
        }
        bot = FakeBot()

        await handle_page(bot, pool, source, HTML_V1)
        assert bot.sent == []
        assert await _snapshot_count(pool, source_id) == 1

        await handle_page(bot, pool, source, HTML_V1)
        assert bot.sent == []
        assert await _snapshot_count(pool, source_id) == 1

        await handle_page(bot, pool, source, HTML_V2)
        assert bot.sent == [
            (
                TELEGRAM_ID,
                "Сроки теста\n"
                "Публикация конкурсных списков | 28 июля\n"
                "http://example.test/calendar",
            )
        ]
        assert await _snapshot_count(pool, source_id) == 2
    finally:
        await _cleanup(pool)
        await pool.close()


async def test_subscriber_is_notified_when_place_changes():
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=2)
    telegram_id = 900000002
    try:
        await ensure_schema(pool)
        await pool.execute("DELETE FROM users WHERE telegram_id = $1", telegram_id)
        await pool.execute(
            "INSERT INTO users (telegram_id) VALUES ($1)",
            telegram_id,
        )
        place_id = await pool.fetchval(
            """
            INSERT INTO places (
                user_id, direction_code, applicant_code, basis, place, score, status
            )
            SELECT id, '09.03.04', '222', '1', '42', '270', 'К зачислению'
            FROM users WHERE telegram_id = $1
            RETURNING id
            """,
            telegram_id,
        )
        watch = {
            "id": place_id,
            "telegram_id": telegram_id,
            "direction_code": "09.03.04",
            "applicant_code": "222",
            "place": "42",
            "score": "270",
            "status": "К зачислению",
        }
        bot = FakeBot()
        await apply_position(bot, pool, watch, Position("37", "280", "К зачислению"))
        assert bot.sent == [
            (
                telegram_id,
                "09.03.04 222\nбыло 42, стало 37\nбалл 280\nК зачислению",
            )
        ]
        stored = await pool.fetchrow("SELECT place, score FROM places WHERE id = $1", place_id)
        assert stored["place"] == "37"
        assert stored["score"] == "280"

        watch["place"] = "37"
        watch["score"] = "280"
        await apply_position(bot, pool, watch, Position("37", "280", "К зачислению"))
        assert len(bot.sent) == 1
    finally:
        await pool.execute("DELETE FROM users WHERE telegram_id = $1", telegram_id)
        await pool.close()
