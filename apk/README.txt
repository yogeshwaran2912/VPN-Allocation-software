VPN ALLOCATION - PHONE APP (Android)
====================================

VPN-Allocation.apk  = the app. Copy it to the phone and install it.
Works on Android 7.0 and newer (almost every phone in use today).

BEFORE USING THE APP
--------------------
The phone uses the SAME online database as the PCs, so bookings match everywhere.
1. On the main PC: Settings -> Shared Database -> connect (see the PC software).
2. On the phone, open the app and type the same Database link and Token.
3. Sign in with your staff username and password (the same as on the PC).

INSTALL ON A PHONE
------------------
1. Send VPN-Allocation.apk to the phone (WhatsApp to yourself, Google Drive, or a USB cable).
2. Tap the file on the phone. Android asks to "allow installing from this source": allow it.
3. Tap Install. If Play Protect shows a warning (the app is not from the Play Store), tap
   "More details" -> "Install anyway".

WHAT THE APP DOES (version 2.0: the same features as the PC software)
-----------------
Home:      Dashboard - greeting + live clock, Active bookings (with trend line), Free slots today,
           Exams in 7 days, Failed notifications, New bookings last 30 days chart, Machine usage
           ring, utilisation by category, recent bookings.
Book:      phone number -> details -> pick a free machine -> Confirm. Same rules as the PC
           (11-day slot, one open booking per phone, no double booking, machines under repair hidden,
           Find next free date). Gmail opens by itself after booking when that is on in Settings -> Email.
Send:      "WhatsApp" opens the candidate's chat with the message AND the VPN document attached.
           "Gmail" opens a new email with the details AND the VPN document attached. Just press Send.
           Also: WhatsApp text only, Copy message, Call, Booking slip (PDF - print or Save as PDF).
Booking:   every detail like the PC (machine login with Show password, slot, messages, record,
           slot-days tracker), Edit Allocation, Change booking (Extend / Change shift / Move machine),
           Cancel with reason, Delete permanently (Admin).
Bookings:  search + filters (status, category, PC, course, shift, date range).
Machines:  category + date, every PC with its 4 shifts (free / booked <10 days / booked >=10 days /
           under repair), tap a free shift to Allocate, View Records.
More:      Today (starting / ending / exams / tomorrow / repairs + WhatsApp reminders), Reports (6 types,
           Export to Excel), Monthly summary (Export to Excel), Settings (Admin: PCs & IP addresses with
           login / repair / deactivate, Courses, Shift timings, Email, WhatsApp, Staff & Activity,
           Import Candidate Details from Excel), Appearance (7 colour sets, automatic change),
           Help & Guide, welcome tour, Connection, Sign out.
Only on the PC: Backup & Restore, Shared Database set-up and the daily Google Drive file (they work
with files on a PC; bookings made on phones are in every PC backup).

MAKE A NEW VERSION OF THE APP
-----------------------------
Double-click build_apk.bat. It takes about a minute and writes a new VPN-Allocation.apk.
- New/changed VPN documents: put them in the software's "Documents" folder, then build again.
- Before giving an update to phones, raise $VersionCode in build_apk.ps1 by 1.
- KEEP the "signing" folder safe (and backed up). Phones only accept an update that is
  signed with the same key. If it is lost, staff must uninstall the old app first.
- The build tools are in %LOCALAPPDATA%\VPNAllocApkTools (outside OneDrive).

FOLDERS
-------
app\assets\www   the phone screens (index.html, styles.css, app.js) and booking rules (rules.js, db.js)
app\java         the Android part (internet, WhatsApp / Gmail with attachment, passwords)
app\res          app icons (made from logo.png)
signing          the app's signing key - do not delete
