# DATABASE MIGRATION GUIDE: VPN ALLOCATION SOFTWARE

This guide documents the database schema evolution, version tracking, sequential migration procedures, and disaster recovery for **VPN Allocation Software**.

---

## 1. Schema Version History

The application maintains a dedicated `schema_migrations` table that records all applied schema modifications chronologically:

```sql
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL,
    description TEXT NOT NULL
);
```

| Version | Description | Target Tables / Changes |
|---|---|---|
| **v1** | Initial base schema | `categories`, `courses`, `pcs`, `shift_templates`, `app_settings`, `candidates`, `allocations`, `historical_records` |
| **v2** | Email notification tracking | Added `email_status TEXT`, `email_sent_at TEXT`, `email_error TEXT` to `allocations` |
| **v3** | Performance & integrity indexes | Added `idx_alloc_candidate`, `idx_alloc_status_dates`, `idx_candidates_phone_gmail`, `idx_historical_phone`, `idx_historical_name` |

---

## 2. Supported Source Versions

The sequential migration engine in `database/schema.py` natively supports upgrading from any previous state:

1. **Brand New Database (Clean Install)**:
   - Evaluates `schema_migrations`.
   - Runs migrations 1, 2, and 3 in sequence.
   - Seeds initial configuration data from `config.py`.
   - Sets `schema_version = 3`.
2. **Upgrading from Version 1 (Pre-email)**:
   - Detects absence of email tracking columns.
   - Executes migration 2 (`ALTER TABLE allocations ADD COLUMN...`).
   - Executes migration 3 (indexes).
   - Records migrations in `schema_migrations`.
3. **Upgrading from Version 2 (Email-enabled baseline)**:
   - Detects existing `allocations` table with email columns.
   - Auto-registers legacy versions 1 and 2 in `schema_migrations`.
   - Executes migration 3 to add query optimization indexes.
   - Preserves all existing user allocations, candidates, and administrator settings.

---

## 3. Migration Safety Checks & Invariants

All migrations conform to strict safety rules:

1. **Explicit Sequential Execution**: Each migration is assigned an integer version and is executed strictly in ascending order.
2. **Idempotence**: Table creations use `CREATE TABLE IF NOT EXISTS`; index creations use `CREATE INDEX IF NOT EXISTS`; column additions check existing columns in `PRAGMA table_info` before executing `ALTER TABLE`.
3. **Atomic Recording**: The migration runner records the version into `schema_migrations` only after the modification script executes successfully.
4. **Preservation of Administrator Configurations**: Configuration seeding utilizes `INSERT OR IGNORE`. Custom PCs added via Settings, custom shift timings, custom courses, and deactivated PC statuses are never overwritten by defaults.
5. **Data Preservation**: No columns or tables are dropped during migration. Legacy columns and historical candidate details remain intact.

---

## 4. Manual Database Migration / Inspection Commands

To inspect the schema version and applied migrations on any target database using Python:

```bash
python -c "import sqlite3, os, pathlib; p = pathlib.Path(os.environ['APPDATA']) / 'VPN Allocation Software' / 'vpn_allocation.db'; conn = sqlite3.connect(str(p)); conn.row_factory = sqlite3.Row; print('Migrations:', [dict(r) for r in conn.execute('SELECT * FROM schema_migrations')])"
```

To run an integrity check manually:

```bash
python -c "import sqlite3, os, pathlib; p = pathlib.Path(os.environ['APPDATA']) / 'VPN Allocation Software' / 'vpn_allocation.db'; conn = sqlite3.connect(str(p)); print('Integrity check:', conn.execute('PRAGMA integrity_check').fetchall())"
```

---

## 5. Rollback & Recovery Procedures

If a database fails to initialize or a migration is interrupted (e.g. power failure during startup):

1. **Automatic Safety Copies**:
   - Before any restore operation, an automated copy is preserved in:
     ```
     %APPDATA%\VPN Allocation Software\safety_copies\before_restore_<timestamp>.db
     ```
2. **Manual Rollback**:
   - Close `VPN Allocation Software.exe`.
   - Locate the most recent backup in `Documents\VPN Allocation Backups\` or `%APPDATA%\VPN Allocation Software\safety_copies\`.
   - Copy the verified `.db` file over `%APPDATA%\VPN Allocation Software\vpn_allocation.db`.
   - Delete any orphaned `vpn_allocation.db-wal` or `vpn_allocation.db-shm` files.
   - Restart the application.
