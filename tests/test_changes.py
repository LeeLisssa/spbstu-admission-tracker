from app.changes import make_message

URL = "https://www.spbstu.ru/abit/bachelor/oznakomitsya-with-the-regulations/plan-the-calendar-of-admission-to-the-1st-year/"


def test_first_snapshot_is_not_a_notification():
    assert make_message("Сроки", URL, "calendar", None, "Публикация | 27 июля", True) is None


def test_same_text_is_not_a_notification():
    text = "Публикация конкурсных списков | 27 июля"
    assert make_message("Сроки", URL, "calendar", text, text, False) is None


def test_calendar_message_contains_only_changed_line():
    old = "Событие | Бюджет\nПубликация конкурсных списков | 27 июля\nПриказ о зачислении | 7 августа"
    new = "Событие | Бюджет\nПубликация конкурсных списков | 28 июля\nПриказ о зачислении | 7 августа"
    text = make_message("Сроки приёма", URL, "calendar", old, new, True)
    assert text == f"Сроки приёма\nПубликация конкурсных списков | 28 июля\n{URL}"


