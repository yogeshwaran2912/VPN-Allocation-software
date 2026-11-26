"""Database schema creation, sequential migrations, and seeding from config.py."""
from datetime import datetime
import config

SCHEMA_VERSION = "4"

SCHEMA_V1_SQL = """
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS courses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name        TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (category_id, name)
);

CREATE TABLE IF NOT EXISTS pcs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    ip_address  TEXT NOT NULL UNIQUE,
    label       TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_active   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS shift_templates (
    shift_number INTEGER PRIMARY KEY,
    start_time   TEXT NOT NULL,
    end_time     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS candidates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    gmail       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_candidates_phone ON candidates(phone);

CREATE TABLE IF NOT EXISTS allocations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id      INTEGER NOT NULL REFERENCES categories(id),
    pc_id            INTEGER NOT NULL REFERENCES pcs(id),
    candidate_id     INTEGER NOT NULL REFERENCES candidates(id),
    course           TEXT NOT NULL,
    shift_number     INTEGER NOT NULL,
    shift_start_time TEXT NOT NULL,
    shift_end_time   TEXT NOT NULL,
    starting_date    TEXT NOT NULL,
    ending_date      TEXT NOT NULL,
    actual_start     TEXT NOT NULL,
    actual_end       TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'Active'
                     CHECK (status IN ('Active', 'Cancelled')),
    cancel_reason    TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alloc_pc_period
    ON allocations(pc_id, actual_start, actual_end);
CREATE INDEX IF NOT EXISTS idx_alloc_dates
    ON allocations(starting_date, ending_date);

CREATE TABLE IF NOT EXISTS historical_records (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    record_hash       TEXT NOT NULL UNIQUE,
    source_file       TEXT NOT NULL,
    source_sheet      TEXT NOT NULL,
    source_row        INTEGER NOT NULL,
    foundation_name   TEXT,
    course            TEXT,
    timing            TEXT,
    starting_date_raw TEXT,
    starting_date     TEXT,
    ending_date_raw   TEXT,
    ending_date       TEXT,
    phone             TEXT,
    gmail             TEXT,
    missing_fields    TEXT,
    imported_at       TEXT NOT NULL
);
"""


def _migration_1(conn):
    """Initial base schema."""
    conn.executescript(SCHEMA_V1_SQL)


def _migration_2(conn):
    """Add email tracking columns to allocations table."""
    existing_tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "allocations" in existing_tables:
        existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(allocations)")}
        for name, col_type in [
            ("email_status", "TEXT"),
            ("email_sent_at", "TEXT"),
            ("email_error", "TEXT"),
        ]:
            if name not in existing_cols:
                conn.execute(f"ALTER TABLE allocations ADD COLUMN {name} {col_type}")


def _migration_3(conn):
    """Add performance and query optimization indexes."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "allocations" in tables:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_alloc_candidate ON allocations(candidate_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_alloc_status_dates ON allocations(status, starting_date, ending_date)")
    if "candidates" in tables:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_phone_gmail ON candidates(phone, gmail)")
    if "historical_records" in tables:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_historical_phone ON historical_records(phone)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_historical_name ON historical_records(foundation_name)")


def _add_columns(conn, table, columns):
    existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    for name, col_type in columns:
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {col_type}")


def _migration_4(conn):
    """V3: machine credentials, optional exam date, WhatsApp delivery tracking."""
    _add_columns(conn, "pcs", [("username", "TEXT"), ("password", "TEXT")])
    _add_columns(conn, "allocations", [
        ("exam_date", "TEXT"), ("whatsapp_status", "TEXT"),
        ("whatsapp_sent_at", "TEXT"), ("whatsapp_error", "TEXT"),
    ])
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alloc_status_end ON allocations(status, actual_end)")


V3_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS v3_pc_maintenance (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pc_id      INTEGER NOT NULL REFERENCES pcs(id),
    from_date  TEXT NOT NULL,
    to_date    TEXT NOT NULL,
    reason     TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_v3_maint_pc ON v3_pc_maintenance(pc_id, from_date, to_date);

CREATE TABLE IF NOT EXISTS v3_users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'staff')),
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL,
    last_login    TEXT
);

CREATE TABLE IF NOT EXISTS v3_activity_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    at            TEXT NOT NULL,
    username      TEXT NOT NULL,
    action        TEXT NOT NULL,
    allocation_id INTEGER,
    details       TEXT
);
CREATE INDEX IF NOT EXISTS idx_v3_activity_at ON v3_activity_log(at);

CREATE TABLE IF NOT EXISTS v3_reminders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_id INTEGER NOT NULL,
    kind          TEXT NOT NULL,
    channel       TEXT NOT NULL,
    status        TEXT NOT NULL,
    at            TEXT NOT NULL,
    error         TEXT,
    UNIQUE (allocation_id, kind, channel)
);
"""


def _migration_310(conn):
    """V3.3: machine repair dates, staff logins, activity log, reminder log."""
    conn.executescript(V3_TABLES_SQL)
    _add_columns(conn, "allocations", [("created_by", "TEXT")])


