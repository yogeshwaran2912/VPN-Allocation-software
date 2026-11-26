"""Candidate allocation form (new and edit)."""
from datetime import date, timedelta

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout,
)

import config
from database.models import AllocationInput
from services import date_utils, email_service
from services.validation import ConflictError, ValidationError
from ui.background import get_dispatcher
from ui.widgets import (
    confirm, from_qdate, make_button, make_date_edit, make_label, show_errors, to_qdate,
)


class AllocationForm(QDialog):
    def __init__(self, service, pc, parent=None, preset_shift=None,
                 default_exam_date=None, allocation=None, no_exam=False):
        super().__init__(parent)
        self.service = service
        self.pc = pc
        self.allocation = allocation
        self.no_exam = no_exam
        self.category = service.get_category(pc.category_id)
        self.default_exam_date = default_exam_date or (
            date.today() + timedelta(days=config.STARTING_DATE_OFFSET_DAYS))
        self.saved_allocation_id = None
        self.suggested_exam_date = None

        self.setWindowTitle(
            f"Edit Allocation #{allocation.id}" if allocation else "New Allocation")
        self.setMinimumWidth(600)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        subtitle = "  ·  No Exam Booking" if no_exam else ""
        layout.addWidget(make_label(
            f"◆  {self.category.name}  ·  {pc.label}{subtitle}", "sectionTitle"))

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)

        # 1. PC IP Address (read-only)
        self.ip_edit = QLineEdit(pc.ip_address)
        self.ip_edit.setReadOnly(True)
        self.ip_edit.setFocusPolicy(Qt.NoFocus)
        form.addRow("PC IP Address", self.ip_edit)

        # 2. Candidate Name
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Candidate's full name")
        self.name_edit.setMaxLength(120)
        form.addRow("Candidate Name *", self.name_edit)

        # 3. Shift
        self.shift_combo = QComboBox()
        self.shift_combo.addItem("Select a shift", None)
        for shift in service.list_shifts():
            self.shift_combo.addItem(shift.label, shift.shift_number)
        self.shift_combo.currentIndexChanged.connect(self._update_availability)
        form.addRow("Shift *", self.shift_combo)

        # 4. Course (options for this PC's category only)
        self.course_combo = QComboBox()
        self.course_combo.addItem("Select a course", None)
        for course in service.list_courses(pc.category_id):
            self.course_combo.addItem(course, course)
        form.addRow("Course *", self.course_combo)

        if no_exam:
            # 5. Starting Date — directly editable (no exam date needed)
            default_start = default_exam_date or date.today()
            self.start_date_picker = make_date_edit(default_start)
            self.start_date_picker.dateChanged.connect(self._update_availability)
            form.addRow("Starting Date *", self.start_date_picker)
        else:
            # 5. Starting Date (calculated, not editable)
            self.start_date_edit = QLineEdit()
            self.start_date_edit.setReadOnly(True)
            self.start_date_edit.setFocusPolicy(Qt.NoFocus)
            self.start_date_edit.setToolTip(
                "Calculated automatically: Exam / Ending Date minus 10 days")
            form.addRow("Starting Date", self.start_date_edit)

            # 6. Exam / Ending Date
            self.exam_date_edit = make_date_edit(self.default_exam_date)
            self.exam_date_edit.dateChanged.connect(self._on_exam_date_changed)
            form.addRow("Exam / Ending Date *", self.exam_date_edit)
            form.addRow("", make_label(
                f"Starting Date = this date − {config.STARTING_DATE_OFFSET_DAYS} days. "
                "The shift is booked for the whole period.", "hint"))

        # Phone Number
        self.phone_edit = QLineEdit()
        from components.widgets import PHONE_INPUT_RE
        self.phone_edit.setPlaceholderText("India: 10 digits  ·  other countries: +971 50 123 4567")
        self.phone_edit.setMaxLength(22)
        self.phone_edit.setValidator(
            QRegularExpressionValidator(QRegularExpression(PHONE_INPUT_RE), self))
        form.addRow("Phone Number *", self.phone_edit)

        # Gmail ID
        self.gmail_edit = QLineEdit()
        self.gmail_edit.setPlaceholderText("name@gmail.com")
        self.gmail_edit.setMaxLength(254)
        form.addRow("Gmail ID *", self.gmail_edit)

        layout.addLayout(form)

        # Live availability for the chosen shift and period.
        availability = QHBoxLayout()
        self.availability_label = make_label("", "hint")
        self.availability_label.setWordWrap(True)
        self.suggest_button = make_button("Use earliest free date")
        self.suggest_button.clicked.connect(self._use_suggestion)
        self.suggest_button.hide()
        availability.addWidget(self.availability_label, 1)
        availability.addWidget(self.suggest_button)
        layout.addLayout(availability)

        self.email_note = make_label("", "hint")
        self.email_note.setWordWrap(True)
        layout.addWidget(self.email_note)
        layout.addWidget(make_label("* Required fields", "hint"))

        buttons = QHBoxLayout()
        self.clear_button = make_button("Clear Form")
        self.clear_button.clicked.connect(self.clear_form)
        self.cancel_button = make_button("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = make_button("Save Allocation", primary=True)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        buttons.addWidget(self.clear_button)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

        if allocation:
            self.clear_button.hide()
            self._populate(allocation)
        else:
            self._select_data(self.shift_combo, preset_shift)
        if not no_exam:
            self._on_exam_date_changed()
        self._update_availability()
        self._update_email_note()
        self.name_edit.setFocus()

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _select_data(combo, value):
        index = combo.findData(value) if value is not None else 0
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _populate(self, a):
        self.name_edit.setText(a.candidate_name)
        self._select_data(self.shift_combo, a.shift_number)
        if self.course_combo.findData(a.course) < 0:
            # Course no longer offered: still show it so the record is accurate.
            self.course_combo.addItem(a.course, a.course)
        self._select_data(self.course_combo, a.course)
        if self.no_exam:
            self.start_date_picker.setDate(to_qdate(a.starting_date))
        else:
            self.exam_date_edit.setDate(to_qdate(a.ending_date))
        self.phone_edit.setText(a.phone)
        self.gmail_edit.setText(a.gmail)

    def _on_exam_date_changed(self):
        starting = date_utils.compute_starting_date(from_qdate(self.exam_date_edit.date()))
        self.start_date_edit.setText(date_utils.format_display_date(starting))
        self._update_availability()

    def _update_availability(self):
        fmt = date_utils.format_display_date
        shift_number = self.shift_combo.currentData()
        self.suggest_button.hide()
        self.suggested_exam_date = None
        self.save_button.setEnabled(True)
        if shift_number is None:
            self.availability_label.setObjectName("hint")
            self.availability_label.setText("Select a shift to check availability.")
            self._repolish(self.availability_label)
            return

        exclude = self.allocation.id if self.allocation else None

        if self.no_exam:
            starting = from_qdate(self.start_date_picker.date())
            conflicts = self.service.check_availability_no_exam(
                self.pc.id, shift_number, starting, exclude)
            if not conflicts:
                self.availability_label.setObjectName("hint")
                self.availability_label.setText(
                    f"✓  Free: Shift {shift_number} on {self.pc.ip_address} "
                    f"is available on {fmt(starting)}.")
            else:
                c = conflicts[0]
                free_from = max(x.ending_date for x in conflicts) + timedelta(days=1)
                self.availability_label.setObjectName("errorText")
                self.availability_label.setText(
                    f"✗  Booked: {c.candidate_name} has Shift {c.shift_number} on this PC "
                    f"from {fmt(c.starting_date)} to {fmt(c.ending_date)}. "
                    f"Free again from {fmt(free_from)}.")
                self.save_button.setEnabled(False)
        else:
            ending = from_qdate(self.exam_date_edit.date())
            starting = date_utils.compute_starting_date(ending)
            conflicts = self.service.check_availability(self.pc.id, shift_number, ending, exclude)
            if not conflicts:
                days_from_today = (starting - date.today()).days
                if days_from_today >= 10:
                    color_badge = (f"● Booking Color: BLUE (Advance booking — "
                                   f"starts in {days_from_today} days ≥ 10d)")
                    self.availability_label.setObjectName("advanceText")
                else:
                    color_badge = (f"● Booking Color: RED (Imminent booking — "
                                   f"starts in {days_from_today} days < 10d)")
                    self.availability_label.setObjectName("imminentText")
                self.availability_label.setText(
                    f"✓  Free: Shift {shift_number} on {self.pc.ip_address} is available "
                    f"from {fmt(starting)} to {fmt(ending)}.\n{color_badge}")
            else:
                c = conflicts[0]
                free_from = max(x.ending_date for x in conflicts) + timedelta(days=1)
                self.availability_label.setObjectName("errorText")
                self.availability_label.setText(
                    f"✗  Booked: {c.candidate_name} has Shift {c.shift_number} on this PC from "
                    f"{fmt(c.starting_date)} to {fmt(c.ending_date)}. "
                    f"This shift is free again from {fmt(free_from)}.")
                self.save_button.setEnabled(False)
                self.suggested_exam_date = self.service.next_available_exam_date(
                    self.pc.id, shift_number, ending, exclude)
                if self.suggested_exam_date:
                    self.suggest_button.setText(
                        f"Use earliest free exam date ({fmt(self.suggested_exam_date)})")
                    self.suggest_button.show()
        self._repolish(self.availability_label)

    def _use_suggestion(self):
        if self.suggested_exam_date:
            self.exam_date_edit.setDate(to_qdate(self.suggested_exam_date))

    def _update_email_note(self):
        dispatcher = get_dispatcher()
        settings = dispatcher.settings() if dispatcher else None
        if settings and settings.ready and (not self.allocation or settings.send_on_update):
            self.email_note.setText("✉  A confirmation email will be sent to the Gmail ID automatically after saving.")
        elif self.allocation and settings and settings.ready:
            self.email_note.setText("✉  Update emails are turned off in Settings → Email.")
        else:
            self.email_note.setText("✉  Automatic email is off. Set it up in Settings → Email.")

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def clear_form(self):
        self.name_edit.clear()
        self.shift_combo.setCurrentIndex(0)
        self.course_combo.setCurrentIndex(0)
        if self.no_exam:
            self.start_date_picker.setDate(to_qdate(date.today()))
        else:
            self.exam_date_edit.setDate(to_qdate(self.default_exam_date))
        self.phone_edit.clear()
        self.gmail_edit.clear()
        self.name_edit.setFocus()

    def collect_input(self):
        if self.no_exam:
            return AllocationInput(
                pc_id=self.pc.id,
                candidate_name=self.name_edit.text().strip(),
                shift_number=self.shift_combo.currentData(),
                course=self.course_combo.currentData(),
                ending_date=None,
                phone=self.phone_edit.text().strip(),
                gmail=self.gmail_edit.text().strip(),
                starting_date=from_qdate(self.start_date_picker.date()),
            )
        return AllocationInput(
            pc_id=self.pc.id,
            candidate_name=self.name_edit.text().strip(),
            shift_number=self.shift_combo.currentData(),
            course=self.course_combo.currentData(),
            ending_date=from_qdate(self.exam_date_edit.date()),
            phone=self.phone_edit.text().strip(),
            gmail=self.gmail_edit.text().strip(),
        )

    # -------------------------------------------------------------------- save
    def save(self):
        self.save_button.setEnabled(False)
        data = self.collect_input()
        try:
            if self.allocation:
                if not confirm(self, "Confirm Changes",
                               f"Save changes to allocation #{self.allocation.id} "
                               f"for {self.allocation.candidate_name}?"):
                    self.save_button.setEnabled(True)
                    return
                self.service.update_allocation(self.allocation.id, data)
                self.saved_allocation_id = self.allocation.id
            else:
                self.saved_allocation_id = self.service.create_allocation(data)
        except ValidationError as exc:
            self.save_button.setEnabled(True)
            show_errors(self, "Please correct the following", exc.errors)
            return
        except ConflictError as exc:
            QMessageBox.warning(
                self, "Allocation Conflict",
                "This PC is already allocated during the requested period:\n\n"
                + "\n\n".join(c.describe() for c in exc.conflicts)
                + "\n\nThe allocation was not saved. Choose another shift, date or PC.")
            self._update_availability()
            return
        except Exception as exc:  # keep the form open with the user's data
            self.save_button.setEnabled(True)
            QMessageBox.critical(self, "Could Not Save", f"The allocation could not be saved:\n{exc}")
            return


        saved = self.service.get_allocation(self.saved_allocation_id)
        email_line = self._send_email(saved)
        fmt = date_utils.format_display_date
        if self.no_exam:
            date_lines = f"Starting Date: {fmt(saved.starting_date)}\n"
        else:
            days_from_today = (saved.starting_date - date.today()).days
            color_info = "BLUE (Advance: ≥ 10 days)" if days_from_today >= 10 else "RED (Imminent: < 10 days)"
            date_lines = (f"Starting Date: {fmt(saved.starting_date)}\n"
                          f"Exam / Ending Date: {fmt(saved.ending_date)}\n"
                          f"Status Color: {color_info}\n")
        QMessageBox.information(
            self, "Allocation Saved",
            f"Allocation #{saved.id} saved.\n\n"
            f"Candidate: {saved.candidate_name}\n"
            f"PC: {saved.ip_address} ({saved.pc_label})\n"
            f"{saved.shift_label}\n"
            f"Course: {saved.course}\n"
            f"{date_lines}\n"
            f"{email_line}")
        self.accept()

    def _send_email(self, saved):
        dispatcher = get_dispatcher()
        settings = dispatcher.settings() if dispatcher else None
        if not settings or not settings.ready:
            self.service.set_email_status(saved.id, email_service.EMAIL_NOT_SENT,
                                          "Email is not set up (Settings → Email).")
            return "Email not sent: automatic email is not set up (Settings → Email)."
        if self.allocation and not settings.send_on_update:
            return "No email sent (update emails are turned off)."
        kind = email_service.KIND_UPDATED if self.allocation else email_service.KIND_NEW
        dispatcher.send(saved.id, kind)
        return f"✉ Sending confirmation email to {saved.gmail}…"
