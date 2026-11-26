"""Application settings, PC mappings and shift timings."""
import ipaddress
import re

import config

BACKUP_FOLDER_KEY = "backup_folder"
LAST_BACKUP_KEY = "last_backup"
THEME_KEY = "theme"

HHMM_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class SettingsError(Exception):
    pass


# With the shared online database these stay on each PC (its own file):
# colours / look, folders on this PC, the welcome tour and how WhatsApp opens here.
PC_ONLY_KEYS = {THEME_KEY, BACKUP_FOLDER_KEY, LAST_BACKUP_KEY, "welcome_tour_seen", "wa_mode",
                "design_version"}
PC_ONLY_PREFIXES = ("ui_", "auto_backup_", "daily_export_")


def is_pc_only(key):
    return key in PC_ONLY_KEYS or key.startswith(PC_ONLY_PREFIXES)


class SettingsService:
    def __init__(self, db):
        self.db = db

    def _store(self, key):
        local = getattr(self.db, "local", None)
        return local if local is not None and is_pc_only(key) else self.db

    def get(self, key, default=None):
        with self._store(key).read() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row and row["value"] is not None else default

    def set(self, key, value):
        with self._store(key).transaction() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", (key, value)
            )

    def get_backup_folder(self):
        return self.get(BACKUP_FOLDER_KEY, str(config.get_default_backup_dir()))

    # ---------------------------------------------------------------------- PCs
    def add_pc(self, category_id, ip_address):
        ip_address = (ip_address or "").strip()
        try:
            parsed = ipaddress.IPv4Address(ip_address)
        except ValueError:
            raise SettingsError(f"'{ip_address}' is not a valid IPv4 address.")
        if str(parsed) != ip_address:
            raise SettingsError(f"'{ip_address}' is not a valid IPv4 address.")

        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone() is None:
                raise SettingsError("Please select a category.")
            dup = conn.execute(
                "SELECT p.label, c.name FROM pcs p JOIN categories c ON c.id = p.category_id "
                "WHERE p.ip_address = ?", (ip_address,)
            ).fetchone()
            if dup:
                raise SettingsError(
                    f"{ip_address} is already configured as {dup['label']} in {dup['name']}."
                )
            next_order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM pcs WHERE category_id = ?",
                (category_id,),
            ).fetchone()[0]
            cur = conn.execute(
                "INSERT INTO pcs (category_id, ip_address, label, sort_order) VALUES (?, ?, ?, ?)",
                (category_id, ip_address, f"PC-{next_order:02d}", next_order),
            )
            return cur.lastrowid

    def set_pc_active(self, pc_id, active):
        """Deactivated PCs are hidden from the PC screen; history is kept."""
        with self.db.transaction() as conn:
            conn.execute("UPDATE pcs SET is_active = ? WHERE id = ?", (1 if active else 0, pc_id))

    def set_pc_credentials(self, pc_id, username, password):
        """Login sent to candidates with their booking. Password is DPAPI-encrypted."""
        from services import secret_store
        username = (username or "").strip()
        if len(username) > 64 or len(password or "") > 128:
            raise SettingsError("Username or password is too long.")
        with self.db.transaction() as conn:
            cur = conn.execute("UPDATE pcs SET username = ?, password = ? WHERE id = ?",
                               (username or None, secret_store.protect(password or "") or None, pc_id))
            if cur.rowcount == 0:
                raise SettingsError("PC not found.")

    # ------------------------------------------------------------------- shifts
    def update_shifts(self, timings):
        """timings: {shift_number: (start 'HH:MM', end 'HH:MM')}.
        Applies to new allocations; saved allocations keep their own timing."""
        for number, (start, end) in timings.items():
            if not HHMM_RE.match(start) or not HHMM_RE.match(end):
                raise SettingsError(f"Shift {number}: times must be in HH:MM format.")
            if start == end:
                raise SettingsError(f"Shift {number}: start and end times cannot be the same.")
        with self.db.transaction() as conn:
            for number, (start, end) in timings.items():
                cur = conn.execute(
                    "UPDATE shift_templates SET start_time = ?, end_time = ? WHERE shift_number = ?",
                    (start, end, number),
                )
                if cur.rowcount == 0:
                    raise SettingsError(f"Shift {number} does not exist.")

    # ------------------------------------------------------------------ courses
    def list_courses(self, category_id=None):
        sql = "SELECT c.*, cat.name AS category_name FROM courses c JOIN categories cat ON cat.id = c.category_id"
        params = []
        if category_id is not None:
            sql += " WHERE c.category_id = ?"
            params.append(category_id)
        sql += " ORDER BY c.category_id, c.sort_order, c.name"
        with self.db.read() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def add_course(self, category_id, name):
        name = (name or "").strip()
        if not name:
            raise SettingsError("Course name is required.")
        with self.db.transaction() as conn:
            cat = conn.execute("SELECT name FROM categories WHERE id = ?", (category_id,)).fetchone()
            if cat is None:
                raise SettingsError("Please select a category.")
            dup = conn.execute(
                "SELECT 1 FROM courses WHERE category_id = ? AND name = ? COLLATE NOCASE",
                (category_id, name),
            ).fetchone()
            if dup:
                raise SettingsError(f"Course '{name}' already exists in category '{cat['name']}'.")
            next_order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM courses WHERE category_id = ?",
                (category_id,),
            ).fetchone()[0]
            cur = conn.execute(
                "INSERT INTO courses (category_id, name, sort_order) VALUES (?, ?, ?)",
                (category_id, name, next_order),
            )
            return cur.lastrowid

    def delete_course(self, category_id, name):
        name = (name or "").strip()
        with self.db.transaction() as conn:
            in_use = conn.execute(
                "SELECT COUNT(*) FROM allocations WHERE category_id = ? AND course = ? COLLATE NOCASE",
                (category_id, name),
            ).fetchone()[0]
            if in_use > 0:
                raise SettingsError(
                    f"Cannot remove course '{name}' because it is in use by {in_use} allocation(s)."
                )
            cur = conn.execute(
                "DELETE FROM courses WHERE category_id = ? AND name = ? COLLATE NOCASE",
                (category_id, name),
            )
            if cur.rowcount == 0:
                raise SettingsError(f"Course '{name}' was not found in this category.")

