import pytest

from app.parser import parse_page


CALENDAR_HTML = """
<table>
  <tr><td>шапка сайта</td><td>меню</td></tr>
  <tr><td>институты</td><td>контакты</td></tr>
  <tr><td>новости</td><td>телефон</td></tr>
  <tr><td>общежитие</td><td>адрес</td></tr>
  <tr><td>поступление</td><td>абитуриенту</td></tr>
</table>
<table>
  <tr><th>Событие</th><th>Бюджет</th><th>Контракт</th></tr>
  <tr><td>Начало приема документов</td><td>20 июня</td><td>20 июня</td></tr>
  <tr><td>Публикация конкурсных списков</td><td>27 июля</td><td>17 августа</td></tr>
</table>
"""


def test_calendar_parser_takes_deadline_table():
    parsed = parse_page("calendar", CALENDAR_HTML)
    assert "Публикация конкурсных списков | 27 июля | 17 августа" in parsed.summary
    assert "шапка сайта" not in parsed.summary
    assert parsed.body == parsed.summary


def test_calendar_without_table_is_rejected():
    with pytest.raises(ValueError):
        parse_page("calendar", "<p>Сроки будут позже</p>")
