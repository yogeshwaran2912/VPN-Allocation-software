"""Settings: PC mappings, shift timings, backup/restore and Excel import."""
import os
from pathlib import Path

from PySide6.QtCore import QTime, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit,
    QMessageBox, QSpinBox, QTabWidget, QTimeEdit, QVBoxLayout, QWidget,
)

import config
from services import date_utils, email_service
from services.backup_service import BackupError, backup_database, restore_database
from services.import_export_service import import_candidate_details, list_historical_records
from services.settings_service import (
    BACKUP_FOLDER_KEY, LAST_BACKUP_KEY, THEME_KEY, SettingsError,
)
from services.validation import validate_gmail
from ui.background import run_in_background
from design.theme import ACCENTS, ANIMATION, DENSITY, theme
from services import whatsapp_service
from ui.styles import apply_theme
from ui.widgets import confirm, make_button, make_label, make_table, table_item


def _tab_page():
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)
    return page, layout


class SettingsScreen(QWidget):
    data_changed = Signal()

    def __init__(self, db, service, settings, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.settings = settings
        self.setObjectName("page")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(10)
        layout.addWidget(make_label("Settings", "pageTitle"))
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_pcs_tab(), "PCs && IP Addresses")
        self.tabs.addTab(self._build_courses_tab(), "Courses")
        self.tabs.addTab(self._build_shifts_tab(), "Shift Timings")
        self.tabs.addTab(self._build_backup_tab(), "Backup && Restore")
        self.tabs.addTab(self._build_shared_tab(), "Shared Database")
        self.tabs.addTab(self._build_email_tab(), "Email")
        self.tabs.addTab(self._build_whatsapp_tab(), "WhatsApp")
        self.tabs.addTab(self._build_appearance_tab(), "Appearance")
        self.tabs.addTab(self._build_import_tab(), "Import Candidate Details")
        from ui.staff_tab import StaffTab
        self.staff_tab = StaffTab(db)
        self.tabs.addTab(self.staff_tab, "Staff && Activity")
        layout.addWidget(self.tabs, 1)
        self.refresh()

    def refresh(self):
        if hasattr(self, "staff_tab"):
            self.staff_tab.refresh()
        self._load_pcs()
        self._load_courses()
        self._load_shifts()
        self._load_backup_info()
        self._load_shared()
        self._load_daily()
        self._load_email()
        self._load_whatsapp()
        self._load_appearance()
        self._load_historical()

    # ------------------------------------------------------ shared database tab
    SHARED_STEPS = (
        "One-time setup (free, about 5 minutes):\n"
        "1. Open turso.tech in the browser and sign up free (Sign in with Google is fine).\n"
        "2. Create a database. Pick the location nearest to you (for India: Mumbai).\n"
        "3. Open the database and copy its link (it looks like libsql://name-yourname.turso.io).\n"
        "4. Click 'Create Token' (full access, no expiry) and copy the token.\n"
        "5. Paste both below and click Connect this PC. Do this on every PC, with the same link and token.\n"
        "The first PC that connects uploads its bookings. The other PCs then use the same bookings.")

    def _build_shared_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label("Shared online database (all offices and PCs)", "sectionTitle"))
        intro = make_label(
            "Turn this on so every PC, in any place, shows the same bookings. A booking, edit or cancel "
            "on one PC appears on all the others within a few seconds. Two PCs can never book the same "
            "machine and shift. Needs the internet. Without internet, PCs still show the last saved bookings.",
            "hint")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.shared_status = make_label("", "muted")
        self.shared_status.setWordWrap(True)
        layout.addWidget(self.shared_status)
        steps = make_label(self.SHARED_STEPS, "hint")
        steps.setWordWrap(True)
        steps.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(steps)
        grid = QGridLayout()
        grid.addWidget(make_label("Database link"), 0, 0)
        self.shared_url = QLineEdit()
        self.shared_url.setPlaceholderText("libsql://name-yourname.turso.io")
        grid.addWidget(self.shared_url, 0, 1)
        grid.addWidget(make_label("Token"), 1, 0)
        self.shared_token = QLineEdit()
        self.shared_token.setEchoMode(QLineEdit.Password)
        self.shared_token.setPlaceholderText("Paste the token from Turso")
        grid.addWidget(self.shared_token, 1, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        buttons = QHBoxLayout()
        self.shared_connect = make_button("Connect this PC", primary=True)
        self.shared_connect.clicked.connect(self.connect_shared)
        self.shared_stop = make_button("Stop sharing on this PC", danger=True)
        self.shared_stop.clicked.connect(self.stop_shared)
        buttons.addWidget(self.shared_connect)
        buttons.addWidget(self.shared_stop)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addStretch(1)
        return page

    def _load_shared(self):
        from database import shared
        cfg = shared.load_config()
        on = getattr(self.db, "is_shared", False)
        if on:
            when = self.db.last_sync.strftime("%I:%M:%S %p") if self.db.last_sync else "not yet"
            state = "online" if self.db.online is not False else "OFFLINE (no internet)"
            self.shared_status.setText(f"This PC uses the SHARED online database ({state}).\n"
                                       f"Link: {self.db.url}\nLast update from other PCs: {when}")
        elif cfg:
            self.shared_status.setText("Connected. Close and open the software again to start sharing.")
        else:
            self.shared_status.setText("This PC uses only its own bookings (not shared).")
        if cfg and not self.shared_url.text():
            self.shared_url.setText(cfg["url"])
        self.shared_stop.setEnabled(bool(cfg))

    def connect_shared(self):
        from database import shared
        url, token = self.shared_url.text().strip(), self.shared_token.text().strip()
        if not url:
            QMessageBox.warning(self, "Shared Database", "Please paste the database link first.")
            return
        if "://" in url and not token:
            QMessageBox.warning(self, "Shared Database", "Please paste the token too.")
            return
        if getattr(self.db, "is_shared", False):
            QMessageBox.information(self, "Shared Database", "This PC is already using the shared database.")
            return
        self.shared_connect.setEnabled(False)
        self.shared_connect.setText("Connecting… please wait")

        def done(result, error):
            self.shared_connect.setEnabled(True)
            self.shared_connect.setText("Connect this PC")
            if error is not None:
                QMessageBox.warning(self, "Could Not Connect", str(error))
                return
            _, uploaded = result
            self.shared_token.clear()
            self._load_shared()
            QMessageBox.information(
                self, "Connected",
                ("This PC's bookings, machines, courses and staff logins were uploaded. "
                 if uploaded else
                 "The online database already had bookings, so this PC now uses them. "
                 "(This PC's own earlier bookings stay saved on this PC, not uploaded.) ")
                + "\n\nPlease close the software and open it again to start sharing.")

        run_in_background(lambda: shared.connect_this_pc(self.db, url, token), done)

    def stop_shared(self):
        from database import shared
        if not confirm(self, "Stop Sharing",
                       "This PC will stop using the shared online database and go back to its own "
                       "bookings file. Bookings made on other PCs will not show here any more.\n\nContinue?"):
            return
        shared.remove_config()
        self._load_shared()
        QMessageBox.information(self, "Stop Sharing", "Done. Please close the software and open it again.")

    # ------------------------------------------------------------ whatsapp tab
    def _build_whatsapp_tab(self):
        from services import whatsapp_web
        page, layout = _tab_page()
        layout.addWidget(make_label("WhatsApp Web", "sectionTitle"))
        self.wa_mode_help = make_label(
            "After booking, click Send on WhatsApp: WhatsApp Web opens in your browser with the message "
            "already typed, and you press Enter. Free, no setup. Keep WhatsApp Web signed in in your browser.",
            "hint")
        self.wa_mode_help.setWordWrap(True)
        layout.addWidget(self.wa_mode_help)
        url_row = QHBoxLayout()
        url_row.addWidget(make_label("WhatsApp Web link"))
        self.wa_url = QLineEdit()
        self.wa_url.setPlaceholderText(whatsapp_web.DEFAULT_WEB_URL)
        self.wa_url.setMinimumWidth(240)
        url_row.addWidget(self.wa_url, 1)
        layout.addLayout(url_row)
        cc_row = QHBoxLayout()
        cc_row.addWidget(make_label("Country code"))
        self.wa_country = QLineEdit()
        self.wa_country.setMaxLength(4)
        self.wa_country.setFixedWidth(80)
        cc_row.addWidget(self.wa_country)
        cc_row.addWidget(make_label("(91 for India: used for 10-digit numbers. Numbers typed with + keep "
                                    "their own country code.)", "hint"))
        cc_row.addStretch(1)
        layout.addLayout(cc_row)
        layout.addSpacing(8)
        buttons = QHBoxLayout()
        save = make_button("Save WhatsApp Settings", primary=True)
        save.clicked.connect(self.save_whatsapp)
        self.wa_test_to = QLineEdit()
        self.wa_test_to.setPlaceholderText("Number for a test message (India: 10 digits, others: +971…)")
        self.wa_test_button = make_button("Send Test Message")
        self.wa_test_button.clicked.connect(self.test_whatsapp)
        buttons.addWidget(save)
        buttons.addSpacing(16)
        buttons.addWidget(self.wa_test_to, 1)
        buttons.addWidget(self.wa_test_button)
        layout.addLayout(buttons)
        self.wa_status = make_label("", "hint")
        self.wa_status.setWordWrap(True)
        layout.addWidget(self.wa_status)
        layout.addStretch(1)
        return page

    def _load_whatsapp(self):
        from services import whatsapp_web
        s = whatsapp_service.load_settings(self.db)
        self._wa_saved = s
        self.wa_country.setText(s.country_code)
        self.wa_url.setText(whatsapp_web.get_web_url(self.db))

    def save_whatsapp(self):
        """WhatsApp Web only: the link and the country code."""
        from services import whatsapp_web
        url = whatsapp_web.normalize_web_url(self.wa_url.text())
        if not url:
            QMessageBox.warning(self, "WhatsApp Settings",
                                "• The WhatsApp Web link must be a whatsapp.com address, "
                                "for example https://web.whatsapp.com")
            return
        st = getattr(self, "_wa_saved", None) or whatsapp_service.WhatsAppSettings()
        st.country_code = self.wa_country.text().strip() or "91"
        st.enabled = False  # no automatic Cloud API sending
        try:
            whatsapp_service.save_settings(self.db, st)
            whatsapp_web.set_mode(self.db, whatsapp_web.MODE_WEB)
            whatsapp_web.set_web_url(self.db, url)
        except OSError as exc:
            QMessageBox.critical(self, "WhatsApp Settings", str(exc))
            return
        self.wa_url.setText(url)
        QMessageBox.information(self, "WhatsApp Settings", f"WhatsApp settings saved.\n\nWhatsApp Web: {url}")
        self.data_changed.emit()

    def test_whatsapp(self):
        from PySide6.QtCore import QUrl
        from services import whatsapp_web
        from services.validation import normalize_phone, validate_phone
        to = normalize_phone(self.wa_test_to.text())
        error = validate_phone(to)
        if error:
            QMessageBox.warning(self, "Test WhatsApp", error)
            return
        base = whatsapp_web.normalize_web_url(self.wa_url.text()) or whatsapp_web.DEFAULT_WEB_URL
        from ui import actions
        actions._opener(QUrl(whatsapp_web.chat_url(
            to, "Test message from the VPN Allocation Software. WhatsApp sending works.",
            self.wa_country.text().strip() or "91", whatsapp_web.MODE_WEB, base)))
        self.wa_status.setText(f"✓  WhatsApp Web opened for {to}. Press Enter there to send the test.")


    # --------------------------------------------------------------- email tab
    def _build_email_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label("Gmail", "sectionTitle"))
        hint = make_label(
            "Only your office Gmail ID is needed: no App Password and no server settings. After each "
            "booking, Gmail opens in your browser with the email to the candidate already written "
            "(machine, login, shift, dates). Just click Send. Keep this Gmail signed in in your browser.",
            "hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        self.email_enabled = QCheckBox("Open Gmail automatically after each booking")
        self.email_sender = QLineEdit()
        self.email_sender.setPlaceholderText("yourname@gmail.com")
        self.email_sender_name = QLineEdit()
        self.email_sender_name.setPlaceholderText(config.COMPANY_NAME)
        for widget in (self.email_sender, self.email_sender_name):
            widget.setMinimumWidth(260)
        self.email_test_to = QLineEdit()
        self.email_test_to.setPlaceholderText("Address to send a test email to")

        grid.addWidget(make_label("Your Gmail ID"), 0, 0)
        grid.addWidget(self.email_sender, 0, 1)
        grid.addWidget(make_label("Sender name"), 1, 0)
        grid.addWidget(self.email_sender_name, 1, 1)
        grid.addWidget(self.email_enabled, 2, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        buttons = QHBoxLayout()
        save = make_button("Save Gmail Settings", primary=True)
        save.clicked.connect(self.save_email)
        self.test_email_button = make_button("Test: open Gmail")
        self.test_email_button.clicked.connect(self.test_email)
        buttons.addWidget(save)
        buttons.addSpacing(16)
        buttons.addWidget(self.email_test_to, 1)
        buttons.addWidget(self.test_email_button)
        layout.addLayout(buttons)
        self.email_status_label = make_label("", "hint")
        self.email_status_label.setWordWrap(True)
        layout.addWidget(self.email_status_label)
        layout.addStretch(1)
        return page

    def _load_email(self):
        s = email_service.load_email_settings(self.db)
        self._email_saved = s  # keeps any older hidden values unchanged on save
        self.email_enabled.setChecked(s.enabled or not s.sender)
        self.email_sender.setText(s.sender)
        self.email_sender_name.setText(s.sender_name)
        if not self.email_test_to.text():
            self.email_test_to.setText(s.sender)

    def _email_form_settings(self):
        old = getattr(self, "_email_saved", None) or email_service.EmailSettings()
        return email_service.EmailSettings(
            enabled=self.email_enabled.isChecked(),
            sender=self.email_sender.text().strip(),
            app_password=old.app_password,
            sender_name=self.email_sender_name.text().strip() or config.COMPANY_NAME,
            smtp_host=old.smtp_host or "smtp.gmail.com",
            smtp_port=old.smtp_port or 465,
            send_on_update=old.send_on_update,
        )

    def _gmail_errors(self, settings):
        error = validate_gmail(settings.sender)
        return [error.replace("Gmail ID", "Your Gmail ID")] if error else []

    def save_email(self):
        settings = self._email_form_settings()
        errors = self._gmail_errors(settings)
        if errors:
            QMessageBox.warning(self, "Gmail Settings", "\n".join(f"• {e}" for e in errors))
            return
        try:
            email_service.save_email_settings(self.db, settings)
        except OSError as exc:
            QMessageBox.critical(self, "Gmail Settings", str(exc))
            return
        self._email_saved = settings
        state = "ON" if settings.enabled else "OFF"
        QMessageBox.information(self, "Gmail Settings",
                                f"Gmail settings saved.\n\nGmail ID: {settings.sender}\n"
                                f"Open Gmail automatically after booking: {state}")
        self.data_changed.emit()

    def test_email(self):
        from PySide6.QtCore import QUrl
        settings = self._email_form_settings()
        to_address = self.email_test_to.text().strip()
        errors = self._gmail_errors(settings)
        if validate_gmail(to_address):
            errors.append("Enter a valid address to send the test email to.")
        if errors:
            QMessageBox.warning(self, "Test Gmail", "\n".join(f"• {e}" for e in errors))
            return
        from ui import actions
        actions._opener(QUrl(email_service.gmail_compose_url(
            settings.sender, to_address, f"{config.COMPANY_NAME}: test email",
            "This is a test email from the VPN Allocation Software. Gmail sending works.")))
        self.email_status_label.setText(f"✓  Gmail opened with a test email to {to_address}. Click Send there.")

    # ---------------------------------------------------------- appearance tab
    def _build_appearance_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label("Glass appearance", "sectionTitle"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        tm = theme()
        self.mode_combo = QComboBox()
        from design.theme import MODE_NAMES, ROTATION
        for key in ROTATION + ["light"]:
            self.mode_combo.addItem(MODE_NAMES[key], key)
        self.rotate_check = QCheckBox("Change colour automatically, one after another, every")
        self.rotate_check.setChecked(tm.rotate)
        self.rotate_seconds = QSpinBox()
        self.rotate_seconds.setRange(5, 3600)
        self.rotate_seconds.setSuffix(" seconds")
        self.rotate_seconds.setValue(tm.rotate_seconds)
        self.rotate_check.toggled.connect(self.rotate_seconds.setEnabled)
        self.rotate_seconds.setEnabled(tm.rotate)
        self.cursor_check = QCheckBox("Network cursor effect (brackets lock onto buttons, network trail, data packets on click)")
        self.cursor_check.setChecked(tm.cursor_fx)
        self.accent_combo = QComboBox()
        from design.theme import ACCENT_NAMES
        for key in ACCENTS:
            self.accent_combo.addItem(ACCENT_NAMES.get(key, key.title()), key)
        self.density_combo = QComboBox()
        for key in DENSITY:
            self.density_combo.addItem(key.title(), key)
        self.anim_combo = QComboBox()
        for key in ANIMATION:
            self.anim_combo.addItem({"off": "Off", "subtle": "Subtle", "full": "Full"}[key], key)
        for combo, value in ((self.mode_combo, tm.mode), (self.accent_combo, tm.accent),
                             (self.density_combo, tm.density), (self.anim_combo, tm.animation)):
            combo.setCurrentIndex(max(combo.findData(value), 0))
            combo.setMinimumWidth(240)
        for row, (label, combo) in enumerate([("Colour", self.mode_combo), ("Accent colour", self.accent_combo),
                                              ("Density", self.density_combo),
                                              ("Animations", self.anim_combo)]):
            grid.addWidget(make_label(label), row, 0)
            grid.addWidget(combo, row, 1)
        rot = QHBoxLayout()
        rot.addWidget(self.rotate_check)
        rot.addWidget(self.rotate_seconds)
        rot.addStretch(1)
        grid.addLayout(rot, 4, 0, 1, 3)
        grid.addWidget(self.cursor_check, 5, 0, 1, 3)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)
        apply = make_button("Apply Appearance", primary=True)
        apply.clicked.connect(self.apply_selected_theme)
        row = QHBoxLayout()
        row.addWidget(apply)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(make_label(
            "Changes apply to the whole application immediately. Order of the automatic change: Lavender → "
            "Aurora → Royal Gold → Ocean → Emerald Night → Rose Quartz. Tip: the sun button in the title bar "
            "jumps to the next colour at once. Keep Accent colour on Lavender so each colour set shows its own "
            "highlight colour.", "hint"))
        layout.addStretch(1)
        return page

    def apply_selected_theme(self):
        tm = theme()
        tm.configure(self.mode_combo.currentData(), self.accent_combo.currentData(),
                     self.density_combo.currentData(), self.anim_combo.currentData(), emit=False)
        tm.rotate = self.rotate_check.isChecked()
        tm.rotate_seconds = self.rotate_seconds.value()
        tm.cursor_fx = self.cursor_check.isChecked()
        tm.save(self.settings)
        apply_theme(QApplication.instance(), None, config.get_data_dir() / "ui")
        self.data_changed.emit()  # main window restarts the colour timer

    def _load_appearance(self):
        tm = theme()
        self.mode_combo.setCurrentIndex(max(self.mode_combo.findData(tm.mode), 0))
        self.rotate_check.setChecked(tm.rotate)
        self.rotate_seconds.setValue(tm.rotate_seconds)
        self.cursor_check.setChecked(tm.cursor_fx)

    # ---------------------------------------------------------------- PCs tab
    def _build_pcs_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label(
            "Add a PC when a new IP address is provided (for example, the fifth Foundation PC). "
            "Deactivated PCs are hidden from the PC screen; their allocation history is kept.",
            "muted"))

        add_row = QHBoxLayout()
        self.add_category_combo = QComboBox()
        for cat in self.service.list_categories():
            self.add_category_combo.addItem(cat.name, cat.id)
        self.add_ip_edit = QLineEdit()
        self.add_ip_edit.setPlaceholderText("e.g. 172.25.254.5")
        add_button = make_button("Add PC", primary=True)
        add_button.clicked.connect(self.add_pc)
        add_row.addWidget(make_label("Category"))
        add_row.addWidget(self.add_category_combo)
        add_row.addWidget(make_label("IP Address"))
        add_row.addWidget(self.add_ip_edit)
        add_row.addWidget(add_button)
        add_row.addStretch(1)
        layout.addLayout(add_row)

        self.pc_table = make_table(["Category", "PC", "IP Address", "Username", "Password", "Status"])
        self.pc_table.itemSelectionChanged.connect(self._update_pc_button)
        layout.addWidget(self.pc_table, 1)

        row = QHBoxLayout()
        row.addWidget(make_label(
            "The username and password are sent to the candidate with the booking confirmation.", "hint"))
        row.addStretch(1)
        self.repair_button = make_button("Under Repair…")
        self.repair_button.setToolTip("Mark a machine under repair for some dates so nobody books it")
        self.repair_button.clicked.connect(self.edit_repairs)
        row.addWidget(self.repair_button)
        self.login_button = make_button("Set Login…")
        self.login_button.setEnabled(False)
        self.login_button.clicked.connect(self.edit_login)
        row.addWidget(self.login_button)
        self.toggle_pc_button = make_button("Deactivate PC")
        self.toggle_pc_button.setEnabled(False)
        self.toggle_pc_button.clicked.connect(self.toggle_pc)
        row.addWidget(self.toggle_pc_button)
        layout.addLayout(row)
        return page

    def _load_pcs(self):
        categories = {c.id: c.name for c in self.service.list_categories()}
        pcs = self.service.list_pcs(include_inactive=True)
        self.pc_table.setRowCount(len(pcs))
        for r, pc in enumerate(pcs):
            self.pc_table.setItem(r, 0, table_item(categories.get(pc.category_id, ""), pc.id))
            self.pc_table.setItem(r, 1, table_item(pc.label))
            self.pc_table.setItem(r, 2, table_item(pc.ip_address))
            self.pc_table.setItem(r, 3, table_item(pc.username or "—"))
            self.pc_table.setItem(r, 4, table_item("••••••" if pc.password_stored else "Not set"))
            self.pc_table.setItem(r, 5, table_item("Active" if pc.is_active else "Deactivated"))
        self.pc_table.resizeColumnsToContents()
        self._update_pc_button()

    def _selected_pc(self):
        rows = self.pc_table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.service.get_pc(self.pc_table.item(rows[0].row(), 0).data(Qt.UserRole))

    def _update_pc_button(self):
        pc = self._selected_pc()
        self.toggle_pc_button.setEnabled(pc is not None)
        self.login_button.setEnabled(pc is not None)
        self.toggle_pc_button.setText("Reactivate PC" if pc and not pc.is_active else "Deactivate PC")

    def add_pc(self):
        category_id = self.add_category_combo.currentData()
        ip = self.add_ip_edit.text()
        if not confirm(self, "Add PC",
                       f"Add {ip.strip()} to {self.add_category_combo.currentText()}?"):
            return
        try:
            self.settings.add_pc(category_id, ip)
        except SettingsError as exc:
            QMessageBox.warning(self, "Cannot Add PC", str(exc))
            return
        self.add_ip_edit.clear()
        self._load_pcs()
        self.data_changed.emit()

    def edit_login(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
        pc = self._selected_pc()
        if pc is None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Login for {pc.label} · {pc.ip_address}")
        form = QFormLayout(dlg)
        form.setContentsMargins(20, 18, 20, 18)
        form.setSpacing(10)
        user = QLineEdit(pc.username)
        user.setMaxLength(64)
        pwd = QLineEdit(pc.password)
        pwd.setMaxLength(128)
        pwd.setEchoMode(QLineEdit.Password)
        show = QCheckBox("Show password")
        show.toggled.connect(lambda on: pwd.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        form.addRow("Username", user)
        form.addRow("Password", pwd)
        form.addRow("", show)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        user.setMinimumWidth(320)
        if not dlg.exec():
            return
        try:
            self.settings.set_pc_credentials(pc.id, user.text(), pwd.text())
        except (SettingsError, OSError) as exc:
            QMessageBox.warning(self, "Cannot Save Login", str(exc))
            return
        self._load_pcs()

    def edit_repairs(self):
        from ui.repair_dialog import RepairDialog
        pc = self._selected_pc()
        dlg = RepairDialog(self.db, self.service, pc.id if pc else None, self)
        dlg.exec()
        if dlg.changed:
            self.data_changed.emit()

    def toggle_pc(self):
        pc = self._selected_pc()
        if pc is None:
            return
        if pc.is_active:
            open_count = self.service.count_open_allocations(pc.id)
            warning = (f"\n\nThis PC has {open_count} current or upcoming allocation(s). "
                       "They stay in history but the PC will no longer appear on the PC screen."
                       if open_count else "")
            if not confirm(self, "Deactivate PC", f"Deactivate {pc.ip_address} ({pc.label})?{warning}"):
                return
        elif not confirm(self, "Reactivate PC", f"Reactivate {pc.ip_address} ({pc.label})?"):
            return
        self.settings.set_pc_active(pc.id, not pc.is_active)
        self._load_pcs()
        self.data_changed.emit()

    # ------------------------------------------------------------- courses tab
    def _build_courses_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label(
            "Manage courses offered in each category. Courses must be configured here before "
            "they can be selected on the allocation form.", "muted"))

        add_row = QHBoxLayout()
        self.course_category_combo = QComboBox()
        self.course_filter_combo = QComboBox()
        self.course_filter_combo.addItem("All Categories", None)
        for cat in self.service.list_categories():
            self.course_category_combo.addItem(cat.name, cat.id)
            self.course_filter_combo.addItem(cat.name, cat.id)
        self.course_filter_combo.currentIndexChanged.connect(self._load_courses)

        self.add_course_edit = QLineEdit()
        self.add_course_edit.setPlaceholderText("e.g. DO380")
        add_button = make_button("Add Course", primary=True)
        add_button.clicked.connect(self.add_course)
        add_row.addWidget(make_label("Category"))
        add_row.addWidget(self.course_category_combo)
        add_row.addWidget(make_label("Course Name"))
        add_row.addWidget(self.add_course_edit)
        add_row.addWidget(add_button)
        add_row.addStretch(1)
        add_row.addWidget(make_label("Filter"))
        add_row.addWidget(self.course_filter_combo)
        layout.addLayout(add_row)

        self.course_table = make_table(["Category", "Course Name", "Sort Order"])
        self.course_table.itemSelectionChanged.connect(self._update_course_button)
        layout.addWidget(self.course_table, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        self.remove_course_button = make_button("Remove Course", danger=True)
        self.remove_course_button.setEnabled(False)
        self.remove_course_button.clicked.connect(self.remove_course)
        row.addWidget(self.remove_course_button)
        layout.addLayout(row)
        return page

    def _load_courses(self):
        cat_id = self.course_filter_combo.currentData()
        courses = self.settings.list_courses(cat_id)
        self.course_table.setRowCount(len(courses))
        for r, c in enumerate(courses):
            self.course_table.setItem(r, 0, table_item(c["category_name"], (c["category_id"], c["name"])))
            self.course_table.setItem(r, 1, table_item(c["name"]))
            self.course_table.setItem(r, 2, table_item(c["sort_order"]))
        self.course_table.resizeColumnsToContents()
        self._update_course_button()

    def _selected_course(self):
        rows = self.course_table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.course_table.item(rows[0].row(), 0).data(Qt.UserRole)

    def _update_course_button(self):
        course_data = self._selected_course()
        self.remove_course_button.setEnabled(course_data is not None)

    def add_course(self):
        cat_id = self.course_category_combo.currentData()
        name = self.add_course_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Course Name Required", "Please enter a course name.")
            return
        cat_name = self.course_category_combo.currentText()
        if not confirm(self, "Add Course", f"Add course '{name}' to {cat_name}?"):
            return
        try:
            self.settings.add_course(cat_id, name)
        except SettingsError as exc:
            QMessageBox.warning(self, "Cannot Add Course", str(exc))
            return
        self.add_course_edit.clear()
        self._load_courses()
        self.data_changed.emit()

    def remove_course(self):
        course_data = self._selected_course()
        if not course_data:
            return
        cat_id, name = course_data
        if not confirm(self, "Remove Course", f"Remove course '{name}'?\n\n(Courses in active use cannot be removed.)"):
            return
        try:
            self.settings.delete_course(cat_id, name)
        except SettingsError as exc:
            QMessageBox.warning(self, "Cannot Remove Course", str(exc))
            return
        self._load_courses()
        self.data_changed.emit()

    # -------------------------------------------------------------- shifts tab
    def _build_shifts_tab(self):

        page, layout = _tab_page()
        layout.addWidget(make_label(
            "Changes apply to new allocations. Saved allocations keep the timing they were "
            "created with. An end time earlier than the start time means the shift ends the next day.",
            "muted"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.addWidget(make_label("Shift", "sectionTitle"), 0, 0)
        grid.addWidget(make_label("Start", "sectionTitle"), 0, 1)
        grid.addWidget(make_label("End", "sectionTitle"), 0, 2)
        self.shift_edits = {}
        for row, shift in enumerate(self.service.list_shifts(), start=1):
            start, end = QTimeEdit(), QTimeEdit()
            for edit in (start, end):
                edit.setDisplayFormat("hh:mm AP")
            note = make_label("", "hint")
            start.timeChanged.connect(lambda _=None, n=shift.shift_number: self._update_shift_note(n))
            end.timeChanged.connect(lambda _=None, n=shift.shift_number: self._update_shift_note(n))
            grid.addWidget(make_label(f"Shift {shift.shift_number}"), row, 0)
            grid.addWidget(start, row, 1)
            grid.addWidget(end, row, 2)
            grid.addWidget(note, row, 3)
            self.shift_edits[shift.shift_number] = (start, end, note)
        grid.setColumnStretch(4, 1)
        layout.addLayout(grid)
        buttons = QHBoxLayout()
        save = make_button("Save Shift Timings", primary=True)
        save.clicked.connect(self.save_shifts)
        reset = make_button("Discard Changes")
        reset.clicked.connect(self._load_shifts)
        buttons.addWidget(reset)
        buttons.addWidget(save)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addStretch(1)
        return page

    def _load_shifts(self):
        for shift in self.service.list_shifts():
            start, end, _ = self.shift_edits[shift.shift_number]
            start.setTime(QTime.fromString(shift.start_time, "HH:mm"))
            end.setTime(QTime.fromString(shift.end_time, "HH:mm"))
            self._update_shift_note(shift.shift_number)

    def _shift_values(self, number):
        start, end, _ = self.shift_edits[number]
        return start.time().toString("HH:mm"), end.time().toString("HH:mm")

    def _update_shift_note(self, number):
        start, end = self._shift_values(number)
        note = self.shift_edits[number][2]
        note.setText("Ends the next day" if start != end and date_utils.ends_next_day(start, end) else "")

    def save_shifts(self):
        timings = {n: self._shift_values(n) for n in self.shift_edits}
        summary = "\n".join(
            date_utils.shift_label(n, s, e) for n, (s, e) in timings.items() if s != e)
        if not confirm(self, "Save Shift Timings", f"Save these shift timings?\n\n{summary}"):
            return
        try:
            self.settings.update_shifts(timings)
        except SettingsError as exc:
            QMessageBox.warning(self, "Invalid Shift Timings", str(exc))
            return
        QMessageBox.information(self, "Saved", "Shift timings saved.")
        self.data_changed.emit()

    # -------------------------------------------------------------- backup tab
    def _build_backup_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label("Database location", "sectionTitle"))
        db_row = QHBoxLayout()
        self.db_path_edit = QLineEdit(str(self.db.path))
        self.db_path_edit.setReadOnly(True)
        open_folder = make_button("Open Folder")
        open_folder.clicked.connect(lambda: os.startfile(str(Path(self.db.path).parent)))
        db_row.addWidget(self.db_path_edit, 1)
        db_row.addWidget(open_folder)
        layout.addLayout(db_row)
        layout.addWidget(make_label(
            "The database is stored separately from the program, so updating or replacing the "
            "EXE does not delete your data.", "hint"))
        layout.addSpacing(10)

        layout.addWidget(make_label("Backup folder", "sectionTitle"))
        folder_row = QHBoxLayout()
        self.backup_folder_edit = QLineEdit()
        self.backup_folder_edit.setReadOnly(True)
        browse = make_button("Change Folder…")
        browse.clicked.connect(self.choose_backup_folder)
        folder_row.addWidget(self.backup_folder_edit, 1)
        folder_row.addWidget(browse)
        layout.addLayout(folder_row)
        self.last_backup_label = make_label("", "muted")
        layout.addWidget(self.last_backup_label)

        buttons = QHBoxLayout()
        backup = make_button("Back Up Now", primary=True)
        backup.clicked.connect(self.backup_now)
        restore = make_button("Restore from Backup…", danger=True)
        restore.clicked.connect(self.restore)
        buttons.addWidget(backup)
        buttons.addWidget(restore)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addWidget(make_label(
            "Before restoring, a safety copy of the current database is saved in the "
            "'safety_copies' folder next to the database.", "hint"))
        layout.addSpacing(12)

        layout.addWidget(make_label("Automatic backup", "sectionTitle"))
        auto_row = QHBoxLayout()
        self.auto_backup_check = QCheckBox("Back up automatically on close and once a day")
        auto_row.addWidget(self.auto_backup_check)
        auto_row.addStretch(1)
        auto_row.addWidget(make_label("Keep the newest"))
        self.auto_keep = QSpinBox()
        self.auto_keep.setRange(1, 365)
        self.auto_keep.setSuffix("  backups")
        auto_row.addWidget(self.auto_keep)
        save_auto = make_button("Save")
        save_auto.clicked.connect(self.save_auto_backup)
        auto_row.addWidget(save_auto)
        layout.addLayout(auto_row)
        self.auto_info = make_label("", "hint")
        self.auto_info.setWordWrap(True)
        layout.addWidget(self.auto_info)
        layout.addWidget(make_label(
            "Tip: install Google Drive for desktop and choose a folder inside \"My Drive\" with Change Folder… "
            "above. Automatic backups then go to Google Drive too, so data survives even if this PC fails.",
            "hint"))
        layout.addSpacing(12)

        # ---- daily bookings file (Google Drive)
        layout.addWidget(make_label("Daily bookings file (Google Drive)", "sectionTitle"))
        daily_hint = make_label(
            "Every day one Excel file, \"Bookings yyyy-mm-dd.xlsx\", with ONLY the people booked that day "
            "(not the old bookings again). It updates every hour, after each booking and when the software "
            "closes. Choose a folder inside Google Drive (\"My Drive\") and Google uploads it by itself.", "hint")
        daily_hint.setWordWrap(True)
        layout.addWidget(daily_hint)
        daily_row = QHBoxLayout()
        self.daily_check = QCheckBox("Make the daily file")
        self.daily_folder_edit = QLineEdit()
        self.daily_folder_edit.setReadOnly(True)
        self.daily_folder_edit.setPlaceholderText("No folder chosen yet")
        daily_browse = make_button("Choose Folder…")
        daily_browse.clicked.connect(self.choose_daily_folder)
        daily_now = make_button("Update Now", primary=True)
        daily_now.clicked.connect(self.daily_export_now)
        self.daily_check.toggled.connect(self._save_daily_enabled)
        daily_row.addWidget(self.daily_check)
        daily_row.addWidget(self.daily_folder_edit, 1)
        daily_row.addWidget(daily_browse)
        daily_row.addWidget(daily_now)
        layout.addLayout(daily_row)
        self.daily_info = make_label("", "hint")
        self.daily_info.setWordWrap(True)
        layout.addWidget(self.daily_info)
        layout.addStretch(1)
        return page

    def _load_daily(self):
        from services import daily_export_service as d
        enabled, folder, last_run = d.settings(self.db)
        self.daily_check.blockSignals(True)
        self.daily_check.setChecked(enabled)
        self.daily_check.blockSignals(False)
        self.daily_folder_edit.setText(folder)
        self.daily_info.setText(f"Last update: {last_run}" if last_run else
                                "Not updated yet. Choose a folder inside Google Drive, then click Update Now.")

    def _save_daily_enabled(self, on):
        from services import daily_export_service as d
        d.set_folder(self.db, self.daily_folder_edit.text(), on)

    def choose_daily_folder(self):
        from services import daily_export_service as d
        start = self.daily_folder_edit.text() or (r"G:\My Drive" if Path(r"G:\My Drive").exists() else "")
        folder = QFileDialog.getExistingDirectory(self, "Choose the Google Drive folder", start)
        if folder:
            d.set_folder(self.db, folder, self.daily_check.isChecked())
            self._load_daily()

    def daily_export_now(self):
        from services import daily_export_service as d
        if not self.daily_folder_edit.text():
            QMessageBox.information(self, "Daily Bookings File", "Choose the Google Drive folder first.")
            return
        if not self.daily_check.isChecked():
            self.daily_check.setChecked(True)
        try:
            written = d.run(self.db)  # missed days + today
        except Exception as exc:
            QMessageBox.warning(self, "Daily Bookings File", f"Could not write the file:\n{exc}")
            return
        self._load_daily()
        names = {p.name for p in written}
        QMessageBox.information(
            self, "Daily Bookings File",
            ("Updated:\n" + "\n".join(sorted(names))) if names else "Nobody has been booked today yet, "
            "so there is no file for today.")

    def save_auto_backup(self):
        from services import backup_service
        self.settings.set(backup_service.AUTO_ENABLED_KEY, "1" if self.auto_backup_check.isChecked() else "0")
        self.settings.set(backup_service.AUTO_KEEP_KEY, str(self.auto_keep.value()))
        self._load_backup_info()
        QMessageBox.information(self, "Automatic Backup", "Automatic backup settings saved.")

    def _load_backup_info(self):
        self.db_path_edit.setText(str(self.db.path))
        self.backup_folder_edit.setText(self.settings.get_backup_folder())
        last = self.settings.get(LAST_BACKUP_KEY)
        self.last_backup_label.setText(f"Last backup: {last}" if last else "No backup made yet.")
        from services import backup_service
        enabled, keep, last_auto = backup_service.auto_backup_settings(self.db)
        self.auto_backup_check.setChecked(enabled)
        self.auto_keep.setValue(keep)
        self.auto_info.setText(
            f"Automatic backups are saved in: {backup_service.auto_backup_folder(self.db)}\n"
            + (f"Last automatic backup: {last_auto}" if last_auto else "No automatic backup yet."))

    def choose_backup_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose Backup Folder", self.backup_folder_edit.text())
        if folder:
            self.settings.set(BACKUP_FOLDER_KEY, folder)
            self._load_backup_info()

    def backup_now(self):
        try:
            path = backup_database(self.db, self.backup_folder_edit.text())
        except Exception as exc:
            QMessageBox.critical(self, "Backup Failed", str(exc))
            return
        self.settings.set(LAST_BACKUP_KEY, f"{date_utils.now_timestamp()}  →  {path}")
        self._load_backup_info()
        QMessageBox.information(self, "Backup Complete", f"Database backed up to:\n{path}")

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Backup to Restore", self.backup_folder_edit.text(),
            "Database backup (*.db);;All files (*)")
        if not path:
            return
        if not confirm(self, "Restore Backup",
                       f"Replace ALL current data with this backup?\n\n{path}\n\n"
                       "A safety copy of the current database will be saved first."):
            return
        try:
            safety = restore_database(self.db, path)
        except BackupError as exc:
            QMessageBox.warning(self, "Restore Failed", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))
            return
        QMessageBox.information(
            self, "Restore Complete",
            f"Backup restored successfully.\n\nSafety copy of previous data:\n{safety}\n\n"
            "Please check your Gmail ID in Settings → Email.")
        self.refresh()
        self.data_changed.emit()

    # -------------------------------------------------------------- import tab
    def _build_import_tab(self):
        page, layout = _tab_page()
        layout.addWidget(make_label(
            "Import the 'Candidate Details' worksheet from the existing Excel workbook for review. "
            "Imported rows are kept exactly as found and are NOT turned into allocations. "
            "Rows with missing details are flagged.", "muted"))
        row = QHBoxLayout()
        import_button = make_button("Import from Excel…", primary=True)
        import_button.clicked.connect(self.import_excel)
        self.incomplete_only = QCheckBox("Show incomplete records only")
        self.incomplete_only.toggled.connect(self._load_historical)
        self.historical_search = QLineEdit()
        self.historical_search.setPlaceholderText("Search name, phone or course")
        self.historical_search.setClearButtonEnabled(True)
        self.historical_search.textChanged.connect(self._load_historical)
        self.historical_count = make_label("", "muted")
        row.addWidget(import_button)
        row.addWidget(self.historical_search, 1)
        row.addWidget(self.incomplete_only)
        row.addWidget(self.historical_count)
        layout.addLayout(row)
        self.historical_table = make_table([
            "Source File", "Row", "Foundation Name", "Course", "Timing", "Starting Date",
            "Exam / Ending Date", "Phone number", "Gmail ID", "Missing Fields",
        ])
        self.historical_table.setSortingEnabled(True)
        layout.addWidget(self.historical_table, 1)
        return page

    def _load_historical(self):
        records = list_historical_records(
            self.db, self.incomplete_only.isChecked(), self.historical_search.text())
        self.historical_table.setSortingEnabled(False)
        self.historical_table.setRowCount(len(records))
        for r, rec in enumerate(records):
            values = [rec["source_file"], rec["source_row"], rec["foundation_name"], rec["course"],
                      rec["timing"], rec["starting_date_raw"], rec["ending_date_raw"],
                      rec["phone"], rec["gmail"], rec["missing_fields"]]
            for c, v in enumerate(values):
                self.historical_table.setItem(r, c, table_item(v))
        self.historical_table.setSortingEnabled(True)
        self.historical_table.resizeColumnsToContents()
        self.historical_count.setText(f"{len(records)} record(s)")

    def import_excel(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Excel Workbook", "", "Excel Workbook (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            from services.import_export_service import read_candidate_details
            sheet_name, header_row, mapping, records = read_candidate_details(path)
        except PermissionError:
            QMessageBox.warning(self, "Import Failed",
                                "The workbook could not be opened. If it is open in Excel, close it and try again.")
            return
        except Exception as exc:
            QMessageBox.warning(self, "Import Preview Failed", str(exc))
            return

        total = len(records)
        incomplete = sum(1 for r in records if r.get("missing_fields"))
        col_list = "\n".join(f"  • {name} (col {col+1})" for name, col in mapping.items())
        preview_text = (
            f"Workbook: {Path(path).name}\n"
            f"Worksheet: '{sheet_name}' (Header row: {header_row})\n\n"
            f"Columns detected:\n{col_list}\n\n"
            f"Total candidate rows found: {total}\n"
            f"Rows with missing fields: {incomplete}\n\n"
            "Do you want to proceed with importing these records into history?"
        )
        if not confirm(self, "Confirm Historical Import", preview_text):
            return

        try:
            result = import_candidate_details(self.db, path)
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))
            return

        columns = "\n".join(f"  {name}: column {col}" for name, col in result.columns_found.items())
        QMessageBox.information(
            self, "Import Complete",
            f"Worksheet: {result.sheet_name} (header on row {result.header_row})\n"
            f"Columns found:\n{columns}\n\n"
            f"Rows read: {result.total_rows}\n"
            f"New records imported: {result.inserted}\n"
            f"Already imported (skipped): {result.duplicates}\n"
            f"Imported records with missing details: {result.incomplete}")
        self._load_historical()

