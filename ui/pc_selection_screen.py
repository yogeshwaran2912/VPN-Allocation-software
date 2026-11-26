"""PC selection screen: every PC in a category with its four shift statuses."""
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

import config
from services import date_utils
from ui.allocation_form import AllocationForm
from ui.allocation_history import PCRecordsDialog
from ui.widgets import from_qdate, make_button, make_date_edit, make_label, to_qdate

CARD_MIN_WIDTH = 330


class PCCard(QFrame):
    allocate_requested = Signal(int, object)  # pc_id, shift_number or None
    records_requested = Signal(int)

    def __init__(self, pc, shifts, shift_allocations, parent=None, viewing_date=None, repair=None):
        super().__init__(parent)
        self.pc = pc
        self.repair = repair
        self.viewing_date = viewing_date or date.today()
        self.setObjectName("pcCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip("Under repair: cannot be booked" if repair else "Click to allocate this PC")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self.free = 0 if repair else sum(1 for s in shifts if s.shift_number not in shift_allocations)
        header = QHBoxLayout()
        title = QVBoxLayout()
        title.setSpacing(0)
        title.addWidget(make_label(pc.label, "pcLabel"))
        title.addWidget(make_label(pc.ip_address, "pcIp"))
        header.addLayout(title)
        header.addStretch(1)
        header.addWidget(make_label("Under repair" if repair else
                                    f"{self.free} of {len(shifts)} shifts available", "muted"))
        layout.addLayout(header)
        if repair:
            fmt = date_utils.format_display_date
            banner = make_label(f"🔧  Under repair {fmt(repair.from_date)} → {fmt(repair.to_date)}"
                                + (f"  ·  {repair.reason}" if repair.reason else ""), "repairBanner")
            banner.setWordWrap(True)
            layout.addWidget(banner)

        self.shift_buttons = {}
        sorted_shifts = sorted(shifts, key=lambda s: (0 if s.shift_number in shift_allocations else 1, s.shift_number))
        for shift in sorted_shifts:
            allocation = shift_allocations.get(shift.shift_number)
            btn = QPushButton()
            btn.setObjectName("shiftButton")
            btn.setCursor(Qt.PointingHandCursor)
            timing = f"Shift {shift.shift_number}  ·  {shift.timing_text}"
            if allocation:
                fmt = date_utils.format_display_date
                free_from = allocation.ending_date + timedelta(days=1)
                today = self.viewing_date  # colour relative to the date being viewed
                days_from_today = (allocation.starting_date - today).days
                if days_from_today >= 10:
                    # Blue color: >= 10 days in advance
                    btn.setProperty("status", "booked_advance")
                    btn.setText(f"{timing}\n● BOOKED (BLUE) — {allocation.candidate_name}  ·  starts "
                                f"{allocation.starting_date:%d-%b}")
                    btn.setToolTip(
                        f"{allocation.candidate_name}  ·  {allocation.course}\n"
                        f"Advance Booking (starts in {days_from_today} days ≥ 10d) → BLUE\n"
                        f"Period: {fmt(allocation.starting_date)} to {fmt(allocation.ending_date)}\n"
                        f"Exam Date: {fmt(allocation.ending_date)}\n"
                        f"This shift is free again from {fmt(free_from)}\n"
                        "Click to view this PC's records")
                else:
                    # Red color: < 10 days or active booking
                    btn.setProperty("status", "allocated")
                    if allocation.starting_date <= today:
                        btn.setText(f"{timing}\n● BOOKED (RED) — {allocation.candidate_name}  ·  until "
                                    f"{allocation.ending_date:%d-%b}")
                        btn.setToolTip(
                            f"{allocation.candidate_name}  ·  {allocation.course}\n"
                            f"Active Booking (< 10 days) → RED\n"
                            f"Period: {fmt(allocation.starting_date)} to {fmt(allocation.ending_date)}\n"
                            f"This shift is free again from {fmt(free_from)}\n"
                            "Click to view this PC's records")
                    else:
                        btn.setText(f"{timing}\n● BOOKED (RED) — {allocation.candidate_name}  ·  starts "
                                    f"{allocation.starting_date:%d-%b}")
                        btn.setToolTip(
                            f"{allocation.candidate_name}  ·  {allocation.course}\n"
                            f"Imminent Booking (starts in {days_from_today} days < 10d) → RED\n"
                            f"Period: {fmt(allocation.starting_date)} to {fmt(allocation.ending_date)}\n"
                            f"Exam Date: {fmt(allocation.ending_date)}\n"
                            f"This shift is free again from {fmt(free_from)}\n"
                            "Click to view this PC's records")
                btn.clicked.connect(lambda _=False: self.records_requested.emit(self.pc.id))
            elif repair:
                btn.setProperty("status", "repair")
                btn.setText(f"{timing}\n✕ Under repair — not bookable")
                btn.setToolTip("This machine is under repair on this date")
                btn.clicked.connect(lambda _=False: self.records_requested.emit(self.pc.id))
            else:
                btn.setProperty("status", "available")
                btn.setText(f"{timing}\n○ Available — click to book")
                btn.setToolTip(f"Click to allocate Shift {shift.shift_number}")
                btn.clicked.connect(
                    lambda _=False, n=shift.shift_number: self.allocate_requested.emit(self.pc.id, n))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            layout.addWidget(btn)
            self.shift_buttons[shift.shift_number] = btn

        actions = QHBoxLayout()
        records = make_button("View Records")
        records.clicked.connect(lambda: self.records_requested.emit(self.pc.id))
        allocate = make_button("Allocate", primary=True)
        allocate.setEnabled(self.free > 0)
        allocate.clicked.connect(lambda: self.allocate_requested.emit(self.pc.id, None))
        actions.addWidget(records)
        actions.addStretch(1)
        actions.addWidget(allocate)
        layout.addSpacing(4)
        layout.addLayout(actions)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            if self.free > 0:
                self.allocate_requested.emit(self.pc.id, None)
            else:
                self.records_requested.emit(self.pc.id)
        super().mouseReleaseEvent(event)


class PCSelectionScreen(QWidget):
    back_requested = Signal()
    data_changed = Signal()

    def __init__(self, service, parent=None, no_exam=False):
        super().__init__(parent)
        self.service = service
        self.no_exam = no_exam
        self.category = None
        self.cards = []
        self._columns = 0
        self.setObjectName("page")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 20, 30, 20)
        outer.setSpacing(12)

        top = QHBoxLayout()
        self.back_button = make_button("←  Back")
        self.back_button.clicked.connect(self.back_requested.emit)
        self.title_label = make_label("", "pageTitle")
        top.addWidget(self.back_button)
        top.addSpacing(12)
        top.addWidget(self.title_label)
        top.addStretch(1)
        top.addWidget(make_label("Availability for date:"))
        self.date_edit = make_date_edit(date.today())
        self.date_edit.dateChanged.connect(self.refresh)
        top.addWidget(self.date_edit)
        today = make_button("Today")
        today.clicked.connect(lambda: self.date_edit.setDate(to_qdate(date.today())))
        top.addWidget(today)
        outer.addLayout(top)

        info = QHBoxLayout()
        self.summary_label = make_label("", "muted")
        info.addWidget(self.summary_label)
        info.addStretch(1)
        info.addWidget(make_label("○ Available", "legendAvailable"))
        info.addWidget(make_label("● Booked (< 10 days)", "legendAllocated"))
        info.addWidget(make_label("● Booked (≥ 10 days)", "legendAdvance"))
        outer.addLayout(info)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("scrollContent")
        self.grid = QGridLayout(content)
        self.grid.setSpacing(16)
        self.grid.setContentsMargins(0, 0, 4, 0)
        self.grid.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)

    @property
    def selected_date(self):
        return from_qdate(self.date_edit.date())

    def load_category(self, category_id):
        self.category = self.service.get_category(category_id)
        suffix = "  ·  No Exam Booking" if self.no_exam else ""
        self.title_label.setText(self.category.name + suffix)
        self.refresh()

    def refresh(self):
        if self.category is None:
            return
        for card in self.cards:
            self.grid.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self.cards = []

        day = self.selected_date
        pcs = self.service.list_pcs(self.category.id)
        shifts = self.service.list_shifts()
        statuses = self.service.get_shift_status_with_upcoming(self.category.id, day)
        from services import maintenance_service
        repairs = maintenance_service.under_repair_on(self.service.db, day)
        allocated = sum(len(v) for v in statuses.values())
        self.summary_label.setText(
            f"{len(pcs)} PCs  ·  {allocated} of {len(pcs) * len(shifts)} shift slots booked "
            f"on/after {date_utils.format_display_date(day)}  ·  Click an available shift to allocate")

        for pc in pcs:
            card = PCCard(pc, shifts, statuses.get(pc.id, {}), viewing_date=day, repair=repairs.get(pc.id))
            card.allocate_requested.connect(self.open_allocation_form)
            card.records_requested.connect(self.open_records)
            self.cards.append(card)
        self.cards.sort(key=lambda c: (c.free, c.pc.sort_order))
        self._columns = 0
        self._layout_cards()

    def _layout_cards(self):
        card_width = max([CARD_MIN_WIDTH] + [c.sizeHint().width() for c in self.cards[:1]])
        spacing = self.grid.spacing()
        columns = max(1, (self.scroll.viewport().width() + spacing) // (card_width + spacing))
        if columns == self._columns:
            return
        self._columns = columns
        for card in self.cards:
            self.grid.removeWidget(card)
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // columns, index % columns)
        for col in range(self.grid.columnCount()):
            self.grid.setColumnStretch(col, 1 if col < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_cards()

    def showEvent(self, event):
        super().showEvent(event)
        self._columns = 0
        self._layout_cards()

    def open_allocation_form(self, pc_id, shift_number=None):
        pc = self.service.get_pc(pc_id)
        if self.no_exam:
            form = AllocationForm(self.service, pc, self, preset_shift=shift_number,
                                  default_exam_date=self.selected_date, no_exam=True)
        else:
            default_exam = self.selected_date + timedelta(days=config.STARTING_DATE_OFFSET_DAYS)
            form = AllocationForm(self.service, pc, self, preset_shift=shift_number,
                                  default_exam_date=default_exam)
        if form.exec():
            self.refresh()
            self.data_changed.emit()

    def open_records(self, pc_id):
        dialog = PCRecordsDialog(self.service, self.service.get_pc(pc_id), self)
        dialog.exec()
        if dialog.changed:
            self.data_changed.emit()
        self.refresh()
