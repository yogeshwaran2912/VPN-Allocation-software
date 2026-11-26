import os
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from database.connection import Database  # noqa: E402
from database.models import AllocationInput  # noqa: E402
from database.schema import init_db  # noqa: E402
from services.allocation_service import AllocationService  # noqa: E402


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("VPN_ALLOC_DATA_DIR", str(tmp_path / "appdata"))
    database = Database(tmp_path / "test.db")
    init_db(database)
    return database


@pytest.fixture
def service(db):
    return AllocationService(db)


def pc_by_ip(service, ip):
    return next(p for p in service.list_pcs(include_inactive=True) if p.ip_address == ip)


def make_input(service, ip="172.25.254.11", name="Ravi Kumar", shift=1, course="RHCSA-199",
               ending=date(2026, 11, 15), phone="9876543210", gmail="ravi.kumar@gmail.com"):
    return AllocationInput(
        pc_id=pc_by_ip(service, ip).id, candidate_name=name, shift_number=shift,
        course=course, ending_date=ending, phone=phone, gmail=gmail,
    )


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _no_shared_key():
    """A shared-database test must not leave its password key switched on."""
    from services import secret_store
    secret_store.set_shared_key(None)
    yield
    secret_store.set_shared_key(None)


@pytest.fixture(autouse=True)
def _cleanup_windows():
    """Delete windows left by a test, so later colour switches only restyle
    what is really open (otherwise every test gets slower)."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        w.close()
        w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
