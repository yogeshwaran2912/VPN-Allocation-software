"""Staff accounts. Passwords are stored only as salted PBKDF2-SHA256 hashes.

Login is OFF while no account exists. The first account must be an Admin;
from then on everyone signs in. Admins can do everything; Front-desk staff
cannot open Settings or permanently delete bookings."""
import hashlib
import hmac
import re
import secrets

from services import activity_service, date_utils
from services.session import ROLE_ADMIN, ROLE_STAFF, User

ITERATIONS = 200_000
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
MIN_PASSWORD = 6


class UserError(Exception):
    pass


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), ITERATIONS).hex()


def _user(row):
    return User(row["id"], row["username"], row["full_name"], row["role"], bool(row["is_active"]),
                row["last_login"] or "")


def has_users(db):
    with db.read() as conn:
        return conn.execute("SELECT COUNT(*) FROM v3_users").fetchone()[0] > 0


def list_users(db):
    with db.read() as conn:
        rows = conn.execute("SELECT * FROM v3_users ORDER BY role, username COLLATE NOCASE").fetchall()
    return [_user(r) for r in rows]


def _check_password(password):
    if len(password or "") < MIN_PASSWORD:
        raise UserError(f"Password must be at least {MIN_PASSWORD} characters.")


def create_user(db, username, full_name, role, password):
    username = (username or "").strip()
    full_name = " ".join((full_name or "").split())
    errors = []
    if not USERNAME_RE.match(username):
        errors.append("Username: 3–30 letters, digits, dot, dash or underscore (no spaces).")
    if not full_name:
        errors.append("Full name is required.")
    if role not in (ROLE_ADMIN, ROLE_STAFF):
        errors.append("Choose a role.")
    try:
        _check_password(password)
    except UserError as exc:
        errors.append(str(exc))
    if errors:
        raise UserError("\n".join(errors))
    salt = secrets.token_hex(16)
    with db.transaction() as conn:
        if conn.execute("SELECT COUNT(*) FROM v3_users").fetchone()[0] == 0 and role != ROLE_ADMIN:
            raise UserError("The first account must be an Admin.")
        if conn.execute("SELECT 1 FROM v3_users WHERE username = ?", (username,)).fetchone():
            raise UserError(f"The username '{username}' is already taken.")
        cur = conn.execute(
            "INSERT INTO v3_users (username, full_name, role, password_hash, salt, is_active, created_at) "
            "VALUES (?, ?, ?, ?, ?, 1, ?)",
            (username, full_name, role, _hash(password, salt), salt, date_utils.now_timestamp()))
        activity_service.log(conn, "Staff account added", details=f"{username} ({role})")
        return cur.lastrowid


def authenticate(db, username, password):
    """Return the User on success, None otherwise (unknown, wrong password or disabled)."""
    with db.read() as conn:
        row = conn.execute("SELECT * FROM v3_users WHERE username = ?", ((username or "").strip(),)).fetchone()
    if row is None or not row["is_active"]:
        return None
    if not hmac.compare_digest(_hash(password or "", row["salt"]), row["password_hash"]):
        return None
    with db.transaction() as conn:
        conn.execute("UPDATE v3_users SET last_login = ? WHERE id = ?", (date_utils.now_timestamp(), row["id"]))
    return _user(row)


def _active_admins(conn):
    return conn.execute("SELECT COUNT(*) FROM v3_users WHERE role = ? AND is_active = 1",
                        (ROLE_ADMIN,)).fetchone()[0]


def set_active(db, user_id, active):
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM v3_users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise UserError("Account not found.")
        if not active and row["role"] == ROLE_ADMIN and row["is_active"] and _active_admins(conn) <= 1:
            raise UserError("You cannot disable the last Admin account.")
        conn.execute("UPDATE v3_users SET is_active = ? WHERE id = ?", (1 if active else 0, user_id))
        activity_service.log(conn, "Staff account " + ("enabled" if active else "disabled"),
                             details=row["username"])


def reset_password(db, user_id, new_password):
    _check_password(new_password)
    salt = secrets.token_hex(16)
    with db.transaction() as conn:
        row = conn.execute("SELECT username FROM v3_users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise UserError("Account not found.")
        conn.execute("UPDATE v3_users SET password_hash = ?, salt = ? WHERE id = ?",
                     (_hash(new_password, salt), salt, user_id))
        activity_service.log(conn, "Password reset", details=row["username"])
