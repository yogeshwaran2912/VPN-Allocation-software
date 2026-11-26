"""Monthly report: bookings, machine usage by category / shift and top
courses, with month navigation and Excel export."""
from datetime import date

from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from components.widgets import (
    AuroraButton, BarChart, FlowGrid, KPIWidget, PremiumCard, RingGauge, Text, card_header,
)
from services import monthly_service
from ui.pages.booking_pages import _scroll


class MonthlyPage(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        today = date.today()
        self.year, self.month = today.year, today.month
        self.summary = None
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 18, 24, 18)
        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(16)
        outer.addWidget(_scroll(inner))

        head = QHBoxLayout()
        prev = AuroraButton("", "secondary", icon="back")
        prev.setToolTip("Previous month")
        prev.setFixedWidth(52)
        prev.clicked.connect(lambda: self.go(-1))
        nxt = AuroraButton("", "secondary", icon="arrow_right")
        nxt.setToolTip("Next month")
        nxt.setFixedWidth(52)
        nxt.clicked.connect(lambda: self.go(1))
        self.title = Text("", "title")
        head.addWidget(prev)
        head.addWidget(self.title)
        head.addWidget(nxt)
        this = AuroraButton("This month", "ghost")
        this.clicked.connect(self.this_month)
        head.addWidget(this)
        head.addStretch(1)
        export = AuroraButton("Export to Excel", "primary", icon="reports")
        export.clicked.connect(self.export)
        head.addWidget(export)
        body.addLayout(head)

        self.k_new = KPIWidget("New bookings", accent="accent", icon="user")
        self.k_running = KPIWidget("Running this month", accent="success", icon="calendar")
        self.k_usage = KPIWidget("Machine usage", accent="cyan", icon="machines")
        self.k_cancel = KPIWidget("Cancellations", accent="pink", icon="alert")
        self.k_busiest = KPIWidget("Busiest shift", accent="gold", icon="history")
        body.addWidget(FlowGrid((self.k_new, self.k_running, self.k_usage, self.k_cancel, self.k_busiest),
                                min_width=175, spacing=14))

        row_cards = []
        gauge_card = PremiumCard()
        gauge_card.body.addWidget(card_header("machines", "Overall usage", "All machines, whole month", "pink"))
        self.gauge = RingGauge(size=220)
        gauge_card.body.addWidget(self.gauge, 1)
        row_cards.append(gauge_card)
        self.cat_chart = BarChart()
        self.shift_chart = BarChart()
        for chart, icon, key, title, sub in (
                (self.cat_chart, "dashboard", "cyan", "Usage by category", "Machine-shift-days used out of available"),
                (self.shift_chart, "history", "accent", "Busiest shifts", "Machine-days used in each shift")):
            card = PremiumCard()
            card.body.addWidget(card_header(icon, title, sub, key))
            card.body.addWidget(chart)
            card.body.addStretch(1)
            row_cards.append(card)
        body.addWidget(FlowGrid(row_cards, min_width=300))

        self.course_card = PremiumCard()
        self.course_card.body.addWidget(card_header("reports", "Bookings by course", "Most booked courses this month",
                                                    "gold"))
        self.course_chart = BarChart(show_total=False)
        self.course_card.body.addWidget(self.course_chart)
        body.addWidget(self.course_card)
        body.addStretch(1)

    def this_month(self):
        today = date.today()
        self.year, self.month = today.year, today.month
        self.refresh()

    def go(self, delta):
        self.year, self.month = monthly_service.shift_month(self.year, self.month, delta)
        self.refresh()

    def refresh(self):
        s = monthly_service.month_summary(self.db, self.year, self.month)
        self.summary = s
        self.title.setText(s.title)
        self.k_new.set_value(s.new_bookings, "Bookings made this month")
        self.k_running.set_value(s.running_bookings, f"{s.candidates} different candidates")
        self.k_usage.set_value(f"{s.utilisation}%", f"{s.used} of {s.capacity} machine-shift-days")
        self.k_cancel.set_value(s.cancellations, "Cancelled this month")
        busiest = s.busiest_shift
        if busiest:
            label = busiest[0].split(" · ")
            self.k_busiest.set_value(label[0], label[1] if len(label) > 1 else f"{busiest[1]} machine-days")
        else:
            self.k_busiest.set_value("—", "No bookings this month")
        self.gauge.set_value(s.utilisation / 100, f"{s.utilisation}%", f"{s.used} of {s.capacity} machine-shift-days")
        self.cat_chart.set_rows(s.by_category)
        self.shift_chart.set_rows([(label.split(" · ")[0], used, cap) for label, used, cap in s.by_shift])
        top = s.by_course[:8]
        most = max([n for _, n in top], default=0)
        self.course_chart.set_rows([(c, n, most) for c, n in top])

    def export(self):
        if self.summary is None:
            self.refresh()
        name = f"monthly_report_{self.year}_{self.month:02d}.xlsx"
        path, _ = QFileDialog.getSaveFileName(self, "Export Monthly Report", name, "Excel Workbook (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            monthly_service.export_month_to_excel(self.summary, path)
        except PermissionError:
            QMessageBox.warning(self, "Export Failed", "Close the file in Excel and try again.")
            return
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
            return
        QMessageBox.information(self, "Export Complete", f"Monthly report saved:\n{path}")


class ReportsHub(QWidget):
    """Reports page: detailed reports and the monthly summary as two tabs."""

    def __init__(self, reports_screen, monthly_page, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QTabWidget
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 8, 6, 0)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(monthly_page, "Monthly summary")
        self.tabs.addTab(reports_screen, "Detailed reports")
        self.tabs.currentChanged.connect(lambda i: monthly_page.refresh() if i == 0 else None)
        lay.addWidget(self.tabs)
        self.monthly = monthly_page
        self.reports = reports_screen

    def refresh(self):
        if self.tabs.currentIndex() == 0:
            self.monthly.refresh()
