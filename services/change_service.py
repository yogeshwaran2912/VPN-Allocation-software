"""One-click changes to an existing booking: extend it, change its shift, or
move it to another machine. Every change goes through
AllocationService.update_allocation, so the same clash and repair checks
apply as for a new booking."""
from dataclasses import dataclass
from datetime import timedelta

from database.models import STATUS_CANCELLED, AllocationInput
from services import date_utils, maintenance_service
from services.allocation_service import AllocationService
from services.conflict_service import find_conflicts
from services.validation import ValidationError

fmt = date_utils.format_display_date


@dataclass(frozen=True)
class Option:
    """A shift or machine the booking could change to, and why not (if busy)."""
    key: int
    label: str
    free: bool
    reason: str = ""


class ChangeService:
    def __init__(self, db):
        self.db = db
        self.allocations = AllocationService(db)

    def _get(self, allocation_id):
        a = self.allocations.get_allocation(allocation_id)
        if a is None:
            raise ValidationError([f"Booking #{allocation_id} was not found."])
        if a.status == STATUS_CANCELLED:
            raise ValidationError(["A cancelled booking cannot be changed."])
        return a

    @staticmethod
    def _input(a, **changes):
        values = dict(pc_id=a.pc_id, candidate_name=a.candidate_name, shift_number=a.shift_number,
                      course=a.course, ending_date=a.ending_date, phone=a.phone, gmail=a.gmail,
                      starting_date=a.starting_date, exam_date=a.exam_date, period_explicit=True)
        values.update(changes)
        return AllocationInput(**values)

    # ------------------------------------------------------------- checks
    def _problems(self, a, pc_id, shift_number, start, end):
        """Why `a` cannot occupy pc_id/shift for start..end (empty list = it can)."""
        with self.db.read() as conn:
            timing = self.allocations._shift_timing(conn, shift_number, a.id)
            if timing is None:
                return ["That shift does not exist."]
            clashes = find_conflicts(conn, pc_id, start, end, *timing, exclude_allocation_id=a.id)
            repairs = maintenance_service.overlapping(conn, pc_id, start, end) \
                if (pc_id != a.pc_id or start != a.starting_date or end != a.ending_date) else []
        out = [f"Booked by {c.candidate_name} until {fmt(c.ending_date)}" for c in clashes]
        out += [f"Under repair {fmt(r.from_date)} → {fmt(r.to_date)}" for r in repairs]
        return out

    def check_extend(self, allocation_id, days):
        a = self._get(allocation_id)
        new_end = a.ending_date + timedelta(days=days)
        return new_end, self._problems(a, a.pc_id, a.shift_number, a.starting_date, new_end)

    def shift_options(self, allocation_id):
        a = self._get(allocation_id)
        options = []
        for s in self.allocations.list_shifts():
            if s.shift_number == a.shift_number:
                options.append(Option(s.shift_number, s.label, False, "Current shift"))
                continue
            problems = self._problems(a, a.pc_id, s.shift_number, a.starting_date, a.ending_date)
            options.append(Option(s.shift_number, s.label, not problems, "; ".join(problems)))
        return options

    def machine_options(self, allocation_id):
        """Machines that offer this course; free ones first."""
        a = self._get(allocation_id)
        with self.db.read() as conn:
            cats = {r["category_id"] for r in conn.execute(
                "SELECT category_id FROM courses WHERE name = ?", (a.course,)).fetchall()}
        cats.add(a.category_id)
        options = []
        for pc in self.allocations.list_pcs():
            if pc.category_id not in cats or pc.id == a.pc_id:
                continue
            problems = self._problems(a, pc.id, a.shift_number, a.starting_date, a.ending_date)
            options.append(Option(pc.id, f"{pc.label}  ·  {pc.ip_address}", not problems, "; ".join(problems)))
        options.sort(key=lambda o: (not o.free, o.label))
        return options

    # ------------------------------------------------------------ changes
    def extend(self, allocation_id, days):
        if days < 1:
            raise ValidationError(["Choose at least 1 extra day."])
        a = self._get(allocation_id)
        new_end = a.ending_date + timedelta(days=days)
        self.allocations.update_allocation(
            a.id, self._input(a, ending_date=new_end), action="Extended",
            details=f"{a.candidate_name}: ending date {fmt(a.ending_date)} → {fmt(new_end)} (+{days} day(s))")
        return new_end

    def change_shift(self, allocation_id, shift_number):
        a = self._get(allocation_id)
        if shift_number == a.shift_number:
            raise ValidationError(["That is already the booking's shift."])
        self.allocations.update_allocation(
            a.id, self._input(a, shift_number=shift_number), action="Shift changed",
            details=f"{a.candidate_name}: Shift {a.shift_number} → Shift {shift_number}")

    def move_machine(self, allocation_id, pc_id):
        a = self._get(allocation_id)
        if pc_id == a.pc_id:
            raise ValidationError(["The booking is already on that machine."])
        pc = self.allocations.get_pc(pc_id)
        self.allocations.update_allocation(
            a.id, self._input(a, pc_id=pc_id), action="Moved machine",
            details=f"{a.candidate_name}: {a.ip_address} → {pc.ip_address if pc else pc_id}")
