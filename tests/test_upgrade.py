"""Booking lock / free slots, delete, email and theme features."""
import smtplib
import sqlite3
import time
from datetime import date

import pytest
from PySide6.QtCore import QDate

from database.connection import Database
from database.schema import init_db
from services import email_service, secret_store
from services.validation import ValidationError
from tests.conftest import make_input, pc_by_ip

# ------------------------------------------------------------ booking lock


def test_check_availability_and_free_from(service):
    pc = pc_by_ip(service, "172.25.254.11")
    service.create_allocation(make_input(service, shift=2, ending=date(2026, 11, 15)))  # 5-15 Nov
    # Any exam date whose 11-day period touches 5-15 Nov is blocked for Shift 2.
    for exam in (date(2026, 11, 10), date(2026, 11, 15), date(2026, 11, 25)):
        assert service.check_availability(pc.id, 2, exam)
    # 16-26 Nov is free; other shifts are free throughout.
    assert service.check_availability(pc.id, 2, date(2026, 11, 26)) == []
    assert service.check_availability(pc.id, 1, date(2026, 11, 15)) == []


def test_next_available_exam_date(service):
    pc = pc_by_ip(service, "172.25.254.11")
    service.create_allocation(make_input(service, shift=2, ending=date(2026, 11, 15)))
    service.create_allocation(make_input(service, shift=2, name="B", ending=date(2026, 11, 26),
                                         phone="9000000001", gmail="b@gmail.com"))
    # Both bookings must be skipped: first free start is 27 Nov -> exam 7 Dec.
    assert service.next_available_exam_date(pc.id, 2, date(2026, 11, 12)) == date(2026, 12, 7)
    assert service.next_available_exam_date(pc.id, 3, date(2026, 11, 12)) == date(2026, 11, 12)


def test_free_slots_cover_full_booking_period(service):
    pc = pc_by_ip(service, "172.25.254.11")
    service.create_allocation(make_input(service, shift=2, ending=date(2026, 11, 15)))  # 5-15 Nov
    free = service.get_free_slots(date(2026, 11, 16))
    assert pc in free[2][pc.category_id]  # 16-26 Nov is clear
    free = service.get_free_slots(date(2026, 10, 30))  # 30 Oct-9 Nov overlaps
    assert pc not in free[2][pc.category_id]
    assert pc in free[1][pc.category_id]
    assert sum(len(v) for v in free[1].values()) == 38


def test_dashboard_stats(service):
    service.create_allocation(make_input(service, ending=date(2026, 11, 15)))
    stats = service.get_dashboard_stats(date(2026, 11, 10))
    assert stats == {"total_pcs": 38, "total_slots": 152, "booked_today": 1,
                     "free_today": 151, "exams_this_week": 1}


# ------------------------------------------------------------------ delete


def test_delete_allocation_removes_record_and_unused_candidate(service, db):
    keep = service.create_allocation(make_input(service, shift=1))
    gone = service.create_allocation(make_input(service, shift=2, name="Temp",
                                                phone="9000000001", gmail="t@gmail.com"))
    service.delete_allocation(gone)
    assert service.get_allocation(gone) is None
    assert [a.id for a in service.search_allocations()] == [keep]
    with db.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0] == 1
    with pytest.raises(ValidationError):
        service.delete_allocation(gone)


def test_delete_frees_the_shift(service):
    a = service.create_allocation(make_input(service))
    service.delete_allocation(a)
    service.create_allocation(make_input(service, name="New", phone="9000000001", gmail="n@gmail.com"))


# --------------------------------------------------------------- migration


def test_migration_adds_email_columns_to_v1_database(tmp_path):
    path = tmp_path / "v1.db"
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE allocations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, category_id INTEGER NOT NULL, pc_id INTEGER NOT NULL,
        candidate_id INTEGER NOT NULL, course TEXT NOT NULL, shift_number INTEGER NOT NULL,
        shift_start_time TEXT NOT NULL, shift_end_time TEXT NOT NULL, starting_date TEXT NOT NULL,
        ending_date TEXT NOT NULL, actual_start TEXT NOT NULL, actual_end TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Active', cancel_reason TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
    conn.commit()
    conn.close()
    init_db(Database(path))
    conn = sqlite3.connect(path)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(allocations)")}
    conn.close()
    assert {"email_status", "email_sent_at", "email_error"} <= columns


# ------------------------------------------------------------------- email


def test_password_is_encrypted_at_rest(db):
    settings = email_service.EmailSettings(enabled=True, sender="lab@gmail.com",
                                           app_password="abcd efgh ijkl mnop")
    email_service.save_email_settings(db, settings)
    with db.read() as conn:
        stored = conn.execute("SELECT value FROM app_settings WHERE key = 'email_password'").fetchone()[0]
    assert "abcd" not in stored and stored.startswith(secret_store.PREFIX)
    loaded = email_service.load_email_settings(db)
    assert loaded.app_password == "abcd efgh ijkl mnop" and loaded.ready


def test_email_settings_validation():
    bad = email_service.EmailSettings(enabled=True, sender="nope", app_password="")
    assert len(email_service.validate_email_settings(bad)) == 2
    assert email_service.validate_email_settings(email_service.EmailSettings()) == []


