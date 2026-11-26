"""Regression and audit verification test suite for all fixes and enhancements."""
import sqlite3
from datetime import date
from pathlib import Path
import pytest

from database.connection import Database
from database.schema import SCHEMA_VERSION, init_db
from database.models import STATUS_CANCELLED
from services import date_utils, email_service
from services.backup_service import BackupError, backup_database, restore_database, validate_backup_file
from services.settings_service import SettingsError, SettingsService
from services.validation import ValidationError, normalize_phone, normalize_whitespace
from tests.conftest import make_input, pc_by_ip


# -------------------------------------------------------- Database & Migrations
def test_schema_migrations_recorded(db):
    """Verify that schema_migrations records applied versions sequentially."""
    with db.read() as conn:
        versions = [r["version"] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
        assert versions == [1, 2, 3, 300, 310, 320]


def test_schema_v3_indexes_exist(db):
    """Verify that performance indexes exist in the database."""
    with db.read() as conn:
        indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert "idx_alloc_candidate" in indexes
        assert "idx_alloc_status_dates" in indexes
        assert "idx_candidates_phone_gmail" in indexes
        assert "idx_historical_phone" in indexes
        assert "idx_historical_name" in indexes


def test_connection_pragmas(db):
    """Verify that foreign keys and busy_timeout pragmas are active."""
    with db.read() as conn:
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk == 1
        timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        assert timeout >= 10000


def test_upgrade_from_v2_to_v3(tmp_path):
    """Simulate a v2 database (without schema_migrations) and verify automatic upgrade to v3."""
    db_path = tmp_path / "legacy_v2.db"
    conn = sqlite3.connect(db_path)
    # Create tables without schema_migrations, but with email columns
    conn.execute("""
        CREATE TABLE categories (id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, sort_order INTEGER);
    """)
    conn.execute("""
        CREATE TABLE allocations (
            id INTEGER PRIMARY KEY, category_id INTEGER, pc_id INTEGER, candidate_id INTEGER,
            course TEXT, shift_number INTEGER, shift_start_time TEXT, shift_end_time TEXT,
            starting_date TEXT, ending_date TEXT, actual_start TEXT, actual_end TEXT,
            status TEXT DEFAULT 'Active', cancel_reason TEXT, created_at TEXT, updated_at TEXT,
            email_status TEXT, email_sent_at TEXT, email_error TEXT
        );
    """)
    conn.execute("CREATE TABLE candidates (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, gmail TEXT, created_at TEXT, updated_at TEXT);")
    conn.execute("CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT);")
    conn.execute("INSERT INTO app_settings VALUES ('schema_version', '2');")
    conn.commit()
    conn.close()

    legacy_db = Database(db_path)
    init_db(legacy_db)

    with legacy_db.read() as c:
        applied = {r["version"] for r in c.execute("SELECT version FROM schema_migrations")}
        assert {1, 2, 3} <= applied
        cur_version = c.execute("SELECT value FROM app_settings WHERE key='schema_version'").fetchone()["value"]
        assert cur_version == SCHEMA_VERSION


# ---------------------------------------------------------- Course Configuration
def test_course_crud_in_settings(db, service):
    settings = SettingsService(db)
    cat = service.list_categories()[0]
    initial_count = len(settings.list_courses(cat.id))

    # Add a course
    new_course_id = settings.add_course(cat.id, "NEW-COURSE-101")
    assert new_course_id > 0
    courses = settings.list_courses(cat.id)
    assert len(courses) == initial_count + 1
    assert any(c["name"] == "NEW-COURSE-101" for c in courses)

    # Reject duplicate in same category
    with pytest.raises(SettingsError):
        settings.add_course(cat.id, "NEW-COURSE-101")

    # Delete course when unused
    settings.delete_course(cat.id, "NEW-COURSE-101")
    assert len(settings.list_courses(cat.id)) == initial_count


def test_cannot_delete_course_in_use(db, service):
    settings = SettingsService(db)
    pc = pc_by_ip(service, "172.25.254.11")
    alloc_id = service.create_allocation(make_input(service, ip="172.25.254.11", course="RHCSA-199"))

    with pytest.raises(SettingsError) as exc:
        settings.delete_course(pc.category_id, "RHCSA-199")
    assert "in use" in str(exc.value)


def test_grandfathered_course_can_be_edited(db, service):
    """If an allocation has an older course that is no longer in the active catalog,
    editing other details (e.g. phone) must not raise validation error."""
    alloc_id = service.create_allocation(make_input(service, course="RHCSA-199"))
    pc = pc_by_ip(service, "172.25.254.11")

    # Remove course from category's active list via raw SQL to simulate retired course
    with db.transaction() as conn:
        conn.execute("DELETE FROM courses WHERE category_id = ? AND name = 'RHCSA-199'", (pc.category_id,))

    # Editing the allocation while keeping course="RHCSA-199" must succeed
    data = make_input(service, course="RHCSA-199", phone="9111111111")
    service.update_allocation(alloc_id, data)
    updated = service.get_allocation(alloc_id)
    assert updated.phone == "9111111111"
    assert updated.course == "RHCSA-199"


# ----------------------------------------------------- Validation & Normalization
def test_whitespace_normalization_helpers():
    assert normalize_whitespace("   John   Doe  ") == "John Doe"
    assert normalize_whitespace("") == ""
    assert normalize_whitespace(None) == ""
    assert normalize_phone("  9876543210  ") == "9876543210"
    assert normalize_phone(None) == ""


def test_candidate_name_and_phone_normalized_on_save(service):
    alloc_id = service.create_allocation(
        make_input(service, name="  Alice   Wonderland  ", phone="  9876543210  ", gmail="  alice@test.org  ")
    )
    saved = service.get_allocation(alloc_id)
    assert saved.candidate_name == "Alice Wonderland"
    assert saved.phone == "9876543210"
    assert saved.gmail == "alice@test.org"


def test_orphan_candidate_cleaned_up_on_update(db, service):
    """When allocation updates to a new candidate, old candidate is deleted if unused."""
    alloc_id = service.create_allocation(make_input(service, name="Old Candidate", phone="9000000001", gmail="old@test.com"))
    with db.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM candidates WHERE name='Old Candidate'").fetchone()[0] == 1

    # Update allocation with new candidate details
    new_data = make_input(service, name="New Candidate", phone="9000000002", gmail="new@test.com")
    service.update_allocation(alloc_id, new_data)

    with db.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM candidates WHERE name='Old Candidate'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM candidates WHERE name='New Candidate'").fetchone()[0] == 1


# -------------------------------------------------------------- Backup & Restore
def test_backup_creates_valid_database(db, tmp_path):
    backup_file = backup_database(db, tmp_path / "backups")
    assert backup_file.exists()
    # Verification should succeed without raising BackupError
    validate_backup_file(backup_file)


def test_restore_rejects_corrupted_file(db, tmp_path):
    corrupt_file = tmp_path / "corrupt.db"
    corrupt_file.write_text("not a real sqlite database")

    with pytest.raises(BackupError):
        restore_database(db, corrupt_file)


def test_restore_rejects_live_database_itself(db):
    with pytest.raises(BackupError) as exc:
        restore_database(db, db.path)
    assert "live database itself" in str(exc.value)


def test_restore_creates_safety_copy(db, tmp_path, service):
    service.create_allocation(make_input(service))
    backup_file = backup_database(db, tmp_path / "backups")

    safety_path = restore_database(db, backup_file)
    assert safety_path.exists()
    validate_backup_file(safety_path)


# ------------------------------------------------------------- Email & Dashboard
def test_email_pending_status_and_failure_count(db, service):
    alloc_id = service.create_allocation(make_input(service))
    assert service.count_failed_emails() == 0

    service.set_email_status(alloc_id, email_service.EMAIL_PENDING)
    assert service.get_allocation(alloc_id).email_status == "Pending"

    service.set_email_status(alloc_id, email_service.EMAIL_FAILED, "Network error")
    assert service.count_failed_emails() == 1


def test_friendly_error_masks_excessive_length():
    long_msg = "Error: " + ("x" * 200)
    err = email_service.friendly_error(Exception(long_msg))
    assert len(err) <= 150
    assert err.endswith("...")


# ------------------------------------------------------ Allocation History Filters
def test_search_allocations_by_shift_and_course(service):
    service.create_allocation(make_input(service, shift=1, course="RHCSA-199"))
    service.create_allocation(make_input(service, shift=2, course="RHCE-294", phone="9000000002", gmail="two@test.com"))

    # Filter by shift
    shift1 = service.search_allocations(shift_number=1)
    assert len(shift1) == 1
    assert shift1[0].shift_number == 1

    shift2 = service.search_allocations(shift_number=2)
    assert len(shift2) == 1
    assert shift2[0].shift_number == 2

    # Filter by course
    rhce = service.search_allocations(course="RHCE-294")
    assert len(rhce) == 1
    assert rhce[0].course == "RHCE-294"

    empty = service.search_allocations(course="NONEXISTENT")
    assert len(empty) == 0


# --------------------------------------------------------- UI Details & Dialogs
def test_allocation_details_dialog(qapp, service):
    from ui.allocation_history import AllocationDetailsDialog
    alloc_id = service.create_allocation(make_input(service))
    alloc = service.get_allocation(alloc_id)
    dialog = AllocationDetailsDialog(alloc)
    assert f"#{alloc.id}" in dialog.windowTitle()
    dialog.close()
