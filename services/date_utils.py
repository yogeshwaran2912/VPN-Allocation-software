"""Date and shift-time calculations, including overnight shifts."""
from datetime import date, datetime, timedelta

import config

ISO_DATE = "%Y-%m-%d"
ISO_DATETIME = "%Y-%m-%d %H:%M"
DISPLAY_DATE = "%d-%b-%Y"


def compute_starting_date(ending_date):
    """Starting Date = Exam / Ending Date minus 10 calendar days."""
    if isinstance(ending_date, datetime):
        ending_date = ending_date.date()
    if not isinstance(ending_date, date):
        raise TypeError("ending_date must be a date")
    return ending_date - timedelta(days=config.STARTING_DATE_OFFSET_DAYS)


def parse_hhmm(value):
    return datetime.strptime(value, "%H:%M").time()


def ends_next_day(start_time, end_time):
    return parse_hhmm(end_time) <= parse_hhmm(start_time)


def shift_session(day, start_time, end_time):
    """Actual (start, end) datetimes of a shift beginning on `day`.

    An end time at or before the start time rolls over to the next day, so
    Shift 4 starting 10 Nov 23:30 ends 11 Nov 04:30.
    """
    start = datetime.combine(day, parse_hhmm(start_time))
    end = datetime.combine(day, parse_hhmm(end_time))
    if end <= start:
        end += timedelta(days=1)
    return start, end


def iter_sessions(starting_date, ending_date, start_time, end_time):
    """One session per calendar day from starting_date to ending_date inclusive."""
    day = starting_date
    while day <= ending_date:
        yield shift_session(day, start_time, end_time)
        day += timedelta(days=1)


def allocation_bounds(starting_date, ending_date, start_time, end_time):
    """Start of the first session and end of the last session."""
    first_start, _ = shift_session(starting_date, start_time, end_time)
    _, last_end = shift_session(ending_date, start_time, end_time)
    return first_start, last_end


def intervals_overlap(start_a, end_a, start_b, end_b):
    return start_a < end_b and end_a > start_b


def format_time_12h(value):
    return datetime.strptime(value, "%H:%M").strftime("%I:%M %p")


def shift_timing_text(start_time, end_time):
    text = f"{format_time_12h(start_time)} to {format_time_12h(end_time)}"
    if ends_next_day(start_time, end_time):
        text += " next day"
    return text


def shift_label(shift_number, start_time, end_time):
    return f"Shift {shift_number} — {shift_timing_text(start_time, end_time)}"


def to_iso_date(value):
    return value.strftime(ISO_DATE)


def from_iso_date(value):
    return datetime.strptime(value, ISO_DATE).date()


def to_iso_datetime(value):
    return value.strftime(ISO_DATETIME)


def from_iso_datetime(value):
    return datetime.strptime(value, ISO_DATETIME)


def format_display_date(value):
    return value.strftime(DISPLAY_DATE) if value else ""


def now_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
