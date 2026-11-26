"""Automatic reminders.

Kinds (each sent at most once per booking and channel):
- start: the slot starts tomorrow (or today, if the software was closed yesterday)
- end:   the slot ends within 2 days
- exam:  the exam is tomorrow (or today)

Email reminders are sent automatically in the background. WhatsApp
reminders are listed on the Today board for one-click sending."""
from dataclasses import dataclass
from datetime import date

from database.models import STATUS_ACTIVE, Allocation
from services import date_utils
from services.allocation_service import ALLOCATION_SELECT
from services.settings_service import SettingsService

KINDS = {"start": "Slot starts", "end": "Slot ends", "exam": "Exam"}
WINDOW = {"start": 1, "end": 2, "exam": 1}  # days ahead the reminder becomes due
CH_EMAIL, CH_WHATSAPP = "email", "whatsapp"
SENT, FAILED, SKIPPED = "Sent", "Failed", "Skipped"
ENABLED_KEY = "reminders_enabled"


@dataclass(frozen=True)
class Reminder:
    allocation: Allocation
    kind: str

    @property
    def title(self):
        a = self.allocation
        from services.whatsapp_web import when
        day = {"start": a.starting_date, "end": a.ending_date, "exam": a.exam_date}[self.kind]
        return f"{KINDS[self.kind]} {when(day)}"


def enabled(db):
    return SettingsService(db).get(ENABLED_KEY, "1") == "1"


def set_enabled(db, on):
    SettingsService(db).set(ENABLED_KEY, "1" if on else "0")


def due_reminders(db, today=None):
    today = today or date.today()
    from datetime import timedelta
    iso = date_utils.to_iso_date
    lo = iso(today)
    hi = {k: iso(today + timedelta(days=d)) for k, d in WINDOW.items()}
    with db.read() as conn:
        rows = conn.execute(
            ALLOCATION_SELECT + " WHERE a.status = ? AND ("
            "(a.starting_date BETWEEN ? AND ?) OR (a.ending_date BETWEEN ? AND ?) OR "
            "(a.exam_date IS NOT NULL AND a.exam_date BETWEEN ? AND ?)) ORDER BY a.starting_date, a.id",
            (STATUS_ACTIVE, lo, hi["start"], lo, hi["end"], lo, hi["exam"])).fetchall()
    out = []
    for r in rows:
        a = Allocation.from_row(r)
        # A booking made today already got its confirmation: no "starts soon" reminder.
        if lo <= iso(a.starting_date) <= hi["start"] and (a.created_at or "")[:10] < lo:
            out.append(Reminder(a, "start"))
        if lo <= iso(a.ending_date) <= hi["end"]:
            out.append(Reminder(a, "end"))
        if a.exam_date and lo <= iso(a.exam_date) <= hi["exam"]:
            out.append(Reminder(a, "exam"))
    return out


def done_keys(db, channel):
    with db.read() as conn:
        rows = conn.execute("SELECT allocation_id, kind FROM v3_reminders WHERE channel = ? AND status IN (?, ?)",
                            (channel, SENT, SKIPPED)).fetchall()
    return {(r["allocation_id"], r["kind"]) for r in rows}


def pending(db, channel, today=None):
    done = done_keys(db, channel)
    return [r for r in due_reminders(db, today) if (r.allocation.id, r.kind) not in done]


def mark(db, allocation_id, kind, channel, status, error=None):
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO v3_reminders (allocation_id, kind, channel, status, at, error) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(allocation_id, kind, channel) DO UPDATE SET status = excluded.status, "
            "at = excluded.at, error = excluded.error",
            (allocation_id, kind, channel, status, date_utils.now_timestamp(), error))


def sent_today(db, channel, today=None):
    day = date_utils.to_iso_date(today or date.today())
    with db.read() as conn:
        return conn.execute("SELECT COUNT(*) FROM v3_reminders WHERE channel = ? AND status = ? AND at LIKE ?",
                            (channel, SENT, day + "%")).fetchone()[0]


def send_email_reminders(db, today=None, sender=None):
    """Send every pending email reminder. Returns (sent, failed). Runs on a worker thread."""
    from services import email_service
    if not enabled(db):
        return 0, 0
    settings = email_service.load_email_settings(db)
    if not settings.ready:
        return 0, 0
    send = sender or email_service.send_message
    sent = failed = 0
    for r in pending(db, CH_EMAIL, today):
        try:
            send(settings, email_service.build_reminder_email(r.allocation, settings, r.kind, today))
        except Exception as exc:
            mark(db, r.allocation.id, r.kind, CH_EMAIL, FAILED, email_service.friendly_error(exc))
            failed += 1
        else:
            mark(db, r.allocation.id, r.kind, CH_EMAIL, SENT)
            sent += 1
    return sent, failed
