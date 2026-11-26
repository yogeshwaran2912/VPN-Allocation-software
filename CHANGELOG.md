# CHANGELOG: VPN ALLOCATION SOFTWARE

All notable changes, bug fixes, and reliability enhancements to the VPN Allocation Software are documented in this file.

---

## [V3.13.2 — Phone app 2.2: main menu at the top] — 27-Nov-2026
- Home / Book / Bookings / Machines / More moved from the bottom to the top, under the title bar (user request);
  the selected one is highlighted. Toast and the Confirm-booking bar adjusted. Phone version code 4 / 2.2.

## [V3.13.1 — Phone app 2.1: search like the PC] — 27-Nov-2026
- 🔍 button in the phone's top bar on every screen (PC top-bar search pill) + search box on Home: a phone number opens
  the open booking or the new-booking form (PC `on_search`); any text lists matching bookings live (name, phone,
  Gmail, course, IP).
- Book tab is now "Search by phone number" with the PC's live digit counter ("5 of 10 digits typed…").
- Help topic updated; 5 more end-to-end checks (38 total). Phone version code 3 / 2.1.

## [V3.13 — Phone app 2.0: every PC feature on the phone] — 27-Nov-2026
- Bottom tabs Home / Book / Bookings / Machines / More, live clock in the header, welcome tour, Help & Guide.
- **Dashboard** like the PC (KPIs + sparkline, 30-day new-bookings area chart with week-on-week badge, usage ring,
  utilisation by category, recent 6). **Today** board with WhatsApp reminders (Send / Done → `v3_reminders`).
- Booking details = PC details dialog (Show password, Messages, Record, Slot-days tracker), **Edit Allocation**
  (live availability, BLUE/RED colour, earliest free exam date), **Change booking** (extend / shift / move with
  reasons), Delete permanently (Admin), **Booking slip** (Android print → Save as PDF), auto-Gmail after booking.
- **Bookings** filters (status, category, PC, course, shift, date range); **Machines** grid by category + date with
  Allocate / View Records; **Reports** (6 types) and **Monthly summary** with real .xlsx export (shared via Android).
- **Settings** (Admin): PCs & IP (add, login, under repair + affected bookings, deactivate), Courses, Shift timings,
  Email (+ reminders on/off), WhatsApp, Staff & Activity (accounts made on the phone sign in on the PC), Import
  Candidate Details (.xlsx read on the phone; same record fingerprints as the PC). **Appearance**: the 7 PC colour sets.
- Android: file chooser, `printHtml`, `shareFile`, `sharedEncrypt`, bar colour. Screens that finish loading after
  staff moved on no longer draw over the new screen. Phone version code 2 / 2.0.
- `tests\mobile\phone_preview.py`: 33 end-to-end checks against the PC code (dashboard numbers, free machines,
  reports, monthly, Excel, staff passwords, machine passwords, import fingerprints, edit / extend / cancel / delete).

