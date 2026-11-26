"""V3.3 services: repair dates, staff logins, activity log, one-click changes,
reminders, WhatsApp Web links, branded email + PDF slip, auto-backup and
the monthly summary."""
from datetime import date, datetime, timedelta
from urllib.parse import unquote

import pytest

from services import (
    activity_service, backup_service, email_service, maintenance_service, monthly_service,
    reminder_service, session, user_service, whatsapp_web,
)
from services.booking_service import BookingRequest, BookingService
from services.change_service import ChangeService
from services.validation import ConflictError, ValidationError
from tests.conftest import pc_by_ip

TODAY = date.today()
START = TODAY + timedelta(days=1)


@pytest.fixture(autouse=True)
def _no_login():
    session.set_user(None)
    yield
    session.set_user(None)


def book(db, phone="9876500001", course="CKA", start=START, ip=None, shift=None, **kw):
    b = BookingService(db)
    slots = b.free_slots(course, start)
    slot = next(s for s in slots if (ip is None or s.ip_address == ip) and (shift is None or s.shift_number == shift))
    return b.book(BookingRequest(phone=phone, name=kw.pop("name", "Asha"), gmail="asha@gmail.com",
                                 course=course, starting_date=start, **kw), slot)


# ----------------------------------------------------------------- repairs
def test_repair_blocks_free_slots_and_booking(db, service):
    pc = pc_by_ip(service, "172.25.254.228")
    maintenance_service.add_maintenance(db, pc.id, START, START + timedelta(days=3), "Fan noise")
    slots = BookingService(db).free_slots("CKA", START)
    assert {s.ip_address for s in slots} == {"172.25.254.230"}
    assert pc.id in maintenance_service.under_repair_on(db, START)
    # Moving a booking onto the machine under repair is refused with a clear reason.
    a_id = book(db, ip="172.25.254.230", shift=1)
    with pytest.raises(ConflictError) as exc:
        ChangeService(db).move_machine(a_id, pc.id)
    assert "under repair" in str(exc.value)
    m = maintenance_service.list_maintenance(db)[0]
    maintenance_service.remove_maintenance(db, m.id)
    assert len(BookingService(db).free_slots("CKA", START)) == 7


def test_repair_affected_bookings_listed(db, service):
    a_id = book(db, ip="172.25.254.228", shift=2)
    pc = pc_by_ip(service, "172.25.254.228")
    hits = maintenance_service.affected_bookings(db, pc.id, START + timedelta(days=2), START + timedelta(days=4))
    assert [a.id for a in hits] == [a_id]
    with pytest.raises(maintenance_service.MaintenanceError):
        maintenance_service.add_maintenance(db, pc.id, START, START - timedelta(days=1))


# ------------------------------------------------------------ staff logins
def test_users_first_admin_login_and_permissions(db):
    assert not user_service.has_users(db)
    with pytest.raises(user_service.UserError):
        user_service.create_user(db, "desk1", "Front Desk", "staff", "secret1")  # first must be admin
    admin_id = user_service.create_user(db, "admin", "Office Admin", "admin", "admin123")
    staff_id = user_service.create_user(db, "desk1", "Priya", "staff", "secret1")
    assert user_service.authenticate(db, "admin", "wrong") is None
    user = user_service.authenticate(db, "ADMIN", "admin123")  # username is not case-sensitive
    assert user is not None and user.is_admin
    with pytest.raises(user_service.UserError):
        user_service.set_active(db, admin_id, False)  # last admin
    with pytest.raises(user_service.UserError):
        user_service.create_user(db, "desk1", "Dup", "staff", "secret1")
    user_service.set_active(db, staff_id, False)
    assert user_service.authenticate(db, "desk1", "secret1") is None
    user_service.set_active(db, staff_id, True)
    user_service.reset_password(db, staff_id, "newpass1")
    staff = user_service.authenticate(db, "desk1", "newpass1")
    with db.read() as conn:
        stored = conn.execute("SELECT password_hash FROM v3_users WHERE id = ?", (staff_id,)).fetchone()[0]
    assert "newpass1" not in stored and len(stored) == 64

    # Front-desk staff cannot delete permanently; actions are logged under their name.
    session.set_user(staff)
    a_id = book(db)
    with pytest.raises(ValidationError):
        BookingService(db).allocations.delete_allocation(a_id)
    log = activity_service.list_activity(db)
    assert log[0].action == "Booked" and log[0].username == "desk1" and log[0].allocation_id == a_id
    assert BookingService(db).allocations.get_allocation(a_id).created_by == "desk1"