def test_email_content(service):
    a = service.get_allocation(service.create_allocation(make_input(service, shift=4, name="Ravi <K>")))
    msg = email_service.build_allocation_email(
        a, email_service.EmailSettings(sender="lab@gmail.com", sender_name="VPN Lab"))
    assert msg["To"] == "ravi.kumar@gmail.com"
    assert "Confirmed" in msg["Subject"] and "Shift 4" in msg["Subject"]
    text = msg.get_body(("plain",)).get_content()
    for expected in ("172.25.254.11", "RHCSA-199", "05-Nov-2026", "15-Nov-2026",
                     "11:30 PM to 04:30 AM next day"):
        assert expected in text
    assert "Ravi &lt;K&gt;" in msg.get_body(("html",)).get_content()  # HTML-escaped


class FakeSMTP:
    sent = []
    fail_login = False

    def __init__(self, host, port, context=None, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        if FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
        self.login_args = (user, password)

    def send_message(self, msg):
        FakeSMTP.sent.append((self.login_args, msg))


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.sent = []
    FakeSMTP.fail_login = False
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def _enable_email(db):
    email_service.save_email_settings(db, email_service.EmailSettings(
        enabled=True, sender="lab@gmail.com", app_password="abcd efgh ijkl mnop"))


def test_send_allocation_email_records_sent(db, service, fake_smtp):
    _enable_email(db)
    new_id = service.create_allocation(make_input(service))
    ok, message = email_service.send_allocation_email(db, new_id)
    assert ok and "ravi.kumar@gmail.com" in message
    (login, msg), = fake_smtp.sent
    assert login == ("lab@gmail.com", "abcdefghijklmnop")  # spaces removed
    assert msg["To"] == "ravi.kumar@gmail.com"
    a = service.get_allocation(new_id)
    assert a.email_status == "Sent" and a.email_sent_at


def test_send_allocation_email_records_failure(db, service, fake_smtp):
    _enable_email(db)
    fake_smtp.fail_login = True
    new_id = service.create_allocation(make_input(service))
    ok, message = email_service.send_allocation_email(db, new_id)
    assert not ok and "App Password" in message
    assert service.get_allocation(new_id).email_status == "Failed"


def test_email_not_configured(db, service, fake_smtp):
    new_id = service.create_allocation(make_input(service))
    ok, _ = email_service.send_allocation_email(db, new_id)
    assert not ok and fake_smtp.sent == []
    assert service.get_allocation(new_id).email_status == "Not sent"


def test_dispatcher_sends_in_background(qapp, db, service, fake_smtp):
    from ui.background import EmailDispatcher
    _enable_email(db)
    new_id = service.create_allocation(make_input(service))
    results = []
    dispatcher = EmailDispatcher(db)
    dispatcher.finished.connect(lambda *args: results.append(args))
    dispatcher.send(new_id)
    deadline = time.time() + 10
    while not results and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    assert results and results[0][0] == new_id and results[0][1] is True


# ---------------------------------------------------------------------- UI


def test_form_shows_booked_and_blocks_save(qapp, service):
    from ui.allocation_form import AllocationForm
    service.create_allocation(make_input(service, shift=2, ending=date(2026, 11, 15)))
    form = AllocationForm(service, pc_by_ip(service, "172.25.254.11"))
    form.shift_combo.setCurrentIndex(form.shift_combo.findData(2))
    form.exam_date_edit.setDate(QDate(2026, 11, 20))
    assert "Booked" in form.availability_label.text()
    assert "16-Nov-2026" in form.availability_label.text()  # free again from
    assert not form.save_button.isEnabled()
    form._use_suggestion()
    assert form.exam_date_edit.date() == QDate(2026, 11, 26)
    assert form.save_button.isEnabled() and "Free" in form.availability_label.text()
    form.close()


def test_pc_card_shows_booked_shift_in_red(qapp, db, service):
    from ui.main_window import MainWindow
    service.create_allocation(make_input(service, shift=2, ending=date(2026, 11, 15)))
    window = MainWindow(db)
    pc = pc_by_ip(service, "172.25.254.11")
    window.open_category(pc.category_id)
    window.pc_screen.date_edit.setDate(QDate(2026, 11, 8))
    card = next(c for c in window.pc_screen.cards if c.pc.id == pc.id)
    assert card.shift_buttons[2].property("status") == "allocated"
    assert "BOOKED" in card.shift_buttons[2].text()
    assert card.shift_buttons[1].property("status") == "available"
    window.close()


def test_dashboard_kpis_use_real_data(qapp, db):
    from ui.main_window import MainWindow
    window = MainWindow(db)
    window.navigate("dashboard")
    stats = window.service.get_dashboard_stats(date.today())
    assert window.dashboard.k_free.value_label.text() == str(stats["free_today"])
    assert len(window.dashboard.chart.rows) == 4
    window.close()


def test_themes_build(qapp, tmp_path):
    from design.theme import theme
    from ui.styles import THEMES, build_stylesheet
    for mode in ("dark", "light"):
        theme().configure(mode=mode, emit=False)
        sheet = build_stylesheet(None, tmp_path)
        assert "QPushButton#shiftButton" in sheet and "chevron_" in sheet
    theme().configure(mode="dark", accent="teal", emit=False)
    assert theme().hex("teal") in build_stylesheet()
    assert set(THEMES) == {"Aurora Dark", "Aurora Light"}
