from dataclasses import dataclass

import httpx

BASE = "https://my.spbstu.ru"
FORM_FULL_TIME = "2"
BASIS_BUDGET = "1"
BASIS_CONTRACT = "2"
LEVELS = {
    "bachelor": ("bachelor_competition_lists", "bachelor_enrolled_lists"),
    "master": ("master_competition_lists", "master_enrolled_lists"),
}


@dataclass(frozen=True)
class Position:
    place: str
    score: str
    status: str


def study_level(direction: str) -> str:
    parts = direction.split(".")
    if len(parts) > 1 and parts[1] == "04":
        return "master"
    return "bachelor"


def pick_applicant(rows: list[dict], code: str) -> Position | None:
    wanted = code.strip()
    for row in rows:
        if str(row.get("code", "")).strip() != wanted:
            continue
        score = row.get("sum")
        return Position(
            str(row.get("num", "")),
            "" if score is None else str(score),
            str(row.get("comment_status") or ""),
        )
    return None


def format_position(direction: str, applicant: str, position: Position) -> str:
    lines = [f"{direction} {applicant}", f"место {position.place}"]
    if position.score:
        lines.append(f"балл {position.score}")
    if position.status:
        lines.append(position.status)
    return "\n".join(lines)


def format_change(direction: str, applicant: str, old_place: str, position: Position) -> str:
    lines = [f"{direction} {applicant}", f"было {old_place}, стало {position.place}"]
    if position.score:
        lines.append(f"балл {position.score}")
    if position.status:
        lines.append(position.status)
    return "\n".join(lines)


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=30,
        follow_redirects=True,
        headers={"User-Agent": "admission-monitor/1.0", "Accept-Language": "ru"},
    )


async def open_session(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{BASE}/home/abit/")
    response.raise_for_status()


async def direction_titles(client: httpx.AsyncClient, level: str, basis: str) -> list[tuple[str, str]]:
    for education_level in LEVELS[level]:
        codes = await _code_list(client, education_level, basis)
        titles = []
        seen = set()
        for item in codes:
            title = str(item.get("title", "")).strip()
            code = title.split()[0] if title else ""
            if not code or code in seen:
                continue
            seen.add(code)
            titles.append((code, title))
        if titles:
            return titles
    return []


async def load_direction(
    client: httpx.AsyncClient,
    direction: str,
    basis: str,
) -> dict[str, Position] | None:
    for education_level in LEVELS[study_level(direction)]:
        codes = await _code_list(client, education_level, basis)
        match = next((item for item in codes if str(item.get("title", "")).split()[0] == direction), None)
        if match is None:
            continue
        rows = await _rows(client, education_level, basis, match["id"])
        found = {}
        for row in rows:
            code = str(row.get("code", "")).strip()
            position = pick_applicant([row], code)
            if code and position is not None:
                found[code] = position
        return found
    return None


async def _code_list(client: httpx.AsyncClient, education_level: str, basis: str) -> list[dict]:
    response = await client.post(
        f"{BASE}/home/get-code-list",
        headers={"Content-Type": "application/json", "Referer": f"{BASE}/"},
        json={"id_1": FORM_FULL_TIME, "id_2": basis, "education_level": education_level},
    )
    response.raise_for_status()
    return response.json().get("code_list") or []


async def _rows(client: httpx.AsyncClient, education_level: str, basis: str, direction_id) -> list[dict]:
    response = await client.get(
        f"{BASE}/home/get-abit-list",
        params={
            "filter_1": FORM_FULL_TIME,
            "filter_2": basis,
            "filter_3": str(direction_id),
            "education_level": education_level,
        },
    )
    response.raise_for_status()
    return response.json().get("results") or []
