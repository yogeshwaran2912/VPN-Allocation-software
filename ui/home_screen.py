"""Home dashboard: free-slot panel (left), stats and the four category cards."""
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import config
from services import date_utils
from ui.allocation_form import AllocationForm
from ui.styles import ACCENTS
from ui.widgets import from_qdate, make_button, make_date_edit, make_label, to_qdate

CATEGORY_LETTERS = "ABCD"
PC_ROLE = Qt.UserRole
SHIFT_ROLE = Qt.UserRole + 1


class CategoryCard(QFrame):
    clicked = Signal(int)

    def __init__(self, category, letter, accent, pc_count, courses, free_today, slots, parent=None):
        super().__init__(parent)
        self.category_id = category.id
        self.setObjectName("categoryCard")
        self.setProperty("accent", accent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMinimumHeight(130)
        self.setMaximumHeight(170)
        self.setAccessibleName(f"Open {category.name}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(4)
        top = QHBoxLayout()
        badge = make_label(f"Category {letter}", "cardBadge")
        badge.setProperty("accent", accent)
        top.addWidget(badge)
        top.addStretch(1)
        free = make_label(f"{free_today} / {slots} shifts free today", "statLabel")
        top.addWidget(free)
        layout.addLayout(top)
        layout.addWidget(make_label(category.name, "cardTitle"))
        layout.addWidget(make_label(
            f"{pc_count} PCs  ·  Courses: {', '.join(courses)}", "muted"))
        layout.addStretch(1)
        layout.addWidget(make_label("Open PCs  →", "cardLink"))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.category_id)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self.category_id)
            return
        super().keyPressEvent(event)