# --------------------------------------------------------- one-click changes
def test_extend_change_shift_and_move(db, service):
    changes = ChangeService(db)
    a_id = book(db, ip="172.25.254.228", shift=1)
    other = book(db, phone="9876500002", ip="172.25.254.228", shift=2, start=START + timedelta(days=12))

    new_end, problems = changes.check_extend(a_id, 1)
    assert not problems
    assert changes.extend(a_id, 1) == START + timedelta(days=11)

    # Shift 2 on this machine is busy later; extending far would clash with it only if same shift.
    opts = {o.key: o for o in changes.shift_options(a_id)}
    assert not opts[1].free and opts[1].reason == "Current shift"
    assert opts[3].free
    changes.change_shift(a_id, 3)
    assert service.get_allocation(a_id).shift_number == 3

    machines = changes.machine_options(a_id)
    assert machines and machines[0].free and "172.25.254.230" in machines[0].label
    changes.move_machine(a_id, machines[0].key)
    moved = service.get_allocation(a_id)
    assert moved.ip_address == "172.25.254.230" and moved.ending_date == START + timedelta(days=11)

    # Extending the other booking into an already-booked period is refused.
    blocker = book(db, phone="9876500003", ip="172.25.254.228", shift=2, start=START + timedelta(days=23))
    _, problems = changes.check_extend(other, 3)
    assert problems and "Booked by" in problems[0]
    with pytest.raises(ConflictError):
        changes.extend(other, 3)
    actions = [x.action for x in activity_service.list_activity(db)]
    assert {"Extended", "Shift changed", "Moved machine"} <= set(actions)
    assert blocker


# -------------------------------------------------------- payments removed
def test_no_payment_option_anywhere(qapp, db):
    from services.booking_service import BookingRequest as BR
    from ui.change_dialog import ChangeBookingDialog
    from ui.main_window import MainWindow
    assert not hasattr(BookingService(db).allocations, "set_payment")
    assert "fee_amount" not in BR.__dataclass_fields__
    a_id = book(db)
    dlg = ChangeBookingDialog(db, BookingService(db).allocations.get_allocation(a_id))
    assert [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())] == ["Extend", "Change shift", "Move machine"]
    dlg.close()
    window = MainWindow(db)
    assert not hasattr(window.form_page, "fee")
    window.close()


# -------------------------------------------------------------- reminders
def test_reminders_due_once_per_channel(db, service):
    # Created "yesterday" so the start reminder is due today.
    a_id = book(db, exam_date=START + timedelta(days=10))
    with db.transaction() as conn:
        conn.execute("UPDATE allocations SET created_at = ? WHERE id = ?",
                     ((TODAY - timedelta(days=3)).strftime("%Y-%m-%d 10:00:00"), a_id))
    due = reminder_service.pending(db, reminder_service.CH_EMAIL)
    assert [(r.allocation.id, r.kind) for r in due] == [(a_id, "start")]
    # 9 days later, the end (2 days ahead) and exam reminders are due.
    later = START + timedelta(days=8)
    kinds = {r.kind for r in reminder_service.pending(db, reminder_service.CH_EMAIL, today=later)}
    assert kinds == {"end"}
    kinds = {r.kind for r in reminder_service.pending(db, reminder_service.CH_EMAIL, today=START + timedelta(days=9))}
    assert kinds == {"end", "exam"}

    email_service.save_email_settings(db, email_service.EmailSettings(
        enabled=True, sender="lab@gmail.com", app_password="abcd efgh ijkl mnop"))
    sent = []
    assert reminder_service.send_email_reminders(db, sender=lambda st, m: sent.append(m)) == (1, 0)
    assert "starts tomorrow" in sent[0]["Subject"]
    assert reminder_service.send_email_reminders(db, sender=lambda st, m: sent.append(m)) == (0, 0)
    # WhatsApp is tracked separately.
    assert len(reminder_service.pending(db, reminder_service.CH_WHATSAPP)) == 1
    reminder_service.mark(db, a_id, "start", reminder_service.CH_WHATSAPP, reminder_service.SENT)
    assert reminder_service.pending(db, reminder_service.CH_WHATSAPP) == []
    reminder_service.set_enabled(db, False)
    assert reminder_service.send_email_reminders(db) == (0, 0)


