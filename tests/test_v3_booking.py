"""V3 phone-first booking: lock rule, course-limited free slots, notifications, UI flow."""
from datetime import date, datetime, timedelta

import pytest

from database.schema import init_db
from services import email_service, whatsapp_service
from services.booking_service import ActiveBookingError, BookingRequest, BookingService
from services.settings_service import SettingsService
from tests.conftest import pc_by_ip

START = date.today() + timedelta(days=1)


def request(phone="9876500001", course="CKA", start=START, exam=None, name="Asha"):
    return BookingRequest(phone=phone, name=name, gmail="asha@gmail.com", course=course,
                          starting_date=start, exam_date=exam)


@pytest.fixture
def booking(db):
    return BookingService(db)


def test_period_is_start_plus_ten_and_exam_optional(booking):
    slot = booking.free_slots("CKA", START)[0]
    a = booking.allocations.get_allocation(booking.book(request(), slot))
    assert a.starting_date == START and a.ending_date == START + timedelta(days=10)
    assert a.exam_date is None
    slot2 = booking.free_slots("RHCSA-199", START)[0]
    b_id = booking.book(request(phone="9876500002", course="RHCSA-199", exam=START + timedelta(days=12)), slot2)
    assert booking.allocations.get_allocation(b_id).exam_date == START + timedelta(days=12)


def test_free_slots_only_for_course_machines_and_exclude_booked(booking, service):
    cka_ips = {"172.25.254.228", "172.25.254.230"}
    slots = booking.free_slots("CKA", START)
    assert {s.ip_address for s in slots} == cka_ips and len(slots) == 8  # 2 PCs x 4 shifts
    booking.book(request(), slots[0])
    after = booking.free_slots("CKA", START)
    assert len(after) == 7
    assert (slots[0].pc_id, slots[0].shift_number) not in {(s.pc_id, s.shift_number) for s in after}
    assert booking.free_slots("UNKNOWN", START) == []


def test_one_open_slot_per_phone_until_completed(booking):
    slot = booking.free_slots("CKA", START)[0]
    first = booking.book(request(), slot)
    with pytest.raises(ActiveBookingError) as exc:
        booking.book(request(), booking.free_slots("CKA", START)[0])
    assert "already booked 1 slot" in exc.value.errors[0]
    assert exc.value.allocation.id == first
    assert booking.find_active_booking("9876500001").id == first
    # After the slot has finished, the same phone can book again.
    later = datetime.combine(START + timedelta(days=12), datetime.min.time())
    assert booking.find_active_booking("9876500001", now=later) is None
    new_start = START + timedelta(days=12)
    booking.book(request(start=new_start), booking.free_slots("CKA", new_start)[0], now=later)


def test_known_candidate_prefill(booking):
    booking.book(request(name="Asha Devi"), booking.free_slots("CKA", START)[0])
    assert booking.known_candidate("9876500001") == ("Asha Devi", "asha@gmail.com")
    assert booking.known_candidate("9000000000") is None


def test_rejects_past_start(booking):
    from services.validation import ValidationError
    with pytest.raises(ValidationError):
        booking.book(request(start=date.today() - timedelta(days=1)), booking.free_slots("CKA", START)[0])


def test_credentials_in_email_and_whatsapp(db, booking, service):
    pc = pc_by_ip(service, "172.25.254.228")
    SettingsService(db).set_pc_credentials(pc.id, "student", "S3cret!")
    assert service.get_pc(pc.id).password == "S3cret!"
    slot = next(s for s in booking.free_slots("CKA", START) if s.pc_id == pc.id)
    a = service.get_allocation(booking.book(request(exam=START + timedelta(days=11)), slot))
    text = email_service.build_allocation_email(
        a, email_service.EmailSettings(sender="lab@gmail.com")).get_body(("plain",)).get_content()
    for expected in ("172.25.254.228", "student", "S3cret!", "Asha", "CKA", "9876500001"):
        assert expected in text
    st = whatsapp_service.WhatsAppSettings(enabled=True, phone_number_id="123", token="t")
    payload = whatsapp_service.build_payload(a, st)
    assert payload["to"] == "919876500001" and "S3cret!" in payload["text"]["body"]
    st.template = "slot_booked"
    params = whatsapp_service.build_payload(a, st)["template"]["components"][0]["parameters"]
    assert len(params) == 9 and params[4]["text"] == "S3cret!"