class StatTile(QFrame):
    def __init__(self, label, accent, parent=None):
        super().__init__(parent)
        self.setObjectName("statTile")
        self.setProperty("accent", accent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(0)
        self.value_label = make_label("0", "statValue")
        self.value_label.setProperty("accent", accent)
        layout.addWidget(self.value_label)
        layout.addWidget(make_label(label, "statLabel"))

    def set_value(self, value):
        self.value_label.setText(str(value))


class FreeSlotsPanel(QFrame):
    """PCs that can take a full booking (start date + 10 days) in each shift."""
    book_requested = Signal(int, int, object)  # pc_id, shift_number, start date

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.setObjectName("sidebar")
        self.setFixedWidth(340)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(make_label("◆  Free Slots", "sectionTitle"))
        layout.addWidget(make_label("Booking start date", "hint"))
        row = QHBoxLayout()
        self.date_edit = make_date_edit(date.today())
        self.date_edit.dateChanged.connect(self.refresh)
        today = make_button("Today")
        today.clicked.connect(lambda: self.date_edit.setDate(to_qdate(date.today())))
        row.addWidget(self.date_edit, 1)
        row.addWidget(today)
        layout.addLayout(row)
        self.period_label = make_label("", "hint")
        self.period_label.setWordWrap(True)
        layout.addWidget(self.period_label)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setAnimated(True)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.tree, 1)
        layout.addWidget(make_label("Double-click a PC to book it in that shift.", "hint"))

    @property
    def start_date(self):
        return from_qdate(self.date_edit.date())

    def refresh(self):
        start = self.start_date
        end = start + timedelta(days=config.STARTING_DATE_OFFSET_DAYS)
        fmt = date_utils.format_display_date
        self.period_label.setText(
            f"Free for the full booking period {fmt(start)} → {fmt(end)} (exam date).")
        categories = {c.id: c for c in self.service.list_categories()}
        shifts = self.service.list_shifts()
        free = self.service.get_free_slots(start)
        total_pcs = len(self.service.list_pcs())

        self.tree.clear()

        # ── Booked Slots section ──────────────────────────────────
        pcs_by_id = {pc.id: pc for pc in self.service.list_pcs()}
        booked_by_shift = {}
        for cat_id, category in categories.items():
            statuses = self.service.get_shift_status_for_date(cat_id, start)
            for pc_id, shift_map in statuses.items():
                pc = pcs_by_id.get(pc_id)
                for shift_num, alloc in shift_map.items():
                    booked_by_shift.setdefault(shift_num, []).append((category, alloc, pc))

        booked_total = sum(len(v) for v in booked_by_shift.values())
        booked_header = QTreeWidgetItem([f"● BOOKED SLOTS  ·  {booked_total} booked on {fmt(start)}"])
        hfont = booked_header.font(0)
        hfont.setBold(True)
        booked_header.setFont(0, hfont)
        self.tree.addTopLevelItem(booked_header)

        for shift in shifts:
            entries = booked_by_shift.get(shift.shift_number, [])
            timing = (f"{date_utils.format_time_12h(shift.start_time)}–"
                      f"{date_utils.format_time_12h(shift.end_time)}"
                      + (" (+1)" if shift.ends_next_day else ""))
            shift_item = QTreeWidgetItem(
                [f"Shift {shift.shift_number}  ·  {timing}  ·  {len(entries)} booked"])
            sfont = shift_item.font(0)
            sfont.setBold(True)
            shift_item.setFont(0, sfont)
            booked_header.addChild(shift_item)
            for category, alloc, pc in entries:
                label = pc.label if pc else f"PC {alloc.pc_id}"
                entry = QTreeWidgetItem([f"{label}  ·  {alloc.candidate_name}  ·  {alloc.course}"])
                entry.setToolTip(0,
                    f"{alloc.candidate_name}  |  {alloc.course}\n"
                    f"Period: {fmt(alloc.starting_date)} → {fmt(alloc.ending_date)}\n"
                    f"{category.name}")
                shift_item.addChild(entry)
            if not entries:
                shift_item.addChild(QTreeWidgetItem(["No bookings for this date"]))
            shift_item.setExpanded(True)
        booked_header.setExpanded(True)

        # ── Free Slots section ────────────────────────────────────
        free_header = QTreeWidgetItem([f"○ FREE SLOTS  ·  available for full period"])
        ffont = free_header.font(0)
        ffont.setBold(True)
        free_header.setFont(0, ffont)
        self.tree.addTopLevelItem(free_header)

        for shift in shifts:
            per_category = free.get(shift.shift_number, {})
            count = sum(len(v) for v in per_category.values())
            timing = (f"{date_utils.format_time_12h(shift.start_time)}–"
                      f"{date_utils.format_time_12h(shift.end_time)}"
                      + (" (+1)" if shift.ends_next_day else ""))
            shift_item = QTreeWidgetItem([f"Shift {shift.shift_number}  ·  {timing}  ·  {count} free"])
            shift_item.setToolTip(0, f"{shift.label}\n{count} of {total_pcs} PCs free for this period")
            sfont = shift_item.font(0)
            sfont.setBold(True)
            shift_item.setFont(0, sfont)
            free_header.addChild(shift_item)
            for category_id, category in categories.items():
                pcs = per_category.get(category_id, [])
                if not pcs:
                    continue
                cat_item = QTreeWidgetItem([f"{category.name}  ({len(pcs)} free)"])
                shift_item.addChild(cat_item)
                for pc in pcs:
                    pc_item = QTreeWidgetItem([f"{pc.ip_address}   ·   {pc.label}"])
                    pc_item.setData(0, PC_ROLE, pc.id)
                    pc_item.setData(0, SHIFT_ROLE, shift.shift_number)
                    pc_item.setToolTip(0, f"Double-click to book {pc.ip_address} in Shift {shift.shift_number}")
                    cat_item.addChild(pc_item)
            if count == 0:
                shift_item.addChild(QTreeWidgetItem(["No PCs free for this period"]))
            shift_item.setExpanded(True)
        free_header.setExpanded(True)

    def _on_double_click(self, item, _column):
        pc_id = item.data(0, PC_ROLE)
        if pc_id is not None:
            self.book_requested.emit(pc_id, item.data(0, SHIFT_ROLE), self.start_date)


