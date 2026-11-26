"""GUI checks run with the offscreen Qt platform (no window is shown)."""
from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QLineEdit

from database.connection import Database
from database.schema import init_db
from services.allocation_service import AllocationService
from tests.conftest import pc_by_ip
from tests.test_allocation import EXPECTED_COURSES, EXPECTED_IPS
from ui.allocation_form import AllocationForm
from ui.main_window import MainWindow


def test_home_is_only_a_phone_search(qapp, db):
    window = MainWindow(db)
    assert window.stack.currentWidget() is window.search_page
    edit = window.search_page.search.edit
    assert edit.maxLength() == 22  # room for +country code and spaces
    from PySide6.QtTest import QTest
    QTest.keyClicks(edit, "+971 50 123 4567")
    assert edit.text() == "+971 50 123 4567"
    window.close()


def test_home_search_finds_foreign_number(qapp, db, service):
    from datetime import date, timedelta
    from tests.conftest import make_input
    start = date.today()
    service.create_allocation(make_input(service, phone="+971 50 123 4567",
                                         ending=start + timedelta(days=10)))
    window = MainWindow(db)
    window.search_page._submit("00971-50-123-4567")    # same number, written differently
    assert window.stack.currentWidget() is window.status_page
    assert window.status_page.phone == "+971501234567"
    window.close()


def test_pc_screen_lists_pcs_with_four_shifts(qapp, db):
    window = MainWindow(db)
    for cat in window.service.list_categories():
        window.open_category(cat.id)
        name = cat.name
        assert [c.pc.ip_address for c in window.pc_screen.cards] == EXPECTED_IPS[name]
        for pc_card in window.pc_screen.cards:
            assert sorted(pc_card.shift_buttons) == [1, 2, 3, 4]
            assert all(b.property("status") == "available" for b in pc_card.shift_buttons.values())
    window.close()


def test_form_course_options_follow_category(qapp, service):
    for cat in service.list_categories():
        pc = service.list_pcs(cat.id)[0]
        form = AllocationForm(service, pc)
        options = [form.course_combo.itemData(i) for i in range(form.course_combo.count())]
        assert options[1:] == EXPECTED_COURSES[cat.name] and options[0] is None
        form.close()


def test_form_fields_and_starting_date(qapp, service):
    pc = pc_by_ip(service, "172.25.254.21")
    form = AllocationForm(service, pc)
    assert form.ip_edit.text() == "172.25.254.21" and form.ip_edit.isReadOnly()
    assert form.start_date_edit.isReadOnly()
    assert form.start_date_edit.focusPolicy() == Qt.NoFocus
    assert form.shift_combo.count() == 5  # placeholder + 4 shifts
    assert form.shift_combo.itemText(4) == "Shift 4 — 11:30 PM to 04:30 AM next day"

    form.exam_date_edit.setDate(QDate(2026, 11, 15))
    assert form.start_date_edit.text() == "05-Nov-2026"
    form.exam_date_edit.setDate(QDate(2026, 12, 10))
    assert form.start_date_edit.text() == "30-Nov-2026"

    # Typing into the read-only starting date is ignored.
    form.start_date_edit.setFocus()
    from PySide6.QtTest import QTest
    QTest.keyClicks(form.start_date_edit, "01-Jan-2020")
    assert form.start_date_edit.text() == "30-Nov-2026"

    # Phone field refuses letters; + is allowed only at the start (other countries).
    QTest.keyClicks(form.phone_edit, "98a76543+210")
    assert form.phone_edit.text() == "9876543210"
    form.phone_edit.clear()
    QTest.keyClicks(form.phone_edit, "+971 50 123 4567")
    assert form.phone_edit.text() == "+971 50 123 4567"
    form.close()


def test_form_save_and_persist(qapp, db, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnings.append(a))

    service = AllocationService(db)
    pc = pc_by_ip(service, "172.25.254.228")
    form = AllocationForm(service, pc)
    form.name_edit.setText("Meena")
    form.shift_combo.setCurrentIndex(form.shift_combo.findData(3))
    form.course_combo.setCurrentIndex(form.course_combo.findData("CKA"))
    form.exam_date_edit.setDate(QDate(2026, 12, 10))
    form.phone_edit.setText("98765")
    form.gmail_edit.setText("meena@gmail.com")
    form.save()
    assert warnings and form.result() == 0
    assert form.name_edit.text() == "Meena"  # data retained after a validation error

    form.phone_edit.setText("9876543210")
    form.save()
    assert form.result() == 1

    reopened = AllocationService(Database(db.path))
    saved = reopened.search_allocations()[0]
    assert (saved.candidate_name, saved.shift_number, saved.starting_date) == ("Meena", 3, date(2026, 11, 30))


def test_pc_selection_red_imminent_vs_blue_advance(qapp, db, service):
    from tests.conftest import make_input
    pc = pc_by_ip(service, "172.25.254.11")
    # Exam 13-11-2026 -> Start 03-11-2026 (3 days from 31-10 -> RED)
    service.create_allocation(make_input(service, name="Candidate Red", shift=1,
                                         ending=date(2026, 11, 13), ip=pc.ip_address))
    # Exam 20-11-2026 -> Start 10-11-2026 (10 days from 31-10 -> BLUE)
    service.create_allocation(make_input(service, name="Candidate Blue", shift=2,
                                         ending=date(2026, 11, 20), ip=pc.ip_address))

    window = MainWindow(db)
    window.open_category(pc.category_id)
    window.pc_screen.date_edit.setDate(QDate(2026, 10, 31))
    card = next(c for c in window.pc_screen.cards if c.pc.id == pc.id)

    # Shift 1 (starts in 3 days < 10 days): RED
    assert card.shift_buttons[1].property("status") == "allocated"
    assert "BOOKED (RED)" in card.shift_buttons[1].text()
    assert "Candidate Red" in card.shift_buttons[1].text()

    # Shift 2 (starts in 10 days >= 10 days): BLUE
    assert card.shift_buttons[2].property("status") == "booked_advance"
    assert "BOOKED (BLUE)" in card.shift_buttons[2].text()
    assert "Candidate Blue" in card.shift_buttons[2].text()

    # Shift 3 (unbooked): GREEN
    assert card.shift_buttons[3].property("status") == "available"

    # Allocation History
    window.navigate("history")
    assert window.history.table.rowCount() == 2
    # Status text depends on the real clock (these dates may already be past),
    # so only check that both rows carry a status.
    assert all(window.history.table.item(r, 11).text() for r in (0, 1))

    window.close()

