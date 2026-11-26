"""Try the phone app on this PC, in a phone-sized window.

Uses a COPY of this PC's bookings in a stand-in online database, so nothing
done here changes the real data. Close the window to finish.

    python tests/mobile/try_phone_app.py <work folder>
"""
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)
for f in WORK.glob("*.db*"):
    f.unlink()
live = Path(os.environ.get("APPDATA", "")) / "VPN Allocation Software" / "vpn_allocation.db"
os.environ["VPN_ALLOC_DATA_DIR"] = str(WORK / "appdata")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import fake_turso  # noqa: E402
from database import shared  # noqa: E402
from database.connection import Database  # noqa: E402
from database.schema import init_db  # noqa: E402

# Copy of the real bookings (read only from the live file)
copy = WORK / "pc_copy.db"
if live.exists():
    src = sqlite3.connect(live.as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(str(copy))
    src.backup(dst)
    dst.close()
    src.close()
local = Database(copy)
init_db(local)
shared.connect_this_pc(local, str(WORK / "online.db"), "tok", folder=WORK / "pc")
srv = fake_turso.serve(str(WORK / "online.db"), 8766)
BASE = "http://127.0.0.1:8766"

app = QApplication(sys.argv)
view = QWebEngineView()
view.setWindowTitle("VPN Allocation - phone app (test copy)")
view.setWindowIcon(QIcon(str(ROOT / "logo.png")))
view.resize(400, 820)


def first_load(ok):
    view.loadFinished.disconnect(first_load)
    # Fill in the connection like a staff member would on first start
    view.page().runJavaScript(
        "localStorage.clear(); DB.save('%s', 'tok'); localStorage.removeItem('vpn_user'); location.reload();" % BASE)


view.loadFinished.connect(first_load)
view.load(QUrl(BASE + "/index.html"))
view.show()
print("Phone app window is open. Close it to finish.", flush=True)
app.exec()
srv.shutdown()
