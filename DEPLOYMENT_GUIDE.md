# DEPLOYMENT GUIDE: VPN ALLOCATION SOFTWARE

This guide covers deployment, configuration, maintenance, backup/restore procedures, upgrades, and architecture options for **VPN Allocation Software**.

---

## 1. Prerequisites

### Operating System
- Windows 10 (64-bit) or Windows 11 / Windows Server 2016+
- No administrative rights required for running the application.

### Software Requirements
- **Pre-packaged Executable**: No external runtime or Python installation required. The onedir distribution includes the bundled Python interpreter, Qt libraries, and SQLite binaries.
- **Development / Build Environment**:
  - Python 3.10+ (64-bit)
  - Dependencies listed in `requirements.txt` (`PySide6>=6.5.0`, `openpyxl>=3.1.2`, `pytest>=7.4.0`)
  - PyInstaller (`pip install pyinstaller`)

---

## 2. Directory Structure & Database Location

### Executable Location
The recommended production build is the **onedir** package:
```
dist\VPN Allocation Software\
├── VPN Allocation Software.exe   (Application launcher)
├── python310.dll
├── PySide6\                      (Qt framework binaries and plugins)
└── ...
```
> **IMPORTANT:** Always distribute the **entire `VPN Allocation Software` folder**, not just the `.exe` file. Users can create a desktop shortcut pointing to `VPN Allocation Software.exe`.

### Database & User Data Location
The SQLite database and runtime configurations are stored outside the program directory under the current user's roaming AppData profile:
```
%APPDATA%\VPN Allocation Software\
├── vpn_allocation.db             (Main production SQLite database)
├── vpn_allocation.db-wal         (Write-Ahead Log, present during operation)
├── vpn_allocation.db-shm         (Shared memory index, present during operation)
├── safety_copies\                (Automatic pre-restore safety copies)
└── ui\                           (Cached user theme and stylesheet data)
```

To quickly navigate to this folder in Windows Explorer:
1. Press `Win + R`.
2. Type `%APPDATA%\VPN Allocation Software` and press **Enter**.
3. Alternatively, open **Settings → Backup & Restore → Open Folder** inside the app.

---

## 3. Configuration & Initial Setup

Initial IP addresses, categories, courses, and shift templates are defined in `config.py` and seeded on first launch. Afterwards, all configurations can be managed directly in the application GUI without modifying code:

1. **PC & IP Address Management**:
   - Open **Settings → PCs & IP Addresses**.
   - Select a Category, enter the IP address (e.g. `172.25.254.5`), and click **Add PC**.
   - Deactivate or reactivate PCs as laboratory hardware changes.
2. **Course Management**:
   - Open **Settings → Courses**.
   - Add new courses under any category or remove obsolete ones.
3. **Shift Timing Adjustments**:
   - Open **Settings → Shift Timings**.
   - Modify the start or end times for Shifts 1–4 and click **Save Shift Timings**.
   - *Note: Changes apply to new bookings. Existing bookings preserve the timings with which they were saved.*
4. **Email Configuration (Gmail SMTP)**:
   - On the sending Google Account, enable **2-Step Verification**.
   - Create an **App Password** (`Google Account → Security → 2-Step Verification → App passwords`).
   - Open **Settings → Email**, enter the Gmail address and the 16-character App Password, check **Send emails automatically**, and click **Save Email Settings**.
   - Click **Send Test Email** to verify SMTP connectivity.

---

## 4. Backup & Disaster Recovery Procedures

### Automated On-Demand Backups
1. Navigate to **Settings → Backup & Restore**.
2. Confirm the destination folder (default: `Documents\VPN Allocation Backups`).
3. Click **Back Up Now**.
4. The software uses SQLite's online backup API to take an atomic snapshot and validates its readability with `PRAGMA integrity_check` before confirming success.

