"""V3 phone-first booking workflow.

Rules
- A phone number may hold only ONE open booking (Active and not yet finished,
  including upcoming ones). A new slot can be booked only after it ends.
- A booking always lasts BOOKING_DAYS days: Ending Date = Starting Date + 10.
- The exam date is optional and stored separately.
- Only machines in categories that offer the chosen course are offered, and
  only machine/shift slots free for the whole period.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

import config
from database.models import STATUS_ACTIVE, Allocation, AllocationInput
from services import activity_service, date_utils
from services.allocation_service import ALLOCATION_SELECT, AllocationService
from services.validation import ValidationError, normalize_phone, validate_phone

BOOKING_DAYS = config.STARTING_DATE_OFFSET_DAYS


class ActiveBookingError(ValidationError):
    def __init__(self, allocation):
        self.allocation = allocation
        super().__init__([
            "You have already booked 1 slot. Only after completing this slot can you book "
            f"another slot. Current slot ends on {date_utils.format_display_date(allocation.ending_date)}."
        ])


@dataclass(frozen=True)
class CourseOption:
    course: str
    category_id: int
    category_name: str

    @property
    def label(self):
        return f"{self.course}  ·  {self.category_name}"


@dataclass(frozen=True)
class Slot:
    pc_id: int
    pc_label: str
    ip_address: str
    category_id: int
    category_name: str
    shift_number: int
    shift_label: str
    timing_text: str


@dataclass
class BookingRequest:
    phone: str
    name: str
    gmail: str
    course: str
    starting_date: date
    exam_date: Optional[date] = None


def ending_date_for(starting_date):
    return starting_date + timedelta(days=BOOKING_DAYS)


class BookingService:
    def __init__(self, db):
        self.db = db
        self.allocations = AllocationService(db)

    # ------------------------------------------------------------- lookup
    @staticmethod
    def check_phone(phone):
        phone = normalize_phone(phone)
        error = validate_phone(phone)
        if error:
            raise ValidationError([error])
        return phone

    def _active_booking(self, conn, phone, now):
        row = conn.execute(
            ALLOCATION_SELECT + " WHERE c.phone = ? AND a.status = ? AND a.actual_end > ?"
            " ORDER BY a.actual_start LIMIT 1",
            (phone, STATUS_ACTIVE, date_utils.to_iso_datetime(now)),
        ).fetchone()
        return Allocation.from_row(row) if row else None

    def find_active_booking(self, phone, now=None):
        with self.db.read() as conn:
            return self._active_booking(conn, normalize_phone(phone), now or datetime.now())

    def history_for_phone(self, phone):
        with self.db.read() as conn:
            rows = conn.execute(ALLOCATION_SELECT + " WHERE c.phone = ? ORDER BY a.starting_date DESC",
                                (normalize_phone(phone),)).fetchall()
        return [Allocation.from_row(r) for r in rows]

    def known_candidate(self, phone):
        """Most recent name / Gmail stored for this phone (for pre-filling)."""
        with self.db.read() as conn:
            row = conn.execute("SELECT name, gmail FROM candidates WHERE phone = ? "
                               "ORDER BY updated_at DESC, id DESC LIMIT 1",
                               (normalize_phone(phone),)).fetchone()
        return (row["name"], row["gmail"]) if row else None

    def course_options(self):
        with self.db.read() as conn:
            rows = conn.execute(
                "SELECT c.name, c.category_id, cat.name AS category_name FROM courses c "
                "JOIN categories cat ON cat.id = c.category_id ORDER BY cat.sort_order, c.sort_order, c.id"
            ).fetchall()
        return [CourseOption(r["name"], r["category_id"], r["category_name"]) for r in rows]

    # -------------------------------------------------------------- slots
    def free_slots(self, course, starting_date):
        """Free machine/shift slots for the full 10-day period, limited to the
        categories that offer `course`."""
        categories = {o.category_id: o.category_name for o in self.course_options() if o.course == course}
        if not categories:
            return []
        shifts = {s.shift_number: s for s in self.allocations.list_shifts()}
        free = self.allocations.get_free_slots(starting_date)
        slots = []
        for shift_number in sorted(free):
            shift = shifts[shift_number]
            for category_id, pcs in free[shift_number].items():
                if category_id not in categories:
                    continue
                for pc in pcs:
                    slots.append(Slot(pc.id, pc.label, pc.ip_address, category_id,
                                      categories[category_id], shift_number, shift.label,
                                      shift.timing_text))
        return slots

    def next_free_start(self, course, after, max_days=60):
        """First starting date after `after` (within `max_days`) that has at
        least one free slot for `course`, or None."""
        for offset in range(1, max_days + 1):
            day = after + timedelta(days=offset)
            if self.free_slots(course, day):
                return day
        return None

    # -------------------------------------------------------------- write
    def book(self, request: BookingRequest, slot: Slot, now=None):
        """Create the booking atomically. Raises ActiveBookingError,
        ValidationError or ConflictError. Returns the allocation id."""
        now = now or datetime.now()
        phone = self.check_phone(request.phone)
        if request.starting_date < now.date():
            raise ValidationError(["Starting Date cannot be in the past."])
        data = AllocationInput(
            pc_id=slot.pc_id, candidate_name=request.name, shift_number=slot.shift_number,
            course=request.course, ending_date=ending_date_for(request.starting_date),
            phone=phone, gmail=request.gmail, starting_date=request.starting_date,
            exam_date=request.exam_date, period_explicit=True,
        )
        with self.db.transaction() as conn:
            existing = self._active_booking(conn, phone, now)
            if existing is not None:
                raise ActiveBookingError(existing)
            v = self.allocations._validate(conn, data)
            new_id = self.allocations._save(conn, v, v["shift"].start_time, v["shift"].end_time)
            activity_service.log(conn, "Booked", new_id, self.allocations._summary(v))
            return new_id
