"""Plain data objects built from database rows."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from services import date_utils

STATUS_ACTIVE = "Active"
STATUS_CANCELLED = "Cancelled"
STATUS_COMPLETED = "Completed"  # derived for display, never stored


@dataclass(frozen=True)
class Category:
    id: int
    code: str
    name: str
    sort_order: int

    @classmethod
    def from_row(cls, row):
        return cls(row["id"], row["code"], row["name"], row["sort_order"])


@dataclass(frozen=True)
class PC:
    id: int
    category_id: int
    ip_address: str
    label: str
    sort_order: int
    is_active: bool
    username: str = ""
    password_stored: str = ""  # DPAPI-protected; read via .password

    @classmethod
    def from_row(cls, row):
        keys = row.keys()
        return cls(
            row["id"], row["category_id"], row["ip_address"], row["label"],
            row["sort_order"], bool(row["is_active"]),
            (row["username"] or "") if "username" in keys else "",
            (row["password"] or "") if "password" in keys else "",
        )

    @property
    def password(self):
        from services import secret_store
        return secret_store.unprotect(self.password_stored)


@dataclass(frozen=True)
class ShiftTemplate:
    shift_number: int
    start_time: str
    end_time: str

    @classmethod
    def from_row(cls, row):
        return cls(row["shift_number"], row["start_time"], row["end_time"])

    @property
    def ends_next_day(self):
        return date_utils.ends_next_day(self.start_time, self.end_time)

    @property
    def timing_text(self):
        return date_utils.shift_timing_text(self.start_time, self.end_time)

    @property
    def label(self):
        return date_utils.shift_label(self.shift_number, self.start_time, self.end_time)


@dataclass
class AllocationInput:
    """Values entered on the allocation form."""
    pc_id: int
    candidate_name: str
    shift_number: Optional[int]
    course: Optional[str]
    ending_date: Optional[date]
    phone: str
    gmail: str
    starting_date: Optional[date] = None  # set for no-exam bookings; overrides ending_date offset
    exam_date: Optional[date] = None      # V3: optional, independent of the booking period
    period_explicit: bool = False         # V3: use starting_date..ending_date exactly as given


@dataclass
class Allocation:
    id: int
    category_id: int
    category_name: str
    pc_id: int
    pc_label: str
    ip_address: str
    candidate_id: int
    candidate_name: str
    phone: str
    gmail: str
    course: str
    shift_number: int
    shift_start_time: str
    shift_end_time: str
    starting_date: date
    ending_date: date
    actual_start: datetime
    actual_end: datetime
    status: str
    cancel_reason: Optional[str]
    created_at: str
    updated_at: str
    email_status: Optional[str] = None
    email_sent_at: Optional[str] = None
    email_error: Optional[str] = None
    exam_date: Optional[date] = None
    whatsapp_status: Optional[str] = None
    whatsapp_error: Optional[str] = None
    pc_username: str = ""
    pc_password_stored: str = ""
    created_by: Optional[str] = None

    @property
    def pc_password(self):
        from services import secret_store
        return secret_store.unprotect(self.pc_password_stored)

    def days_left(self, today=None):
        """Days remaining in the booking period including today (0 when finished)."""
        today = today or date.today()
        if today > self.ending_date:
            return 0
        return (self.ending_date - max(today, self.starting_date)).days + 1

    @classmethod
    def from_row(cls, row):
        keys = row.keys()

        def opt(key):
            return row[key] if key in keys else None
        exam = opt("exam_date")
        return cls(
            exam_date=date_utils.from_iso_date(exam) if exam else None,
            whatsapp_status=opt("whatsapp_status"),
            whatsapp_error=opt("whatsapp_error"),
            pc_username=opt("pc_username") or "",
            pc_password_stored=opt("pc_password_stored") or "",
            created_by=opt("created_by"),
            email_status=row["email_status"] if "email_status" in keys else None,
            email_sent_at=row["email_sent_at"] if "email_sent_at" in keys else None,
            email_error=row["email_error"] if "email_error" in keys else None,
            id=row["id"],
            category_id=row["category_id"],
            category_name=row["category_name"],
            pc_id=row["pc_id"],
            pc_label=row["pc_label"],
            ip_address=row["ip_address"],
            candidate_id=row["candidate_id"],
            candidate_name=row["candidate_name"],
            phone=row["phone"],
            gmail=row["gmail"],
            course=row["course"],
            shift_number=row["shift_number"],
            shift_start_time=row["shift_start_time"],
            shift_end_time=row["shift_end_time"],
            starting_date=date_utils.from_iso_date(row["starting_date"]),
            ending_date=date_utils.from_iso_date(row["ending_date"]),
            actual_start=date_utils.from_iso_datetime(row["actual_start"]),
            actual_end=date_utils.from_iso_datetime(row["actual_end"]),
            status=row["status"],
            cancel_reason=row["cancel_reason"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def display_status(self, now=None):
        if self.status == STATUS_CANCELLED:
            return STATUS_CANCELLED
        now = now or datetime.now()
        return STATUS_COMPLETED if self.actual_end <= now else STATUS_ACTIVE

    @property
    def shift_timing_text(self):
        return date_utils.shift_timing_text(self.shift_start_time, self.shift_end_time)

    @property
    def shift_label(self):
        return date_utils.shift_label(self.shift_number, self.shift_start_time, self.shift_end_time)
