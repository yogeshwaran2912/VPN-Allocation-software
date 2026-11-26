# PROJECT AUDIT: VPN ALLOCATION SOFTWARE

**Date:** 31-Oct-2026  
**Auditor:** Senior Software Architect, Security Specialist & Desktop Systems Engineer  
**Target Codebase:** `VPN Allocation Software` (Python 3.10+, PySide6, SQLite, openpyxl, PyInstaller)  
**Baseline Test Status:** 99 passed in 13.52s  

---

## 1. Executive Summary

A comprehensive code audit was performed on the **VPN Allocation Software** codebase, covering the database layer, allocation business logic, validation routines, background email dispatching, user interface screens, backup and restore subsystems, Excel import/export pipelines, build automation, and application security.

The application has a well-designed modular structure separating the SQLite database layer, domain services, and PySide6 UI screens. Core allocation conflict detection operates with actual session datetimes, accurately managing boundary conditions and overnight shifts (Shift 4).

However, critical architectural, reliability, security, and usability gaps were identified:
1. **Database Schema & Migrations**: Ad-hoc schema versioning without sequential migration recording or audit history; missing indexes on foreign keys and search fields.
2. **Backup & Restore Vulnerabilities**: Backups are created without immediate integrity verification; database restoration directly overwrites the live database file before verification, leaving the system open to corruption if interrupted.
3. **Candidate Validation & Data Normalization**: Phone and candidate fields reject valid entries with harmless leading/trailing whitespace; email format restriction unnecessarily implies Gmail only.
4. **UI Double-Submission & Missing Controls**: Allocation form does not disable the submit button during save execution, allowing accidental duplicate submits; Allocation History lacks Course and Shift filters; Course management is completely absent from the Settings screen.
5. **Background Thread Termination**: Application shutdown does not wait for background email tasks to complete cleanly, risking thread termination errors or interrupted SMTP sessions.
6. **Excel Import Without Preview**: Importing historical records immediately commits into the database without displaying a confirmation summary of rows to be imported.

The findings below are categorized by severity with root cause analyses, potential impacts, and concrete remediation steps.

---

## 2. Audit Findings by Category & Severity

| ID | Category | Severity | Affected File(s) | Description |
|---|---|---|---|---|
| **DB-01** | Database | **HIGH** | `database/schema.py`, `database/connection.py` | Ad-hoc schema migrations without sequential version tracking or transactional safety. |
| **DB-02** | Database | **MEDIUM** | `database/schema.py` | Missing foreign key and search indexes (`allocations.candidate_id`, `historical_records.phone`). |
| **DB-03** | Database | **LOW** | `database/connection.py` | Missing `busy_timeout` pragma and optimized WAL journal mode settings for concurrency. |
| **BK-01** | Backup/Restore | **HIGH** | `services/backup_service.py` | Restoring database directly overwrites target file before verifying restoration success. |
| **BK-02** | Backup/Restore | **MEDIUM** | `services/backup_service.py` | `backup_database` returns path without running integrity validation on the generated file. |
| **AL-01** | Allocation Logic | **MEDIUM** | `services/allocation_service.py` | Editing an allocation with a grandfathered/renamed course fails validation against active course lists. |
| **AL-02** | Allocation Logic | **LOW** | `services/allocation_service.py`, `services/candidate_service.py` | Orphan candidate records persist after candidate details change during allocation editing. |
| **VAL-01** | Validation | **MEDIUM** | `services/validation.py`, `ui/allocation_form.py` | Harmless leading/trailing whitespace in phone numbers causes rejection. |
| **VAL-02** | Validation | **LOW** | `services/validation.py`, `services/email_service.py` | Strict Gmail terminology causes confusion when corporate or alternative valid emails are used. |
| **EM-01** | Email | **MEDIUM** | `services/email_service.py`, `ui/background.py` | Email status lacks an explicit "Pending" state during background dispatching. |
| **EM-02** | Email | **LOW** | `services/email_service.py` | Exception handling could theoretically leak connection or authentication details in edge cases. |
| **UI-01** | User Interface | **HIGH** | `ui/allocation_form.py` | Save button remains enabled during processing, permitting rapid duplicate clicks and race conditions. |
| **UI-02** | User Interface | **MEDIUM** | `ui/allocation_history.py` | Missing Shift and Course filter controls in Allocation History; no dedicated Allocation Details modal. |
| **UI-03** | User Interface | **MEDIUM** | `ui/settings_screen.py`, `services/settings_service.py` | No interface or service methods to configure courses within categories. |
| **UI-04** | User Interface | **LOW** | `ui/main_window.py`, `ui/background.py` | Window close event does not wait for active worker threads, causing abrupt termination. |
| **UI-05** | User Interface | **LOW** | `ui/home_screen.py`, `services/allocation_service.py` | Dashboard stats lack visibility for email delivery failures requiring attention. |
| **EX-01** | Reports & Excel | **MEDIUM** | `ui/settings_screen.py`, `services/import_export_service.py` | Historical Excel import performs immediate commit without a pre-import validation preview. |
| **EX-02** | Reports & Excel | **LOW** | `services/import_export_service.py`, `ui/reports_screen.py` | Excel export writes directly to output path without atomic staging, leaving partial files if aborted. |

