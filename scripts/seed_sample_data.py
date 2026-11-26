"""Create a SEPARATE sample database for testing V3.

    python scripts\\seed_sample_data.py            # creates .\\sample_data\\vpn_allocation.db
    python scripts\\seed_sample_data.py --reset    # wipe and recreate it

It never touches the real database in %APPDATA%. Open V3 on the sample data
with scripts\\run_with_sample_data.bat. All dates are relative to today, so the
scenarios stay valid whenever you run it.
"""
import argparse
import os
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "sample_data"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=str(DEFAULT_DIR))
    parser.add_argument("--reset", action="store_true", help="delete existing sample data first")
    args = parser.parse_args()

    data_dir = Path(args.data_dir).resolve()
    live = (Path(os.environ.get("APPDATA") or Path.home()) / "VPN Allocation Software").resolve()
    if data_dir == live:
        sys.exit("Refusing to write sample data into the real database folder.")
    if args.reset and data_dir.exists():
        # Remove the contents, not the folder: OneDrive may hold a lock on it.
        for child in data_dir.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
    os.environ["VPN_ALLOC_DATA_DIR"] = str(data_dir)
    sys.path.insert(0, str(ROOT))

    from database.connection import Database
    from database.models import AllocationInput
    from database.schema import init_db
    from services.allocation_service import AllocationService
    from services.settings_service import SettingsService

    db = Database(data_dir / "vpn_allocation.db")
    init_db(db)
    svc, settings = AllocationService(db), SettingsService(db)
    if svc.search_allocations():
        sys.exit(f"Sample data already exists in {data_dir}. Use --reset to recreate it.")

    # ---- machine logins (sent in the confirmation email / WhatsApp)
    for pc in svc.list_pcs(include_inactive=True):
        settings.set_pc_credentials(pc.id, f"student{pc.ip_address.split('.')[-1]}", f"Lab@{pc.ip_address.split('.')[-1]}#24")

    ip = {p.ip_address: p.id for p in svc.list_pcs()}
    today = date.today()

    def book(name, phone, course, pc_ip, shift, start_offset, exam_offset=None, gmail=None):
        start = today + timedelta(days=start_offset)
        return svc.create_allocation(AllocationInput(
            pc_id=ip[pc_ip], candidate_name=name, shift_number=shift, course=course,
            ending_date=start + timedelta(days=10), phone=phone,
            gmail=gmail or f"{name.split()[0].lower()}.test@gmail.com", starting_date=start,
            exam_date=today + timedelta(days=exam_offset) if exam_offset is not None else None,
            period_explicit=True))

    scenarios = []

    # 1. Running now -> search shows "already booked 1 slot"
    a = book("Arun Prakash", "9000000001", "RHCSA-199", "172.25.254.11", 1, -3, exam_offset=9)
    svc.set_email_status(a, "Sent")
    svc.set_whatsapp_status(a, "Sent")
    scenarios.append(("9000000001", "Active booking (started 3 days ago, exam set)"))

    # 2. Ends today -> last day of slot (overnight Shift 4 runs until 04:30 tomorrow,
    #    so it is still open whatever time today you test it)
    a = book("Bhavana Reddy", "9000000002", "DO374", "172.25.254.1", 4, -10)
    svc.set_email_status(a, "Sent")
    scenarios.append(("9000000002", "Active booking, LAST day today (no exam date)"))

    # 3. Upcoming -> also locked
    a = book("Charan Kumar", "9000000003", "RHCE-294", "172.25.254.12", 3, 5, exam_offset=16)
    svc.set_email_status(a, "Failed", "Could not reach the mail server.")
    svc.set_whatsapp_status(a, "Failed", "WhatsApp API error 401: invalid token")
    scenarios.append(("9000000003", "Upcoming booking (starts in 5 days) - email/WhatsApp FAILED"))

    # 4. Finished -> can book again, name/Gmail pre-filled
    book("Deepa Lakshmi", "9000000004", "DO280", "172.25.254.13", 1, -25, exam_offset=-14)
    scenarios.append(("9000000004", "Completed booking -> new booking allowed (details pre-filled)"))

    # 5. Cancelled -> can book again
    a = book("Ezhil Arasan", "9000000005", "294", "172.25.254.21", 2, 2)
    svc.cancel_allocation(a, "Candidate rescheduled")
    scenarios.append(("9000000005", "Cancelled booking -> new booking allowed"))

    # 6. CKA almost full: 3 of 8 CKA machine-shifts busy from tomorrow
    book("Farhan Ali", "9000000006", "CKA", "172.25.254.228", 1, 0, exam_offset=11)
    book("Gayathri S", "9000000007", "CKA", "172.25.254.228", 2, 1)
    book("Harish V", "9000000008", "CKA", "172.25.254.230", 4, -2, exam_offset=10)  # overnight shift
    scenarios.append(("9000000006-08", "CKA bookings: CKA slot screen shows only the remaining free slots"))

    # 7. Foundation busy for dashboard utilisation
    for i, pc_ip in enumerate(["172.25.254.2", "172.25.254.3", "172.25.254.4"]):
        book(f"Foundation Trainee {i + 1}", f"90000001{i:02d}", "DO374", pc_ip, 1 + i, -1)
    scenarios.append(("9000000100-102", "Foundation bookings (dashboard utilisation)"))

    # 8. Exam this week for the dashboard KPI
    book("Indhu Priya", "9000000009", "DO188", "172.25.254.14", 3, -6, exam_offset=4)
    scenarios.append(("9000000009", "Exam date within 7 days"))

    print(f"Sample database created: {db.path}\n")
    print("Phone numbers to try on the Home search:")
    for phone, what in scenarios:
        print(f"  {phone:<16} {what}")
    print("  9999999999       Brand-new candidate -> booking form")
    print("\nMachine logins: username studentNN / password Lab@NN#24 (NN = last part of the IP).")
    print("Open V3 on this data: scripts\\run_with_sample_data.bat")


if __name__ == "__main__":
    main()
