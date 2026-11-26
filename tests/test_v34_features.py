"""V3.4: PC-day tracker, read-only person details, Gmail in the browser,
WhatsApp Web link, shorter menu."""
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from tests.conftest import make_input


def test_slot_days_counts_completed_days():
    from components.widgets import slot_days
    start = date(2026, 11, 10)
    end = start + timedelta(days=10)          # normal booking: 11 days
    assert slot_days(start, end, start) == (11, 0)            # first day: nothing over yet
    assert slot_days(start, end, start + timedelta(days=3)) == (11, 3)  # 3 days over = 3 X
    assert slot_days(start, end, end) == (11, 10)             # last day: 1 still to go
    assert slot_days(start, end, end + timedelta(days=5)) == (11, 11)
    assert slot_days(start, end, start - timedelta(days=4)) == (11, 0)  # upcoming


def test_details_dialog_is_read_only_with_edit_button_and_days(qapp, service):
    from PySide6.QtWidgets import QLineEdit
    from ui.allocation_history import AllocationDetailsDialog
    a = service.get_allocation(service.create_allocation(make_input(service)))
    dlg = AllocationDetailsDialog(a)
    assert not [e for e in dlg.findChildren(QLineEdit) if not e.isReadOnly()]
    assert dlg.edit_button.text() == "Edit Allocation"
    assert dlg.days_card.tracker.total == (a.ending_date - a.starting_date).days + 1
    assert dlg.details["person"].values["Phone number"].text() == a.phone
    dlg.close()


def test_double_click_opens_details_not_edit(qapp, service, monkeypatch):
    from ui import allocation_history as ah
    service.create_allocation(make_input(service))
    w = ah.AllocationHistoryWidget(service)
    w.table.selectRow(0)
    seen = []
    monkeypatch.setattr(ah.AllocationDetailsDialog, "exec", lambda self: seen.append("details") or 0)
    monkeypatch.setattr(w, "edit_selected", lambda: seen.append("edit"))
    w._on_double_click()
    assert seen == ["details"]


def test_gmail_compose_url_has_everything(service):
    from services import email_service
    a = service.get_allocation(service.create_allocation(make_input(service)))
    s = email_service.EmailSettings(enabled=True, sender="office.lab@gmail.com", sender_name="Advantage Pro")
    assert email_service.gmail_web_ready(s) and not s.ready  # no App Password needed
    url = urlparse(email_service.allocation_gmail_url(a, s))
    q = parse_qs(url.query)
    assert url.netloc == "mail.google.com"
    assert q["to"] == [a.gmail] and q["authuser"] == ["office.lab@gmail.com"]
    assert a.ip_address in q["body"][0] and a.course in q["su"][0]


def test_open_gmail_marks_status(db, service):
    from services import email_service
    from ui import actions
    email_service.save_email_settings(db, email_service.EmailSettings(enabled=True, sender="office.lab@gmail.com"))
    a = service.get_allocation(service.create_allocation(make_input(service)))
    opened = []
    actions.set_url_opener(lambda u: opened.append(u.toString()))
    try:
        actions.open_gmail(db, a)
    finally:
        from PySide6.QtGui import QDesktopServices
        actions.set_url_opener(QDesktopServices.openUrl)
    assert opened and opened[0].startswith("https://mail.google.com/")
    assert service.get_allocation(a.id).email_status == email_service.GMAIL_OPENED


def test_whatsapp_web_link(db):
    from services import whatsapp_web as ww
    assert ww.get_web_url(db) == "https://web.whatsapp.com"
    assert ww.normalize_web_url("web.whatsapp.com/") == "https://web.whatsapp.com"
    assert ww.normalize_web_url("https://evil.example.com") == ""
    ww.set_web_url(db, "https://web.whatsapp.com/")
    assert ww.chat_url("9876543210", "hi", "91", ww.MODE_WEB, ww.get_web_url(db)).startswith(
        "https://web.whatsapp.com/send?phone=919876543210")


def test_colours_rotate_one_by_one_only_when_idle(qapp, db, monkeypatch):
    from design.theme import PALETTES, ROTATION, theme
    from ui.main_window import MainWindow
    for key in ROTATION:  # every colour set has every token
        assert set(PALETTES[key]) >= set(PALETTES["dark"])
    assert MainWindow.idle_seconds() >= 0
    tm = theme()
    tm.configure(mode="dark", accent="nebula", animation="off", emit=False)
    w = MainWindow(db)
    w.show()
    assert w._color_timer.isActive() and w._color_timer.interval() == tm.rotate_seconds * 1000
    monkeypatch.setattr(MainWindow, "idle_seconds", staticmethod(lambda: 60))  # nobody working
    w._auto_color()
    assert tm.mode == "aurora"
    monkeypatch.setattr(MainWindow, "idle_seconds", staticmethod(lambda: 1))   # someone typing: wait
    w._auto_color()
    assert tm.mode == "aurora" and w._color_retry.isActive()
    monkeypatch.setattr(MainWindow, "idle_seconds", staticmethod(lambda: 60))
    for expected in ROTATION[2:] + ["dark"]:
        w._auto_color()
        assert tm.mode == expected
    w.close()


