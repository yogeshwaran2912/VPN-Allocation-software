"""Command-centre dashboard built from live database values, plus the
Machines page (the per-category PC / shift grid from V2)."""
from datetime import date, datetime, timedelta

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from components.widgets import (
    AreaChart, AuroraButton, BarChart, FlowGrid, KPIWidget, PremiumCard, RingGauge, StatusBadge, Text, card_header,
)
from database.models import STATUS_CANCELLED
from services import date_utils
from ui.pages.booking_pages import _scroll
from ui.pc_selection_screen import PCSelectionScreen


class DashboardPage(QWidget):
    action_requested = Signal(str)

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(18)
        outer.addWidget(_scroll(inner))

        from PySide6.QtWidgets import QBoxLayout
        welcome = QBoxLayout(QBoxLayout.LeftToRight)
        self.welcome = welcome
        col = QVBoxLayout()
        col.setSpacing(2)
        self.greeting = Text("", "display")
        self.clock = Text("", "body", "muted")
        col.addWidget(self.greeting)
        col.addWidget(self.clock)
        welcome.addLayout(col, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        for key, text, variant, icon in (("today", "Today", "secondary", "calendar"),
                                         ("reports", "Monthly report", "secondary", "reports"),
                                         ("search", "New booking", "primary", "search")):
            b = AuroraButton(text, variant, icon=icon)
            b.clicked.connect(lambda _=False, k=key: self.action_requested.emit(k))
            buttons.addWidget(b, 0, Qt.AlignBottom)
        welcome.addLayout(buttons)
        body.addLayout(welcome)

        self.k_active = KPIWidget("Active bookings", accent="accent", icon="user")
        self.k_free = KPIWidget("Free slots today", accent="success", icon="machines")
        self.k_exams = KPIWidget("Exams in 7 days", accent="cyan", icon="calendar")
        self.k_alerts = KPIWidget("Failed notifications", accent="pink", icon="alert")
        body.addWidget(FlowGrid((self.k_active, self.k_free, self.k_exams, self.k_alerts), min_width=200))

        # ---- bookings trend + usage ring (sample 1 / 5)
        row1 = QHBoxLayout()
        row1.setSpacing(16)
        self.trend_card = PremiumCard()
        trend_head = card_header("reports", "New bookings · last 30 days", "How many bookings were made each day")
        self.trend_total = Text("0", "kpi")
        self.trend_note = StatusBadge("", "success")
        trend_head.right.addWidget(self.trend_note, 0, Qt.AlignTop)
        self.trend_card.body.addWidget(trend_head)
        self.trend_card.body.addWidget(self.trend_total)
        self.area = AreaChart()
        self.trend_card.body.addWidget(self.area, 1)
        self.gauge_card = PremiumCard()
        self.gauge_card.body.addWidget(card_header("machines", "Machine usage today",
                                                   "Booked machine-shifts out of all", "pink"))
        self.gauge = RingGauge(size=230)
        self.gauge_card.body.addWidget(self.gauge, 1)
        body.addWidget(FlowGrid((self.trend_card, self.gauge_card), min_width=360))

        # ---- category bars + recent bookings
        row = QHBoxLayout()
        row.setSpacing(16)
        self.util_card = PremiumCard()
        self.util_card.body.addWidget(card_header("dashboard", "Today's utilisation by category",
                                                  "Booked machine-shifts out of total", "cyan"))
        self.chart = BarChart()
        self.util_card.body.addWidget(self.chart)
        self.util_card.body.addStretch(1)
        self.recent_card = PremiumCard()
        self.recent_card.body.addWidget(card_header("history", "Recent bookings", "The latest 6 bookings", "accent"))
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(8)
        self.recent_card.body.addLayout(self.recent_box)
        self.recent_card.body.addStretch(1)
        body.addWidget(FlowGrid((self.util_card, self.recent_card), min_width=360))
        body.addStretch(1)

        self._timer = QTimer(self, interval=30000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._tick()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        # Narrow window: the action buttons go under the greeting instead of beside it.
        from PySide6.QtWidgets import QBoxLayout
        want = QBoxLayout.TopToBottom if self.width() < 980 else QBoxLayout.LeftToRight
        if self.welcome.direction() != want:
            self.welcome.setDirection(want)

    def _tick(self):
        now = datetime.now()
        part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
        self.greeting.setText(f"Good {part}")
        self.clock.setText(now.strftime("%A, %d %B %Y  ·  %I:%M %p"))

    def refresh(self):
        today = date.today()
        stats = self.service.get_dashboard_stats(today)
        active = self.service.search_allocations(status="Active")
        self.k_active.set_value(len(active), "Open now or upcoming")
        self.k_free.set_value(stats["free_today"], f"of {stats['total_slots']} machine-shifts")
        self.k_exams.set_value(stats["exams_this_week"], "Ending / exam dates this week")
        failed = self.service.count_failed_emails()
        self.k_alerts.set_value(failed, "Resend from Allocation History" if failed else "All delivered")

        # ---- daily new bookings (last 30 days) for the area chart and sparklines
        start = today - timedelta(days=29)
        with self.service.db.read() as conn:
            counts = dict(conn.execute(
                "SELECT substr(created_at, 1, 10) AS d, COUNT(*) FROM allocations "
                "WHERE substr(created_at, 1, 10) >= ? GROUP BY d", (start.isoformat(),)).fetchall())
        days = [start + timedelta(days=i) for i in range(30)]
        series = [counts.get(d.isoformat(), 0) for d in days]
        self.area.set_points([(d.strftime("%d %b"), n) for d, n in zip(days, series)])
        self.trend_total.setText(f"{sum(series)}  bookings")
        last7, prev7 = sum(series[-7:]), sum(series[-14:-7])
        if prev7:
            change = round(100 * (last7 - prev7) / prev7)
            self.trend_note.set(f"{'▲' if change >= 0 else '▼'} {abs(change)}% vs last week",
                                "success" if change >= 0 else "error")
        else:
            self.trend_note.set(f"{last7} this week", "info")
        self.k_active.set_trend(series[-14:])

        shifts = len(self.service.list_shifts())
        rows = []
        for cat in self.service.list_categories():
            total = len(self.service.list_pcs(cat.id)) * shifts
            booked = sum(len(v) for v in self.service.get_shift_status_for_date(cat.id, today).values())
            rows.append((cat.name, booked, total))
        self.chart.set_rows(rows)
        used, cap = sum(r[1] for r in rows), sum(r[2] for r in rows)
        self.gauge.set_value(used / cap if cap else 0, caption=f"{used} of {cap} machine-shifts booked today")

        while self.recent_box.count():
            w = self.recent_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        recent = sorted(self.service.search_allocations(include_cancelled=False),
                        key=lambda a: a.created_at, reverse=True)[:6]
        if not recent:
            self.recent_box.addWidget(Text("No bookings yet. Use New booking to add one.", "body", "muted"))
        for a in recent:
            self.recent_box.addWidget(_RecentRow(a))


class _RecentRow(QWidget):
    """List row in the style of sample 5: check circle, two lines, coloured dot."""

    def __init__(self, a, parent=None):
        super().__init__(parent)
        self.status = a.display_status()
        self.setMinimumHeight(54)
        line = QHBoxLayout(self)
        line.setContentsMargins(46, 6, 14, 6)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(Text(f"{a.candidate_name}  ·  {a.course}", "body_strong"))
        col.addWidget(Text(f"{a.pc_label} {a.ip_address}  ·  {date_utils.format_display_date(a.starting_date)}"
                           f" → {date_utils.format_display_date(a.ending_date)}", "small", "muted"))
        line.addLayout(col, 1)
        line.addWidget(StatusBadge(self.status, "success" if self.status == "Active" else "muted"))

    def paintEvent(self, _e):
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QPainter, QPen
        from components.icons import draw_icon
        from design.theme import theme
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(tm.color("border"), 1))
        p.setBrush(tm.color("surface2", 200))
        p.drawRoundedRect(r, 12, 12)
        c = QPointF(r.left() + 23, r.center().y())
        key = "accent" if self.status == "Active" else "muted"
        p.setPen(QPen(tm.color(key), 1.6))
        p.setBrush(tm.color(key, 30))
        p.drawEllipse(c, 11, 11)
        draw_icon(p, "check", QRectF(c.x() - 7, c.y() - 7, 14, 14), tm.color(key), 2)


class MachinesPage(QWidget):
    """Category picker + the V2 PC/shift availability grid (kept intact)."""
    data_changed = Signal()

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 8, 6, 0)
        top = QHBoxLayout()
        top.setContentsMargins(30, 12, 30, 0)
        top.addWidget(Text("Machines", "title"))
        top.addStretch(1)
        top.addWidget(Text("Category", "caption", "muted"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(220)
        top.addWidget(self.combo)
        lay.addLayout(top)
        self.screen = PCSelectionScreen(service)
        self.screen.back_button.hide()
        self.screen.data_changed.connect(self.data_changed.emit)
        lay.addWidget(self.screen, 1)
        self.combo.currentIndexChanged.connect(self._load)
        self.reload_categories()

    def reload_categories(self):
        current = self.combo.currentData()
        self.combo.blockSignals(True)
        self.combo.clear()
        for cat in self.service.list_categories():
            self.combo.addItem(cat.name, cat.id)
        i = self.combo.findData(current)
        self.combo.setCurrentIndex(i if i >= 0 else 0)
        self.combo.blockSignals(False)
        self._load()

    def open_category(self, category_id):
        i = self.combo.findData(category_id)
        if i >= 0:
            self.combo.setCurrentIndex(i)
        self._load()

    def _load(self):
        cid = self.combo.currentData()
        if cid is not None:
            self.screen.load_category(cid)

    def refresh(self):
        self.screen.refresh()
