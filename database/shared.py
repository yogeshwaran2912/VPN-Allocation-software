"""Shared online database: every office / PC sees the same bookings.

The bookings live in ONE online database (Turso, a free cloud SQLite service,
reached with the `libsql` package). Each PC keeps a full local copy
("shared_copy.db") so screens stay fast:

* Reading (screens, search, reports) uses the local copy.
* Saving (booking, edit, cancel, settings) goes straight to the online
  database inside one transaction. The machine/shift conflict check runs
  there too, so two offices can never book the same slot.
* `v3_sync_tables` keeps a version number per table. Every save bumps the
  numbers of the tables it changed; every PC checks them every few seconds
  and downloads only the tables that changed, then refreshes the screen.

Settings that belong to one PC (colours, backup folder, Drive folder, tour
seen...) stay in that PC's own database file (`local`), see settings_service.
"""
import contextlib
import json
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

import config
from database.connection import Database

CONFIG_FILENAME = "shared_database.json"
MIRROR_FILENAME = "shared_copy.db"
SYNC_TABLE = "v3_sync_tables"
UPLOAD_BATCH = 100

_WRITE_RE = re.compile(
    r"^\s*(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+[\"`\[]?(\w+)",
    re.IGNORECASE)
_DDL_RE = re.compile(r"^\s*(?:CREATE|ALTER|DROP)\s", re.IGNORECASE)


class SharedDatabaseError(Exception):
    """Shown to staff in plain words."""


# ------------------------------------------------------------- saved choice
def config_path(folder=None):
    return Path(folder or config.get_data_dir()) / CONFIG_FILENAME


def load_config(folder=None):
    """{'url': ..., 'token': ...} when this PC uses the shared database, else None."""
    from services import secret_store
    path = config_path(folder)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    url = (data.get("url") or "").strip()
    if not url:
        return None
    return {"url": url, "token": secret_store.unprotect(data.get("token") or "")}


def save_config(url, token, folder=None):
    from services import secret_store
    path = config_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": url.strip(), "token": secret_store.protect_local(token.strip()),
                                "connected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}),
                    encoding="utf-8")


def remove_config(folder=None):
    try:
        config_path(folder).unlink()
    except OSError:
        pass


def normalize_url(url):
    """'my-db-name.turso.io' -> 'libsql://my-db-name.turso.io'. File paths (tests) are kept."""
    url = (url or "").strip()
    if not url:
        return ""
    if "://" in url or Path(url).suffix == ".db":
        return url
    return "libsql://" + url


def shared_key_secret(url, token):
    """What the shared password key is made from (the phone app uses the same rule)."""
    return token or url


SECRET_SETTING_KEYS = ("email_password", "wa_token")


def share_secrets(db):
    """Re-lock passwords that were saved with this PC's Windows-only lock
    (DPAPI) so every PC and the phone app can read them."""
    from services import secret_store
    with db.read() as conn:
        pcs = conn.execute("SELECT id, password FROM pcs WHERE password LIKE 'dpapi:%'").fetchall()
        marks = ",".join("?" for _ in SECRET_SETTING_KEYS)
        settings = conn.execute(
            f"SELECT key, value FROM app_settings WHERE value LIKE 'dpapi:%' AND key IN ({marks})",
            SECRET_SETTING_KEYS).fetchall()
    pc_updates = [(secret_store.protect(p), r["id"]) for r in pcs if (p := secret_store.unprotect(r["password"]))]
    set_updates = [(secret_store.protect(v), r["key"]) for r in settings if (v := secret_store.unprotect(r["value"]))]
    if not pc_updates and not set_updates:
        return 0
    with db.transaction() as conn:
        for value, pc_id in pc_updates:
            conn.execute("UPDATE pcs SET password = ? WHERE id = ?", (value, pc_id))
        for value, key in set_updates:
            conn.execute("UPDATE app_settings SET value = ? WHERE key = ?", (value, key))
    return len(pc_updates) + len(set_updates)


