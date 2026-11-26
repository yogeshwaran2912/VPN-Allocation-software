"""Settings → Staff & Activity: staff accounts (Admin / Front desk) and the
activity log (who booked, changed, cancelled or deleted what, and when)."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox,
    QVBoxLayout, QWidget,
)

from services import activity_service, session, user_service
from services.session import ROLE_ADMIN, ROLE_STAFF
from ui.widgets import confirm, make_button, make_label, make_table, table_item


class AddUserDialog(QDialog):
    def __init__(self, first=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add the first Admin account" if first else "Add staff account")
        form = QFormLayout(self)
        form.setContentsMargins(20, 18, 20, 18)
        form.setSpacing(10)
        if first:
            note = make_label("This turns on login. From now on everyone signs in with their own "
                              "username and password. Keep the Admin password safe.", "hint")
            note.setWordWrap(True)
            form.addRow(note)
        self.full_name = QLineEdit()
        self.full_name.setPlaceholderText("e.g. Priya Sharma")
        self.username = QLineEdit()
        self.username.setPlaceholderText("e.g. priya (no spaces)")
        self.role = QComboBox()
        self.role.addItem("Admin: can do everything", ROLE_ADMIN)
        if not first:
            self.role.addItem("Front desk: bookings only (no Settings, no permanent delete)", ROLE_STAFF)
            self.role.setCurrentIndex(1)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(f"At least {user_service.MIN_PASSWORD} characters")
        self.password2 = QLineEdit()
        self.password2.setEchoMode(QLineEdit.Password)
        for label, w in (("Full name", self.full_name), ("Username", self.username), ("Role", self.role),
                         ("Password", self.password), ("Repeat password", self.password2)):
            w.setMinimumWidth(320)
            form.addRow(label, w)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _check(self):
        if self.password.text() != self.password2.text():
            QMessageBox.warning(self, "Passwords differ", "The two passwords are not the same.")
            return
        self.accept()


class StaffTab(QWidget):
    users_changed = Signal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        lay.addWidget(make_label("Staff accounts", "sectionTitle"))
        self.login_state = make_label("", "muted")
        self.login_state.setWordWrap(True)
        lay.addWidget(self.login_state)
        self.users = make_table(["Full name", "Username", "Role", "Status", "Last sign-in"])
        self.users.setMaximumHeight(210)
        self.users.itemSelectionChanged.connect(self._update_buttons)
        lay.addWidget(self.users)
        row = QHBoxLayout()
        self.add_button = make_button("Add Account…", primary=True)
        self.add_button.clicked.connect(self.add_user)
        self.reset_button = make_button("Reset Password…")
        self.reset_button.clicked.connect(self.reset_password)
        self.toggle_button = make_button("Disable")
        self.toggle_button.clicked.connect(self.toggle_user)
        row.addWidget(self.add_button)
        row.addWidget(self.reset_button)
        row.addWidget(self.toggle_button)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addSpacing(10)

        head = QHBoxLayout()
        head.addWidget(make_label("Activity log", "sectionTitle"))
        head.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by staff name, action, candidate or #booking")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(340)
        self.search.textChanged.connect(self._load_activity)
        head.addWidget(self.search)
        lay.addLayout(head)
        self.activity = make_table(["When", "Who", "Action", "Booking", "Details"])
        lay.addWidget(self.activity, 1)
        self.refresh()

    # ------------------------------------------------------------- loading
    def refresh(self):
        self._load_users()
        self._load_activity()

    def _load_users(self):
        users = user_service.list_users(self.db)
        if users:
            self.login_state.setText("Login is ON. Everyone signs in at start-up. Front-desk accounts cannot "
                                     "open Settings or delete bookings permanently.")
        else:
            self.login_state.setText("Login is OFF: anyone who opens the software can use everything. "
                                     "Add the first Admin account to turn login on.")
        self.add_button.setText("Add Account…" if users else "Add First Admin…")
        self.users.setRowCount(len(users))
        for r, u in enumerate(users):
            for c, v in enumerate((u.full_name, u.username, u.role_label,
                                   "Active" if u.is_active else "Disabled", u.last_login or "Never")):
                self.users.setItem(r, c, table_item(v, u.id if c == 0 else None))
        self.users.resizeColumnsToContents()
        self._update_buttons()

    def _load_activity(self):
        items = activity_service.list_activity(self.db, self.search.text())
        self.activity.setRowCount(len(items))
        for r, x in enumerate(items):
            for c, v in enumerate((x.at[:16], x.username, x.action,
                                   f"#{x.allocation_id}" if x.allocation_id else "", x.details)):
                self.activity.setItem(r, c, table_item(v))
        self.activity.resizeColumnsToContents()

    def _selected(self):
        rows = self.users.selectionModel().selectedRows()
        if not rows:
            return None
        uid = self.users.item(rows[0].row(), 0).data(Qt.UserRole)
        return next((u for u in user_service.list_users(self.db) if u.id == uid), None)

    def _update_buttons(self):
        u = self._selected()
        self.reset_button.setEnabled(u is not None)
        self.toggle_button.setEnabled(u is not None)
        self.toggle_button.setText("Enable" if u is not None and not u.is_active else "Disable")

    # ------------------------------------------------------------- actions
    def add_user(self):
        first = not user_service.has_users(self.db)
        dlg = AddUserDialog(first, self)
        if not dlg.exec():
            return
        try:
            user_service.create_user(self.db, dlg.username.text(), dlg.full_name.text(),
                                     dlg.role.currentData(), dlg.password.text())
        except user_service.UserError as exc:
            QMessageBox.warning(self, "Cannot Add Account", str(exc))
            return
        if first:
            user = user_service.authenticate(self.db, dlg.username.text(), dlg.password.text())
            session.set_user(user)
            QMessageBox.information(self, "Login turned on",
                                    "Done. You are now signed in as the Admin. From the next start, "
                                    "everyone signs in with their own account.")
        self.refresh()
        self.users_changed.emit()

    def reset_password(self):
        u = self._selected()
        if u is None:
            return
        pwd, ok = QInputDialog.getText(self, "Reset Password", f"New password for {u.full_name} ({u.username}):",
                                       QLineEdit.Password)
        if not ok:
            return
        try:
            user_service.reset_password(self.db, u.id, pwd)
        except user_service.UserError as exc:
            QMessageBox.warning(self, "Cannot Reset", str(exc))
            return
        QMessageBox.information(self, "Password Reset", f"{u.full_name} can now sign in with the new password.")
        self._load_activity()

    def toggle_user(self):
        u = self._selected()
        if u is None:
            return
        if u.is_active and not confirm(self, "Disable Account", f"Disable {u.full_name} ({u.username})? "
                                       "They will not be able to sign in."):
            return
        try:
            user_service.set_active(self.db, u.id, not u.is_active)
        except user_service.UserError as exc:
            QMessageBox.warning(self, "Not Allowed", str(exc))
            return
        self.refresh()
        self.users_changed.emit()
