from app.rating import Position, format_change, format_position, pick_applicant, study_level

ROWS = [
    {"num": 1, "code": "111", "sum": 300, "comment_status": "К зачислению"},
    {"num": 12, "code": "222", "sum": 280, "comment_status": "В резерве"},
    {"num": 40, "code": "333", "sum": None, "comment_status": "Зачислен"},
]


def test_master_direction_is_detected():
    assert study_level("09.04.01") == "master"
    assert study_level("09.03.04") == "bachelor"
    assert study_level("08.05.01") == "bachelor"


def test_pick_applicant_returns_place_score_and_status():
    position = pick_applicant(ROWS, "222")
    assert position == Position("12", "280", "В резерве")


def test_missing_applicant_is_absent():
    assert pick_applicant(ROWS, "999") is None


def test_missing_score_stays_empty():
    position = pick_applicant(ROWS, "333")
    assert position is not None
    assert position.score == ""
    assert "балл" not in format_position("09.03.04", "333", position)


def test_place_change_message():
    position = Position("37", "280", "К зачислению")
    assert format_change("09.03.04", "222", "42", position) == (
        "09.03.04 222\nбыло 42, стало 37\nбалл 280\nК зачислению"
    )
