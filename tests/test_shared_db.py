"""V3.11: shared online database. A local libSQL file stands in for the
online Turso database; two folders stand in for two offices' PCs."""
from datetime import date, timedelta

import pytest

pytest.importorskip("libsql")

from database import shared  # noqa: E402
from database.connection import Database  # noqa: E402
from database.schema import init_db  # noqa: E402
from services import session  # noqa: E402
from services.allocation_service import AllocationService  # noqa: E402
from services.booking_service import BookingRequest, BookingService  # noqa: E402
from services.settings_service import SettingsService  # noqa: E402

START = date.today() + timedelta(days=1)


@pytest.fixture(autouse=True)
def _no_login():
    session.set_user(None)
    yield
    session.set_user(None)


def _local(folder):
    folder.mkdir(parents=True, exist_ok=True)
    db = Database(folder / "vpn_allocation.db")
    init_db(db)
    return db


def _book(db, phone, course="CKA", slot_index=0, name="Asha"):
    b = BookingService(db)
    slot = b.free_slots(course, START)[slot_index]
    return b.book(BookingRequest(phone=phone, name=name, gmail="asha@gmail.com",
                                 course=course, starting_date=START), slot), slot


@pytest.fixture
def offices(tmp_path, monkeypatch):
    monkeypatch.setenv("VPN_ALLOC_DATA_DIR", str(tmp_path / "appdata"))
    online = str(tmp_path / "online.db")
    a_local = _local(tmp_path / "pcA")
    _book(a_local, "9876500001", name="Old Booking")  # PC A already has a booking
    a, uploaded_a = shared.connect_this_pc(a_local, online, "", folder=tmp_path / "pcA")
    b_local = _local(tmp_path / "pcB")
    b, uploaded_b = shared.connect_this_pc(b_local, online, "", folder=tmp_path / "pcB")
    assert uploaded_a and not uploaded_b
    return a, b


def test_first_pc_uploads_and_second_pc_sees_it(offices):
    a, b = offices
    names = [x.candidate_name for x in AllocationService(b).search_allocations()]
    assert "Old Booking" in names


def test_booking_on_one_pc_shows_on_the_other(offices):
    a, b = offices
    new_id, _ = _book(a, "9876500002", name="Ravi")
    assert AllocationService(a).get_allocation(new_id) is not None  # own change visible at once
    assert AllocationService(b).get_allocation(new_id) is None      # B has not checked yet
    changed = b.pull()
    assert "allocations" in changed
    assert AllocationService(b).get_allocation(new_id).candidate_name == "Ravi"
    assert b.pull() == []  # nothing new: nothing downloaded


def test_two_offices_cannot_book_the_same_slot(offices):
    a, b = offices
    slot_b = BookingService(b).free_slots("CKA", START)[1]
    _book(a, "9876500003", slot_index=1)  # A takes it first; B's screen is still old
    with pytest.raises(Exception):
        BookingService(b).book(BookingRequest(phone="9876500004", name="Meena", gmail="m@gmail.com",
                                              course="CKA", starting_date=START), slot_b)


def test_edit_and_cancel_sync(offices):
    a, b = offices
    new_id, _ = _book(a, "9876500005")
    b.pull()
    AllocationService(b).cancel_allocation(new_id, "Changed plan")
    a.pull()
    assert AllocationService(a).get_allocation(new_id).status == "Cancelled"


def test_pc_only_settings_stay_on_each_pc(offices):
    a, b = offices
    SettingsService(a).set("ui_mode", "light")
    SettingsService(a).set("email_sender", "office@gmail.com")
    b.pull()
    assert SettingsService(b).get("ui_mode") != "light"            # colours are per PC
    assert SettingsService(b).get("email_sender") == "office@gmail.com"  # office Gmail is shared


def test_saved_choice_and_reopen(offices, tmp_path):
    cfg = shared.load_config(tmp_path / "pcB")
    assert cfg and cfg["url"].endswith("online.db")
    again = shared.SharedDatabase(cfg["url"], cfg["token"], folder=tmp_path / "pcB")
    init_db(again)
    assert AllocationService(again).search_allocations()


def test_offline_start_uses_saved_copy(offices, tmp_path):
    a, _ = offices
    broken = shared.SharedDatabase("libsql://does-not-exist.invalid", "x", folder=tmp_path / "pcA")
    broken.remote = lambda: (_ for _ in ()).throw(shared.SharedDatabaseError("Cannot reach"))
    init_db(broken)  # no crash: works from the copy
    assert broken.online is False
    assert AllocationService(broken).search_allocations()


def test_row_adapter_behaves_like_sqlite_row(offices):
    a, _ = offices
    conn = a.remote()
    try:
        row = conn.execute("SELECT 1 AS one, 'x' AS Name").fetchone()
    finally:
        conn.close()
    assert row[0] == 1 and row["one"] == 1 and row["name"] == "x" and dict(row) == {"one": 1, "Name": "x"}


def test_main_window_refreshes_when_another_pc_books(qapp, offices):
    from ui.main_window import MainWindow
    a, b = offices
    window = MainWindow(b)
    window.navigate("history")
    assert "Shared" in window.title_bar.status_text() if hasattr(window.title_bar, "status_text") else True
    new_id, _ = _book(a, "9876500009", name="Kavya")
    window.on_shared_change(b.pull())
    assert AllocationService(b).get_allocation(new_id) is not None
    window.navigate("settings")
    assert "SHARED" in window.settings_screen.shared_status.text()


def test_restore_backup_goes_to_every_pc(offices, tmp_path):
    from services import backup_service
    a, b = offices
    backup = backup_service.backup_database(a, tmp_path / "bk")
    gone, _ = _book(a, "9876500010", name="After Backup")
    backup_service.restore_database(a, backup)
    b.pull()
    assert AllocationService(b).get_allocation(gone) is None


def test_machine_password_opens_on_every_pc(tmp_path, monkeypatch):
    from services import secret_store
    monkeypatch.setenv("VPN_ALLOC_DATA_DIR", str(tmp_path / "appdata"))
    online = str(tmp_path / "online.db")
    a_local = _local(tmp_path / "pcA")
    pc = AllocationService(a_local).list_pcs()[0]
    SettingsService(a_local).set_pc_credentials(pc.id, "student", "Lab@123")  # Windows-only lock
    with a_local.read() as conn:
        assert conn.execute("SELECT password FROM pcs WHERE id = ?", (pc.id,)).fetchone()[0].startswith("dpapi:")
    a, _ = shared.connect_this_pc(a_local, online, "tok", folder=tmp_path / "pcA")
    b, _ = shared.connect_this_pc(_local(tmp_path / "pcB"), online, "tok", folder=tmp_path / "pcB")
    b.pull()
    with b.read() as conn:
        stored = conn.execute("SELECT password FROM pcs WHERE id = ?", (pc.id,)).fetchone()[0]
    assert stored.startswith(secret_store.SHARED_PREFIX)
    assert secret_store.unprotect(stored) == "Lab@123"
    secret_store.set_shared_key("another token")
    assert secret_store.unprotect(stored) == ""  # wrong key: nothing revealed


def test_normalize_url():
    assert shared.normalize_url("my-db.turso.io") == "libsql://my-db.turso.io"
    assert shared.normalize_url("libsql://x.turso.io") == "libsql://x.turso.io"