### Restoring from a Backup
1. Navigate to **Settings → Backup & Restore**.
2. Click **Restore from Backup…** and select the `.db` backup file.
3. Confirm the restoration prompt.
4. The application automatically creates an emergency safety copy of the current live data in `%APPDATA%\VPN Allocation Software\safety_copies\` before replacing the database.
5. If the backup fails validation or restoration is interrupted, the software automatically rolls back to the safety copy.

> **CRITICAL NOTE ON CREDENTIALS:** Windows DPAPI encrypts the email password for the specific Windows user account on that specific PC. If a backup is restored on a **different computer** or under a **different Windows profile**, the email password must be re-entered in **Settings → Email**.

---

## 5. Upgrading the Application

Because application data is stored in `%APPDATA%`, updating the application does **not** touch user records or configurations:

1. Close any running instances of `VPN Allocation Software.exe`.
2. Delete the old application directory: `dist\VPN Allocation Software\`.
3. Unzip/copy the new `VPN Allocation Software\` folder to the same location.
4. Launch `VPN Allocation Software.exe`.
5. The software automatically applies any pending sequential schema migrations recorded in `schema_migrations` and updates the schema version.

---

## 6. Building the Windows Executable

To compile the application from source code:

1. Open PowerShell or Command Prompt in the project root:
   ```bat
   cd "C:\Users\...\VPN_Allocation_Software"
   ```
2. Run the build script:
   ```bat
   scripts\build_exe.bat
   ```
3. To also generate a single-file portable executable:
   ```bat
   scripts\build_exe.bat onefile
   ```
4. Output binaries will be located at:
   - **Recommended onedir**: `dist\VPN Allocation Software\VPN Allocation Software.exe`
   - **Single-file (optional)**: `dist_onefile\VPN Allocation Software.exe`

---

## 7. Multi-Computer Deployment & Centralized Server Architecture

### Limitations of Local SQLite for Multi-Computer Use
- **Do NOT place `vpn_allocation.db` on a shared network drive (SMB/NFS/OneDrive/Dropbox).**
- Network filesystem protocols do not reliably support SQLite file locking primitives. Simultaneous writes across network shares result in corrupted database pages or chronic `database is locked` errors.

### Recommended Client-Server Architecture

```
+---------------------------+       +---------------------------+
|    Desktop Client (PC 1)  |       |    Desktop Client (PC 2)  |
|    PySide6 GUI            |       |    PySide6 GUI            |
+-------------+-------------+       +-------------+-------------+
              |                                   |
              | HTTPS (TLS 1.3 + JWT Token)       |
              v                                   v
+---------------------------------------------------------------+
|             Central API Service (FastAPI / Python)            |
| - Authentication & RBAC (Admin vs Operator)                   |
| - Central Conflict Detection Engine                           |
| - Transaction Management (`SELECT ... FOR UPDATE`)            |
| - Background Email Queue                                      |
+-------------------------------+-------------------------------+
                                |
                                v
+---------------------------------------------------------------+
|             PostgreSQL Database Server (Postgres 15+)         |
| - ACID Row-Level Locking                                      |
| - Automated Nightly pg_dump Backups                           |
| - Connection Pooling (pgBouncer)                              |
+---------------------------------------------------------------+
```

### Server Setup Steps (If Converting to Centralized Deployment):
1. **Database Setup**:
   - Provision a PostgreSQL 15+ database instance.
   - Run the relational migration script to create `categories`, `courses`, `pcs`, `candidates`, `allocations`, and `app_settings`.
2. **API Backend**:
   - Implement a lightweight FastAPI application exposing `/allocations`, `/pcs`, `/availability`, and `/settings` endpoints.
   - Move conflict detection from `conflict_service.py` to backend transactions with `SELECT ... FOR UPDATE` on target PC records.
3. **Client Configuration**:
   - Update desktop client service layer to communicate over HTTPS using `requests` or `httpx`.
   - Store API endpoint URL and authentication token in Windows Credential Store or encrypted AppData.
