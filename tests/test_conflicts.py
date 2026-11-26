from datetime import date

import pytest

from services.settings_service import SettingsService
from services.validation import ConflictError
from tests.conftest import make_input


def test_overlapping_allocation_rejected(service):
    service.create_allocation(make_input(service, ending=date(2026, 11, 15)))
    with pytest.raises(ConflictError) as exc:
        service.create_allocation(make_input(service, name="Second", ending=date(2026, 11, 20),
                                             phone="9000000001", gmail="second@gmail.com"))
    c = exc.value.conflicts[0]
    assert c.candidate_name == "Ravi Kumar"
    assert c.ip_address == "172.25.254.11"
    assert c.shift_number == 1
    assert "Ravi Kumar" in c.describe() and "172.25.254.11" in c.describe()
    assert len(service.search_allocations()) == 1


def test_same_pc_different_shift_accepted(service):
    service.create_allocation(make_input(service, shift=1))
    for shift in (2, 3, 4):
        service.create_allocation(make_input(service, shift=shift, name=f"C{shift}",
                                             phone=f"900000000{shift}", gmail=f"c{shift}@gmail.com"))
    assert len(service.search_allocations()) == 4


def test_same_pc_and_shift_non_overlapping_dates_accepted(service):
    # 5-15 Nov, then 16-26 Nov: no shared day.
    service.create_allocation(make_input(service, ending=date(2026, 11, 15)))
    service.create_allocation(make_input(service, name="Next", ending=date(2026, 11, 26),
                                         phone="9000000001", gmail="next@gmail.com"))
    assert len(service.search_allocations()) == 2


def test_sharing_the_end_date_is_a_conflict(service):
    # 5-15 Nov and 15-25 Nov share the 15 Nov session.
    service.create_allocation(make_input(service, ending=date(2026, 11, 15)))
    with pytest.raises(ConflictError):
        service.create_allocation(make_input(service, name="Next", ending=date(2026, 11, 25),
                                             phone="9000000001", gmail="next@gmail.com"))


def test_different_pc_same_shift_accepted(service):
    service.create_allocation(make_input(service, ip="172.25.254.11"))
    service.create_allocation(make_input(service, ip="172.25.254.12", name="Other",
                                         phone="9000000001", gmail="o@gmail.com"))
    assert len(service.search_allocations()) == 2


def test_overnight_shift_4_does_not_block_next_morning_shift_1(service):
    # Shift 4 last session: 15 Nov 23:30 -> 16 Nov 04:30.
    service.create_allocation(make_input(service, shift=4, ending=date(2026, 11, 15)))
    # Shift 1 from 16 Nov 07:00 is after 04:30, so accepted.
    service.create_allocation(make_input(service, shift=1, name="Morning", ending=date(2026, 11, 26),
                                         phone="9000000001", gmail="m@gmail.com"))


def test_overnight_overlap_across_calendar_dates_detected(service, db):
    service.create_allocation(make_input(service, shift=4, ending=date(2026, 11, 15)))
    # Make Shift 1 start at 04:00 so it overlaps the previous night's Shift 4 (ends 04:30).
    SettingsService(db).update_shifts({1: ("04:00", "09:00")})
    with pytest.raises(ConflictError) as exc:
        # Shift 1 sessions 16-26 Nov; 16 Nov 04:00 overlaps Shift 4 from 15 Nov.
        service.create_allocation(make_input(service, shift=1, name="Early", ending=date(2026, 11, 26),
                                             phone="9000000001", gmail="e@gmail.com"))
    assert exc.value.conflicts[0].shift_number == 4


def test_shift_4_overlaps_itself_on_consecutive_ranges(service):
    service.create_allocation(make_input(service, shift=4, ending=date(2026, 11, 15)))
    with pytest.raises(ConflictError):
        service.create_allocation(make_input(service, shift=4, name="B", ending=date(2026, 11, 18),
                                             phone="9000000001", gmail="b@gmail.com"))


def test_cancelled_allocation_does_not_block(service):
    first = service.create_allocation(make_input(service))
    service.cancel_allocation(first, "Candidate withdrew")
    service.create_allocation(make_input(service, name="Replacement",
                                         phone="9000000001", gmail="r@gmail.com"))
    assert len(service.search_allocations()) == 2


def test_edit_rechecks_conflicts_and_excludes_itself(service):
    a = service.create_allocation(make_input(service, ending=date(2026, 11, 15)))
    b = service.create_allocation(make_input(service, name="B", ending=date(2026, 11, 30),
                                             phone="9000000001", gmail="b@gmail.com"))
    # Editing A without changing its period must not conflict with itself.
    service.update_allocation(a, make_input(service, name="Ravi K", ending=date(2026, 11, 15)))
    # Moving B onto A's dates must fail and leave B unchanged.
    with pytest.raises(ConflictError):
        service.update_allocation(b, make_input(service, name="B", ending=date(2026, 11, 16),
                                                phone="9000000001", gmail="b@gmail.com"))
    assert service.get_allocation(b).ending_date == date(2026, 11, 30)
    assert service.get_allocation(a).candidate_name == "Ravi K"