---

## 3. Detailed Findings & Proposed Remediations

### DB-01: Ad-hoc Schema Migrations Without Sequential Tracking
- **Severity**: HIGH
- **Affected File**: `database/schema.py`
- **Underlying Cause**: Currently, migrations are evaluated by inspecting table columns in `MIGRATION_COLUMNS` and unconditionally writing `schema_version = "2"` into `app_settings`. There is no table recording applied migrations, dates, or sequential versions.
- **Impact**: Schema changes cannot be audited or applied incrementally. If a migration fails mid-way, the database is left in an unknown state with no rollback capability.
- **Proposed Fix**: Create a dedicated `schema_migrations` table (`version INTEGER PRIMARY KEY`, `applied_at TEXT NOT NULL`, `description TEXT NOT NULL`). Implement sequential migration functions (v1 -> v2 -> v3 -> v4) wrapped in transactions so each step is atomic and idempotently executed.

### DB-02: Missing Foreign Key and Query Indexes
- **Severity**: MEDIUM
- **Affected File**: `database/schema.py`
- **Underlying Cause**: The `allocations` table has foreign key `candidate_id` without an index. Deletions and candidate joins cause full table scans. Furthermore, search queries frequently filter on `allocations(status, starting_date, ending_date)`, `candidates(name, phone, gmail)`, and `historical_records(phone)`.
- **Impact**: Degraded performance as allocation history and candidate records accumulate over months of operation.
- **Proposed Fix**: Add explicit indexes: `idx_alloc_candidate`, `idx_alloc_status_dates`, `idx_candidates_phone_gmail`, and `idx_historical_phone`.

### DB-03: Missing SQLite Concurrency and Busy Timeout Pragmas
- **Severity**: LOW
- **Affected File**: `database/connection.py`
- **Underlying Cause**: SQLite connections execute `PRAGMA foreign_keys = ON`, but omit `PRAGMA busy_timeout = 10000` and journal optimization.
- **Impact**: Under concurrent file operations (e.g. background email status write and UI lookup), transactions may immediately throw `sqlite3.OperationalError: database is locked` instead of waiting for the lock to clear.
- **Proposed Fix**: Execute `PRAGMA busy_timeout = 10000` on every connection. Set `PRAGMA journal_mode = WAL` and `PRAGMA synchronous = NORMAL` where filesystem support allows, ensuring non-blocking reads during background writes.

