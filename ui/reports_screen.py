"""Reports screen with Excel export."""
from datetime import date, timedelta

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox,
    QVBoxLayout, QWidget,
)

from database.models import STATUS_ACTIVE, STATUS_CANCELLED, STATUS_COMPLETED
from services import date_utils
from services.import_export_service import export_allocations_to_excel
from services.report_service import (
    REPORT_COLUMNS, REPORT_DAILY, REPORT_TYPES, REPORT_UPCOMING_EXAM,
    allocation_row, display_value, generate_report, report_title,
)
from services.settings_service import THEME_KEY, SettingsService
from ui.styles import DEFAULT_THEME, theme_colors
from ui.widgets import (
    date_item, from_qdate, make_button, make_date_edit, make_label, make_table, table_item,
)


class ReportsScreen(QWidget):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.results = []
        self.generated_type = None
        self.generated_filters = ""
        self.setObjectName("page")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(10)
        layout.addWidget(make_label("Reports", "pageTitle"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.type_combo = QComboBox()
        for key, title in REPORT_TYPES:
            self.type_combo.addItem(title, key)
        self.type_combo.currentIndexChanged.connect(self._update_filter_state)

        self.category_combo = QComboBox()
        self.category_combo.currentIndexChanged.connect(lambda _: self._reload_pcs())
        self.pc_combo = QComboBox()

        self.from_label = make_label("From")
        self.date_from = make_date_edit(date.today())
        self.to_label = make_label("To")
        self.date_to = make_date_edit(date.today() + timedelta(days=30))
        self.candidate_edit = QLineEdit()
        self.candidate_edit.setPlaceholderText("Candidate name, phone or Gmail ID (optional)")
        self.include_cancelled = QCheckBox("Include cancelled")

        grid.addWidget(make_label("Report"), 0, 0)
        grid.addWidget(self.type_combo, 0, 1, 1, 3)
        grid.addWidget(make_label("Category"), 0, 4)
        grid.addWidget(self.category_combo, 0, 5)
        grid.addWidget(make_label("PC"), 0, 6)
        grid.addWidget(self.pc_combo, 0, 7)
        grid.addWidget(self.from_label, 1, 0)
        grid.addWidget(self.date_from, 1, 1)
        grid.addWidget(self.to_label, 1, 2)
        grid.addWidget(self.date_to, 1, 3)
        grid.addWidget(make_label("Candidate"), 1, 4)
        grid.addWidget(self.candidate_edit, 1, 5, 1, 2)
        grid.addWidget(self.include_cancelled, 1, 7)
        grid.setColumnStretch(5, 1)
        grid.setColumnStretch(7, 1)
        layout.addLayout(grid)

        buttons = QHBoxLayout()
        self.generate_button = make_button("Generate Report", primary=True)
        self.generate_button.clicked.connect(self.generate)
        self.export_button = make_button("Export to Excel")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export)
        self.count_label = make_label("", "muted")
        buttons.addWidget(self.generate_button)
        buttons.addWidget(self.export_button)
        buttons.addSpacing(12)
        buttons.addWidget(self.count_label)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.table = make_table(REPORT_COLUMNS)
        self.table.setSortingEnabled(True)
        layout.addWidget(self.table, 1)

        self.reload_lookups()
        self._update_filter_state()

    def reload_lookups(self):
        selected = self.category_combo.currentData()
        self.category_combo.blockSignals(True)
        self.category_combo.clear()
        self.category_combo.addItem("All categories", None)
        for cat in self.service.list_categories():
            self.category_combo.addItem(cat.name, cat.id)
        index = self.category_combo.findData(selected)
        self.category_combo.setCurrentIndex(index if index >= 0 else 0)
        self.category_combo.blockSignals(False)
        self._reload_pcs()

    def _reload_pcs(self):
        self.pc_combo.clear()
        self.pc_combo.addItem("All PCs", None)
        for pc in self.service.list_pcs(self.category_combo.currentData(), include_inactive=True):
            self.pc_combo.addItem(f"{pc.ip_address}  ({pc.label})", pc.id)

    def _update_filter_state(self):
        report_type = self.type_combo.currentData()
        daily = report_type == REPORT_DAILY
        self.from_label.setText("Date" if daily else
                                "Exam from" if report_type == REPORT_UPCOMING_EXAM else "From")
        self.to_label.setText("Exam to" if report_type == REPORT_UPCOMING_EXAM else "To")
        self.to_label.setVisible(not daily)
        self.date_to.setVisible(not daily)
        self.include_cancelled.setEnabled(report_type != REPORT_UPCOMING_EXAM)

    def _filters_description(self):
        report_type = self.type_combo.currentData()
        start = date_utils.format_display_date(from_qdate(self.date_from.date()))
        end = date_utils.format_display_date(from_qdate(self.date_to.date()))
        parts = [f"Date: {start}" if report_type == REPORT_DAILY else f"{start} to {end}",
                 f"Category: {self.category_combo.currentText()}",
                 f"PC: {self.pc_combo.currentText().strip()}"]
        if self.candidate_edit.text().strip():
            parts.append(f"Candidate: {self.candidate_edit.text().strip()}")
        if self.include_cancelled.isChecked() and report_type != REPORT_UPCOMING_EXAM:
            parts.append("Including cancelled")
        return "  |  ".join(parts)

    def generate(self):
        report_type = self.type_combo.currentData()
        try:
            self.results = generate_report(
                self.service, report_type,
                date_from=from_qdate(self.date_from.date()),
                date_to=from_qdate(self.date_to.date()),
                category_id=self.category_combo.currentData(),
                pc_id=self.pc_combo.currentData(),
                candidate_text=self.candidate_edit.text(),
                include_cancelled=self.include_cancelled.isChecked(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Filters", str(exc))
            return
        self.generated_type = report_type
        self.generated_filters = self._filters_description()

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.results))
        theme_name = SettingsService(self.service.db).get(THEME_KEY, DEFAULT_THEME)
        t = theme_colors(theme_name)
        for row, a in enumerate(self.results):
            for col, value in enumerate(allocation_row(a)):
                if isinstance(value, date):
                    item = date_item(value)
                elif isinstance(value, int):
                    item = table_item(value)
                else:
                    item = table_item(display_value(value))
                # Style Status column (col 12)
                if col == 12:
                    status_text = a.display_status()
                    if a.status == STATUS_CANCELLED:
                        item.setText(STATUS_CANCELLED)
                    elif status_text == STATUS_COMPLETED:
                        item.setText(STATUS_COMPLETED)
                    else:
                        days_left = (a.starting_date - date.today()).days
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)
                        if days_left >= 10:
                            item.setText("Booked (≥10d)")
                            item.setBackground(QColor(t["sapphire_bg"]))
                            item.setForeground(QColor(t["sapphire_text"]))
                        else:
                            item.setText("Booked (<10d)" if days_left > 0 else "Booked (Active)")
                            item.setBackground(QColor(t["ruby_bg"]))
                            item.setForeground(QColor(t["ruby_text"]))
                self.table.setItem(row, col, item)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()
        self.count_label.setText(f"{report_title(report_type)}: {len(self.results)} row(s)")
        self.export_button.setEnabled(True)

    def export(self):
        if self.generated_type is None:
            return
        default_name = f"{self.generated_type}_report_{date.today():%Y%m%d}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Report to Excel", default_name, "Excel Workbook (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            export_allocations_to_excel(self.results, path, report_title(self.generated_type),
                                        self.generated_filters)
        except PermissionError:
            QMessageBox.warning(self, "Export Failed",
                                "The file could not be written. If it is open in Excel, close it and try again.")
            return
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
            return
        QMessageBox.information(self, "Export Complete",
                                f"{len(self.results)} row(s) exported to:\n{path}")
