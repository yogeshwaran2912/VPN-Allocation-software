"""Report definitions shared by the Reports screen and the Excel export."""
import ipaddress
from datetime import datetime

from services import date_utils

REPORT_DAILY = "daily"
REPORT_DATE_WISE = "date_wise"
REPORT_CATEGORY_WISE = "category_wise"
REPORT_PC_WISE = "pc_wise"
REPORT_CANDIDATE_WISE = "candidate_wise"
REPORT_UPCOMING_EXAM = "upcoming_exam"

REPORT_TYPES = [
    (REPORT_DAILY, "Daily allocation report"),
    (REPORT_DATE_WISE, "Date-wise allocation report"),
    (REPORT_CATEGORY_WISE, "Category-wise allocation report"),
    (REPORT_PC_WISE, "PC/IP-wise allocation report"),
    (REPORT_CANDIDATE_WISE, "Candidate-wise allocation report"),
    (REPORT_UPCOMING_EXAM, "Upcoming exam / end-date report"),
]

REPORT_COLUMNS = [
    "Allocation ID", "Category", "PC", "PC IP Address", "Candidate Name", "Course",
    "Shift", "Shift Timing", "Starting Date", "Exam / Ending Date",
    "Phone Number", "Gmail ID", "Status",
]
DATE_COLUMNS = {"Starting Date", "Exam / Ending Date"}


def report_title(report_type):
    return dict(REPORT_TYPES)[report_type]


def _ip_key(a):
    return ipaddress.IPv4Address(a.ip_address)


SORT_KEYS = {
    REPORT_DAILY: lambda a: (a.category_id, _ip_key(a), a.shift_number),
    REPORT_DATE_WISE: lambda a: (a.starting_date, a.category_id, _ip_key(a), a.shift_number),
    REPORT_CATEGORY_WISE: lambda a: (a.category_id, _ip_key(a), a.shift_number, a.starting_date),
    REPORT_PC_WISE: lambda a: (_ip_key(a), a.starting_date, a.shift_number),
    REPORT_CANDIDATE_WISE: lambda a: (a.candidate_name.lower(), a.starting_date, a.shift_number),
    REPORT_UPCOMING_EXAM: lambda a: (a.ending_date, _ip_key(a), a.shift_number),
}


def generate_report(service, report_type, date_from, date_to=None, category_id=None,
                    pc_id=None, candidate_text=None, include_cancelled=False, now=None):
    if report_type not in SORT_KEYS:
        raise ValueError(f"Unknown report type: {report_type}")
    if report_type == REPORT_DAILY or date_to is None:
        date_to = date_from
    if date_to < date_from:
        raise ValueError("The 'To' date cannot be before the 'From' date.")

    if report_type == REPORT_UPCOMING_EXAM:
        allocations = service.search_allocations(
            text=candidate_text, category_id=category_id, pc_id=pc_id,
            exam_from=date_from, exam_to=date_to, include_cancelled=False, now=now,
        )
    else:
        allocations = service.search_allocations(
            text=candidate_text, category_id=category_id, pc_id=pc_id,
            date_from=date_from, date_to=date_to,
            include_cancelled=include_cancelled, now=now,
        )
    return sorted(allocations, key=SORT_KEYS[report_type])


def allocation_row(allocation, now=None):
    """Values in REPORT_COLUMNS order. Dates are returned as date objects."""
    a = allocation
    return [
        a.id, a.category_name, a.pc_label, a.ip_address, a.candidate_name, a.course,
        f"Shift {a.shift_number}", a.shift_timing_text, a.starting_date, a.ending_date,
        a.phone, a.gmail, a.display_status(now or datetime.now()),
    ]


def display_value(value):
    if hasattr(value, "strftime"):
        return date_utils.format_display_date(value)
    return "" if value is None else str(value)
