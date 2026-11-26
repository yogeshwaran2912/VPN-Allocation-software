from datetime import date, datetime

import pytest

from services import date_utils


@pytest.mark.parametrize("ending, expected", [
    (date(2026, 11, 15), date(2026, 11, 5)),
    (date(2026, 12, 10), date(2026, 11, 30)),
    (date(2026, 3, 5), date(2026, 2, 23)),     # across February (non-leap year)
    (date(2028, 3, 5), date(2028, 2, 24)),     # leap year
    (date(2027, 1, 4), date(2026, 12, 25)),    # across year end
])
def test_starting_date_is_ten_calendar_days_before(ending, expected):
    assert date_utils.compute_starting_date(ending) == expected


def test_starting_date_counts_weekends():
    # 10 calendar days, not working days: Sat 21 Nov 2026 -> Wed 11 Nov 2026.
    assert date_utils.compute_starting_date(date(2026, 11, 21)) == date(2026, 11, 11)


def test_shift_4_ends_next_day():
    start, end = date_utils.shift_session(date(2026, 11, 10), "23:30", "04:30")
    assert start == datetime(2026, 11, 10, 23, 30)
    assert end == datetime(2026, 11, 11, 4, 30)
    assert end > start


def test_same_day_shift():
    start, end = date_utils.shift_session(date(2026, 11, 10), "07:00", "12:00")
    assert (start, end) == (datetime(2026, 11, 10, 7), datetime(2026, 11, 10, 12))


def test_allocation_bounds_for_shift_4():
    first, last = date_utils.allocation_bounds(date(2026, 11, 5), date(2026, 11, 15), "23:30", "04:30")
    assert first == datetime(2026, 11, 5, 23, 30)
    assert last == datetime(2026, 11, 16, 4, 30)


def test_sessions_cover_every_day_inclusive():
    sessions = list(date_utils.iter_sessions(date(2026, 11, 5), date(2026, 11, 15), "07:00", "12:00"))
    assert len(sessions) == 11
    assert sessions[0][0].date() == date(2026, 11, 5)
    assert sessions[-1][0].date() == date(2026, 11, 15)


def test_shift_labels():
    assert date_utils.shift_label(1, "07:00", "12:00") == "Shift 1 — 07:00 AM to 12:00 PM"
    assert date_utils.shift_label(2, "12:30", "17:30") == "Shift 2 — 12:30 PM to 05:30 PM"
    assert date_utils.shift_label(3, "18:00", "23:00") == "Shift 3 — 06:00 PM to 11:00 PM"
    assert date_utils.shift_label(4, "23:30", "04:30") == "Shift 4 — 11:30 PM to 04:30 AM next day"
