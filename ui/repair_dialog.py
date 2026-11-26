"""Mark machines as under repair for a date range (and finish repairs)."""
from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout

from services import date_utils, maintenance_service
from ui.widgets import confirm, from_qdate, make_button, make_date_edit, make_label, make_table, table_item

fmt = date_utils.format_display_date


class RepairDialog(QDialog):
    def __init__(self, db, service, pc_id=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.changed = False
        self.setWindowTitle("Machines under repair")
        self.resize(820, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        lay.addWidget(make_label("Mark a machine under repair", "sectionTitle"))
        hint = make_label("While under repair the machine is not offered for booking and shows "
                          "\"Under repair\" on the Machines page and the Today board.", "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        self.pc_combo = QComboBox()
        cats = {c.id: c.name for c in service.list_categories()}
        for pc in service.list_pcs():
            self.pc_combo.addItem(f"{pc.ip_address}  ({pc.label} · {cats.get(pc.category_id, '')})", pc.id)
        if pc_id is not None:
            i = self.pc_combo.findData(pc_id)
            if i >= 0:
                self.pc_combo.setCurrentIndex(i)
        self.from_date = make_date_edit(date.today())
        self.to_date = make_date_edit(date.today() + timedelta(days=2))
        self.reason = QLineEdit()
        self.reason.setPlaceholderText("Reason (optional), e.g. keyboard replacement")
        grid.addWidget(make_label("Machine"), 0, 0)
        grid.addWidget(self.pc_combo, 0, 1, 1, 3)
        grid.addWidget(make_label("From"), 1, 0)
        grid.addWidget(self.from_date, 1, 1)
        grid.addWidget(make_label("To"), 1, 2)
        grid.addWidget(self.to_date, 1, 3)
        grid.addWidget(make_label("Reason"), 2, 0)
        grid.addWidget(self.reason, 2, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        lay.addLayout(grid)
        add = make_button("Mark under repair", primary=True)
        add.clicked.connect(self.add)
        lay.addWidget(add, 0, Qt.AlignRight)

        lay.addWidget(make_label("Current and upcoming repairs", "sectionTitle"))
        self.table = make_table(["Machine", "IP Address", "Category", "From", "To", "Reason"])
        self.table.itemSelectionChanged.connect(
            lambda: self.finish_button.setEnabled(bool(self.table.selectionModel().selectedRows())))
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.finish_button = make_button("Repair finished (remove)")
        self.finish_button.setEnabled(False)
        self.finish_button.clicked.connect(self.finish)
        close = make_button("Close")
        close.clicked.connect(self.accept)
        row.addWidget(self.finish_button)
        row.addWidget(close)
        lay.addLayout(row)
        self._load()

    def _load(self):
        items = maintenance_service.list_maintenance(self.db)
        self.table.setRowCount(len(items))
        for r, m in enumerate(items):
            for c, v in enumerate((m.pc_label, m.ip_address, m.category_name, fmt(m.from_date),
                                   fmt(m.to_date), m.reason or "—")):
                self.table.setItem(r, c, table_item(v, m.id if c == 0 else None))
        self.table.resizeColumnsToContents()

    def add(self):
        pc_id = self.pc_combo.currentData()
        start, end = from_qdate(self.from_date.date()), from_qdate(self.to_date.date())
        if end < start:
            QMessageBox.warning(self, "Check the dates", "The 'To' date cannot be before the 'From' date.")
            return
        affected = maintenance_service.affected_bookings(self.db, pc_id, start, end)
        if affected:
            names = "\n".join(f"• #{a.id} {a.candidate_name} · Shift {a.shift_number} · "
                              f"{fmt(a.starting_date)} → {fmt(a.ending_date)}" for a in affected[:8])
            if not confirm(self, "Bookings on this machine",
                           f"{len(affected)} booking(s) use this machine during the repair:\n\n{names}\n\n"
                           "Mark it under repair anyway? Then move those bookings with "
                           "Allocation History → Change… → Move machine."):
                return
        try:
            maintenance_service.add_maintenance(self.db, pc_id, start, end, self.reason.text())
        except maintenance_service.MaintenanceError as exc:
            QMessageBox.warning(self, "Cannot Save", str(exc))
            return
        self.reason.clear()
        self.changed = True
        self._load()

    def finish(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        mid = self.table.item(rows[0].row(), 0).data(Qt.UserRole)
        maintenance_service.remove_maintenance(self.db, mid)
        self.changed = True
        self._load()
