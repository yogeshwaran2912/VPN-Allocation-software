"""Database backup and restore using SQLite's online backup API."""
import sqlite3
from datetime import datetime
from pathlib import Path

from database.schema import init_db

REQUIRED_TABLES = {"categories", "pcs", "candidates", "allocations", "shift_templates"}


class BackupError(Exception):
    pass


def _unique_path(folder, prefix):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = folder / f"{prefix}_{stamp}.db"
    counter = 2
    while path.exists():
        path = folder / f"{prefix}_{stamp}_{counter}.db"
        counter += 1
    return path


def _copy_sqlite(src_path, dest_path):
    src = sqlite3.connect(str(src_path), timeout=15)
    dst = sqlite3.connect(str(dest_path), timeout=15)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def validate_backup_file(path):
    path = Path(path)
    if not path.is_file():
        raise BackupError(f"Backup file not found: {path}")
    try:
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            if not row or row[0] != "ok":
                raise BackupError("The backup file failed the SQLite integrity check.")
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise BackupError(f"The selected file is not a valid database backup ({exc}).")
    missing = REQUIRED_TABLES - tables
    if missing:
        raise BackupError(
            "The selected file is not a VPN Allocation Software backup "
            f"(missing tables: {', '.join(sorted(missing))})."
        )


def backup_database(db, folder):
    """Create a validated backup of the database in the target folder."""
    folder = Path(folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BackupError(f"Cannot access or create backup folder: {exc}")

    dest = _unique_path(folder, "vpn_allocation_backup")
    try:
        _copy_sqlite(db.path, dest)
    except Exception as exc:
        if dest.exists():
            try:
                dest.unlink()
            except OSError:
                pass
        raise BackupError(f"Backup failed during database copy: {exc}")

    try:
        validate_backup_file(dest)
    except Exception:
        if dest.exists():
            try:
                dest.unlink()
            except OSError:
                pass
        raise
    return dest


# ------------------------------------------------------------ automatic backup
AUTO_ENABLED_KEY = "auto_backup_enabled"
AUTO_KEEP_KEY = "auto_backup_keep"
AUTO_LAST_KEY = "auto_backup_last"
AUTO_PREFIX = "auto_backup"
AUTO_SUBFOLDER = "Automatic backups"


def auto_backup_folder(db):
    """Inside the chosen backup folder (e.g. a Google Drive folder) when one was
    picked in Settings; otherwise next to the database."""
    from services.settings_service import BACKUP_FOLDER_KEY, SettingsService
    chosen = SettingsService(db).get(BACKUP_FOLDER_KEY)
    base = Path(chosen) if chosen else Path(db.path).parent
    return base / AUTO_SUBFOLDER


def auto_backup_settings(db):
    from services.settings_service import SettingsService
    s = SettingsService(db)
    try:
        keep = max(1, min(int(s.get(AUTO_KEEP_KEY, "30")), 365))
    except ValueError:
        keep = 30
    return s.get(AUTO_ENABLED_KEY, "1") == "1", keep, s.get(AUTO_LAST_KEY, "")


def auto_backup(db, force=False, now=None, min_hours=0):
    """Make a validated automatic backup and keep only the newest N.
    Returns the new file path, or None when switched off / not yet due."""
    from services.settings_service import SettingsService
    enabled, keep, last = auto_backup_settings(db)
    if not enabled and not force:
        return None
    now = now or datetime.now()
    if min_hours and last:
        try:
            if (now - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")).total_seconds() < min_hours * 3600:
                return None
        except ValueError:
            pass
    folder = auto_backup_folder(db)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BackupError(f"Cannot create the automatic backup folder: {exc}")
    dest = _unique_path(folder, AUTO_PREFIX)
    try:
        _copy_sqlite(db.path, dest)
        validate_backup_file(dest)
    except Exception as exc:
        if dest.exists():
            try:
                dest.unlink()
            except OSError:
                pass
        raise BackupError(f"Automatic backup failed: {exc}")
    SettingsService(db).set(AUTO_LAST_KEY, now.strftime("%Y-%m-%d %H:%M:%S"))
    prune_auto_backups(folder, keep)
    return dest


def prune_auto_backups(folder, keep):
    files = sorted(Path(folder).glob(f"{AUTO_PREFIX}_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


def restore_database(db, backup_path):
    """Save a safety copy of the current database, then restore the backup.
    Returns the safety copy path."""
    backup_path = Path(backup_path)
    if backup_path.resolve() == Path(db.path).resolve():
        raise BackupError("The selected file is the live database itself.")
    validate_backup_file(backup_path)

    safety_dir = Path(db.path).parent / "safety_copies"
    try:
        safety_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BackupError(f"Cannot create safety directory: {exc}")

    safety = _unique_path(safety_dir, "before_restore")
    try:
        _copy_sqlite(db.path, safety)
        validate_backup_file(safety)
    except Exception as exc:
        raise BackupError(f"Could not create safety copy of current database: {exc}")

    if getattr(db, "is_shared", False):
        # Shared online database: the backup replaces the online data for every PC.
        from services.settings_service import is_pc_only
        try:
            db.upload_from(backup_path, skip_settings=is_pc_only)
            init_db(db)
        except Exception as exc:
            raise BackupError(f"Restoring to the online database failed: {exc}")
        return safety

    try:
        _copy_sqlite(backup_path, db.path)
        validate_backup_file(db.path)
        init_db(db)
    except Exception as exc:
        # Emergency rollback to safety copy if restore failed
        try:
            _copy_sqlite(safety, db.path)
            init_db(db)
        except Exception:
            pass
        raise BackupError(f"Restoration failed; rolled back to safety copy: {exc}")

    return safety