class HomeScreen(QWidget):
    category_selected = Signal(int)
    non_exam_category_selected = Signal(int)
    data_changed = Signal()

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.setObjectName("page")
        self.cards = []
        self.non_exam_cards = []

        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(20)

        self.free_panel = FreeSlotsPanel(service)
        self.free_panel.book_requested.connect(self.open_booking)
        outer.addWidget(self.free_panel)

        right = QVBoxLayout()
        right.setSpacing(12)
        right.addWidget(make_label("Dashboard", "pageTitle"))
        self.subtitle = make_label("", "muted")
        right.addWidget(self.subtitle)

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.tiles = {
            "total_pcs": StatTile("Lab PCs", "gold"),
            "booked_today": StatTile("Shifts booked today", "ruby"),
            "free_today": StatTile("Shifts free today", "emerald"),
            "exams_this_week": StatTile("Exams in the next 7 days", "sapphire"),
            "failed_emails": StatTile("Email failures", "ruby"),
        }
        for tile in self.tiles.values():
            stats.addWidget(tile)
        right.addLayout(stats)

        right.addSpacing(4)
        right.addWidget(make_label("Categories", "sectionTitle"))
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        right.addLayout(self.grid)

        right.addSpacing(8)
        right.addWidget(make_label("Non-Exam Bookings", "sectionTitle"))
        right.addWidget(make_label(
            "For candidates who have not yet booked an exam — only a starting date is required.",
            "muted"))
        self.non_exam_grid = QGridLayout()
        self.non_exam_grid.setSpacing(14)
        right.addLayout(self.non_exam_grid)

        right.addStretch(1)
        outer.addLayout(right, 1)
        self.refresh()

    def refresh(self):
        today = date.today()
        self.subtitle.setText(
            f"{today:%A, %d %B %Y}  ·  Pick a category, or book a free slot from the panel on the left.")
        for key, value in self.service.get_dashboard_stats(today).items():
            if key in self.tiles:
                self.tiles[key].set_value(value)
        self.tiles["failed_emails"].set_value(self.service.count_failed_emails())


        for card in self.cards:
            self.grid.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self.cards = []
        for card in self.non_exam_cards:
            self.non_exam_grid.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self.non_exam_cards = []

        shifts = len(self.service.list_shifts())
        categories = self.service.list_categories()
        for index, category in enumerate(categories):
            pcs = self.service.list_pcs(category.id)
            booked = sum(len(v) for v in self.service.get_shift_status_for_date(category.id, today).values())
            card = CategoryCard(
                category,
                CATEGORY_LETTERS[index] if index < len(CATEGORY_LETTERS) else str(index + 1),
                ACCENTS[index % len(ACCENTS)],
                len(pcs),
                self.service.list_courses(category.id),
                len(pcs) * shifts - booked,
                len(pcs) * shifts,
            )
            card.clicked.connect(self.category_selected.emit)
            self.grid.addWidget(card, index // 2, index % 2)
            self.cards.append(card)

        for index, category in enumerate(categories):
            pcs = self.service.list_pcs(category.id)
            booked = sum(len(v) for v in self.service.get_shift_status_for_date(category.id, today).values())
            ne_card = CategoryCard(
                category,
                CATEGORY_LETTERS[index] if index < len(CATEGORY_LETTERS) else str(index + 1),
                ACCENTS[index % len(ACCENTS)],
                len(pcs),
                self.service.list_courses(category.id),
                len(pcs) * shifts - booked,
                len(pcs) * shifts,
            )
            ne_card.clicked.connect(self.non_exam_category_selected.emit)
            self.non_exam_grid.addWidget(ne_card, index // 2, index % 2)
            self.non_exam_cards.append(ne_card)

        self.free_panel.refresh()

    def open_booking(self, pc_id, shift_number, start_day):
        pc = self.service.get_pc(pc_id)
        form = AllocationForm(
            self.service, pc, self, preset_shift=shift_number,
            default_exam_date=start_day + timedelta(days=config.STARTING_DATE_OFFSET_DAYS))
        if form.exec():
            self.refresh()
            self.data_changed.emit()