def test_daily_drive_file_has_only_that_days_bookings(db, service, tmp_path):
    from openpyxl import load_workbook
    from services import daily_export_service as d
    from services.settings_service import SettingsService
    today = date.today()
    old = service.create_allocation(make_input(service, ip="172.25.254.11", name="Old Person", phone="9000000011"))
    with db.transaction() as conn:  # booked 2 days ago
        conn.execute("UPDATE allocations SET created_at = ? WHERE id = ?",
                     ((today - timedelta(days=2)).isoformat() + " 10:00:00", old))
    service.create_allocation(make_input(service, ip="172.25.254.12", name="New Person", phone="9000000012"))
    assert d.run(db) == []                          # no folder chosen: nothing written
    d.set_folder(db, tmp_path / "Drive")
    SettingsService(db).set(d.LAST_KEY, (today - timedelta(days=3)).isoformat())
    written = d.run(db, today)
    assert {p.name for p in written} == {f"Bookings {today - timedelta(days=2)}.xlsx", f"Bookings {today}.xlsx"}
    ws = load_workbook(d.file_for(tmp_path / "Drive", today))["Report"]
    header = [c.value for c in ws[1]]
    names = [ws.cell(r, header.index("Candidate Name") + 1).value for r in range(2, ws.max_row + 1)]
    assert names == ["New Person"]                  # only today's people, not the old ones
    # next day, nobody booked yet: yesterday's file is finalised once, no file for the new day
    tomorrow = today + timedelta(days=1)
    assert [p.name for p in d.run(db, tomorrow)] == [f"Bookings {today}.xlsx"]
    assert not d.file_for(tmp_path / "Drive", tomorrow).exists()
    assert d.run(db, tomorrow) == []                # and today's file is not touched again


def test_cursor_effect(qapp, db):
    from PySide6.QtWidgets import QLabel, QPushButton, QWidget
    from components.cursor_fx import CursorFX, is_clickable
    from design.theme import theme
    host = QWidget()
    box = QWidget(host)
    assert is_clickable(QPushButton("x", host)) and not is_clickable(QLabel("y", box))
    from PySide6.QtCore import QPointF, QRectF
    fx = CursorFX(host)
    fx.set_enabled(True)
    fx.tick()                         # host not shown/active: effect stays hidden
    assert not fx.isVisible()
    fx.resize(400, 300)
    fx.nodes = [[50 + i * 20, 100, 0.2 + i * 0.1] for i in range(6)]
    fx.cursor_pt = QPointF(180, 100)
    fx.frame, fx.locked, fx.pulse = QRectF(150, 80, 90, 36), 1.0, 0.0
    fx.packets = [[200, 150, 0.4, 0.3]]
    img = fx.grab().toImage()
    assert img.pixelColor(150, 80).alpha() > 0   # bracket corner is painted
    fx._reset()
    assert not fx.nodes and not fx.packets
    fx.set_enabled(False)
    assert not fx._timer.isActive()
    assert theme().cursor_fx in (True, False)
    fx.close()
    host.close()


def test_live_clock_in_top_bar(qapp, db):
    import re
    from ui.main_window import MainWindow
    w = MainWindow(db)
    clock = w.title_bar.clock
    hms, ampm = clock.time_text()
    assert re.fullmatch(r"\d\d:\d\d:\d\d", hms) and ampm in ("AM", "PM")   # seconds shown
    assert str(date.today().year) in clock.date_text()
    assert clock._sec.interval() == 1000
    for phase in (0, 4000, clock.DRAIN_MS + 300):   # draining and flipping both paint
        clock._phase = phase
        assert not clock.grab().isNull()
    w.close()


def test_menu_has_no_today_or_machines(qapp, db):
    from ui.main_window import MainWindow
    w = MainWindow(db)
    assert "today" not in w.sidebar.items and "machines" not in w.sidebar.items
    w.navigate("today")  # still reachable from the Dashboard button
    assert w.stack.currentWidget() is w.today_page
    w.close()
