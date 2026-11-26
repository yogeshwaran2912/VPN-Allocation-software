"""End-to-end check of the phone app on this PC.

Starts the stand-in online database, connects a "PC" to it (shared database),
opens the phone screens at phone size and uses every feature, checking each
result against the PC software's own code. Screenshots go to the folder given
as the first argument.

    python tests/mobile/phone_preview.py <output folder>
"""
import base64
import io
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
os.environ["VPN_ALLOC_DATA_DIR"] = str(OUT / "appdata")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --no-sandbox")

from PySide6.QtCore import QEventLoop, QTimer, QUrl  # noqa: E402
from PySide6.QtWebEngineCore import QWebEnginePage  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import fake_turso  # noqa: E402
from database import shared  # noqa: E402
from database.connection import Database  # noqa: E402
from database.schema import init_db  # noqa: E402
from services import monthly_service, secret_store, user_service  # noqa: E402
from services.allocation_service import AllocationService  # noqa: E402
from services.booking_service import BookingRequest, BookingService  # noqa: E402
from services.settings_service import SettingsService  # noqa: E402

results, js_errors = [], []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


# ------------------------------------------------------------- PC side setup
for f in OUT.glob("*.db*"):
    f.unlink()
local = Database(OUT / "pc_local.db")
init_db(local)
svc = AllocationService(local)
cka = [p for p in svc.list_pcs() if p.ip_address == "172.25.254.228"][0]
SettingsService(local).set_pc_credentials(cka.id, "student", "Lab@123")
user_service.create_user(local, "admin", "Admin User", "admin", "secret1")
online = OUT / "online.db"
pc, _ = shared.connect_this_pc(local, str(online), "tok", folder=OUT / "pcA")
start = date.today() + timedelta(days=1)
b = BookingService(pc)
b.book(BookingRequest(phone="9876500001", name="Booked On PC", gmail="pc@gmail.com", course="RHCSA-199",
                      starting_date=start), b.free_slots("RHCSA-199", start)[0])
b.book(BookingRequest(phone="9876500011", name="Starts Today", gmail="t@gmail.com", course="DO280",
                      starting_date=date.today()), b.free_slots("DO280", date.today())[0])
srv = fake_turso.serve(str(online), 8765)
BASE = "http://127.0.0.1:8765"