def test_whatsapp_send_records_status(db, booking, service):
    a_id = booking.book(request(), booking.free_slots("CKA", START)[0])
    ok, _ = whatsapp_service.send_booking_whatsapp(db, a_id)
    assert not ok and service.get_allocation(a_id).whatsapp_status == "Not sent"
    whatsapp_service.save_settings(db, whatsapp_service.WhatsAppSettings(
        enabled=True, phone_number_id="123", token="tok"))
    sent = []
    ok, _ = whatsapp_service.send_booking_whatsapp(db, a_id, sender=lambda st, p: sent.append(p))
    assert ok and sent and service.get_allocation(a_id).whatsapp_status == "Sent"

    def boom(st, p):
        raise RuntimeError("WhatsApp API error 401: bad token")
    ok, msg = whatsapp_service.send_booking_whatsapp(db, a_id, sender=boom)
    assert not ok and "401" in msg and service.get_allocation(a_id).whatsapp_status == "Failed"


def test_safety_copy_before_migration(db):
    with db.transaction() as conn:
        conn.execute("DELETE FROM schema_migrations WHERE version = 300")
    init_db(db)
    copies = list((db.path.parent / "safety_copies").glob("pre_migration_*.db"))
    assert copies


def test_ui_booking_flow(qapp, db, monkeypatch):
    from ui.main_window import MainWindow
    window = MainWindow(db)
    sent = []
    monkeypatch.setattr(window.dispatcher, "send_booking", lambda i: sent.append(i))

    window.on_search("12ab")
    assert window.stack.currentWidget() is window.search_page and window.search_page.error.text()

    window.on_search("9876500009")
    form = window.form_page
    assert window.stack.currentWidget() is form and form.phone.text() == "9876500009"
    form.submit()  # empty name / course -> stays on form
    assert window.stack.currentWidget() is form
    form.name.setText("Ravi")
    form.gmail.setText("ravi@gmail.com")
    form.course.setCurrentIndex(form.course.findData("CKA"))
    from ui.widgets import to_qdate
    form.start.setDate(to_qdate(START))
    assert form.end.text() == (START + timedelta(days=10)).strftime("%d-%b-%Y")
    form.submit()

    page = window.slot_page
    assert window.stack.currentWidget() is page and len(page.tiles) == 8
    assert {t.slot.ip_address for t in page.tiles} == {"172.25.254.228", "172.25.254.230"}
    assert not page.confirm_button.isEnabled()
    page.tiles[0].setChecked(True)
    assert page.confirm_button.isEnabled()
    page.confirm()
    assert sent and window.stack.currentWidget() is window.status_page
    assert "successfully" in window.status_page.title.text()

    window.navigate("home")
    window.on_search("9876500009")
    assert window.stack.currentWidget() is window.status_page
    assert "already booked 1 slot" in window.status_page.notice_title.text()
    assert window.status_page.details.values["Allocated system"].text().endswith("172.25.254.228") or \
        "172.25.254" in window.status_page.details.values["Allocated system"].text()
    window.close()


def test_theme_switch_updates_tokens(qapp, db):
    from design.theme import theme
    from ui.main_window import MainWindow
    window = MainWindow(db)
    before = theme().mode
    window.toggle_mode()
    assert theme().mode != before
    assert SettingsService(db).get("ui_mode") == theme().mode
    window.toggle_mode()
    window.close()
