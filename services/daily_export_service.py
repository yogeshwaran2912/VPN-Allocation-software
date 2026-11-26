"""Daily bookings file for Google Drive.

Every day one Excel file, "Bookings 2026-11-26.xlsx", holding ONLY the people
whose slot was booked on that day (not the whole history again). Choose a
folder inside Google Drive for desktop ("My Drive\\...") and Google uploads the
files by itself.

- Today's file is rewritten while the software is open (every hour, after each
  booking and on close), so it always has the latest bookings of the day.
- Days the software missed (PC off) are filled in the next time it runs,
  up to CATCH_UP_DAYS back. Days with no bookings get no file.
"""
from datetime import date, datetime, timedelta
from pathlib import Path

from services.allocation_service import AllocationService
from services.settings_service import SettingsService

FOLDER_KEY = "daily_export_folder"
ENABLED_KEY = "daily_export_enabled"
LAST_KEY = "daily_export_last"        # last day whose file is final (yyyy-mm-dd)
LAST_RUN_KEY = "daily_export_last_run"
PREFIX = "Bookings"
CATCH_UP_DAYS = 14


def settings(db):
    s = SettingsService(db)
    return (s.get(ENABLED_KEY, "1") == "1", s.get(FOLDER_KEY, ""), s.get(LAST_RUN_KEY, ""))


def set_folder(db, folder, enabled=True):
    s = SettingsService(db)
    s.set(FOLDER_KEY, str(folder or ""))
    s.set(ENABLED_KEY, "1" if enabled else "0")


def file_for(folder, day):
    return Path(folder) / f"{PREFIX} {day.isoformat()}.xlsx"


def bookings_made_on(db, day):
    """Allocations whose booking was made on `day` (created_at), cancelled ones included
    so the office sees them, newest first."""
    key = day.isoformat()
    rows = [a for a in AllocationService(db).search_allocations() if (a.created_at or "")[:10] == key]
    return sorted(rows, key=lambda a: a.created_at or "", reverse=True)


def export_day(db, day, folder):
    """Write the file for one day. Returns the path, or None when nobody was booked that day."""
    from services.import_export_service import export_allocations_to_excel
    rows = bookings_made_on(db, day)
    path = file_for(folder, day)
    if not rows:
        return None
    return export_allocations_to_excel(
        rows, path, report_name=f"Bookings made on {day.strftime('%d-%b-%Y')}",
        filters_description="Only the candidates booked on this day")


def run(db, today=None):
    """Bring the folder up to date. Returns the list of files written."""
    enabled, folder, _ = settings(db)
    if not enabled or not folder:
        return []
    today = today or date.today()
    s = SettingsService(db)
    try:
        last_final = date.fromisoformat(s.get(LAST_KEY, ""))
    except ValueError:
        last_final = today - timedelta(days=1)
    start = max(last_final + timedelta(days=1), today - timedelta(days=CATCH_UP_DAYS))
    written = []
    day = start
    while day <= today:
        path = export_day(db, day, folder)
        if path:
            written.append(path)
        day += timedelta(days=1)
    s.set(LAST_KEY, (today - timedelta(days=1)).isoformat())  # past days are final now
    s.set(LAST_RUN_KEY, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return written