### BK-01: Insecure Live Database Restoration
- **Severity**: HIGH
- **Affected File**: `services/backup_service.py`
- **Underlying Cause**: `restore_database` creates a safety copy, then executes `_copy_sqlite(backup_path, db.path)`. If an I/O error, power disruption, or permission error occurs during this copy, `db.path` is left half-written and corrupt.
- **Impact**: Total data loss of live operations without automatic recovery.
- **Proposed Fix**: Stage the restoration into a temporary database file adjacent to `db.path`. Validate its integrity check with `PRAGMA integrity_check` before copying. Wrap the file copy in a `try...except` block that automatically restores the safety copy if any exception occurs.

### BK-02: Unvalidated Backup Generation
- **Severity**: MEDIUM
- **Affected File**: `services/backup_service.py`
- **Underlying Cause**: `backup_database` copies database bytes via `sqlite3.backup` and returns the path without verifying readability or table completeness.
- **Impact**: Administrators believe a backup was successful when disk corruption or low storage resulted in an unusable backup file.
- **Proposed Fix**: Invoke `validate_backup_file(dest)` immediately after backup completion. Delete partial files and raise `BackupError` if validation fails.

### AL-01: Editing Historic Allocations with Renamed Courses
- **Severity**: MEDIUM
- **Affected File**: `services/allocation_service.py`
- **Underlying Cause**: In `_validate`, course validity is checked against `self._courses(conn, pc.category_id)`. If a course was deactivated or renamed in the course catalog, editing any other detail of an existing allocation (e.g., candidate phone) causes an unexpected validation error.
- **Impact**: Administrators cannot update candidate contact information on older allocations without altering the recorded course.
- **Proposed Fix**: If `existing is not None and existing.course == data.course`, allow the existing course value to remain valid during updates.

### AL-02: Orphan Candidate Records
- **Severity**: LOW
- **Affected File**: `services/allocation_service.py`, `services/candidate_service.py`
- **Underlying Cause**: When an allocation is edited and candidate details are changed, a new candidate record is created or linked via `get_or_create_candidate`. If the previous candidate record now has 0 associated allocations, it is never cleaned up.
- **Impact**: Accumulation of unused candidate rows over time.
- **Proposed Fix**: After updating an allocation's `candidate_id`, delete the previous `candidate_id` if no other active or historical allocations reference it.

### VAL-01 & VAL-02: Strict Whitespace & Domain Restrictions
- **Severity**: MEDIUM / LOW
- **Affected File**: `services/validation.py`, `ui/allocation_form.py`
- **Underlying Cause**: `validate_phone` strictly rejects 10-digit numbers if harmless leading/trailing whitespace is present. `validate_gmail` uses generic email regex but labels and messages explicitly demand `@gmail.com`.
- **Impact**: Legitimate copy-pasted phone numbers fail validation. Staff using institutional or corporate email accounts are confused by Gmail-specific wording.
- **Proposed Fix**: Normalize whitespace (`value.strip()`) before validation across all forms and service methods. Retain text storage and leading zeros. Broaden messaging to "Email Address" while retaining seamless backward compatibility with all existing columns and Gmail SMTP sender configurations.

### UI-01: Double-Submission Race Condition on Save
- **Severity**: HIGH
- **Affected File**: `ui/allocation_form.py`
- **Underlying Cause**: The `save_button` is not disabled upon click during validation, database write, and email dispatch preparation.
- **Impact**: Users double-clicking quickly can trigger simultaneous submissions, leading to duplicate bookings or conflict errors.
- **Proposed Fix**: Disable `self.save_button` at the very start of `save()`, re-enabling it only if validation or conflict errors occur before modal closure.

### UI-02: Incomplete Allocation History Filters & Missing Details Modal
- **Severity**: MEDIUM
- **Affected File**: `ui/allocation_history.py`
- **Underlying Cause**: Allocation History provides filters for Category, PC, Status, and Date Range, but lacks Shift and Course filters. Furthermore, double-clicking a cancelled allocation shows an error rather than allowing inspection of its history.
- **Impact**: Difficult to filter by shift/course in high-volume environments; unable to inspect full details (audit dates, email errors, exact session datetimes) of cancelled records.
- **Proposed Fix**: Add Shift and Course filter comboboxes. Provide a "View Allocation Details" modal accessible via button or double-click for any allocation status.