# ----------------------------------------------------- libsql row adapter
class Row(tuple):
    """Like sqlite3.Row: row[0], row['name'] (any case), row.keys(), dict(row)."""

    def __new__(cls, values, names, index):
        row = super().__new__(cls, values)
        row._names = names
        row._index = index
        return row

    def keys(self):
        return list(self._names)

    def __getitem__(self, key):
        if isinstance(key, str):
            try:
                return tuple.__getitem__(self, self._index[key.lower()])
            except KeyError:
                raise IndexError(f"No item with that key: {key}")
        return tuple.__getitem__(self, key)


def _translate(exc):
    msg = str(exc)
    low = msg.lower()
    if "constraint" in low:
        return sqlite3.IntegrityError(msg)
    if any(w in low for w in ("connect", "network", "dns", "timed out", "timeout", "http", "tls",
                              "unauthorized", "401", "403", "hrana", "stream")):
        return SharedDatabaseError(friendly_error(msg))
    return sqlite3.OperationalError(msg)


def friendly_error(msg):
    low = str(msg).lower()
    if any(w in low for w in ("401", "403", "unauthorized", "forbidden", "token", "jwt")):
        return "The online database refused the key (token). Check the token in Settings → Shared Database."
    if any(w in low for w in ("dns", "resolve", "connect", "network", "timed out", "timeout", "unreachable")):
        return "Cannot reach the online database. Please check the internet connection."
    return f"Online database problem: {msg}"


class _Cursor:
    def __init__(self, cur):
        self._cur = cur
        self._names = None
        self._index = None

    def _wrap(self, values):
        if values is None:
            return None
        if self._names is None:
            self._names = [d[0] for d in (self._cur.description or [])]
            self._index = {n.lower(): i for i, n in reversed(list(enumerate(self._names)))}
        return Row(values, self._names, self._index)

    def fetchone(self):
        return self._wrap(self._cur.fetchone())

    def fetchall(self):
        return [self._wrap(r) for r in self._cur.fetchall()]

    def fetchmany(self, size=None):
        rows = self._cur.fetchmany(size) if size is not None else self._cur.fetchmany()
        return [self._wrap(r) for r in rows]

    def __iter__(self):
        return iter(self.fetchall())

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description


class RemoteConnection:
    """sqlite3-style connection to the online database. Remembers which
    tables were written so their versions can be bumped on commit."""

    def __init__(self, raw):
        self._raw = raw
        self.touched = set()
        self.schema_changed = False

    def _note(self, sql):
        m = _WRITE_RE.match(sql)
        if m:
            table = m.group(1)
            if table.lower() != SYNC_TABLE:
                self.touched.add(table)
        elif _DDL_RE.match(sql):
            self.schema_changed = True

    def execute(self, sql, params=()):
        import libsql
        if isinstance(params, list):
            params = tuple(params)
        try:
            cur = self._raw.execute(sql, params)
        except (ValueError, libsql.Error) as exc:
            raise _translate(exc) from exc
        self._note(sql)
        return _Cursor(cur)

    def executemany(self, sql, seq):
        import libsql
        try:
            cur = self._raw.executemany(sql, [tuple(p) for p in seq])
        except (ValueError, libsql.Error) as exc:
            raise _translate(exc) from exc
        self._note(sql)
        return _Cursor(cur)

    def executescript(self, script):
        import libsql
        try:
            self._raw.executescript(script)
        except (ValueError, libsql.Error) as exc:
            raise _translate(exc) from exc
        self.schema_changed = True

    def close(self):
        try:
            self._raw.close()
        except Exception:
            pass


# -------------------------------------------------------- shared database
def _user_tables(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "AND name NOT LIKE 'libsql_%' AND name NOT LIKE '\\_%' ESCAPE '\\' ORDER BY name")]


def _columns(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]