# --------------------------------------------------------------- phone side
class Page(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            js_errors.append(f"{source.split('/')[-1]}:{line} {message}")
            print("JS ERROR", source.split("/")[-1], line, message, flush=True)


app = QApplication(sys.argv)
view = QWebEngineView()
view.setPage(Page(view))
view.resize(412, 880)
view.show()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def js(code):
    box = {}
    loop = QEventLoop()

    def done(v):
        box["v"] = v
        loop.quit()
    view.page().runJavaScript(code, 0, done)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    return box.get("v")


def run_async(code, timeout=60):
    """Run an async JS expression; returns its JSON-able result."""
    js("window.__r = undefined; window.__e = undefined; (async () => { try { const v = await (" + code +
       "); window.__r = v === undefined ? 'null' : JSON.stringify(v); } catch (e) { window.__e = String(e && (e.errors || e.message) || e); } })()")
    end = time.time() + timeout
    while time.time() < end:
        state = js("window.__e !== undefined ? 'e' : window.__r !== undefined ? 'r' : ''")
        if state == "e":
            raise RuntimeError(js("window.__e"))
        if state == "r":
            import json
            raw = js("window.__r")
            return json.loads(raw) if raw not in (None, "undefined") else None
        wait(150)
    raise TimeoutError(code)


def until(expr, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if js(f"!!({expr})"):
            return True
        wait(200)
    return False


def shot(name):
    wait(1500)
    view.grab().save(str(OUT / f"{name}.png"))


def text():
    return js("document.body.innerText") or ""


def click(sel):
    js(f"document.querySelector({sel!r}).click()")


view.load(QUrl(BASE + "/index.html"))
check("app opens", until("document.querySelector('#url')"))
js("localStorage.clear(); localStorage.setItem('vpn_look', JSON.stringify({mode:'dark', rotate:false, seconds:10}))")
view.reload()
until("document.querySelector('#url')")
shot("01_connect")

js("document.querySelector('#url').value='%s'; document.querySelector('#token').value='wrong'; document.querySelector('#go').click()" % BASE)
check("wrong token refused", until("document.querySelector('.errors')") and "refused the token" in text())
js("document.querySelector('#token').value='tok'; document.querySelector('#go').click()")
check("asks for sign in", until("document.querySelector('#u')"))
js("document.querySelector('#u').value='admin'; document.querySelector('#p').value='secret1'; document.querySelector('#go').click()")
check("signs in with the PC staff password", until("document.querySelector('.tour-dots')"))
shot("02_welcome_tour")
click("#t-skip")

# ---- Dashboard numbers = PC
check("dashboard shown", until("document.body.innerText.includes('New bookings · last 30 days')"))
shot("03_dashboard")
stats = svc_shared = AllocationService(pc).get_dashboard_stats(date.today())
d = run_async("Data.dashboard()")
check("dashboard free slots = PC", d["stats"]["free"] == stats["free_today"], f"{d['stats']['free']} vs {stats['free_today']}")
check("dashboard exams in 7 days = PC", d["stats"]["exams"] == stats["exams_this_week"])
check("dashboard active bookings = PC", d["stats"]["active"] == len(AllocationService(pc).search_allocations(status="Active")))

# ---- Search (top bar on every screen, like the PC)
check("search button in the top bar", js("!document.querySelector('#search-btn').classList.contains('hidden')"))
click("#search-btn")
until("document.querySelector('#qs')")
js("{ const q = document.querySelector('#qs'); q.value = 'Booked On'; q.dispatchEvent(new Event('input')); }")
check("search finds bookings by name", until("document.querySelector('#qs-res') && document.querySelector('#qs-res').innerText.includes('Booked On PC')"))
shot("03b_search")
js("{ const q = document.querySelector('#qs'); q.value = '98765 00001'; q.dispatchEvent(new Event('input')); }")
check("phone hint like the PC", until("document.querySelector('#qs-hint').textContent.includes('10 digits')"))
click("#qs-go")
check("phone search opens the existing booking", until("document.body.innerText.includes('You have already booked 1 slot')"))
js("showTab('book')")
until("document.querySelector('#phone')")
js("{ const p = document.querySelector('#phone'); p.value = '98765'; p.dispatchEvent(new Event('input')); }")
check("Book tab counts digits like the PC", "5 of 10 digits typed" in js("document.querySelector('#hint').textContent"))
shot("03c_search_page")

# ---- Today
js("nav('today', {}, true)")
check("today board", until("document.body.innerText.includes('Starting today')") and "Starts Today" in text())
shot("04_today")

# ---- Book on the phone
js("showTab('book')")
until("document.querySelector('#phone')")
js("document.querySelector('#phone').value='9876500002'; document.querySelector('#go').click()")
until("document.querySelector('#name')")
idx = int(js("Array.from(document.querySelectorAll('#course option')).findIndex(o => o.textContent.startsWith('CKA'))"))
js(f"document.querySelector('#name').value='Phone Candidate'; document.querySelector('#gmail').value='phone@gmail.com';"
   f"document.querySelector('#course').value='{idx}'; document.querySelector('#next').click()")
until("document.querySelectorAll('.slot').length > 0")
js(f"document.querySelector('.slot[data-k=\"{cka.id}-1\"]').click(); document.querySelector('#confirm').click()")
check("booked on the phone", until("document.body.innerText.includes('Slot booked successfully')"))
check("machine password shown", "Lab@123" in text() or until("document.querySelector('#pwb')"))
shot("05_booking_details")
pc.pull()
phone_booking = AllocationService(pc).search_allocations("9876500002")[0]
check("PC sees the phone booking", phone_booking.created_by == "admin")

# ---- Edit Allocation (name) and Change booking (extend 2 days)
js(f"nav('edit', {{id: {phone_booking.id}}}, true)")
until("document.querySelector('#save') && document.querySelector('#avail').textContent.includes('Free')")
shot("06_edit")
js("document.querySelector('#name').value='Phone Candidate Edited'; document.querySelector('#save').click()")
until("document.querySelector('#ask-yes')")
click("#ask-yes")
until("document.body.innerText.includes('Phone Candidate Edited')")
pc.pull()
edited = AllocationService(pc).get_allocation(phone_booking.id)
check("edit reaches the PC", edited.candidate_name == "Phone Candidate Edited")
check("edit keeps PC rule start = end - 10", (edited.ending_date - edited.starting_date).days == 10)
js(f"nav('change', {{id: {phone_booking.id}}}, true)")
until("document.querySelector('#days')")
js("document.querySelector('#days').value='2'; document.querySelector('#days').dispatchEvent(new Event('input'))")
until("document.querySelector('#ext').textContent.includes('New ending date')")
shot("07_change")
click("#go")
until("document.body.innerText.includes('extended')")
pc.pull()
check("extend reaches the PC", AllocationService(pc).get_allocation(phone_booking.id).ending_date == edited.ending_date + timedelta(days=2))

# ---- Bookings with filters
js("showTab('list')")
check("bookings list", until("document.querySelectorAll('.list-item').length >= 3"))
js("document.querySelector('details.filters').open = true")
shot("08_bookings")

# ---- Machines + allocate from a machine
js("showTab('machines')")
check("machines board", until("document.querySelectorAll('.shift-row').length > 0"))
shot("09_machines")
free_row = js("(() => { const r = document.querySelector('.shift-row.free'); return r ? r.dataset.pc + '-' + r.dataset.alloc : ''; })()")
pc_id, shift_no = map(int, free_row.split("-"))
js("document.querySelector('.shift-row.free').click()")
until("document.querySelector('#avail').textContent.includes('Free')")
js("document.querySelector('#name').value='Machine Booking'; document.querySelector('#course').selectedIndex = 1;"
   "document.querySelector('#phone').value='9876500005'; document.querySelector('#gmail').value='m@gmail.com';"
   "document.querySelector('#save').click()")
check("allocate from machine", until("document.body.innerText.includes('Slot booked successfully')"))
pc.pull()
mb = AllocationService(pc).search_allocations("9876500005")
check("PC sees machine allocation", mb and mb[0].pc_id == pc_id and mb[0].shift_number == shift_no)

# ---- Reports + Excel
from openpyxl import load_workbook  # noqa: E402
rows = run_async(f"Data.report('date_wise', D.today() - 5, D.today() + 30, null, null, '', false)")
pc_rows = sorted(AllocationService(pc).search_allocations(date_from=date.today() - timedelta(days=5),
                                                          date_to=date.today() + timedelta(days=30), include_cancelled=False),
                 key=lambda a: a.id)
check("report rows = PC", sorted(r["id"] for r in rows) == [a.id for a in pc_rows], f"{len(rows)} vs {len(pc_rows)}")
b64 = run_async("(async () => makeXlsx([{name:'Report', header:true, rows:[Data.COLUMNS].concat((await Data.report('date_wise', "
                "D.today()-5, D.today()+30, null, null, '', false)).map(a => Data.reportRow(a)))}]))()")
wb = load_workbook(io.BytesIO(base64.b64decode(b64)))
ws = wb["Report"]
check("phone Excel opens on the PC", ws.cell(1, 1).value == "Allocation ID" and ws.max_row == len(rows) + 1)
check("phone Excel dates are real dates", hasattr(ws.cell(2, 9).value, "year"))
js("nav('reports', {}, true)")
until("document.querySelector('#gen')")
js("document.querySelector('#type').value='date_wise'; document.querySelector('#type').dispatchEvent(new Event('change'));"
   "document.querySelector('#to').value=D.toIso(D.today()+30); document.querySelector('#gen').click()")
until("document.querySelectorAll('#out .list-item').length > 0")
shot("10_reports")

# ---- Monthly summary = PC
m = run_async(f"Data.month({date.today().year}, {date.today().month})")
pcm = monthly_service.month_summary(pc, date.today().year, date.today().month)
check("monthly numbers = PC", (m["running"], m["used"], m["capacity"], m["newBookings"]) ==
      (pcm.running_bookings, pcm.used, pcm.capacity, pcm.new_bookings))
js("nav('monthly', {}, true)")
until("document.body.innerText.includes('Machine usage')")
shot("11_monthly")

# ---- Settings: staff account made on the phone signs in on the PC; PC login set on the phone opens on the PC
run_async("Data.createUser('frontdesk1', 'Front Desk One', 'staff', 'desk123')")
pc.pull()
check("phone-made staff account signs in on the PC", user_service.authenticate(pc, "frontdesk1", "desk123") is not None)
pc230 = [p for p in AllocationService(pc).list_pcs() if p.ip_address == "172.25.254.230"][0]
run_async(f"Data.setPcLogin({pc230.id}, 'labuser', 'Phone#Pass1')")
pc.pull()
check("phone-set machine password opens on the PC", AllocationService(pc).get_pc(pc230.id).password == "Phone#Pass1")
run_async("Data.addCourse(1, 'TEST-COURSE')")
pc.pull()
check("course added on phone reaches PC", "TEST-COURSE" in AllocationService(pc).list_courses(1))
run_async("Data.updateShifts([[1,'07:00','12:00'],[2,'12:30','17:30'],[3,'18:00','23:00'],[4,'23:30','04:30']])")
js("nav('settings', {}, true)")
until("document.body.innerText.includes('PCs & IP Addresses')")
shot("12_settings")
js("nav('setStaff', {}, true)")
until("document.body.innerText.includes('frontdesk1')")
shot("13_staff")

# ---- Excel import: same fingerprints as the PC import
from openpyxl import Workbook  # noqa: E402
xl = Workbook()
sh = xl.active
sh.title = "Candidate Details"
sh.append(["Foundation Name", "Course", "Timing", "Starting Date", "Exam / Ending Date", "Phone number", "Gmail ID"])
sh.append(["Ravi Kumar", "RHCSA", "7 AM", date(2026, 1, 5), date(2026, 1, 15), 9876543210, "ravi@gmail.com"])
sh.append(["Asha", "CKA", "", "05-02-2026", "15/02/2026", "", ""])
xl_path = OUT / "candidates.xlsx"
xl.save(xl_path)
b64x = base64.b64encode(xl_path.read_bytes()).decode()
res = run_async(f"(async () => {{ const buf = Uint8Array.from(atob('{b64x}'), c => c.charCodeAt(0)).buffer;"
                f" const p = readCandidateDetails(await readXlsx(buf)); return Data.importRecords('candidates.xlsx', p.sheet, p.records); }})()")
check("phone import reads the sheet", res["inserted"] == 2 and res["incomplete"] == 1, str(res))
from services.import_export_service import import_candidate_details  # noqa: E402
again = import_candidate_details(pc, xl_path)
check("PC sees the same rows as already imported (same fingerprints)", again.inserted == 0 and again.duplicates == 2,
      f"inserted={again.inserted} dup={again.duplicates}")
js("nav('setImport', {}, true)")
until("document.body.innerText.includes('Ravi Kumar')")
shot("14_import")

# ---- Help, appearance, more
js("showTab('more')")
until("document.body.innerText.includes('Monthly summary')")
shot("15_more")
js("nav('help', {topic:'book'}, true)")
until("document.body.innerText.includes('Help & Guide')")
shot("16_help")
js("nav('appearance', {}, true)")
until("document.querySelector('.swatches')")
js("document.querySelector('.sw[data-k=aurora]').click()")
shot("17_appearance")

# ---- Double booking + cancel + delete
js("showTab('book')")
until("document.querySelector('#phone')")
js("document.querySelector('#phone').value='9876500003'; document.querySelector('#go').click()")
until("document.querySelector('#name')")
idx = int(js("Array.from(document.querySelectorAll('#course option')).findIndex(o => o.textContent.startsWith('CKA'))"))
js(f"document.querySelector('#name').value='Late Phone'; document.querySelector('#gmail').value='late@gmail.com';"
   f"document.querySelector('#course').value='{idx}'; document.querySelector('#next').click()")
until("document.querySelectorAll('.slot').length > 0")
pid, sn = map(int, js("document.querySelector('.slot').dataset.k").split("-"))
pc.pull()
pc_free = BookingService(pc).free_slots("CKA", date.today())
phone_keys = js("Array.from(document.querySelectorAll('.slot')).map(s => s.dataset.k).join(',')")
check("phone free machines = PC free machines", sorted(phone_keys.split(",")) == sorted(f"{s.pc_id}-{s.shift_number}" for s in pc_free),
      f"phone={phone_keys} pc={[(s.pc_id, s.shift_number) for s in pc_free]}")
take = [s for s in pc_free if s.pc_id == pid and s.shift_number == sn][0]
BookingService(pc).book(BookingRequest(phone="9876500004", name="PC Was First", gmail="first@gmail.com",
                                       course="CKA", starting_date=date.today()), take)
js("document.querySelector('.slot').click(); document.querySelector('#confirm').click()")
check("double booking blocked", until("document.querySelector('#toast').innerText.includes('just booked')"))
js(f"nav('booking', {{id: {phone_booking.id}}}, true)")
until("document.querySelector('#cancel')")
click("#cancel")
until("document.querySelector('#yes')")
js("document.querySelector('#reason').value='Test cancel'; document.querySelector('#yes').click()")
until("document.body.innerText.includes('Cancellation reason')")
pc.pull()
check("cancel reaches the PC", AllocationService(pc).get_allocation(phone_booking.id).status == "Cancelled")
click("#del")
until("document.querySelector('#ask-yes')")
click("#ask-yes")
wait(2500)
pc.pull()
check("admin delete reaches the PC", AllocationService(pc).get_allocation(phone_booking.id) is None)

check("no JavaScript errors", not js_errors, "; ".join(js_errors[:3]))
failed = [r for r in results if not r[1]]
print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed. Screenshots: {OUT}")
srv.shutdown()
sys.exit(1 if failed else 0)