def test_no_start_reminder_for_booking_made_today(db):
    book(db)
    assert reminder_service.pending(db, reminder_service.CH_EMAIL) == []


# ------------------------------------------------------- WhatsApp Web links
def test_whatsapp_web_links(db, service):
    a = service.get_allocation(book(db))
    text = whatsapp_web.booking_message(a, "Advantage Pro")
    url = whatsapp_web.chat_url(a.phone, text, "91", whatsapp_web.MODE_WEB)
    assert url.startswith("https://web.whatsapp.com/send?phone=919876500001&text=")
    assert "172.25.254" in unquote(url) and "Advantage Pro" in unquote(url)
    assert whatsapp_web.chat_url(a.phone, "hi", "91", whatsapp_web.MODE_APP) == \
        "whatsapp://send?phone=919876500001&text=hi"
    assert whatsapp_web.get_mode(db) == whatsapp_web.MODE_WEB  # default
    whatsapp_web.set_mode(db, "cloud")
    assert whatsapp_web.get_mode(db) == "cloud"
    msg = whatsapp_web.reminder_message(a, "start", today=TODAY)
    assert "starts tomorrow" in msg


# ------------------------------------------------------ email + PDF slip
def test_branded_email_with_logo_and_slip(qapp, db, service):
    a = service.get_allocation(book(db))
    settings = email_service.EmailSettings(sender="lab@gmail.com")
    msg = email_service.build_allocation_email(a, settings)
    assert "Advantage Pro" in msg["Subject"]
    html_part = msg.get_body(("html",))
    assert "cid:company-logo" in html_part.get_content()
    assert any(p.get_content_type() == "image/png" for p in msg.walk())
    assert email_service.attach_slip(msg, a)
    pdf = [p for p in msg.walk() if p.get_content_type() == "application/pdf"]
    assert pdf and pdf[0].get_content().startswith(b"%PDF") and len(pdf[0].get_content()) > 3000


# ------------------------------------------------------------ auto backup
def test_auto_backup_keeps_newest(db):
    paths = [backup_service.auto_backup(db, force=True) for _ in range(4)]
    assert all(p and p.exists() for p in paths)
    from services.settings_service import SettingsService
    SettingsService(db).set(backup_service.AUTO_KEEP_KEY, "2")
    backup_service.auto_backup(db, force=True)
    left = list(backup_service.auto_backup_folder(db).glob("auto_backup_*.db"))
    assert len(left) == 2
    # Not due again within the minimum interval.
    assert backup_service.auto_backup(db, min_hours=12) is None
    SettingsService(db).set(backup_service.AUTO_ENABLED_KEY, "0")
    assert backup_service.auto_backup(db) is None


# -------------------------------------------------------- monthly summary
def test_monthly_summary_and_excel(db, service, tmp_path):
    a_id = book(db)
    b_id = book(db, phone="9876500002", course="RHCSA-199")
    s = monthly_service.month_summary(db, START.year, START.month)
    assert s.running_bookings == 2 and s.candidates == 2 and s.new_bookings == 2
    assert s.busiest_shift is not None
    first, last = monthly_service.month_bounds(START.year, START.month)
    expected_days = (min(START + timedelta(days=10), last) - START).days + 1
    assert s.used == 2 * expected_days
    assert dict((c, n) for c, n in s.by_course) == {"CKA": 1, "RHCSA-199": 1}
    service.cancel_allocation(b_id, "Changed plan")
    s = monthly_service.month_summary(db, START.year, START.month)
    assert s.running_bookings == 1 and s.cancellations == 1
    path = monthly_service.export_month_to_excel(s, tmp_path / "month.xlsx")
    from openpyxl import load_workbook
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "Bookings"] and wb["Bookings"].max_row == 2
    assert monthly_service.shift_month(2026, 12, 1) == (2027, 1)
    assert monthly_service.shift_month(2026, 1, -1) == (2025, 12)
    assert a_id