class SharedDatabase:
    """Same interface as Database (read / transaction / connect / path)."""
    is_shared = True

    def __init__(self, url, token="", folder=None, local=None):
        folder = Path(folder or config.get_data_dir())
        self.url = normalize_url(url)
        self.token = token or ""
        self.mirror = Database(folder / MIRROR_FILENAME)
        self.path = self.mirror.path           # backups copy the shared data
        self.local = local or Database(folder / config.DB_FILENAME)  # this PC's own settings
        self._versions = {}
        self._lock = threading.RLock()
        self.online = None                    # None = not checked yet
        self.last_error = ""
        self.last_sync = None
        from services import secret_store
        secret_store.set_shared_key(shared_key_secret(self.url, self.token))

    # ---------------------------------------------------------- connections
    def remote(self):
        import libsql
        try:
            if "://" in self.url:
                raw = libsql.connect(self.url, auth_token=self.token, isolation_level=None)
            else:  # a local file standing in for the online database (tests)
                raw = libsql.connect(self.url, isolation_level=None)
        except (ValueError, libsql.Error) as exc:
            raise SharedDatabaseError(friendly_error(exc)) from exc
        return RemoteConnection(raw)

    def connect(self):
        return self.mirror.connect()

    @contextlib.contextmanager
    def read(self):
        with self.mirror.read() as conn:
            yield conn

    @contextlib.contextmanager
    def transaction(self):
        """Runs on the online database, so every PC's conflict checks see the
        same data. The local copy is refreshed right after the save."""
        conn = self.remote()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except SharedDatabaseError as exc:
                self._set_offline(str(exc))
                raise
            yield conn
            for table in sorted(conn.touched):
                conn.execute(
                    f"INSERT INTO {SYNC_TABLE} (name, version) VALUES (?, 1) "
                    "ON CONFLICT(name) DO UPDATE SET version = version + 1", (table,))
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            conn.close()
        self._set_online()
        if conn.touched or conn.schema_changed:
            try:
                self.pull(None if conn.schema_changed else conn.touched)
            except Exception:
                pass  # the next automatic check downloads it

    def _set_online(self):
        self.online = True
        self.last_error = ""

    def _set_offline(self, message):
        self.online = False
        self.last_error = message

    # ------------------------------------------------------------- download
    def pull(self, tables=None, everything=False):
        """Download changed tables into the local copy. Returns the list of
        tables that were refreshed (empty when nothing changed)."""
        with self._lock:
            try:
                remote = self.remote()
            except SharedDatabaseError as exc:
                self._set_offline(str(exc))
                raise
            try:
                try:
                    versions = {r[0]: r[1] for r in remote.execute(
                        f"SELECT name, version FROM {SYNC_TABLE}").fetchall()}
                    if everything:
                        wanted = _user_tables(remote)
                    elif tables is not None:
                        wanted = list(tables)
                    else:
                        wanted = [t for t, v in versions.items() if self._versions.get(t) != v]
                    data = {}
                    for table in wanted:
                        cur = remote.execute(f'SELECT * FROM "{table}"')
                        rows = cur.fetchall()
                        names = [d[0] for d in (cur.description or [])]
                        data[table] = (names, [tuple(r) for r in rows])
                except SharedDatabaseError as exc:
                    self._set_offline(str(exc))
                    raise
            finally:
                remote.close()
            self._write_mirror(data)
            for table in data:
                if table in versions:
                    self._versions[table] = versions[table]
            self._set_online()
            self.last_sync = datetime.now()
            return list(data)

    def _write_mirror(self, data):
        if not data:
            return
        conn = self.mirror.connect()
        try:
            conn.execute("PRAGMA foreign_keys = OFF")
            local_tables = set(_user_tables(conn))
            conn.execute("BEGIN IMMEDIATE")
            for table, (names, rows) in data.items():
                if table not in local_tables:
                    continue  # made by a newer version of the software on another PC
                local_cols = set(_columns(conn, table))
                keep = [i for i, n in enumerate(names) if n in local_cols]
                cols = ", ".join(f'"{names[i]}"' for i in keep)
                marks = ", ".join("?" for _ in keep)
                conn.execute(f'DELETE FROM "{table}"')
                if rows and keep:
                    conn.executemany(f'INSERT INTO "{table}" ({cols}) VALUES ({marks})',
                                     [tuple(r[i] for i in keep) for r in rows])
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    # -------------------------------------------------------------- upload
    def remote_has_data(self):
        remote = self.remote()
        try:
            tables = set(_user_tables(remote))
            if "allocations" not in tables or "categories" not in tables:
                return False
            return bool(remote.execute("SELECT 1 FROM categories LIMIT 1").fetchone())
        finally:
            remote.close()

    def upload_from(self, source_path, skip_settings=()):
        """Replace the online data with the data in a local database file
        (first PC to connect, or Restore from Backup)."""
        src = sqlite3.connect(str(source_path), timeout=15)
        src.row_factory = sqlite3.Row
        remote = self.remote()
        try:
            remote_tables = set(_user_tables(remote))
            src_tables = set(_user_tables(src))
            tables = sorted((remote_tables & src_tables) - {SYNC_TABLE, "schema_migrations"})
            remote.execute("PRAGMA foreign_keys = OFF")
            remote.execute("BEGIN IMMEDIATE")
            try:
                for table in tables:
                    remote.execute(f'DELETE FROM "{table}"')
                    cols = [c for c in _columns(src, table) if c in set(_columns(remote, table))]
                    if not cols:
                        continue
                    rows = [tuple(r[c] for c in cols) for r in src.execute(f'SELECT * FROM "{table}"')]
                    if table == "app_settings" and skip_settings:
                        k = cols.index("key")
                        rows = [r for r in rows if not skip_settings(r[k])]
                    col_sql = ", ".join(f'"{c}"' for c in cols)
                    one = "(" + ", ".join("?" for _ in cols) + ")"
                    for start in range(0, len(rows), UPLOAD_BATCH):
                        chunk = rows[start:start + UPLOAD_BATCH]
                        remote.execute(f'INSERT INTO "{table}" ({col_sql}) VALUES ' + ", ".join([one] * len(chunk)),
                                       tuple(v for r in chunk for v in r))
                    remote.execute(f"INSERT INTO {SYNC_TABLE} (name, version) VALUES (?, 1) "
                                   "ON CONFLICT(name) DO UPDATE SET version = version + 1", (table,))
                remote.execute("COMMIT")
            except BaseException:
                try:
                    remote.execute("ROLLBACK")
                except Exception:
                    pass
                raise
        finally:
            remote.close()
            src.close()
        self.pull(everything=True)