### UI-03: Missing Course Management in Settings
- **Severity**: MEDIUM
- **Affected File**: `ui/settings_screen.py`, `services/settings_service.py`
- **Underlying Cause**: The database and `config.py` define courses, but the Settings screen provides no tab or dialog to add or remove courses for categories.
- **Impact**: Adding new courses requires manual database intervention or source file modifications.
- **Proposed Fix**: Add course management methods to `SettingsService` (`add_course`, `delete_course`, `list_courses_with_counts`) and introduce a Courses tab/section in `SettingsScreen`.

### UI-04: Background Worker Thread Clean Shutdown
- **Severity**: LOW
- **Affected File**: `ui/main_window.py`, `ui/background.py`
- **Underlying Cause**: `MainWindow` does not implement `closeEvent`. If an email dispatch is underway when the application window is closed, threads are abruptly aborted by the OS.
- **Impact**: Incomplete SMTP socket closures and potential GUI thread warning traces in console logs.
- **Proposed Fix**: Implement `closeEvent` in `MainWindow` calling `QThreadPool.globalInstance().waitForDone(2000)` to gracefully wait for active workers up to 2 seconds.

### UI-05: Missing Email Failure Visibility on Dashboard
- **Severity**: LOW
- **Affected File**: `ui/home_screen.py`, `services/allocation_service.py`
- **Underlying Cause**: `get_dashboard_stats` returns total PCs, booked today, free today, and upcoming exams, but omits failed email count.
- **Impact**: Administrators must navigate to Allocation History to discover failed notification emails.
- **Proposed Fix**: Include `failed_emails` count in dashboard statistics. Add a visual indicator/tile on the home screen that links directly to failed allocations.

### EX-01 & EX-02: Excel Import Preview & Safe Export Staging
- **Severity**: MEDIUM / LOW
- **Affected File**: `services/import_export_service.py`, `ui/settings_screen.py`, `ui/reports_screen.py`
- **Underlying Cause**: Excel import commits immediately without showing a preview dialog of extracted rows. Excel export directly opens and writes to the destination path.
- **Impact**: Unwanted or corrupted rows can enter historical records before verification. Unhandled exceptions during Excel workbook creation leave corrupt files on disk.
- **Proposed Fix**: Provide a pre-import confirmation modal showing row count, detected columns, and flagged rows. Export to a temporary `.tmp` file first and atomically rename upon complete writing.

---

## 4. Multi-Computer Deployment Analysis (Phase 3)

The application currently operates with a local SQLite database at `%APPDATA%\VPN Allocation Software\vpn_allocation.db`.

### Local SQLite Suitability:
- Ideal for a single computer running in the lab or reception office.
- With WAL mode and `PRAGMA busy_timeout = 10000`, local concurrency between the PySide6 UI and background workers is robust.

### Multi-Computer Deployment Strategy:
- **CAUTION**: Placing the SQLite `.db` file directly onto a network share (SMB/NFS/OneDrive/Dropbox) is strongly discouraged. Network file locking issues frequently cause database corruption or permanent `database is locked` deadlocks.
- **Recommended Centralized Model**:
  1. **Backend Server**: Deploy a lightweight REST/FastAPI service hosting the business logic and conflict detection engine.
  2. **Database Engine**: PostgreSQL with ACID transactions, row-level locking (`SELECT ... FOR UPDATE`), and foreign key enforcement.
  3. **Desktop Client**: Retain PySide6 GUI with an API client layer substituting direct SQLite service calls.
  4. Detailed configuration and migration instructions are documented in `DEPLOYMENT_GUIDE.md`.
