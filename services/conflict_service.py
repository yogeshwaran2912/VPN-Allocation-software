"""Overlap detection between allocations on the same PC.

An allocation occupies one shift session per day from its Starting Date to
its Exam / Ending Date. Two allocations conflict when any of their sessions
overlap in real time: existing_start < new_end AND existing_end > new_start.
Comparing actual datetimes handles Shift 4 crossing midnight and sessions
that overlap across different calendar dates.
"""
from dataclasses import dataclass
from datetime import date, datetime

from database.models import STATUS_CANCELLED
from services import date_utils


@dataclass(frozen=True)
class Conflict:
    allocation_id: int
    pc_label: str
    ip_address: str
    candidate_name: str
    shift_number: int
    shift_start_time: str
    shift_end_time: str
    starting_date: date
    ending_date: date
    overlap_start: datetime

    def describe(self):
        fmt = date_utils.format_display_date
        timing = date_utils.shift_timing_text(self.shift_start_time, self.shift_end_time)
        return (
            f"PC {self.ip_address} ({self.pc_label}) is already allocated to "
            f"{self.candidate_name} (allocation #{self.allocation_id}) in "
            f"Shift {self.shift_number} ({timing}) from {fmt(self.starting_date)} "
            f"to {fmt(self.ending_date)}. First overlapping session: "
            f"{self.overlap_start.strftime('%d-%b-%Y %I:%M %p')}."
        )


def find_conflicts(conn, pc_id, starting_date, ending_date, start_time, end_time,
                   exclude_allocation_id=None):
    new_sessions = list(iter_sessions_safe(starting_date, ending_date, start_time, end_time))
    if not new_sessions:
        return []
    new_start, new_end = new_sessions[0][0], new_sessions[-1][1]

    # Coarse filter on overall bounds, then exact per-session comparison.
    rows = conn.execute(
        """
        SELECT a.id, a.shift_number, a.shift_start_time, a.shift_end_time,
               a.starting_date, a.ending_date, c.name AS candidate_name,
               p.ip_address, p.label AS pc_label
        FROM allocations a
        JOIN candidates c ON c.id = a.candidate_id
        JOIN pcs p ON p.id = a.pc_id
        WHERE a.pc_id = ?
          AND a.status != ?
          AND a.actual_start < ?
          AND a.actual_end > ?
          AND (? IS NULL OR a.id != ?)
        ORDER BY a.actual_start
        """,
        (
            pc_id, STATUS_CANCELLED,
            date_utils.to_iso_datetime(new_end), date_utils.to_iso_datetime(new_start),
            exclude_allocation_id, exclude_allocation_id,
        ),
    ).fetchall()

    conflicts = []
    for row in rows:
        existing_sessions = date_utils.iter_sessions(
            date_utils.from_iso_date(row["starting_date"]),
            date_utils.from_iso_date(row["ending_date"]),
            row["shift_start_time"], row["shift_end_time"],
        )
        overlap = first_overlap(new_sessions, existing_sessions)
        if overlap is not None:
            conflicts.append(Conflict(
                allocation_id=row["id"],
                pc_label=row["pc_label"],
                ip_address=row["ip_address"],
                candidate_name=row["candidate_name"],
                shift_number=row["shift_number"],
                shift_start_time=row["shift_start_time"],
                shift_end_time=row["shift_end_time"],
                starting_date=date_utils.from_iso_date(row["starting_date"]),
                ending_date=date_utils.from_iso_date(row["ending_date"]),
                overlap_start=overlap,
            ))
    return conflicts


def iter_sessions_safe(starting_date, ending_date, start_time, end_time):
    if ending_date < starting_date:
        return iter(())
    return date_utils.iter_sessions(starting_date, ending_date, start_time, end_time)


def first_overlap(new_sessions, existing_sessions):
    """Return the start of the first overlapping existing session, or None."""
    for ex_start, ex_end in existing_sessions:
        for new_start, new_end in new_sessions:
            if new_start >= ex_end:
                break  # new_sessions are in time order
            if date_utils.intervals_overlap(ex_start, ex_end, new_start, new_end):
                return ex_start
    return None
