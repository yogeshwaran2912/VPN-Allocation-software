"""Monthly summary: bookings and usage by category / shift / course.

Usage counts machine-shift-days: one booking on one machine in one shift for
one day = 1. Capacity = active machines x shifts x days in the month."""
import calendar
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from database.models import STATUS_CANCELLED, Allocation
from services import date_utils
from services.allocation_service import ALLOCATION_SELECT, AllocationService


@dataclass
class MonthSummary:
    year: int
    month: int
    days: int
    new_bookings: int = 0
    running_bookings: int = 0
    cancellations: int = 0
    candidates: int = 0
    used: int = 0
    capacity: int = 0
    by_category: list = field(default_factory=list)   # (name, used, capacity)
    by_shift: list = field(default_factory=list)      # (label, used, capacity)
    by_course: list = field(default_factory=list)     # (course, bookings)
    rows: list = field(default_factory=list)          # allocations running in the month

    @property
    def title(self):
        return f"{calendar.month_name[self.month]} {self.year}"

    @property
    def utilisation(self):
        return round(100 * self.used / self.capacity) if self.capacity else 0

    @property
    def busiest_shift(self):
        """(label, used) of the most used shift, or None."""
        best = max(self.by_shift, key=lambda r: r[1], default=None)
        return (best[0], best[1]) if best and best[1] else None


def month_bounds(year, month):
    first = date(year, month, 1)
    return first, date(year, month, calendar.monthrange(year, month)[1])


def shift_month(year, month, delta):
    m = year * 12 + (month - 1) + delta
    return m // 12, m % 12 + 1


def month_summary(db, year, month):
    first, last = month_bounds(year, month)
    s = MonthSummary(year, month, (last - first).days + 1)
    service = AllocationService(db)
    lo, hi = date_utils.to_iso_date(first), date_utils.to_iso_date(last)
    with db.read() as conn:
        rows = [Allocation.from_row(r) for r in conn.execute(
            ALLOCATION_SELECT + " WHERE a.starting_date <= ? AND a.ending_date >= ? "
            "ORDER BY a.starting_date, a.id", (hi, lo)).fetchall()]
        s.new_bookings = conn.execute(
            "SELECT COUNT(*) FROM allocations WHERE substr(created_at, 1, 10) BETWEEN ? AND ?",
            (lo, hi)).fetchone()[0]
        s.cancellations = conn.execute(
            "SELECT COUNT(*) FROM allocations WHERE status = ? AND substr(updated_at, 1, 10) BETWEEN ? AND ?",
            (STATUS_CANCELLED, lo, hi)).fetchone()[0]

    live = [a for a in rows if a.status != STATUS_CANCELLED]
    s.rows = live
    s.running_bookings = len(live)
    s.candidates = len({a.phone for a in live})

    shifts = service.list_shifts()
    categories = service.list_categories()
    pcs = service.list_pcs()
    per_cat_pcs = Counter(pc.category_id for pc in pcs)
    cat_used, shift_used, courses = Counter(), Counter(), Counter()
    for a in live:
        overlap = (min(a.ending_date, last) - max(a.starting_date, first)).days + 1
        if overlap <= 0:
            continue
        cat_used[a.category_id] += overlap
        shift_used[a.shift_number] += overlap
        courses[a.course] += 1

    for cat in categories:
        cap = per_cat_pcs[cat.id] * len(shifts) * s.days
        s.by_category.append((cat.name, cat_used[cat.id], cap))
    for sh in shifts:
        s.by_shift.append((f"Shift {sh.shift_number} · {sh.timing_text}", shift_used[sh.shift_number],
                           len(pcs) * s.days))
    s.by_course = courses.most_common()
    s.used = sum(cat_used.values())
    s.capacity = len(pcs) * len(shifts) * s.days
    return s


def export_month_to_excel(summary, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    import config
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    bold, head = Font(bold=True), PatternFill("solid", fgColor="0E9C90")
    ws.append([f"{config.COMPANY_NAME} · Monthly report · {summary.title}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    for label, value in (("New bookings made", summary.new_bookings),
                         ("Bookings running in the month", summary.running_bookings),
                         ("Cancellations", summary.cancellations),
                         ("Different candidates", summary.candidates),
                         ("Machine usage", f"{summary.utilisation}% ({summary.used} of {summary.capacity} "
                                           "machine-shift-days)")):
        ws.append([label, value])
        ws.cell(ws.max_row, 1).font = bold
    for title, header, data in (("By category", ["Category", "Used", "Capacity", "Usage %"], summary.by_category),
                                ("By shift", ["Shift", "Used", "Capacity", "Usage %"], summary.by_shift)):
        ws.append([])
        ws.append([title])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
        ws.append(header)
        for c in range(1, len(header) + 1):
            ws.cell(ws.max_row, c).font = Font(bold=True, color="FFFFFF")
            ws.cell(ws.max_row, c).fill = head
        for name, used, cap in data:
            ws.append([name, used, cap, round(100 * used / cap) if cap else 0])
    ws.append([])
    ws.append(["Bookings by course"])
    ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
    for course, n in summary.by_course:
        ws.append([course, n])
    ws.column_dimensions["A"].width = 40
    for col in "BCD":
        ws.column_dimensions[col].width = 16

    rows = wb.create_sheet("Bookings")
    header = ["ID", "Candidate", "Phone", "Course", "Category", "Machine", "IP", "Shift", "Start", "End",
              "Booked by"]
    rows.append(header)
    for c in range(1, len(header) + 1):
        rows.cell(1, c).font = Font(bold=True, color="FFFFFF")
        rows.cell(1, c).fill = head
    for a in summary.rows:
        rows.append([a.id, a.candidate_name, a.phone, a.course, a.category_name, a.pc_label, a.ip_address,
                     a.shift_number, a.starting_date, a.ending_date, a.created_by or ""])
    for i, w in enumerate((8, 24, 14, 14, 18, 10, 16, 8, 13, 13, 14), start=1):
        rows.column_dimensions[chr(64 + i)].width = w
    for r in range(2, rows.max_row + 1):
        for c in (9, 10):
            rows.cell(r, c).number_format = "dd-mmm-yyyy"
    tmp = str(path) + ".tmp"
    wb.save(tmp)
    import os
    os.replace(tmp, path)
    return path
