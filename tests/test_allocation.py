from datetime import date, datetime

import pytest
from openpyxl import Workbook, load_workbook

from database.connection import Database
from database.models import STATUS_CANCELLED
from database.schema import init_db
from services.allocation_service import AllocationService
from services.backup_service import BackupError, backup_database, restore_database
from services.import_export_service import (
    export_allocations_to_excel, import_candidate_details, list_historical_records,
)
from services.report_service import (
    REPORT_COLUMNS, REPORT_DAILY, REPORT_PC_WISE, REPORT_UPCOMING_EXAM, generate_report,
)
from services.settings_service import SettingsError, SettingsService
from tests.conftest import make_input, pc_by_ip

EXPECTED_IPS = {
    "Foundation": [f"172.25.254.{n}" for n in range(1, 5)],
    "RHEL Version 9": [f"172.25.254.{n}" for n in list(range(11, 21)) + list(range(31, 43))],
    "RHEL Version 10": [f"172.25.254.{n}" for n in range(21, 31)],
    "CKA": ["172.25.254.228", "172.25.254.230"],
}
EXPECTED_COURSES = {
    "Foundation": ["DO374"],
    "RHEL Version 9": ["RHCSA-199", "RHCE-294", "DO188", "DO280"],
    "RHEL Version 10": ["294"],
    "CKA": ["CKA"],
}


def test_exactly_four_categories(service):
    assert [c.name for c in service.list_categories()] == list(EXPECTED_IPS)


def test_each_category_has_correct_ips(service):
    for cat in service.list_categories():
        assert [p.ip_address for p in service.list_pcs(cat.id)] == EXPECTED_IPS[cat.name]
    assert len(service.list_pcs()) == 4 + 22 + 10 + 2


def test_course_options_per_category(service):
    for cat in service.list_categories():
        assert service.list_courses(cat.id) == EXPECTED_COURSES[cat.name]


def test_four_shifts(service):
    shifts = service.list_shifts()
    assert [(s.shift_number, s.start_time, s.end_time) for s in shifts] == [
        (1, "07:00", "12:00"), (2, "12:30", "17:30"), (3, "18:00", "23:00"), (4, "23:30", "04:30"),
    ]
    assert [s.ends_next_day for s in shifts] == [False, False, False, True]


def test_init_db_is_idempotent(db, service):
    init_db(db)
    init_db(db)
    assert len(service.list_categories()) == 4
    assert len(service.list_pcs()) == 38


def test_saved_allocation_has_all_fields(service):
    new_id = service.create_allocation(make_input(service, shift=4))
    a = service.get_allocation(new_id)
    assert a.category_name == "RHEL Version 9"
    assert a.ip_address == "172.25.254.11"
    assert a.starting_date == date(2026, 11, 5)
    assert a.ending_date == date(2026, 11, 15)
    assert a.actual_start == datetime(2026, 11, 5, 23, 30)
    assert a.actual_end == datetime(2026, 11, 16, 4, 30)
    assert a.status == "Active"
    assert a.created_at and a.updated_at
    assert (a.phone, a.gmail, a.course) == ("9876543210", "ravi.kumar@gmail.com", "RHCSA-199")


def test_allocations_persist_after_restart(db):
    service = AllocationService(db)
    new_id = service.create_allocation(make_input(service))
    # Simulate restarting the application: brand new Database + service objects.
    reopened = Database(db.path)
    init_db(reopened)
    a = AllocationService(reopened).get_allocation(new_id)
    assert a is not None and a.candidate_name == "Ravi Kumar"


def test_candidate_not_duplicated(service, db):
    service.create_allocation(make_input(service, shift=1))
    service.create_allocation(make_input(service, shift=2))
    with db.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0] == 1


def test_cancel_keeps_history(service):
    new_id = service.create_allocation(make_input(service))
    service.cancel_allocation(new_id, "No-show")
    a = service.get_allocation(new_id)
    assert a.status == STATUS_CANCELLED and a.cancel_reason == "No-show"
    assert [x.id for x in service.search_allocations(status="Cancelled")] == [new_id]


def test_completed_status_is_derived(service):
    new_id = service.create_allocation(make_input(service, ending=date(2026, 11, 15)))
    a = service.get_allocation(new_id)
    assert a.display_status(now=datetime(2026, 11, 10)) == "Active"
    assert a.display_status(now=datetime(2026, 11, 16)) == "Completed"
    assert service.search_allocations(status="Completed", now=datetime(2026, 12, 1))[0].id == new_id


def test_shift_status_for_date(service):
    service.create_allocation(make_input(service, shift=2, ending=date(2026, 11, 15)))
    category_id = pc_by_ip(service, "172.25.254.11").category_id
    pc_id = pc_by_ip(service, "172.25.254.11").id
    on_day = service.get_shift_status_for_date(category_id, date(2026, 11, 10))
    assert set(on_day[pc_id]) == {2}
    assert service.get_shift_status_for_date(category_id, date(2026, 11, 4)) == {}
    assert service.get_shift_status_for_date(category_id, date(2026, 11, 16)) == {}


def test_search_filters(service):
    service.create_allocation(make_input(service, name="Anitha", phone="9000000001", gmail="a@gmail.com"))
    service.create_allocation(make_input(service, ip="172.25.254.228", course="CKA", name="Bala",
                                         phone="9000000002", gmail="b@gmail.com"))
    assert [a.candidate_name for a in service.search_allocations(text="anit")] == ["Anitha"]
    cka = pc_by_ip(service, "172.25.254.228")
    assert [a.candidate_name for a in service.search_allocations(category_id=cka.category_id)] == ["Bala"]
    assert service.search_allocations(date_from=date(2026, 12, 1), date_to=date(2026, 12, 31)) == []


