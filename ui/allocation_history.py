"""Allocation history: search, filter, view details, edit and cancel allocations."""
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QInputDialog, QLineEdit,
    QMessageBox, QVBoxLayout, QWidget,
)

from database.models import STATUS_ACTIVE, STATUS_CANCELLED, STATUS_COMPLETED
from services import date_utils, email_service, session
from services.settings_service import THEME_KEY, SettingsService
from services.validation import ValidationError
from ui.allocation_form import AllocationForm
from ui.background import get_dispatcher
from ui.styles import DEFAULT_THEME, theme_colors
from ui.widgets import (
    confirm, date_item, from_qdate, make_button, make_date_edit, make_label, make_table,
    show_errors, table_item,
)

COLUMNS = [
    "ID", "Category", "PC", "IP Address", "Candidate Name", "Course", "Shift",
    "Starting Date", "Exam / Ending Date", "Phone Number", "Gmail ID", "Status", "Email",
]


class AllocationDetailsDialog(QDialog):
    """Everything about one booked person, read-only, in lavender glass cards.
    Scroll down for the PC-day tracker (one PC per day, X = day completed).
    Changes are made only through the Edit Allocation button."""
    EDIT = 2  # exec() result when Edit Allocation was clicked

    def __init__(self, allocation, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QApplication, QScrollArea
        from components.widgets import (
            AuroraBackground, AuroraButton, DayTrackerCard, DetailGrid, PremiumCard, StatusBadge, Text,
        )
        a = allocation
        fmt = date_utils.format_display_date
        today = date.today()
        cancelled = a.status == STATUS_CANCELLED
        self.setWindowTitle(f"Booking #{a.id}  ·  {a.candidate_name}")
        self.setModal(True)
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        w = min(980, avail.width() - 40) if avail else 980
        h = min(760, avail.height() - 60) if avail else 720
        self.resize(w, h)
        self.setMinimumSize(min(560, w), min(420, h))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        bg = AuroraBackground()
        outer.addWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        # ---- header: name, phone, status
        head = QHBoxLayout()
        names = QVBoxLayout()
        names.setSpacing(2)
        names.addWidget(Text(a.candidate_name, "title"))
        names.addWidget(Text(f"Booking #{a.id}  ·  {a.phone}  ·  {a.gmail}", "small", "muted"))
        head.addLayout(names, 1)
        status = a.display_status()
        upcoming = not cancelled and a.starting_date > today
        tone = "muted" if cancelled else ("info" if upcoming else
                                          "success" if status == STATUS_ACTIVE else "accent")
        self.status_badge = StatusBadge("Upcoming" if upcoming else status, tone)
        head.addWidget(self.status_badge, 0, Qt.AlignTop)
        root.addLayout(head)

        inner = QWidget()
        inner.setObjectName("scrollContent")
        body = QVBoxLayout(inner)
        body.setContentsMargins(4, 4, 12, 4)
        body.setSpacing(16)

        def card(title, items, columns=3):
            c = PremiumCard(padding=18)
            c.body.addWidget(Text(title, "section"))
            grid = DetailGrid(columns=columns)
            grid.set_items(items)
            c.body.addWidget(grid)
            body.addWidget(c)
            return grid

        left = a.days_left(today) if not cancelled else 0
        self.details = {}
        self.details["person"] = card("Candidate", [
            ("Name", a.candidate_name), ("Phone number", a.phone), ("Gmail ID", a.gmail),
            ("Course", a.course), ("Category", a.category_name), ("Booked by", a.created_by or "—"),
        ])
        username = getattr(a, "pc_username", "") or "Not set"
        password = getattr(a, "pc_password", "") or ""
        self.details["machine"] = card("Machine", [
            ("Allocated system", f"{a.pc_label}  ·  {a.ip_address}", "accent"),
            ("Username", username), ("Password", "••••••" if password else "Not set"),
        ])
        if password:
            pw_label = self.details["machine"].values["Password"]
            show = AuroraButton("Show password", "ghost", icon="lock")
            show.clicked.connect(lambda: (pw_label.setText(
                password if pw_label.text().startswith("•") else "••••••"),
                show.setText("Hide password" if pw_label.text() == password else "Show password")))
            row = QHBoxLayout()
            row.addStretch(1)
            row.addWidget(show)
            self.details["machine"].parentWidget().body.addLayout(row)
        self.details["slot"] = card("Slot", [
            ("Shift", a.shift_label), ("Starting date", fmt(a.starting_date)),
            ("Ending date", fmt(a.ending_date)),
            ("Exam date", fmt(a.exam_date) if a.exam_date else "Not scheduled"),
            ("Days remaining", str(left), "accent"),
            ("Total days", str((a.ending_date - a.starting_date).days + 1)),
        ])
        messages = [("Email", a.email_status or "Not sent"), ("WhatsApp", a.whatsapp_status or "Not sent")]
        if a.email_sent_at:
            messages.append(("Email sent at", a.email_sent_at))
        if a.email_error:
            messages.append(("Email problem", a.email_error, "error"))
        self.details["messages"] = card("Messages", messages)
        record = [("Booked on", a.created_at), ("Last changed", a.updated_at),
                  ("First session", date_utils.to_iso_datetime(a.actual_start)),
                  ("Last session", date_utils.to_iso_datetime(a.actual_end))]
        if cancelled:
            record.append(("Cancellation reason", a.cancel_reason or "—", "error"))
        self.details["record"] = card("Record", record, columns=2)

        # ---- scroll down: one glowing PC per day, X = day completed
        self.days_card = DayTrackerCard("Slot days")
        self.days_card.set_booking(a.starting_date, a.ending_date, today, cancelled)
        body.addWidget(self.days_card)
        body.addStretch(1)

        area = QScrollArea()
        area.setObjectName("pageScroller")
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea#pageScroller { background: transparent; border: none; }")
        area.viewport().setAutoFillBackground(False)
        area.setWidget(inner)
        root.addWidget(area, 1)

        # ---- buttons: editing only through Edit Allocation
        buttons = QHBoxLayout()
        buttons.addWidget(Text("This view is read-only. To change details use Edit Allocation.",
                               "small", "muted", wrap=True), 1)
        self.edit_button = AuroraButton("Edit Allocation", "secondary", icon="settings")
        self.edit_button.setVisible(not cancelled)
        self.edit_button.clicked.connect(lambda: self.done(self.EDIT))
        close_btn = AuroraButton("Close", "primary")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(self.edit_button)
        buttons.addWidget(close_btn)
        root.addLayout(buttons)


class AllocationHistoryWidget(QWidget):
    data_changed = Signal()
    message = Signal(str, str)  # toast text, tone

    def __init__(self, service, fixed_pc=None, parent=None):
        super().__init__(parent)
        self.service = service
        self.fixed_pc = fixed_pc
        self.allocations = []
        self.setObjectName("page")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24 if fixed_pc is None else 0, 18 if fixed_pc is None else 0,
                                  24 if fixed_pc is None else 0, 18 if fixed_pc is None else 0)
        layout.setSpacing(10)
        if fixed_pc is None:
            layout.addWidget(make_label("Allocation History", "pageTitle"))

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search name, phone, email, course or IP")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh)
        # Search on its own full-width row so the filter drop-downs fit on small screens.
        search_row = QHBoxLayout()
        search_row.addWidget(self.search_edit, 1)
        layout.addLayout(search_row)

        self.category_combo = QComboBox()
        self.pc_combo = QComboBox()
        self.course_combo = QComboBox()
        self.shift_combo = QComboBox()

        if fixed_pc is None:
            self.category_combo.addItem("All categories", None)
            for cat in service.list_categories():
                self.category_combo.addItem(cat.name, cat.id)
            self.category_combo.currentIndexChanged.connect(lambda _: self._on_category_changed())
            self.pc_combo.currentIndexChanged.connect(self.refresh)
            filters.addWidget(self.category_combo)
            filters.addWidget(self.pc_combo)
            self._reload_pcs(refresh=False)

        self.course_combo.addItem("All courses", None)
        self.course_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.course_combo)
        self._reload_courses(refresh=False)

        self.shift_combo.addItem("All shifts", None)
        for s in service.list_shifts():
            self.shift_combo.addItem(f"Shift {s.shift_number}", s.shift_number)
        self.shift_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.shift_combo)

        self.status_combo = QComboBox()
        for label in ["All statuses", STATUS_ACTIVE, STATUS_COMPLETED, STATUS_CANCELLED]:
            self.status_combo.addItem(label, None if label == "All statuses" else label)
        self.status_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.status_combo)
        layout.addLayout(filters)

        dates = QHBoxLayout()
        dates.setSpacing(8)
        self.date_filter_check = QCheckBox("Filter by date range")
        self.date_filter_check.toggled.connect(self._toggle_dates)
        self.date_from = make_date_edit(date.today() - timedelta(days=30))
        self.date_to = make_date_edit(date.today() + timedelta(days=30))
        for w in (self.date_from, self.date_to):
            w.dateChanged.connect(self.refresh)
            w.setEnabled(False)
        dates.addWidget(self.date_filter_check)
        dates.addWidget(make_label("From"))
        dates.addWidget(self.date_from)
        dates.addWidget(make_label("To"))
        dates.addWidget(self.date_to)
        clear = make_button("Clear Filters")
        clear.clicked.connect(self.clear_filters)
        dates.addWidget(clear)
        dates.addStretch(1)
        self.count_label = make_label("", "muted")
        dates.addWidget(self.count_label)
        layout.addLayout(dates)

        self.table = make_table(COLUMNS)
        self.table.setSortingEnabled(True)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(lambda _: self._on_double_click())
        layout.addWidget(self.table, 1)

        send_row = QHBoxLayout()
        send_row.addWidget(make_label(
            "Double-click a person to see all their details and slot days. "
            "Edit Allocation changes details; Change… extends / changes shift / moves machine.", "hint"))
        send_row.addStretch(1)
        self.whatsapp_button = make_button("WhatsApp")
        self.whatsapp_button.setToolTip("Open WhatsApp with the booking details typed in")
        self.whatsapp_button.clicked.connect(self.whatsapp_selected)
        self.slip_button = make_button("Slip (PDF)")
        self.slip_button.setToolTip("Open a printable booking slip with the logo")
        self.slip_button.clicked.connect(self.slip_selected)
        self.email_button = make_button("Email (Gmail)")
        self.email_button.setToolTip("Open Gmail with the booking email already written. Click Send there.")
        self.email_button.clicked.connect(self.resend_email)
        for b in (self.whatsapp_button, self.slip_button, self.email_button):
            send_row.addWidget(b)
        layout.addLayout(send_row)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.details_button = make_button("View Details")
        self.details_button.clicked.connect(self.view_details)
        self.delete_button = make_button("Delete Permanently", danger=True)
        self.delete_button.clicked.connect(self.delete_selected)
        self.cancel_button = make_button("Cancel Allocation", danger=True)
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.edit_button = make_button("Edit Allocation")
        self.edit_button.clicked.connect(self.edit_selected)
        self.change_button = make_button("Change…", primary=True)
        self.change_button.setToolTip("Extend, change shift or move machine")
        self.change_button.clicked.connect(self.change_selected)
        actions.addWidget(self.details_button)
        actions.addWidget(self.delete_button)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.change_button)
        layout.addLayout(actions)

        self.refresh()

    # ----------------------------------------------------------------- filters
    def _on_category_changed(self):
        self._reload_pcs(refresh=False)
        self._reload_courses(refresh=False)
        self.refresh()

    def _reload_pcs(self, refresh=True):
        if self.fixed_pc is not None:
            return
        self.pc_combo.blockSignals(True)
        self.pc_combo.clear()
        self.pc_combo.addItem("All PCs", None)
        cat_id = self.category_combo.currentData()
        for pc in self.service.list_pcs(cat_id, include_inactive=True):
            self.pc_combo.addItem(f"{pc.ip_address}  ({pc.label})", pc.id)
        self.pc_combo.blockSignals(False)
        if refresh:
            self.refresh()

    def _reload_courses(self, refresh=True):
        self.course_combo.blockSignals(True)
        self.course_combo.clear()
        self.course_combo.addItem("All courses", None)
        cat_id = self.fixed_pc.category_id if self.fixed_pc else self.category_combo.currentData()
        courses = []
        if cat_id is not None:
            courses = self.service.list_courses(cat_id)
        else:
            for cat in self.service.list_categories():
                for c in self.service.list_courses(cat.id):
                    if c not in courses:
                        courses.append(c)
        for c in sorted(courses):
            self.course_combo.addItem(c, c)
        self.course_combo.blockSignals(False)
        if refresh:
            self.refresh()

    def _toggle_dates(self, on):
        self.date_from.setEnabled(on)
        self.date_to.setEnabled(on)
        self.refresh()

    def clear_filters(self):
        for w in (self.search_edit, self.status_combo, self.date_filter_check,
                  self.category_combo, self.pc_combo, self.course_combo, self.shift_combo):
            w.blockSignals(True)
        self.search_edit.clear()
        self.status_combo.setCurrentIndex(0)
        self.shift_combo.setCurrentIndex(0)
        self.date_filter_check.setChecked(False)
        self.date_from.setEnabled(False)
        self.date_to.setEnabled(False)
        if self.fixed_pc is None:
            self.category_combo.setCurrentIndex(0)
        for w in (self.search_edit, self.status_combo, self.date_filter_check,
                  self.category_combo, self.pc_combo, self.course_combo, self.shift_combo):
            w.blockSignals(False)
        if self.fixed_pc is None:
            self._reload_pcs(refresh=False)
        self._reload_courses(refresh=False)
        self.refresh()

    def reload_lookups(self):
        """Called after Settings change PCs or courses."""
        if self.fixed_pc is None:
            selected_pc = self.pc_combo.currentData()
            self._reload_pcs(refresh=False)
            index = self.pc_combo.findData(selected_pc)
            if index >= 0:
                self.pc_combo.setCurrentIndex(index)
        selected_course = self.course_combo.currentData()
        self._reload_courses(refresh=False)
        if selected_course:
            idx = self.course_combo.findData(selected_course)
            if idx >= 0:
                self.course_combo.setCurrentIndex(idx)

    # ------------------------------------------------------------------- table
    def refresh(self):
        use_dates = self.date_filter_check.isChecked()
        date_from = from_qdate(self.date_from.date()) if use_dates else None
        date_to = from_qdate(self.date_to.date()) if use_dates else None
        if use_dates and date_to < date_from:
            self.count_label.setText("'To' date is before 'From' date")
            self.table.setRowCount(0)
            return
        pc_id = self.fixed_pc.id if self.fixed_pc else self.pc_combo.currentData()
        category_id = self.fixed_pc.category_id if self.fixed_pc else self.category_combo.currentData()
        shift_number = self.shift_combo.currentData()
        course = self.course_combo.currentData()

        self.allocations = self.service.search_allocations(
            text=self.search_edit.text(), category_id=category_id, pc_id=pc_id,
            date_from=date_from, date_to=date_to, status=self.status_combo.currentData(),
            shift_number=shift_number, course=course,
        )
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.allocations))
        theme_name = SettingsService(self.service.db).get(THEME_KEY, DEFAULT_THEME)
        t = theme_colors(theme_name)
        for row, a in enumerate(self.allocations):
            status_text = a.display_status()
            status_widget = table_item(status_text)
            if a.status == STATUS_CANCELLED:
                status_widget.setText(STATUS_CANCELLED)
                if a.cancel_reason:
                    status_widget.setToolTip(f"Reason: {a.cancel_reason}")
            elif status_text == STATUS_COMPLETED:
                status_widget.setText(STATUS_COMPLETED)
                status_widget.setToolTip(f"Completed on {date_utils.format_display_date(a.ending_date)}")
            else:
                days_left = (a.starting_date - date.today()).days
                font = status_widget.font()
                font.setBold(True)
                status_widget.setFont(font)
                if days_left >= 10:
                    status_widget.setText("Booked (≥10d)")
                    status_widget.setToolTip(
                        f"Advance Booking (≥ 10 days): starts in {days_left} days on {date_utils.format_display_date(a.starting_date)}\n"
                        f"Exam Date: {date_utils.format_display_date(a.ending_date)}"
                    )
                    status_widget.setBackground(QColor(t["sapphire_bg"]))
                    status_widget.setForeground(QColor(t["sapphire_text"]))
                else:
                    if days_left > 0:
                        status_widget.setText("Booked (<10d)")
                        status_widget.setToolTip(
                            f"Imminent Booking (< 10 days): starts in {days_left} days on {date_utils.format_display_date(a.starting_date)}\n"
                            f"Exam Date: {date_utils.format_display_date(a.ending_date)}"
                        )
                    else:
                        status_widget.setText("Booked (Active)")
                        status_widget.setToolTip(f"Currently active until {date_utils.format_display_date(a.ending_date)}")
                    status_widget.setBackground(QColor(t["ruby_bg"]))
                    status_widget.setForeground(QColor(t["ruby_text"]))

            values = [
                table_item(a.id, a.id), table_item(a.category_name), table_item(a.pc_label),
                table_item(a.ip_address), table_item(a.candidate_name), table_item(a.course),
                table_item(a.shift_label), date_item(a.starting_date), date_item(a.ending_date),
                table_item(a.phone), table_item(a.gmail), status_widget,
                table_item(a.email_status or "—"),
            ]
            if a.email_error:
                values[12].setToolTip(a.email_error)
            elif a.email_sent_at:
                values[12].setToolTip(f"Sent {a.email_sent_at}")
            for col, item in enumerate(values):
                self.table.setItem(row, col, item)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()
        self.count_label.setText(f"{len(self.allocations)} record(s)")
        self._update_buttons()

    def selected_allocation(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        allocation_id = self.table.item(rows[0].row(), 0).data(Qt.UserRole)
        return self.service.get_allocation(allocation_id)

    def _update_buttons(self):
        a = self.selected_allocation()
        self.details_button.setEnabled(a is not None)
        editable = a is not None and a.status != STATUS_CANCELLED
        for b in (self.edit_button, self.cancel_button, self.email_button, self.change_button,
                  self.whatsapp_button, self.slip_button):
            b.setEnabled(editable)
        self.delete_button.setVisible(session.is_admin())
        self.delete_button.setEnabled(a is not None)

    def view_details(self):
        a = self.selected_allocation()
        if a is not None:
            if AllocationDetailsDialog(a, self).exec() == AllocationDetailsDialog.EDIT:
                self.edit_selected()

    def _on_double_click(self):
        # Clicking a person shows all their details (read-only); editing is
        # only through the Edit Allocation button.
        self.view_details()

    def delete_selected(self):
        a = self.selected_allocation()
        if a is None:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Delete Allocation Permanently")
        box.setText(f"Permanently delete allocation #{a.id} for {a.candidate_name}?")
        box.setInformativeText(
            f"PC {a.ip_address} · {a.shift_label}\n\n"
            "The record will be removed from history and reports. This cannot be undone.\n"
            "(To keep the record, use Cancel Allocation instead.)")
        delete = box.addButton("Delete Permanently", QMessageBox.DestructiveRole)
        keep = box.addButton("Keep", QMessageBox.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        if box.clickedButton() is not delete:
            return
        try:
            self.service.delete_allocation(a.id)
        except ValidationError as exc:
            show_errors(self, "Could Not Delete", exc.errors)
            return
        self.refresh()
        self.data_changed.emit()

    def resend_email(self):
        a = self.selected_allocation()
        if a is None:
            return
        dispatcher = get_dispatcher()
        settings = email_service.load_email_settings(self.service.db)
        if dispatcher is not None and settings.ready:  # older setup with an App Password
            if not confirm(self, "Resend Email", f"Send the allocation email to {a.gmail} again?"):
                return
            dispatcher.send(a.id, email_service.KIND_NEW)
        elif email_service.gmail_web_ready(settings):
            from ui import actions
            self.message.emit(actions.open_gmail(self.service.db, a), "success")
        else:
            QMessageBox.information(self, "Gmail Not Set Up",
                                    "Enter your office Gmail ID first in Settings → Email.")
            return
        self.refresh()

    # ----------------------------------------------------------------- actions
    def change_selected(self, start_tab=0):
        a = self.selected_allocation()
        if a is None or a.status == STATUS_CANCELLED:
            return
        from ui.change_dialog import ChangeBookingDialog
        dlg = ChangeBookingDialog(self.service.db, a, self, start_tab=start_tab)
        dlg.changed.connect(self._on_changed)
        dlg.exec()
        self.refresh()

    def _on_changed(self, allocation_id, what):
        self.message.emit(f"Booking #{allocation_id} {what}.", "success")
        self.data_changed.emit()
        dispatcher = get_dispatcher()
        if dispatcher is not None and dispatcher.settings().ready and dispatcher.settings().send_on_update:
            dispatcher.send(allocation_id, email_service.KIND_UPDATED)

    def whatsapp_selected(self):
        a = self.selected_allocation()
        if a is not None:
            from ui import actions
            self.message.emit(actions.open_whatsapp(self.service.db, a), "success")
            self.refresh()

    def slip_selected(self):
        a = self.selected_allocation()
        if a is None:
            return
        from ui import actions
        try:
            path = actions.open_slip(self.service.db, a)
        except OSError as exc:
            QMessageBox.warning(self, "Could Not Save Slip", str(exc))
            return
        self.message.emit(f"Slip saved: {path}", "success")

    def edit_selected(self):
        a = self.selected_allocation()
        if a is None:
            return
        if a.status == STATUS_CANCELLED:
            QMessageBox.information(self, "Not Editable", "Cancelled allocations cannot be edited.")
            return
        form = AllocationForm(self.service, self.service.get_pc(a.pc_id), self, allocation=a)
        if form.exec():
            self.refresh()
            self.data_changed.emit()

    def cancel_selected(self):
        a = self.selected_allocation()
        if a is None:
            return
        if not confirm(self, "Cancel Allocation",
                       f"Cancel allocation #{a.id} for {a.candidate_name}?\n\n"
                       f"PC {a.ip_address} · {a.shift_label}\n"
                       "The record will be kept in history and the shift becomes available."):
            return
        reason, ok = QInputDialog.getText(self, "Cancellation Reason",
                                          "Reason for cancellation (optional):")
        if not ok:
            return
        try:
            self.service.cancel_allocation(a.id, reason)
        except ValidationError as exc:
            show_errors(self, "Could Not Cancel", exc.errors)
            return
        self.refresh()
        self.data_changed.emit()


class PCRecordsDialog(QDialog):
    """Allocation records for a single PC, opened from the PC screen."""

    def __init__(self, service, pc, parent=None):
        super().__init__(parent)
        self.changed = False
        self.setWindowTitle(f"Allocation Records — {pc.ip_address} ({pc.label})")
        self.resize(1150, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.addWidget(make_label(f"{pc.ip_address}  ·  {pc.label}", "sectionTitle"))
        self.history = AllocationHistoryWidget(service, fixed_pc=pc, parent=self)
        self.history.data_changed.connect(self._mark_changed)
        layout.addWidget(self.history, 1)
        close = make_button("Close")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)

    def _mark_changed(self):
        self.changed = True