def _migration_320(conn):
    """V3.11: one version number per table; every PC downloads a table again when it changes."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS v3_sync_tables (
            name    TEXT PRIMARY KEY,
            version INTEGER NOT NULL DEFAULT 0
        )
    """)


MIGRATIONS = [
    (1, "Initial base schema", _migration_1),
    (2, "Add email tracking columns to allocations", _migration_2),
    (3, "Add performance and query optimization indexes", _migration_3),
    # V3 uses its own number range: another build of this software already
    # recorded versions 4 and 5 (reminder log, sync triggers) in live databases.
    # New V3 tables use a v3_ prefix for the same reason.
    (300, "V3: PC credentials, exam date, WhatsApp tracking", _migration_4),
    (310, "V3.3: repair dates, staff logins, activity log, reminders", _migration_310),
    (320, "V3.11: change versions for the shared online database", _migration_320),
]


def _backup_before_migration(db, conn):
    """Safety copy of an existing database before pending migrations run."""
    import sqlite3
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "allocations" not in tables:
        return None  # brand-new database, nothing to protect
    applied = set()
    if "schema_migrations" in tables:
        applied = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    if all(v in applied for v, _, _ in MIGRATIONS):
        return None
    folder = db.path.parent / "safety_copies"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"pre_migration_{datetime.now():%Y%m%d_%H%M%S}.db"
    dest = sqlite3.connect(str(target))
    try:
        conn.backup(dest)
    finally:
        dest.close()
    return target


def apply_migrations(conn):
    """Apply sequential schema migrations, recording applied versions."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     INTEGER PRIMARY KEY,
            applied_at  TEXT NOT NULL,
            description TEXT NOT NULL
        )
    """)

    applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}

    for version, desc, func in MIGRATIONS:
        if version not in applied:
            func(conn)
            now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                (version, now_iso, desc),
            )
            applied.add(version)


def init_db(db):
    """Create tables (if missing), run migrations sequentially, and seed config.

    Safe to run on every start: existing rows are never overwritten, so PCs
    added or deactivated in Settings and edited shift timings are kept.
    """
    if getattr(db, "is_shared", False):
        return _init_shared(db)
    # DDL and migrations executed on direct connection to allow executescript / DDL
    conn = db.connect()
    try:
        _backup_before_migration(db, conn)
        apply_migrations(conn)
    finally:
        conn.close()
    _seed(db)


def _init_shared(db):
    """Shared online database: same tables online and in this PC's copy.
    Works offline from the last downloaded copy when the internet is down."""
    from database.shared import SharedDatabaseError
    init_db(db.local)  # this PC's own file keeps its colours, folders, etc.
    conn = db.mirror.connect()
    try:
        apply_migrations(conn)
    finally:
        conn.close()
    try:
        remote = db.remote()
        try:
            apply_migrations(remote)
            seeded = remote.execute("SELECT 1 FROM categories LIMIT 1").fetchone() is not None
        finally:
            remote.close()
        if not seeded:
            _seed(db)
        db.pull(everything=True)
        from database.shared import share_secrets
        share_secrets(db)  # machine passwords readable on every PC and the phone
    except SharedDatabaseError as exc:
        db.online = False
        db.last_error = str(exc)
        with db.mirror.read() as conn:
            has_copy = conn.execute("SELECT 1 FROM categories LIMIT 1").fetchone() is not None
        if not has_copy:
            raise  # nothing downloaded yet: cannot work offline


def _seed(db):
    with db.transaction() as conn:
        for order, cat in enumerate(config.CATEGORIES, start=1):
            conn.execute(
                "INSERT OR IGNORE INTO categories (code, name, sort_order) VALUES (?, ?, ?)",
                (cat["code"], cat["name"], order),
            )
            category_id = conn.execute(
                "SELECT id FROM categories WHERE code = ?", (cat["code"],)
            ).fetchone()["id"]

            for c_order, course in enumerate(cat["courses"], start=1):
                conn.execute(
                    "INSERT OR IGNORE INTO courses (category_id, name, sort_order) VALUES (?, ?, ?)",
                    (category_id, course, c_order),
                )

            for p_order, ip in enumerate(cat["ips"], start=1):
                conn.execute(
                    "INSERT OR IGNORE INTO pcs (category_id, ip_address, label, sort_order) "
                    "VALUES (?, ?, ?, ?)",
                    (category_id, ip, f"PC-{p_order:02d}", p_order),
                )

        for shift in config.SHIFTS:
            conn.execute(
                "INSERT OR IGNORE INTO shift_templates (shift_number, start_time, end_time) "
                "VALUES (?, ?, ?)",
                (shift["number"], shift["start"], shift["end"]),
            )

        row = conn.execute("SELECT value FROM app_settings WHERE key = 'schema_version'").fetchone()
        try:
            current = int(row["value"]) if row else 0
        except (TypeError, ValueError):
            current = 0
        if current < int(SCHEMA_VERSION):  # never downgrade a newer build's marker
            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES ('schema_version', ?)",
                (SCHEMA_VERSION,),
            )
        conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('v3_schema', '310')")
