import logging
import re

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from app.db import (
    delete_place,
    delete_places_by_code,
    list_sources,
    register_user,
    save_place,
    subscribe,
    unsubscribe,
    user_places,
    user_sources,
    user_status,
)
from app.rating import (
    BASIS_BUDGET,
    direction_titles,
    format_position,
    load_direction,
    make_client,
    open_session,
)

log = logging.getLogger(__name__)

PAGE_SIZE = 6
DIRECTION_RE = re.compile(r"^\d{2}\.\d{2}\.\d{2}(?:_\d+)?$")
DEADLINE_BUTTONS = {
    "Сроки, бакалавриат": "bachelor-deadlines",
    "Сроки, магистратура": "master-deadlines",
}
MENU_TEXTS = set(DEADLINE_BUTTONS) | {"Место в списке", "Подписки", "Статус"}
BASIS_LABEL = {BASIS_BUDGET: "бюджет", "2": "контракт"}


class TrackPlace(StatesGroup):
    code = State()


def menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="Сроки, бакалавриат"),
                KeyboardButton(text="Сроки, магистратура"),
            ],
            [KeyboardButton(text="Место в списке")],
            [KeyboardButton(text="Подписки"), KeyboardButton(text="Статус")],
        ],
        resize_keyboard=True,
    )


def level_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Бакалавриат и специалитет, бюджет", callback_data="pg:bachelor:1:0")],
            [InlineKeyboardButton(text="Бакалавриат и специалитет, контракт", callback_data="pg:bachelor:2:0")],
            [InlineKeyboardButton(text="Магистратура, бюджет", callback_data="pg:master:1:0")],
            [InlineKeyboardButton(text="Магистратура, контракт", callback_data="pg:master:2:0")],
        ]
    )


