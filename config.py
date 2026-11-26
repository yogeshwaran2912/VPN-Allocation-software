"""Central configuration for VPN Allocation Software.

Categories, PC/IP mappings, course options and shift timings are defined here
and seeded into the SQLite database on first start. PCs and shift timings can
afterwards be adjusted from the Settings screen.
"""
import os
import sys
from pathlib import Path

APP_NAME = "VPN Allocation Software"
# Never rename: the database folder in %APPDATA% is found by this name.
APP_DATA_FOLDER_NAME = "VPN Allocation Software"
DB_FILENAME = "vpn_allocation.db"

# ---- Company branding (title bar, window icon, Home page, welcome tour)
COMPANY_NAME = "Advantage Pro"
COMPANY_TAGLINE = "Networking with success"
LOGO_FILENAME = "logo.png"


def resource_path(name):
    """Path of a file shipped next to main.py (or inside the PyInstaller bundle)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name

# Starting Date = Exam / Ending Date minus this many calendar days.
STARTING_DATE_OFFSET_DAYS = 10

SUBNET = "172.25.254"


def ip_range(prefix, first, last):
    """Return every address prefix.first .. prefix.last (inclusive)."""
    return [f"{prefix}.{n}" for n in range(first, last + 1)]


# The four main categories. Order here is the order shown on the dashboard.
# To add the fifth Foundation PC, append its IP to "ips" (or use Settings).
CATEGORIES = [
    {
        "code": "FOUNDATION",
        "name": "Foundation",
        "courses": ["DO374"],
        "ips": [
            "172.25.254.1",
            "172.25.254.2",
            "172.25.254.3",
            "172.25.254.4",
        ],
    },
    {
        "code": "RHEL9",
        "name": "RHEL Version 9",
        "courses": ["RHCSA-199", "RHCE-294", "DO188", "DO280"],
        "ips": ip_range(SUBNET, 11, 20) + ip_range(SUBNET, 31, 42),
    },
    {
        "code": "RHEL10",
        "name": "RHEL Version 10",
        "courses": ["294"],
        "ips": ip_range(SUBNET, 21, 30),
    },
    {
        "code": "CKA",
        "name": "CKA",
        "courses": ["CKA"],
        "ips": ["172.25.254.228", "172.25.254.230"],
    },
]

# 24-hour HH:MM. An end time at or before the start time means the shift
# ends on the following calendar day (Shift 4).
SHIFTS = [
    {"number": 1, "start": "07:00", "end": "12:00"},
    {"number": 2, "start": "12:30", "end": "17:30"},
    {"number": 3, "start": "18:00", "end": "23:00"},
    {"number": 4, "start": "23:30", "end": "04:30"},
]


def get_data_dir():
    """Persistent folder for the database (outside the EXE).

    Defaults to %APPDATA%\\VPN Allocation Software. The VPN_ALLOC_DATA_DIR
    environment variable overrides it (used by tests).
    """
    override = os.environ.get("VPN_ALLOC_DATA_DIR")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_DATA_FOLDER_NAME


def get_default_backup_dir():
    return Path.home() / "Documents" / "VPN Allocation Backups"
