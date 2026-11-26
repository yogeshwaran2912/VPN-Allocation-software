"""Ease-of-use features: help page, welcome tour, step tracker, phone digit
counter, "Find next free date", next-step buttons and company branding."""
from datetime import date, timedelta

from components.branding import app_icon, has_logo, logo_pixmap
from components.widgets import StepIndicator
from services.booking_service import BookingService
from ui.main_window import NAV, MainWindow
from ui.pages.help_page import HELP_TOPICS, PAGE_TOPIC
from ui.welcome_dialog import WELCOME_SEEN_KEY, WelcomeDialog, should_show_welcome


def test_branding_logo_loads(qapp):
    assert has_logo()
    pm = logo_pixmap(40)
    assert pm is not None and pm.width() == 40
    assert not app_icon().isNull()


def test_step_indicator_marks_done_steps(qapp):
    s = StepIndicator(1)
    assert [s.is_done(i) for i in range(4)] == [True, False, False, False]
    s.set_current(3)  # "Done": every step ticked
    assert all(s.is_done(i) for i in range(4))
    s.set_current(99)
    assert s.current == 3


def test_phone_counter_and_short_phone_message(qapp, db):
    window = MainWindow(db)
    page = window.search_page
    emitted = []
    page.search_requested.connect(emitted.append)
    page.search.setText("98765")
    assert "5 of 10" in page.counter.text()
    page._submit("98765")
    assert not emitted and "exactly 10 digits" in page.error.text()
    page.search.setText("9876543210")
    assert "Press Enter" in page.counter.text() and page.error.text() == ""
    page._submit("")
    assert "phone number first" in page.error.text()
    window.close()


def test_help_page_in_menu_and_f1_opens_page_topic(qapp, db):
    assert NAV[-1][0] == "help"
    window = MainWindow(db)
    window.navigate("machines")
    window.open_help()
    assert window.stack.currentWidget() is window.help_page
    assert window.help_page.buttons["machines"].isChecked()
    window.navigate("history")
    window.open_help()
    assert window.help_page.buttons["history"].isChecked()
    assert set(PAGE_TOPIC.values()) <= {t["key"] for t in HELP_TOPICS}
    window.close()


def test_help_search_filters_topics(qapp, db):
    window = MainWindow(db)
    window.navigate("help")
    page = window.help_page
    page.filter.setText("Test: open Gmail")
    assert page.visible_topics() == ["email"]
    page.filter.setText("password")  # several topics mention it
    assert "setup" in page.visible_topics() and "reports" not in page.visible_topics()
    page.filter.setText("zzzz-nothing")
    assert page.visible_topics() == [] and not page.no_match.isHidden()
    page.filter.clear()
    assert len(page.visible_topics()) == len(HELP_TOPICS)
    window.close()


def test_welcome_tour_shown_once(qapp, db):
    window = MainWindow(db)
    assert should_show_welcome(window.settings)
    dialog = WelcomeDialog(window.settings, window)
    for _ in range(10):
        dialog._next()
    assert dialog.result() == 1
    assert window.settings.get(WELCOME_SEEN_KEY) == "1"
    assert window.show_welcome() is None          # not shown again at start-up
    forced = window.show_welcome(force=True)       # but Help can always reopen it
    assert forced is not None
    forced.reject()
    window.close()


def test_next_free_start(db, monkeypatch):
    booking = BookingService(db)
    start = date.today()
    target = start + timedelta(days=4)
    monkeypatch.setattr(booking, "free_slots", lambda course, day: ["slot"] if day >= target else [])
    assert booking.next_free_start("CKA", start) == target
    monkeypatch.setattr(booking, "free_slots", lambda course, day: [])
    assert booking.next_free_start("CKA", start, max_days=5) is None


def test_find_next_free_moves_start_and_form(qapp, db, monkeypatch):
    window = MainWindow(db)
    window.on_search("9876500011")
    form = window.form_page
    form.name.setText("Asha")
    form.gmail.setText("asha@gmail.com")
    form.course.setCurrentIndex(form.course.findData("CKA"))
    request = form.validate()
    later = request.starting_date + timedelta(days=7)
    real = window.booking.free_slots
    monkeypatch.setattr(window.booking, "free_slots",
                        lambda course, day: real(course, day) if day >= later else [])
    window.on_form_next(request)
    assert window.slot_page.tiles == []
    window.slot_page.find_next_free()
    assert window.slot_page.request.starting_date == later
    assert window.slot_page.tiles and not window.slot_page.notice.isHidden()
    from ui.widgets import from_qdate
    assert from_qdate(form.start.date()) == later
    window.close()


def test_status_page_next_steps(qapp, db, monkeypatch):
    window = MainWindow(db)
    monkeypatch.setattr(window.dispatcher, "send_booking", lambda *_: None)
    window.on_search("9876500012")
    form = window.form_page
    form.name.setText("Ravi")
    form.gmail.setText("ravi@gmail.com")
    form.course.setCurrentIndex(form.course.findData("CKA"))
    window.on_form_next(form.validate())
    window.slot_page.tiles[0].setChecked(True)
    window.slot_page.confirm()
    status = window.status_page
    assert window.stack.currentWidget() is status
    assert status.new_button.text() == "Book next candidate" and not status.steps.isHidden()
    status.history_requested.emit()
    assert window.stack.currentWidget() is window.history
    assert window.history.search_edit.text() == "9876500012"
    status.back_requested.emit()
    assert window.stack.currentWidget() is window.search_page
    window.close()
