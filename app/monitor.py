import asyncio
import hashlib
import logging

from app.changes import make_message
from app.db import latest_snapshot, list_sources, place_watches, save_snapshot, subscribers, update_place
from app.parser import parse_page
from app.rating import Position, format_change, load_direction, make_client, open_session

log = logging.getLogger(__name__)


async def handle_page(bot, pool, source, html: str) -> None:
    message = await process_source(pool, source, html)
    if message is None:
        return
    for telegram_id in await subscribers(pool, source["id"]):
        try:
            await bot.send_message(telegram_id, message)
        except Exception:
            log.exception("send %s", telegram_id)


async def process_source(pool, source, html: str) -> str | None:
    parsed = parse_page(source["kind"], html)
    digest = hashlib.sha256(parsed.body.encode()).hexdigest()
    previous = await latest_snapshot(pool, source["id"])
    changed = previous is None or previous["content_hash"] != digest
    if not changed:
        return None
    await save_snapshot(pool, source["id"], digest, parsed.summary)
    previous_summary = None if previous is None else previous["summary"]
    return make_message(
        source["title"],
        source["url"],
        source["kind"],
        previous_summary,
        parsed.summary,
        changed,
    )


async def apply_position(bot, pool, watch, position: Position) -> None:
    old = watch["place"]
    if old and old != position.place:
        text = format_change(watch["direction_code"], watch["applicant_code"], old, position)
        try:
            await bot.send_message(watch["telegram_id"], text)
        except Exception:
            log.exception("send %s", watch["telegram_id"])
    if old != position.place or (watch["score"] or "") != position.score or (watch["status"] or "") != position.status:
        await update_place(pool, watch["id"], position.place, position.score, position.status)


async def poll_places(bot, pool, client) -> None:
    grouped: dict[tuple[str, str], list] = {}
    for watch in await place_watches(pool):
        grouped.setdefault((watch["direction_code"], watch["basis"]), []).append(watch)
    for (direction, basis), watches in grouped.items():
        try:
            found = await load_direction(client, direction, basis)
        except Exception:
            log.exception("list %s", direction)
            continue
        if found is None:
            continue
        for watch in watches:
            position = found.get(watch["applicant_code"])
            if position is None:
                continue
            await apply_position(bot, pool, watch, position)


async def monitor_loop(bot, pool, interval: int) -> None:
    async with make_client() as client:
        while True:
            try:
                await open_session(client)
            except Exception:
                log.exception("session")
            for source in await list_sources(pool):
                if source["kind"] != "calendar":
                    continue
                try:
                    response = await client.get(source["url"])
                    response.raise_for_status()
                    await handle_page(bot, pool, source, response.text)
                except Exception:
                    log.exception("source %s", source["code"])
            await poll_places(bot, pool, client)
            await asyncio.sleep(interval)