def test_connection(url, token):
    """Raises SharedDatabaseError in plain words when the online database cannot be used."""
    import libsql
    url = normalize_url(url)
    try:
        if "://" in url:
            raw = libsql.connect(url, auth_token=token or "", isolation_level=None)
        else:
            raw = libsql.connect(url, isolation_level=None)
        remote = RemoteConnection(raw)
        try:
            remote.execute("SELECT 1").fetchone()
        finally:
            remote.close()
    except SharedDatabaseError:
        raise
    except Exception as exc:
        raise SharedDatabaseError(friendly_error(exc)) from exc


def connect_this_pc(local_db, url, token, folder=None):
    """Switch this PC to the shared online database.

    If the online database is still empty (the first PC), this PC's bookings,
    PCs, courses, staff logins and settings are uploaded. Otherwise this PC
    simply uses the online data (its own old file stays untouched on disk).
    Returns (shared_db, uploaded)."""
    from database.schema import apply_migrations, init_db
    from services.settings_service import is_pc_only
    url = normalize_url(url)
    if not url:
        raise SharedDatabaseError("Please enter the database link (URL).")
    test_connection(url, token)
    shared = SharedDatabase(url, token, folder=folder, local=local_db)
    has_data = shared.remote_has_data()
    for conn in (shared.mirror.connect(), shared.remote()):
        try:
            apply_migrations(conn)
        finally:
            conn.close()
    uploaded = False
    if not has_data:
        shared.upload_from(local_db.path, skip_settings=is_pc_only)
        uploaded = True
    init_db(shared)
    save_config(url, token, folder)
    return shared, uploaded


def open_database(folder=None):
    """The database this PC should use: shared online one if set up, else the local file."""
    cfg = load_config(folder)
    if cfg is None:
        return Database()
    return SharedDatabase(cfg["url"], cfg["token"], folder=folder)
