from dataclasses import dataclass

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class Parsed:
    body: str
    summary: str


def parse_page(kind: str, html: str) -> Parsed:
    if kind == "calendar":
        text = _calendar_text(html)
        return Parsed(text, text)
    raise ValueError(f"неизвестный тип страницы: {kind}")


def _calendar_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    options = []
    for table in soup.find_all("table"):
        lines = _table_lines(table)
        if len(lines) >= 2:
            options.append(lines)
    if not options:
        raise ValueError("на странице нет таблицы сроков")
    lines = max(options, key=_calendar_score)
    return "\n".join(lines)


def _calendar_score(lines: list[str]) -> tuple[int, int]:
    text = "\n".join(lines).lower()
    hits = sum(word in text for word in ("конкурс", "прием", "приём", "зачисл"))
    return hits, len(lines)


def _table_lines(table) -> list[str]:
    lines = []
    for tr in table.find_all("tr"):
        cells = []
        for cell in tr.find_all(["th", "td"]):
            text = " ".join(cell.get_text(" ", strip=True).split())
            if text:
                cells.append(text)
        if cells:
            lines.append(" | ".join(cells))
    return lines