def test_reports(service):
    service.create_allocation(make_input(service, ip="172.25.254.12", name="Late",
                                         ending=date(2026, 11, 20), phone="9000000001", gmail="l@gmail.com"))
    service.create_allocation(make_input(service, ip="172.25.254.11", name="Early",
                                         ending=date(2026, 11, 15)))
    # Early: 5-15 Nov, Late: 10-20 Nov.
    daily = generate_report(service, REPORT_DAILY, date(2026, 11, 12))
    assert [a.ip_address for a in daily] == ["172.25.254.11", "172.25.254.12"]
    assert [a.candidate_name for a in generate_report(service, REPORT_DAILY, date(2026, 11, 8))] == ["Early"]
    upcoming = generate_report(service, REPORT_UPCOMING_EXAM, date(2026, 11, 1), date(2026, 11, 30))
    assert [a.candidate_name for a in upcoming] == ["Early", "Late"]
    by_pc = generate_report(service, REPORT_PC_WISE, date(2026, 11, 1), date(2026, 11, 30),
                            pc_id=pc_by_ip(service, "172.25.254.12").id)
    assert [a.candidate_name for a in by_pc] == ["Late"]
    with pytest.raises(ValueError):
        generate_report(service, REPORT_PC_WISE, date(2026, 11, 30), date(2026, 11, 1))


def test_excel_export_contains_correct_data(service, tmp_path):
    service.create_allocation(make_input(service, phone="0987654321"))
    rows = service.search_allocations()
    path = export_allocations_to_excel(rows, tmp_path / "report.xlsx", "Test Report", "All")
    ws = load_workbook(path)["Report"]
    assert [c.value for c in ws[1]] == REPORT_COLUMNS
    values = {REPORT_COLUMNS[i]: c.value for i, c in enumerate(ws[2])}
    assert values["Candidate Name"] == "Ravi Kumar"
    assert values["PC IP Address"] == "172.25.254.11"
    assert values["Phone Number"] == "0987654321"
    assert values["Starting Date"].date() == date(2026, 11, 5)
    assert values["Exam / Ending Date"].date() == date(2026, 11, 15)
    assert ws.cell(2, REPORT_COLUMNS.index("Starting Date") + 1).number_format == "DD-MMM-YYYY"
    assert ws.max_row == 2


def test_add_pc_and_deactivate(db, service):
    settings = SettingsService(db)
    foundation = service.list_categories()[0]
    new_id = settings.add_pc(foundation.id, "172.25.254.5")
    pcs = service.list_pcs(foundation.id)
    assert pcs[-1].ip_address == "172.25.254.5" and pcs[-1].label == "PC-05"
    with pytest.raises(SettingsError):
        settings.add_pc(foundation.id, "172.25.254.5")
    with pytest.raises(SettingsError):
        settings.add_pc(foundation.id, "172.25.254.300")
    settings.set_pc_active(new_id, False)
    assert len(service.list_pcs(foundation.id)) == 4
    init_db(db)  # restart must not re-activate or duplicate it
    assert len(service.list_pcs(foundation.id)) == 4


def test_backup_and_restore(db, service, tmp_path):
    service.create_allocation(make_input(service))
    backup = backup_database(db, tmp_path / "backups")
    service.create_allocation(make_input(service, shift=2, name="After Backup",
                                         phone="9000000001", gmail="x@gmail.com"))
    safety = restore_database(db, backup)
    assert [a.candidate_name for a in service.search_allocations()] == ["Ravi Kumar"]
    # The safety copy holds the data from before the restore.
    assert len(AllocationService(Database(safety)).search_allocations()) == 2
    bogus = tmp_path / "bogus.db"
    bogus.write_bytes(b"not a database")
    with pytest.raises(BackupError):
        restore_database(db, bogus)


def test_import_candidate_details(db, tmp_path):
    wb = Workbook()
    wb.active.title = "Allocation"
    ws = wb.create_sheet("Candidate Details")
    ws.append(["VPN Lab"])  # title row above the header
    ws.append(["S.No", "Foundation Name", "Course", "Timing", "Starting Date",
               "Exam / Ending Date", "Phone number"])
    ws.append([1, "Priya", "RHCSA", "7am-12pm", datetime(2025, 3, 1), datetime(2025, 3, 11), 9876543210])
    ws.append([2, "Karthik", "DO280", None, "05-04-2025", None, "09876543210"])
    ws.append([None] * 7)
    path = tmp_path / "VPN Lab Allocation Details.xlsx"
    wb.save(path)

    result = import_candidate_details(db, path)
    assert (result.sheet_name, result.header_row, result.total_rows) == ("Candidate Details", 2, 2)
    assert (result.inserted, result.incomplete) == (2, 1)
    records = list_historical_records(db)
    priya, karthik = records
    assert priya["phone"] == "9876543210" and priya["starting_date"] == "2025-03-01"
    assert karthik["phone"] == "09876543210"  # kept exactly as written
    assert karthik["starting_date"] == "2025-04-05"
    assert "Timing" in karthik["missing_fields"] and "Exam / Ending Date" in karthik["missing_fields"]
    # Re-import does not duplicate, and nothing becomes an allocation.
    assert import_candidate_details(db, path).duplicates == 2
    assert AllocationService(db).search_allocations() == []
