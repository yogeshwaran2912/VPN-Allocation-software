import pytest

from services.validation import ValidationError, validate_gmail, validate_phone
from tests.conftest import make_input


@pytest.mark.parametrize("phone", ["9876543210", "0123456789", "6000000000",
                                   "+971501234567", "+14155552671", "+447911123456", "+6591234567"])
def test_valid_phone(phone):
    assert validate_phone(phone) is None


@pytest.mark.parametrize("phone", [
    "", "98765", "987654321", "98765432101", "98765 43210", "98765-43210",
    "98765abcde", "abcdefghij", " 9876543210", "９８７６５４３２１０",
    "+", "+0971501234567", "+1234567", "+1234567890123456", "+97150abc4567",
])
def test_invalid_phone(phone):
    assert validate_phone(phone) is not None


@pytest.mark.parametrize("raw, stored", [
    ("  9876543210 ", "9876543210"),
    ("+91 98765 43210", "9876543210"),        # Indian with +91 -> same as old bookings
    ("0091-98765-43210", "9876543210"),
    ("+971 50 123 4567", "+971501234567"),
    ("00971 (50) 123-4567", "+971501234567"),
    ("+1 415 555 2671", "+14155552671"),
])
def test_normalize_phone_any_country(raw, stored):
    from services.validation import normalize_phone
    assert normalize_phone(raw) == stored and validate_phone(stored) is None


def test_whatsapp_number_keeps_foreign_country_code():
    from services.whatsapp_service import recipient
    assert recipient("9876543210", "91") == "919876543210"
    assert recipient("+971501234567", "91") == "971501234567"


@pytest.mark.parametrize("email", [
    "ravi@gmail.com", "ravi.kumar@gmail.com", "ravi+lab@gmail.com", "r_k-1@company.co.in",
])
def test_valid_email(email):
    assert validate_gmail(email) is None


@pytest.mark.parametrize("email", [
    "", "   ", "ravi", "ravi@", "@gmail.com", "ravi@gmail", "ravi@@gmail.com",
    "ravi kumar@gmail.com", "ravi..kumar@gmail.com", ".ravi@gmail.com", "ravi.@gmail.com",
    "ravi@gmail..com", "ravi@-gmail.com", "ravi@gmail.c",
])
def test_invalid_email(email):
    assert validate_gmail(email) is not None


def test_service_rejects_invalid_phone(service):
    with pytest.raises(ValidationError) as exc:
        service.create_allocation(make_input(service, phone="98765abc10"))
    assert any("Phone" in e for e in exc.value.errors)


def test_service_rejects_invalid_email(service):
    with pytest.raises(ValidationError) as exc:
        service.create_allocation(make_input(service, gmail="not-an-email"))
    assert any("Gmail" in e for e in exc.value.errors)


def test_service_rejects_blank_name_and_missing_fields(service):
    data = make_input(service, name="   ", shift=None, course=None)
    data.ending_date = None
    with pytest.raises(ValidationError) as exc:
        service.create_allocation(data)
    text = " ".join(exc.value.errors)
    for word in ("Candidate Name", "Shift", "Course", "Exam / Ending Date"):
        assert word in text


def test_service_rejects_course_from_other_category(service):
    with pytest.raises(ValidationError) as exc:
        service.create_allocation(make_input(service, ip="172.25.254.11", course="CKA"))
    assert any("not offered" in e for e in exc.value.errors)


def test_name_is_trimmed_and_phone_kept_unchanged(service):
    new_id = service.create_allocation(make_input(service, name="  Ravi Kumar  ", phone="0987654321"))
    saved = service.get_allocation(new_id)
    assert saved.candidate_name == "Ravi Kumar"
    assert saved.phone == "0987654321"  # leading zero preserved: stored as text


def test_nothing_saved_when_validation_fails(service):
    with pytest.raises(ValidationError):
        service.create_allocation(make_input(service, phone="123"))
    assert service.search_allocations() == []