## [V3.12 — Android phone app + shared passwords fix] — 27-Nov-2026
- New `apk\` folder: **VPN-Allocation.apk** (Android 7.0+, package com.advantagepro.vpnallocation, v1.0).
  WebView shell (`app\java`: MainActivity, DocProvider, Secrets) + phone screens (`app\assets\www`).
  Talks directly to the shared Turso database over its HTTP API (Hrana v2 pipeline), same tables and rules.
- Screens: connect (link + token), staff sign-in (same PBKDF2 passwords), Book (phone → details → free machines
  → confirm), booking details with **WhatsApp / Gmail that attach the VPN document** (Android share to the
  candidate's chat / a new Gmail email), WhatsApp text only, copy, call, cancel; Bookings search with status
  chips; Machines board (KPIs + shift pills per PC, repair shown). Auto-refresh when PCs change data.
- `rules.js` is a line-by-line port of booking_service / allocation_service / conflict_service / date_utils /
  validation; every phone save is one BEGIN IMMEDIATE transaction that bumps `v3_sync_tables`, so PCs refresh.
- **Fix (shared database):** machine passwords and email/WhatsApp keys were Windows-DPAPI locked, so other PCs and
  phones could not read them. In shared mode they are now stored as `shk1:` (HMAC-SHA256 stream + tag, key from the
  shared token; `secret_store.protect`), and old DPAPI values are re-locked at start (`shared.share_secrets`).
  The PC's own link/token file still uses DPAPI (`protect_local`).
- Build: `apk\build_apk.bat` (javac + d8 + aapt2 + zipalign + apksigner; tools in %LOCALAPPDATA%\VPNAllocApkTools;
  assets added with "/" names because Windows aapt2 writes backslashes). Signing key in `apk\signing\`.
- Tests: `tests\mobile\phone_preview.py` (20 end-to-end checks in a phone-size browser against
  `tests\mobile\fake_turso.py`), Java `Secrets` checked against the Python code, 1 new pytest (194 total).

## [V3.11 — Shared online database for many PCs / offices] — 26-Nov-2026
- `database/shared.py`: `SharedDatabase` (same interface as `Database`). Data lives in one Turso (libSQL)
  online database; each PC keeps a full local copy `shared_copy.db` for fast screens. Saves run as one
  `BEGIN IMMEDIATE` transaction on the online database, so conflict checks see every office's bookings.
- Migration 320: `v3_sync_tables` (version per table). Each save bumps the tables it wrote; every PC checks
  every 5 s and downloads only changed tables, then refreshes Dashboard / Machines / History / Today /
  Reports / the slot list (keeps the chosen machine if still free, otherwise says it was just booked).
- Settings → **Shared Database**: link + token, Connect this PC / Stop sharing; choice saved in
  `%APPDATA%\VPN Allocation Software\shared_database.json` (token DPAPI-encrypted). The first PC uploads its data;
  later PCs use the online data (their own file is kept, not uploaded).
- Per-PC settings stay in each PC's own `vpn_allocation.db`: colours/appearance (`ui_*`), backup + Drive folders,
  automatic backup, daily export, welcome tour, WhatsApp open mode (`settings_service.is_pc_only`).
- Offline: screens show the last downloaded copy; the top bar says Offline; a save shows "Not saved"
  (booking screen + global handler). Restore from Backup in shared mode uploads the backup for every PC.
- New dependency `libsql==0.1.11` (requirements + `--hidden-import libsql` in build_exe.bat). 11 new tests
  (a local libSQL file stands in for the online database, two folders for two PCs).

## [V3.10 — VPN document sent with every booking] — 26-Nov-2026
- `services/vpn_docs.py` picks the candidate's VPN document from the `Documents` folder:
  RHEL Version 9 (RHCSA-199, RHCE-294, DO188, DO280) and CKA → `RH199 VPN Connection.docx`;
  RHEL Version 10 (294) → `RH358 VPN Connection.docx`; Foundation (DO374) → `DO374 VPN Connection.docx`.
- WhatsApp and Gmail text now say which VPN document to connect ("only after connecting the VPN can you
  access the lab and your system").
- WhatsApp Web / Gmail links cannot attach files, so when they open after booking the document is copied to
  the clipboard as a file: staff press **Ctrl+V** in the chat / email to attach it. New **VPN document** button
  on the booking screen copies it again and shows it in File Explorer (to drag in).
- Automatic email (older App Password setup) attaches the .docx by itself.
- `scripts\build_exe.bat` bundles the `Documents` folder into the EXE. 7 new tests.

## [V3.9 — Phone numbers from any country + live clock] — 26-Nov-2026
- **International phone numbers**: Indian numbers stay 10 digits; other countries are typed with + and the
  country code (8–15 digits, e.g. +971 50 123 4567). Spaces, dashes, brackets and a leading 00 are accepted.
  `normalize_phone` stores one form per number (+91 numbers are stored as the plain 10 digits, like older
  bookings; others as +<digits>). WhatsApp uses the number's own country code; the Settings code (91) is only
  for 10-digit numbers. Home search, top-bar search, Edit Allocation and the WhatsApp test box all accept them.
- **Live clock** in the top-bar centre (`LiveClock` in ui/shell.py): line 1 time with seconds (fixed-width digits,
  blinking colon), line 2 the date with a decorative animated sand clock (drains 8 s, flips with glow + sparkle;
  still when Animations = Off). Hidden only below 760 px top-bar width.
- 16 new tests (phone formats, WhatsApp code, foreign-number search, clock).

## [V3.8.1 — Unique "network" cursor] — 26-Nov-2026
- Replaced the common glowing circle with a design for the brand ("Networking with success"):
  focus brackets that lock onto buttons, a fading network trail (diamond nodes + links), data-packet burst
  and bracket pulse on click. Full-window click-through overlay that repaints only changed areas, only while moving.
  Previews: `design/colour_ideas/cursor_network_*.png`.

## [V3.8 — Interactive cursor effect] — 26-Nov-2026
- `components/cursor_fx.py`: a glowing ring follows the mouse with soft easing, grows and fills over clickable
  things (buttons, hand-cursor widgets) and sends a ripple on each click. Uses the theme accent, so it changes
  with the colour sets. The normal arrow stays.
- Built as a tiny click-through transparent window moved by Windows (~60 fps), so app screens never repaint for
  it. Shown only while the app window is active and the pointer is inside it. Started from main.py only.
- Settings → Appearance: "Glowing cursor effect" on/off (also off when Animations = Off).

## [V3.7.1 — Faster colour change] — 26-Nov-2026
- Automatic colour change now every **10 seconds** (was 60); Settings → Appearance allows 5–3600 s.
- Waits for 4 s without typing / clicking (was 8 s) and retries every 2 s, so it keeps up with the shorter time.

## [V3.7 — Daily bookings file for Google Drive] — 26-Nov-2026
- `services/daily_export_service.py`: one Excel file per day, "Bookings yyyy-mm-dd.xlsx", with ONLY the people
  booked that day (by `created_at`). Rewritten every hour, after each booking and on close; missed days
  (PC off) are filled in next time (up to 14 days). Days with no bookings get no file.
- Settings → Backup & Restore → "Daily bookings file (Google Drive)": folder, on/off, Update Now.
  Needs Google Drive for desktop (choose a folder inside "My Drive"); not installed on this PC yet.
- Live data reset on request (26-Nov-2026 08:32): backup `Documents\VPN Allocation Backups\
  vpn_allocation_backup_20261126_083246.db`, the 6 bookings / 4 candidates deleted, 17 sample bookings
  created (2 per course today + 3 dated 1–2 days earlier). Sample phones 91000000xx, Gmail sample.*@gmail.com.
- Tests: windows are cleaned up after each test (full run ~45 s instead of minutes).

## [V3.6 — Colours change by themselves] — 26-Nov-2026
- Six glass colour sets in `design/theme.py`: Lavender, Aurora (teal + violet), Royal Gold, Ocean, Emerald Night,
  Rose Quartz (plus Lavender Dusk). Preview pictures: `design/colour_ideas/`.
- **Automatic colour change**: the next colour every 60 seconds, one after another, with a soft 0.9 s fade.
  A change re-styles every screen (~1.5 s on this PC), so it waits until nobody has typed / clicked for 8 s
  (Windows GetLastInputInfo) and no dialog or drop-down is open. Not saved on each change.
- Settings → Appearance: choose any colour, switch the automatic change on/off and set the seconds (10–3600).
- The ☀ button in the title bar jumps to the next colour at once.

## [V3.5 — Person details, PC-day tracker, Gmail without App Password] — 26-Nov-2026
- Left menu: **Today** and **Machines** removed (pages still open from the Dashboard buttons). Ctrl+1… follow the menu.
- Allocation History: double-clicking a person now opens a **read-only details window** (Candidate, Machine +
  login with Show password, Slot, Messages, Record). Changes only through its **Edit Allocation** button.
- **Slot days** tracker (`DayTracker` / `DayTrackerCard`, `slot_days()` in components/widgets.py): one glowing
  PC per booked day; a day that has passed gets a glowing X. Shown in the details window and on the Home
  phone-search result. Count = Total days (normal booking = 11).
- **Gmail without App Password / SMTP**: Settings → Email now only asks for your Gmail ID and sender name.
  After a booking Gmail opens in the browser with the email written (`email_service.gmail_compose_url`,
  `actions.open_gmail`); staff click Send. "Send on Gmail" on the booking screen, "Email (Gmail)" in History.
  Old setups that still hold an App Password keep sending in the background.
- **WhatsApp Web only**: Settings → WhatsApp has just the WhatsApp Web link and country code
  (Cloud API / Desktop options removed from the screen).
- Help & Guide updated; 7 new tests (`tests/test_v34_features.py`).

## [V3.4 — Dark Lavender Glass design] — 26-Nov-2026
- New look based on `sample_ui/sample6`: dark lavender glassmorphism. Colours live in `design/theme.py`
  (bg #100D1B, sidebar #1C1530, cards #211A38 / #2A2145, lavender #B69AFF / #C9A7FF / #9575E8,
  text #F5F0FF / #B8ACD5, success #65E6B1, warning #FFD580, error #FF7FA8).
- Cards, tables, tabs, inputs and buttons are now translucent glass (`theme().glass()` / `glass_rgba()`),
  with a soft top sheen, thin lavender edges and a lavender glow; the background has soft violet light and faint stars.
- Sidebar is a floating rounded glass panel; the selected menu item has a glowing lavender glass pill.
- No white screens any more: the second mode ("light") is now **Lavender Dusk**, a softer lavender glass.
  Existing installs switch to Lavender Night once on first start.
- Fixed a stray white line under the Reports tabs.
- Only the look changed: no data, database, messaging or workflow changes.

## [V3.3.1 — Fits every screen] — 26-Nov-2026
- Fixed: on laptop screens (and Windows display scaling 125 % / 150 %) the window needed at least 1545×827 px,
  so maximised it spilled off-screen (left menu half hidden) and in a normal window Home looked squashed.
- Every page now sits in its own scroll area (`PageScroller`), so the window always fits the screen; the window
  opens at 90 % of the screen, centred.
- Sidebar menu scrolls on short screens; the help card hides below 760 px height.
- Top bar hides the status chip, then the user name, then the search pill as the window narrows.
- Home has a compact layout on short screens; wrapped texts are never cut.
- KPI cards and dashboard / today / monthly cards wrap onto more rows on narrow windows (`FlowGrid`).
- Long help texts wrap; drop-downs can shrink (full text in the open list); History search on its own row.

## [V3.3 — Advanced features + Nebula design] — 26-Nov-2026

### New features
- **WhatsApp Web one-click** (`services/whatsapp_web.py`): opens WhatsApp Web / Desktop with the message typed in;
  staff press Enter. Meta Cloud API kept as an option (Settings → WhatsApp → sending method). Copy-message button.
- **Reminders** (`services/reminder_service.py`): slot starts tomorrow, slot ends in 2 days, exam tomorrow.
  Email reminders go automatically (hourly check); WhatsApp reminders listed on the Today board. Once per booking.
- **Branded email + PDF booking slip** (`services/slip_service.py`): light HTML email with the logo inline and the
  PDF slip attached; slip printable from the booking screen and Allocation History.
- **Today board** (menu → Today): starting / ending / exams today, starting tomorrow, repairs, reminders to send.
- **One-click changes** (`services/change_service.py`, `ui/change_dialog.py`): extend, change shift, move machine —
  each checked for clashes and repairs before saving.
- **Machine under repair** (`services/maintenance_service.py`): date ranges that block booking; shown on Machines/Today.
- **Staff logins** (`services/user_service.py`): Admin / Front desk roles, PBKDF2-hashed passwords, sign-in at start-up
  once the first Admin exists; **activity log** of every booking, change, cancellation, deletion and sign-in.
- **Automatic backup** on close and once a day, kept to the newest N, optionally into a Google Drive folder.
- **Monthly report** (Reports → Monthly summary): bookings, cancellations, usage by category / shift, busiest shift,
  top courses, Excel export.
- Payment / fee tracking was tried and then removed on request (no fee fields anywhere). Databases upgraded before
  that keep two unused, empty `fee_amount` / `fee_paid` columns; nothing reads them.
- Migration 310 (new `v3_` tables + `created_by` column; safety copy first). 11 new service tests.

### Nebula design (from the sample UI images)
- New dark palette (navy / violet / pink / cyan), glassy cards with glow, gradient buttons and tabs.
- Full-height grouped sidebar with logo and help card; top bar with phone search, live status chip, bell badge, avatar.
- KPI cards with icon tiles and sparklines, glowing ring gauge, neon area chart, gradient bars (`components/widgets.py`).
- Dashboard, Today and Monthly pages rebuilt in this style. Previous accents remain in Settings → Appearance.

## [V3.2 — Easy to Use + Advantage Pro branding] — 26-Nov-2026

### Branding
- Advantage Pro logo (`logo.png`) in the title bar, on Home, in the welcome tour, and as the window / taskbar icon
  (cropped to a circle). Company name and tagline in `config.py` (`COMPANY_NAME`, `COMPANY_TAGLINE`).
- `scripts\build_exe.bat` bundles `logo.png` into the EXE. The database folder name is unchanged, so existing data is kept.

### Ease of use
- **Help & Guide page** (menu, `Ctrl+7`): step-by-step instructions for every task, shortcuts, "Problems & answers",
  and a search box. **F1** or the **?** button opens the topic for the current page.
- **Welcome tour** on first start (4 slides). Can be reopened from Help & Guide.
- **Step tracker** on the booking flow: Enter phone → Candidate details → Choose slot → Done.
- Home: live "N of 10 digits" counter, clear messages for short / empty numbers, a "How it works" strip, and a link to the guide.
- Booking form: plainer hints under each field; Enter moves Name → Gmail → Course; `Ctrl+Enter` = Next.
- Slot screen: **Find next free date** when nothing is free (the date is also updated on the form); `Ctrl+Enter` = Confirm.
- Result screen: **Book next candidate** and **Open in Allocation History** (the phone is searched automatically).
- **New calendar** (`components/calendar.py`) for every date picker: round day cells, filled selected day,
  ring on today, faded past / blocked dates, round month arrows, the chosen date in words and a **Today** button.
  Follows dark / light mode and the accent colour.
- 9 new tests (`tests/test_usability.py`).

## [V3 — Aurora Fusion] — 25-Nov-2026

- Home is now a single centred phone-number search.
- Phone with an open booking → "already booked 1 slot" notice (ending date, days left, next booking date) + full details.
- New phone → booking form (phone pre-filled; name, Gmail, course, starting date; ending date = start + 10 days; optional exam date) → slot screen showing only free machine/shift slots of the chosen course's machines.
- One open booking per phone, enforced inside the booking transaction.
- On booking: email + WhatsApp (Meta WhatsApp Cloud API) with all details, machine IP, username and password, sent in the background.
- Settings: WhatsApp tab; PC login (username / DPAPI-encrypted password); appearance (dark/light, accent, density, animations).
- New UI: frameless window, custom title bar, collapsible sidebar, dashboard with live KPIs, QPainter components (`design/`, `components/`).
- Migration 300 (columns only; safety copy taken first). Uses the same database as V2.

## [Version 3.1.0] — 31-Oct-2026

### Visual Booking Status & Imminent / Advance Color Architecture
- **Instant Booking Status & Double-Booking Lock (`ui/pc_selection_screen.py`, `services/allocation_service.py`)**:
  - Shifts booked immediately turn booked the second an allocation is saved, showing the candidate name, start date, and exam date without requiring date switching.
  - Clicking booked shifts opens PC records instead of opening a duplicate booking form ("no one can book the exam").
- **10-Day Threshold Color-Coding (Red vs Blue)**:
  - **Red (Ruby)**: If the allocation's starting date is less than 10 calendar days away from the viewing date (e.g. today 31-10-2026, exam 13-11-2026 -> start 03-11-2026 = 3 days away) or currently active.
  - **Blue (Sapphire)**: If the allocation's starting date is 10 or more calendar days away (e.g. today 31-10-2026, exam 20-11-2026 -> start 10-11-2026 = 10 days away; or exam 21-11-2026 = 11 days away).
  - PC selection screen legend updated with "○ Available", "● Booked (< 10 days)" (Red), and "● Booked (≥ 10 days)" (Blue).
  - Allocation History and Reports tables feature color-coded "Status" column cells (Red for imminent/active and Blue for advance bookings).

---

## [Version 3.0.0] — 31-Oct-2026

### Critical & High Severity Fixes
- **Sequential Schema Migrations Engine (`database/schema.py`)**:
  - Implemented a dedicated `schema_migrations` audit table (`version`, `applied_at`, `description`).
  - Added structured sequential migrations (v1: Base schema, v2: Email status columns, v3: Performance & integrity indexes).
  - Ensured seamless, non-destructive upgrade path from older v1 and v2 installations without data loss.
- **Atomic Backup & Rollback-Guaranteed Restore (`services/backup_service.py`)**:
  - `backup_database`: Added mandatory post-creation integrity validation (`PRAGMA integrity_check` and table completeness check) before reporting success. Automatically deletes corrupt or truncated partial files if writing fails.
  - `restore_database`: Validates candidate backup files prior to execution, creates a safety backup of live data in `%APPDATA%\VPN Allocation Software\safety_copies\`, and includes an automatic rollback to the safety copy if restoration or schema initialization fails midway.
- **Double-Submission Prevention (`ui/allocation_form.py`)**:
  - Disabled the `Save Allocation` button immediately upon click to prevent rapid double-click race conditions and accidental duplicate allocations. Re-enables the button if validation or conflict checks fail.

### Medium Severity Improvements
- **Performance Indexes (`database/schema.py`)**:
  - Added indexes on `allocations(candidate_id)`, `allocations(status, starting_date, ending_date)`, `candidates(phone, gmail)`, and `historical_records(phone, foundation_name)` to eliminate full table scans during search, dashboard calculation, and candidate deletion.
- **Course Configuration in Settings (`services/settings_service.py`, `ui/settings_screen.py`)**:
  - Added full Course management in Settings: view courses by category, add new courses with validation, and safely remove unused courses (with protection preventing deletion of courses in active allocations).
- **Grandfathered Course Support (`services/allocation_service.py`)**:
  - Fixed a bug where editing an allocation that used a retired or renamed course caused validation failure. Existing allocations now preserve their historical course across edits.
- **Shift & Course Filters in Allocation History (`ui/allocation_history.py`, `services/allocation_service.py`)**:
  - Added dropdown filters for Shift (All, 1..4) and Course (dynamically populated by category) in Allocation History.
  - Enhanced `search_allocations` query engine to support `shift_number` and `course` parameters.
- **Allocation Details Inspector (`ui/allocation_history.py`)**:
  - Added a dedicated `AllocationDetailsDialog` modal accessible via "View Details" button or by double-clicking any record (including cancelled allocations).
- **Pre-Import Preview Confirmation (`services/import_export_service.py`, `ui/settings_screen.py`)**:
  - Excel candidate import now inspects and previews worksheets, column mappings, total rows, and rows flagged with missing fields before prompting the administrator for confirmation to commit.
- **Safe Atomic Excel Export (`services/import_export_service.py`)**:
  - Excel reports are now written to a temporary `.tmp` file and atomically replaced upon success to prevent truncated or corrupt files in the event of an I/O failure.

### Low Severity Improvements & Hardening
- **SQLite Concurrency & Timeout Pragmas (`database/connection.py`)**:
  - Configured `PRAGMA busy_timeout = 15000` to prevent immediate `database is locked` errors during background worker writes.
  - Initialized WAL (Write-Ahead Logging) journal mode and `NORMAL` synchronous pragma for non-blocking concurrent reads.
- **Candidate Normalization (`services/validation.py`, `services/allocation_service.py`)**:
  - Normalized harmless leading and trailing whitespace on candidate names, phone numbers, and email addresses.
  - Maintained text preservation of phone numbers with leading zeros intact.
  - Broadened email validation messaging to clearly accept valid addresses from all email providers while maintaining full backward compatibility.
- **Orphan Candidate Cleanup (`services/allocation_service.py`)**:
  - When an allocation is edited to point to a different candidate, any previous candidate record left with zero allocations is automatically purged.
- **Email Status & Sanitization (`services/email_service.py`, `ui/background.py`)**:
  - Added `EMAIL_PENDING = "Pending"` status to indicate active background delivery in the UI.
  - Sanitized exception formatting in `friendly_error` to protect against credential leaks.
- **Clean Application Shutdown (`ui/main_window.py`)**:
  - Implemented `closeEvent` in `MainWindow` to wait for active background worker threads (up to 2 seconds) before terminating the process.
- **Dashboard Visibility for Email Failures (`ui/home_screen.py`, `services/allocation_service.py`)**:
  - Added an "Email Failures" stat tile to the home dashboard that tracks failed email notifications in real time.

---

## [Version 2.0.0] — Earlier Baseline
- Background email notifications for new and updated allocations.
- Windows DPAPI encryption for email credentials.
- Free slots booking panel and visual PC cards.
- Excel import for historical candidate sheets.
