import asyncio

import asyncpg


async def create_pool(url: str) -> asyncpg.Pool:
    last_error = None
    for _ in range(20):
        try:
            return await asyncpg.create_pool(url)
        except (OSError, asyncpg.PostgresError) as exc:
            last_error = exc
            await asyncio.sleep(1)
    raise last_error


async def ensure_schema(pool: asyncpg.Pool) -> None:
    await pool.execute(
        """
        CREATE TABLE IF NOT EXISTS places (
            id BIGSERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            direction_code TEXT NOT NULL,
            applicant_code TEXT NOT NULL,
            basis TEXT NOT NULL,
            place TEXT,
            score TEXT,
            status TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, direction_code, applicant_code, basis)
        )
        """
    )
    await pool.execute("DELETE FROM sources WHERE code IN ('bachelor-lists', 'master-lists')")


async def register_user(pool: asyncpg.Pool, telegram_id: int) -> None:
    async with pool.acquire() as conn:
        await _ensure_user(conn, telegram_id)


async def list_sources(pool: asyncpg.Pool) -> list[asyncpg.Record]:
    return await pool.fetch("SELECT id, code, title, url, kind FROM sources ORDER BY code")


async def user_sources(pool: asyncpg.Pool, telegram_id: int) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT sources.code, sources.title
        FROM subscriptions
        JOIN users ON users.id = subscriptions.user_id
        JOIN sources ON sources.id = subscriptions.source_id
        WHERE users.telegram_id = $1
        ORDER BY sources.code
        """,
        telegram_id,
    )


async def user_status(pool: asyncpg.Pool, telegram_id: int) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT sources.title, snapshots.summary
        FROM subscriptions
        JOIN users ON users.id = subscriptions.user_id
        JOIN sources ON sources.id = subscriptions.source_id
        LEFT JOIN LATERAL (
            SELECT summary
            FROM snapshots
            WHERE snapshots.source_id = sources.id
            ORDER BY fetched_at DESC, id DESC
            LIMIT 1
        ) snapshots ON true
        WHERE users.telegram_id = $1
        ORDER BY sources.code
        """,
        telegram_id,
    )


async def subscribe(pool: asyncpg.Pool, telegram_id: int, code: str) -> bool:
    async with pool.acquire() as conn:
        user_id = await _ensure_user(conn, telegram_id)
        source_id = await conn.fetchval("SELECT id FROM sources WHERE code = $1", code)
        if source_id is None:
            return False
        await conn.execute(
            """
            INSERT INTO subscriptions (user_id, source_id)
            VALUES ($1, $2)
            ON CONFLICT DO NOTHING
            """,
            user_id,
            source_id,
        )
        return True


async def unsubscribe(pool: asyncpg.Pool, telegram_id: int, code: str) -> bool:
    result = await pool.execute(
        """
        DELETE FROM subscriptions
        USING users, sources
        WHERE subscriptions.user_id = users.id
          AND subscriptions.source_id = sources.id
          AND users.telegram_id = $1
          AND sources.code = $2
        """,
        telegram_id,
        code,
    )
    return result == "DELETE 1"


async def latest_snapshot(pool: asyncpg.Pool, source_id: int) -> asyncpg.Record | None:
    return await pool.fetchrow(
        """
        SELECT content_hash, summary
        FROM snapshots
        WHERE source_id = $1
        ORDER BY fetched_at DESC, id DESC
        LIMIT 1
        """,
        source_id,
    )


async def save_snapshot(pool: asyncpg.Pool, source_id: int, content_hash: str, summary: str) -> None:
    await pool.execute(
        """
        INSERT INTO snapshots (source_id, content_hash, summary)
        VALUES ($1, $2, $3)
        """,
        source_id,
        content_hash,
        summary,
    )


async def save_place(
    pool: asyncpg.Pool,
    telegram_id: int,
    direction: str,
    applicant: str,
    basis: str,
    place: str,
    score: str,
    status: str,
) -> None:
    async with pool.acquire() as conn:
        user_id = await _ensure_user(conn, telegram_id)
        await conn.execute(
            """
            INSERT INTO places (
                user_id, direction_code, applicant_code, basis, place, score, status
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (user_id, direction_code, applicant_code, basis)
            DO UPDATE SET
                place = EXCLUDED.place,
                score = EXCLUDED.score,
                status = EXCLUDED.status,
                updated_at = now()
            """,
            user_id,
            direction,
            applicant,
            basis,
            place,
            score,
            status,
        )


async def user_places(pool: asyncpg.Pool, telegram_id: int) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT places.id, places.direction_code, places.applicant_code,
               places.basis, places.place, places.score, places.status
        FROM places
        JOIN users ON users.id = places.user_id
        WHERE users.telegram_id = $1
        ORDER BY places.direction_code, places.applicant_code
        """,
        telegram_id,
    )


async def place_watches(pool: asyncpg.Pool) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT places.id, users.telegram_id, places.direction_code, places.applicant_code,
               places.basis, places.place, places.score, places.status
        FROM places
        JOIN users ON users.id = places.user_id
        ORDER BY places.direction_code, places.basis, places.applicant_code
        """
    )


async def update_place(pool: asyncpg.Pool, place_id: int, place: str, score: str, status: str) -> None:
    await pool.execute(
        """
        UPDATE places
        SET place = $2, score = $3, status = $4, updated_at = now()
        WHERE id = $1
        """,
        place_id,
        place,
        score,
        status,
    )


async def delete_place(pool: asyncpg.Pool, telegram_id: int, place_id: int) -> bool:
    result = await pool.execute(
        """
        DELETE FROM places
        USING users
        WHERE places.user_id = users.id
          AND users.telegram_id = $1
          AND places.id = $2
        """,
        telegram_id,
        place_id,
    )
    return result == "DELETE 1"


async def delete_places_by_code(pool: asyncpg.Pool, telegram_id: int, direction: str, applicant: str) -> bool:
    result = await pool.execute(
        """
        DELETE FROM places
        USING users
        WHERE places.user_id = users.id
          AND users.telegram_id = $1
          AND places.direction_code = $2
          AND places.applicant_code = $3
        """,
        telegram_id,
        direction,
        applicant,
    )
    return result != "DELETE 0"


async def subscribers(pool: asyncpg.Pool, source_id: int) -> list[int]:
    rows = await pool.fetch(
        """
        SELECT users.telegram_id
        FROM subscriptions
        JOIN users ON users.id = subscriptions.user_id
        WHERE subscriptions.source_id = $1
        ORDER BY users.telegram_id
        """,
        source_id,
    )
    return [row["telegram_id"] for row in rows]


async def _ensure_user(conn: asyncpg.Connection, telegram_id: int) -> int:
    user_id = await conn.fetchval("SELECT id FROM users WHERE telegram_id = $1", telegram_id)
    if user_id is None:
        user_id = await conn.fetchval(
            "INSERT INTO users (telegram_id) VALUES ($1) RETURNING id",
            telegram_id,
        )
    return user_id
