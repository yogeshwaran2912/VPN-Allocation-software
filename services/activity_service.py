"""Activity log: who booked, changed, cancelled or deleted what, and when."""
from dataclasses import dataclass

from services import date_utils, session


@dataclass(frozen=True)
class Activity:
    id: int
    at: str
    username: str
    action: str
    allocation_id: int
    details: str


def log(conn, action, allocation_id=None, details=""):
    """Record an action inside the caller's transaction."""
    conn.execute(
        "INSERT INTO v3_activity_log (at, username, action, allocation_id, details) VALUES (?, ?, ?, ?, ?)",
        (date_utils.now_timestamp(), session.username(), action, allocation_id, details or ""))


def log_now(db, action, allocation_id=None, details=""):
    with db.transaction() as conn:
        log(conn, action, allocation_id, details)


def list_activity(db, text="", limit=500):
    sql = "SELECT * FROM v3_activity_log"
    params = []
    if text and text.strip():
        like = f"%{text.strip()}%"
        sql += " WHERE username LIKE ? OR action LIKE ? OR details LIKE ? OR CAST(allocation_id AS TEXT) = ?"
        params = [like, like, like, text.strip().lstrip("#")]
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(int(limit))
    with db.read() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [Activity(r["id"], r["at"], r["username"], r["action"], r["allocation_id"], r["details"] or "")
            for r in rows]