def directions_keyboard(level: str, basis: str, titles: list[tuple[str, str]], page: int) -> InlineKeyboardMarkup:
    start = page * PAGE_SIZE
    rows = []
    for code, title in titles[start : start + PAGE_SIZE]:
        label = title if len(title) <= 60 else title[:59] + "…"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"dr:{level}:{basis}:{code}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="назад", callback_data=f"pg:{level}:{basis}:{page - 1}"))
    if start + PAGE_SIZE < len(titles):
        nav.append(InlineKeyboardButton(text="дальше", callback_data=f"pg:{level}:{basis}:{page + 1}"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_router(pool) -> Router:
    router = Router()

    async def track_place(message: Message, direction: str, applicant: str, basis: str) -> None:
        if message.from_user is None:
            return
        try:
            async with make_client() as client:
                await open_session(client)
                found = await load_direction(client, direction, basis)
        except Exception:
            log.exception("place %s", direction)
            await message.answer("Список недоступен.")
            return
        position = None if found is None else found.get(applicant)
        if position is None:
            await message.answer("В списке нет.")
            return
        await save_place(
            pool,
            message.from_user.id,
            direction,
            applicant,
            basis,
            position.place,
            position.score,
            position.status,
        )
        await message.answer(format_position(direction, applicant, position), reply_markup=menu_keyboard())

    async def show_subscriptions(message: Message) -> None:
        if message.from_user is None:
            return
        sources = await user_sources(pool, message.from_user.id)
        places = await user_places(pool, message.from_user.id)
        if not sources and not places:
            await message.answer("Нет подписок.")
            return
        lines = [f"{row['code']} — {row['title']}" for row in sources]
        buttons = []
        for row in sources:
            buttons.append(
                [InlineKeyboardButton(text=f"Снять {row['code']}"[:60], callback_data=f"rm:s:{row['code']}")]
            )
        for row in places:
            label = f"{row['direction_code']} {row['applicant_code']}, {BASIS_LABEL.get(row['basis'], row['basis'])}"
            lines.append(label)
            buttons.append(
                [InlineKeyboardButton(text=f"Снять {label}"[:60], callback_data=f"rm:p:{row['id']}")]
            )
        await message.answer("\n".join(lines)[:4000], reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

    async def show_status(message: Message) -> None:
        if message.from_user is None:
            return
        places = await user_places(pool, message.from_user.id)
        deadlines = await user_status(pool, message.from_user.id)
        if not places and not deadlines:
            await message.answer("Нет подписок.")
            return
        parts = []
        for row in places:
            basis = BASIS_LABEL.get(row["basis"], row["basis"])
            place = row["place"] or "ещё нет данных"
            lines = [f"{row['direction_code']} {row['applicant_code']}, {basis}", f"место {place}"]
            if row["score"]:
                lines.append(f"балл {row['score']}")
            if row["status"]:
                lines.append(row["status"])
            parts.append("\n".join(lines))
        for row in deadlines:
            summary = row["summary"] or "ещё нет данных"
            parts.append(f"{row['title']}\n{summary[:1500]}")
        await message.answer("\n\n".join(parts)[:4000])

    @router.message(CommandStart())
    async def start(message: Message, state: FSMContext) -> None:
        if message.from_user is None:
            return
        await state.clear()
        await register_user(pool, message.from_user.id)
        await message.answer("Готово.", reply_markup=menu_keyboard())

    @router.message(Command("sources"))
    async def sources(message: Message) -> None:
        rows = await list_sources(pool)
        await message.answer("\n".join(f"{row['code']} — {row['title']}" for row in rows))

    @router.message(Command("track"))
    async def track(message: Message, state: FSMContext) -> None:
        if message.from_user is None:
            return
        await state.clear()
        parts = (message.text or "").split()
        if len(parts) == 2:
            if await subscribe(pool, message.from_user.id, parts[1].lower()):
                await message.answer("Готово.", reply_markup=menu_keyboard())
            else:
                await message.answer("Источник не найден.")
            return
        if len(parts) == 3 and DIRECTION_RE.match(parts[1]) and parts[2].isdigit():
            await track_place(message, parts[1], parts[2], BASIS_BUDGET)
            return
        await message.answer("Нужен код.")

    @router.message(Command("untrack"))
    async def untrack(message: Message, state: FSMContext) -> None:
        if message.from_user is None:
            return
        await state.clear()
        parts = (message.text or "").split()
        if len(parts) == 2 and await unsubscribe(pool, message.from_user.id, parts[1].lower()):
            await message.answer("Готово.")
            return
        if len(parts) == 3 and await delete_places_by_code(pool, message.from_user.id, parts[1], parts[2]):
            await message.answer("Готово.")
            return
        await message.answer("Подписки нет.")

    @router.message(Command("list"))
    async def show_list(message: Message, state: FSMContext) -> None:
        await state.clear()
        await show_subscriptions(message)

    @router.message(Command("status"))
    async def status_command(message: Message, state: FSMContext) -> None:
        await state.clear()
        await show_status(message)

    @router.message(F.text.in_(tuple(DEADLINE_BUTTONS)))
    async def deadline_button(message: Message, state: FSMContext) -> None:
        if message.from_user is None or message.text is None:
            return
        await state.clear()
        await subscribe(pool, message.from_user.id, DEADLINE_BUTTONS[message.text])
        await message.answer("Готово.", reply_markup=menu_keyboard())

    @router.message(F.text == "Место в списке")
    async def place_button(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer("Очная форма", reply_markup=level_keyboard())

    @router.message(F.text == "Подписки")
    async def subs_button(message: Message, state: FSMContext) -> None:
        await state.clear()
        await show_subscriptions(message)

    @router.message(F.text == "Статус")
    async def status_button(message: Message, state: FSMContext) -> None:
        await state.clear()
        await show_status(message)

    @router.callback_query(F.data.startswith("pg:"))
    async def directions_page(query: CallbackQuery) -> None:
        parsed = _parse_page(query.data or "")
        await query.answer()
        if parsed is None or query.message is None:
            return
        level, basis, page = parsed
        try:
            async with make_client() as client:
                await open_session(client)
                titles = await direction_titles(client, level, basis)
        except Exception:
            log.exception("directions")
            await query.message.edit_text("Список недоступен.")
            return
        if not titles:
            await query.message.edit_text("Списка нет.")
            return
        last = max((len(titles) - 1) // PAGE_SIZE, 0)
        await query.message.edit_text(
            "Направление",
            reply_markup=directions_keyboard(level, basis, titles, min(page, last)),
        )

    @router.callback_query(F.data.startswith("dr:"))
    async def choose_direction(query: CallbackQuery, state: FSMContext) -> None:
        parsed = _parse_direction(query.data or "")
        await query.answer()
        if parsed is None or query.message is None:
            return
        _, basis, direction = parsed
        await state.set_state(TrackPlace.code)
        await state.update_data(direction=direction, basis=basis)
        await query.message.answer("Уникальный код поступающего")

    @router.message(TrackPlace.code)
    async def applicant_code(message: Message, state: FSMContext) -> None:
        if message.from_user is None:
            return
        text = (message.text or "").strip()
        if text in MENU_TEXTS:
            raise SkipHandler()
        if not text.isdigit():
            await message.answer("Нужен код.")
            return
        data = await state.get_data()
        await state.clear()
        await track_place(message, data["direction"], text, data["basis"])

    @router.callback_query(F.data.startswith("rm:"))
    async def remove_subscription(query: CallbackQuery) -> None:
        if query.from_user is None or not query.data:
            return
        await query.answer()
        kind, value = query.data.split(":", 2)[1:]
        if kind == "s":
            removed = await unsubscribe(pool, query.from_user.id, value)
        elif kind == "p" and value.isdigit():
            removed = await delete_place(pool, query.from_user.id, int(value))
        else:
            removed = False
        if query.message is not None:
            await query.message.answer("Готово." if removed else "Подписки нет.")

    return router


def _parse_page(data: str) -> tuple[str, str, int] | None:
    parts = data.split(":")
    if len(parts) != 4:
        return None
    _, level, basis, page = parts
    if level not in ("bachelor", "master") or basis not in ("1", "2") or not page.isdigit():
        return None
    return level, basis, int(page)


def _parse_direction(data: str) -> tuple[str, str, str] | None:
    parts = data.split(":", 3)
    if len(parts) != 4:
        return None
    _, level, basis, direction = parts
    if level not in ("bachelor", "master") or basis not in ("1", "2") or not DIRECTION_RE.match(direction):
        return None
    return level, basis, direction
