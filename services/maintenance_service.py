"""Machines under repair: a PC marked for a date range cannot be booked on
those dates. It is skipped in free slots, blocked when saving, and shown as
"Under repair" on the Machines page and the Today board."""
from dataclasses import dataclass
from datetime import date

from database.models import STATUS_CANCELLED
from services import activity_service, date_utils, session


class MaintenanceError(Exception):
    pass


@dataclass(frozen=True)
class Maintenance:
    id: int
    pc_id: int
    pc_label: str
    ip_address: str
    category_name: str
    from_date: date
    to_date: date
    reason: str

    def covers(self, day):
        return self.from_date <= day <= self.to_date

    def describe(self):
        """Used by ConflictError, so a repair block reads like a booking clash."""
        fmt = date_utils.format_display_date
        why = f" ({self.reason})" if self.reason else ""
        return (f"PC {self.ip_address} ({self.pc_label}) is under repair from {fmt(self.from_date)} "
                f"to {fmt(self.to_date)}{why}. Choose another machine or dates.")


_SELECT = """
    SELECT m.*, p.label AS pc_label, p.ip_address, cat.name AS category_name
    FROM v3_pc_maintenance m
    JOIN pcs p ON p.id = m.pc_id
    JOIN categories cat ON cat.id = p.category_id
"""


def _row(r):
    return Maintenance(r["id"], r["pc_id"], r["pc_label"], r["ip_address"], r["category_name"],
                       date_utils.from_iso_date(r["from_date"]), date_utils.from_iso_date(r["to_date"]),
                       r["reason"] or "")


def overlapping(conn, pc_id, start, end):
    """Repair periods on pc_id that overlap start..end (inclusive)."""
    rows = conn.execute(_SELECT + " WHERE m.pc_id = ? AND m.from_date <= ? AND m.to_date >= ? ORDER BY m.from_date",
                        (pc_id, date_utils.to_iso_date(end), date_utils.to_iso_date(start))).fetchall()
    return [_row(r) for r in rows]


def blocked_pc_ids(db, start, end):
    with db.read() as conn:
        rows = conn.execute("SELECT DISTINCT pc_id FROM v3_pc_maintenance WHERE from_date <= ? AND to_date >= ?",
                            (date_utils.to_iso_date(end), date_utils.to_iso_date(start))).fetchall()
    return {r["pc_id"] for r in rows}


def list_maintenance(db, include_past=False, today=None):
    today = today or date.today()
    sql = _SELECT
    params = []
    if not include_past:
        sql += " WHERE m.to_date >= ?"
        params.append(date_utils.to_iso_date(today))
    sql += " ORDER BY m.from_date, p.ip_address"
    with db.read() as conn:
        return [_row(r) for r in conn.execute(sql, params).fetchall()]


def under_repair_on(db, day):
    """{pc_id: Maintenance} for machines under repair on `day`."""
    iso = date_utils.to_iso_date(day)
    with db.read() as conn:
        rows = conn.execute(_SELECT + " WHERE m.from_date <= ? AND m.to_date >= ?", (iso, iso)).fetchall()
    return {r["pc_id"]: _row(r) for r in rows}


def affected_bookings(db, pc_id, start, end):
    """Active bookings on pc_id that overlap the repair period (so staff can move them)."""
    from services.allocation_service import ALLOCATION_SELECT
    from database.models import Allocation
    with db.read() as conn:
        rows = conn.execute(
            ALLOCATION_SELECT + " WHERE a.pc_id = ? AND a.status != ? AND a.starting_date <= ? AND a.ending_date >= ?"
            " ORDER BY a.starting_date",
            (pc_id, STATUS_CANCELLED, date_utils.to_iso_date(end), date_utils.to_iso_date(start))).fetchall()
    return [Allocation.from_row(r) for r in rows]


def add_maintenance(db, pc_id, from_date, to_date, reason=""):
    if to_date < from_date:
        raise MaintenanceError("The 'to' date cannot be before the 'from' date.")
    reason = " ".join((reason or "").split())[:200]
    with db.transaction() as conn:
        pc = conn.execute("SELECT label, ip_address FROM pcs WHERE id = ?", (pc_id,)).fetchone()
        if pc is None:
            raise MaintenanceError("That machine no longer exists.")
        cur = conn.execute(
            "INSERT INTO v3_pc_maintenance (pc_id, from_date, to_date, reason, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (pc_id, date_utils.to_iso_date(from_date), date_utils.to_iso_date(to_date), reason,
             session.username(), date_utils.now_timestamp()))
        fmt = date_utils.format_display_date
        activity_service.log(conn, "Machine marked under repair",
                             details=f"{pc['ip_address']} ({pc['label']}) {fmt(from_date)} → {fmt(to_date)}"
                                     + (f": {reason}" if reason else ""))
        return cur.lastrowid


def remove_maintenance(db, maintenance_id):
    with db.transaction() as conn:
        row = conn.execute(_SELECT + " WHERE m.id = ?", (maintenance_id,)).fetchone()
        if row is None:
            return
        conn.execute("DELETE FROM v3_pc_maintenance WHERE id = ?", (maintenance_id,))
        activity_service.log(conn, "Machine repair finished", details=f"{row['ip_address']} ({row['pc_label']})")
