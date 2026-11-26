"""Change a booking in one click: extend it, change its shift, or move it to
another machine. Each tab shows straight away whether the change is possible,
and why not."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QListWidget, QListWidgetItem, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from services import date_utils
from services.change_service import ChangeService
from services.validation import ConflictError, ValidationError
from ui.widgets import make_button, make_label, show_errors

fmt = date_utils.format_display_date


class ChangeBookingDialog(QDialog):
    changed = Signal(int, str)  # allocation_id, what changed (for the toast / update email)

    def __init__(self, db, allocation, parent=None, start_tab=0):
        super().__init__(parent)
        self.db = db
        self.changes = ChangeService(db)
        self.a = allocation
        self.setWindowTitle(f"Change booking #{allocation.id} · {allocation.candidate_name}")
        self.setMinimumSize(620, 470)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        self.summary = make_label("", "muted")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._extend_tab(), "Extend")
        self.tabs.addTab(self._shift_tab(), "Change shift")
        self.tabs.addTab(self._machine_tab(), "Move machine")
        lay.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        close = make_button("Close")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        lay.addLayout(row)
        self._reload()
        self.tabs.setCurrentIndex(start_tab)

    # ------------------------------------------------------------ helpers
    def _reload(self):
        self.a = self.changes.allocations.get_allocation(self.a.id)
        a = self.a
        self.summary.setText(
            f"<b>{a.candidate_name}</b> · {a.phone} · {a.course}<br>"
            f"{a.pc_label} {a.ip_address} · {a.shift_label}<br>"
            f"{fmt(a.starting_date)} → {fmt(a.ending_date)}")
        self._update_extend()
        self._load_shifts()
        self._load_machines()

    def _run(self, fn, what):
        try:
            fn()
        except ConflictError as exc:
            show_errors(self, "Not Possible", [c.describe() for c in exc.conflicts])
            return False
        except ValidationError as exc:
            show_errors(self, "Not Possible", exc.errors)
            return False
        self.changed.emit(self.a.id, what)
        self._reload()
        return True

    @staticmethod
    def _page(text):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        hint = make_label(text, "hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        return page, lay

    # ------------------------------------------------------------- extend
    def _extend_tab(self):
        page, lay = self._page("Add extra days to the end of the booking. Same machine and shift.")
        row = QHBoxLayout()
        row.addWidget(make_label("Extra days"))
        self.extra = QSpinBox()
        self.extra.setRange(1, 60)
        self.extra.setValue(1)
        self.extra.valueChanged.connect(self._update_extend)
        row.addWidget(self.extra)
        row.addStretch(1)
        lay.addLayout(row)
        self.extend_info = make_label("", "okText")
        self.extend_info.setWordWrap(True)
        lay.addWidget(self.extend_info)
        lay.addStretch(1)
        self.extend_button = make_button("Extend booking", primary=True)
        self.extend_button.clicked.connect(self.do_extend)
        lay.addWidget(self.extend_button, 0, Qt.AlignRight)
        return page

    def _update_extend(self):
        new_end, problems = self.changes.check_extend(self.a.id, self.extra.value())
        if problems:
            self.extend_info.setObjectName("errorText")
            self.extend_info.setText("✗  Not possible: " + "; ".join(problems))
        else:
            self.extend_info.setObjectName("okText")
            self.extend_info.setText(f"✓  Free. New ending date: {fmt(new_end)}")
        self.extend_info.style().unpolish(self.extend_info)
        self.extend_info.style().polish(self.extend_info)
        self.extend_button.setEnabled(not problems)

    def do_extend(self):
        days = self.extra.value()
        self._run(lambda: self.changes.extend(self.a.id, days), f"extended by {days} day(s)")

    # -------------------------------------------------------------- shift
    def _option_list(self):
        lst = QListWidget()
        lst.setAlternatingRowColors(True)
        lst.setMinimumHeight(180)
        return lst

    @staticmethod
    def _fill(lst, options):
        lst.clear()
        for o in options:
            item = QListWidgetItem(("✓  " if o.free else "✗  ") + o.label
                                   + ("" if o.free else f"   ({o.reason})"))
            item.setData(Qt.UserRole, o.key)
            if not o.free:
                item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
            lst.addItem(item)

    def _shift_tab(self):
        page, lay = self._page("Pick a new shift time for the same machine and dates. "
                               "Only free shifts can be chosen.")
        self.shift_list = self._option_list()
        lay.addWidget(self.shift_list, 1)
        self.shift_button = make_button("Change shift", primary=True)
        self.shift_button.clicked.connect(self.do_shift)
        self.shift_list.itemSelectionChanged.connect(
            lambda: self.shift_button.setEnabled(bool(self.shift_list.selectedItems())))
        self.shift_list.itemDoubleClicked.connect(lambda _: self.do_shift())
        lay.addWidget(self.shift_button, 0, Qt.AlignRight)
        return page

    def _load_shifts(self):
        self._fill(self.shift_list, self.changes.shift_options(self.a.id))
        self.shift_button.setEnabled(False)

    def do_shift(self):
        items = self.shift_list.selectedItems()
        if items:
            n = items[0].data(Qt.UserRole)
            self._run(lambda: self.changes.change_shift(self.a.id, n), f"moved to Shift {n}")

    # ------------------------------------------------------------ machine
    def _machine_tab(self):
        page, lay = self._page("Move the whole booking to another machine for the same course, "
                               "shift and dates. Free machines are listed first.")
        self.machine_list = self._option_list()
        lay.addWidget(self.machine_list, 1)
        self.machine_button = make_button("Move to this machine", primary=True)
        self.machine_button.clicked.connect(self.do_move)
        self.machine_list.itemSelectionChanged.connect(
            lambda: self.machine_button.setEnabled(bool(self.machine_list.selectedItems())))
        self.machine_list.itemDoubleClicked.connect(lambda _: self.do_move())
        lay.addWidget(self.machine_button, 0, Qt.AlignRight)
        return page

    def _load_machines(self):
        self._fill(self.machine_list, self.changes.machine_options(self.a.id))
        self.machine_button.setEnabled(False)

    def do_move(self):
        items = self.machine_list.selectedItems()
        if items:
            pc_id = items[0].data(Qt.UserRole)
            label = items[0].text()[3:].split("   (")[0]
            self._run(lambda: self.changes.move_machine(self.a.id, pc_id), f"moved to {label}")
