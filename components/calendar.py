"""AuroraCalendar: a modern, theme-aware calendar for every date picker.

- Round day cells: filled accent circle for the selected day, accent ring for
  today, soft highlight under the mouse.
- Days outside the allowed range (e.g. past dates) and days of the previous /
  next month are faded, so it is obvious what can be picked.
- Clean month / year header with drawn arrow buttons, short weekday names.
- Footer showing the chosen date in words, plus a one-click "Today" button.
Repaints itself when the light / dark theme or accent changes.
"""
from PySide6.QtCore import QDate, QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap, QTextCharFormat
from PySide6.QtWidgets import (
    QCalendarWidget, QHBoxLayout, QPushButton, QTableView, QToolButton, QWidget,
)

from components.icons import draw_icon
from design.theme import theme


def _arrow_icon(name, color):
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(QSize(20 * scale, 20 * scale))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(scale, scale)
        draw_icon(p, name, QRectF(0, 0, 20, 20), color, 2.6)
        p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    return icon


class AuroraCalendar(QCalendarWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = None
        self._cells = {}
        self.setGridVisible(False)
        self.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
        self.setFirstDayOfWeek(Qt.Monday)
        self.setMinimumSize(348, 352)

        self.nav = self.findChild(QWidget, "qt_calendar_navigationbar")
        self.prev_btn = self.findChild(QToolButton, "qt_calendar_prevmonth")
        self.next_btn = self.findChild(QToolButton, "qt_calendar_nextmonth")
        self.month_btn = self.findChild(QToolButton, "qt_calendar_monthbutton")
        self.year_btn = self.findChild(QToolButton, "qt_calendar_yearbutton")
        for b, tip in ((self.prev_btn, "Previous month"), (self.next_btn, "Next month")):
            if b is not None:
                b.setToolTip(tip)
                b.setIconSize(QSize(20, 20))
                b.setFixedSize(34, 34)
                b.setCursor(Qt.PointingHandCursor)
        for b in (self.month_btn, self.year_btn):
            if b is not None:
                b.setCursor(Qt.PointingHandCursor)
        if self.nav is not None:
            self.nav.setMinimumHeight(52)

        self.view = self.findChild(QTableView, "qt_calendar_calendarview")
        if self.view is not None:
            self.view.setMouseTracking(True)
            self.view.viewport().setMouseTracking(True)
            self.view.viewport().installEventFilter(self)
            self.view.setCursor(Qt.PointingHandCursor)

        # ---- footer: chosen date in words + Today button
        footer = QWidget()
        footer.setObjectName("auroraCalendarFooter")
        row = QHBoxLayout(footer)
        row.setContentsMargins(14, 6, 10, 10)
        from components.widgets import Text  # local: widgets imports nothing from here
        self.summary = Text("", "small", "text2")
        row.addWidget(self.summary, 1)
        self.today_btn = QPushButton("Today")
        self.today_btn.setObjectName("calendarToday")
        self.today_btn.setCursor(Qt.PointingHandCursor)
        self.today_btn.setToolTip("Jump to today's date")
        self.today_btn.clicked.connect(self.go_today)
        row.addWidget(self.today_btn)
        self.layout().addWidget(footer)

        self.selectionChanged.connect(self._update_summary)
        theme().changed.connect(self._restyle)
        self._restyle()
        self._update_summary()

    # ------------------------------------------------------------ helpers
    def go_today(self):
        today = QDate.currentDate()
        if self.minimumDate() <= today <= self.maximumDate():
            self.setSelectedDate(today)
            self.clicked.emit(today)  # closes the popup and updates the date field
        else:
            self.setCurrentPage(today.year(), today.month())

    def showEvent(self, e):  # QDateEdit sets the range from C++, so re-check on open
        self._sync_today_btn()
        self._update_summary()
        super().showEvent(e)

    def _sync_today_btn(self):
        today = QDate.currentDate()
        self.today_btn.setEnabled(self.minimumDate() <= today <= self.maximumDate())

    def _update_summary(self):
        self.summary.setText(self.selectedDate().toString("dddd, d MMMM yyyy"))

    def _restyle(self):
        tm = theme()
        t = tm.tokens
        self.setStyleSheet(f"""
QCalendarWidget {{ background: {t['surface1']}; border: 1px solid {t['border_strong']}; border-radius: 12px; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {t['surface1']}; border: none;
    border-bottom: 1px solid {t['border']}; padding: 6px 6px; }}
QCalendarWidget QToolButton {{ color: {t['text']}; background: transparent; border: none; border-radius: 8px;
    font-size: 11.5pt; font-weight: 600; padding: 4px 10px; margin: 0 2px; }}
QCalendarWidget QToolButton:hover {{ background: {t['surface3']}; color: {t['accent']}; }}
QCalendarWidget QToolButton:pressed {{ background: {tm.hex('selection')}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
QCalendarWidget QToolButton#qt_calendar_prevmonth, QCalendarWidget QToolButton#qt_calendar_nextmonth {{
    qproperty-iconSize: 18px 18px; background: {t['surface3']}; border-radius: 17px; padding: 0; margin: 0 4px;
    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; }}
QCalendarWidget QToolButton#qt_calendar_prevmonth:hover, QCalendarWidget QToolButton#qt_calendar_nextmonth:hover {{
    background: {t['accent']}; }}
QCalendarWidget QMenu {{ background: {t['surface2']}; border: 1px solid {t['border']}; padding: 4px; }}
QCalendarWidget QMenu::item {{ padding: 6px 18px; border-radius: 6px; color: {t['text']}; }}
QCalendarWidget QMenu::item:selected {{ background: {t['accent']}; color: {t['on_accent']}; }}
QCalendarWidget QSpinBox {{ background: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['accent']};
    border-radius: 6px; padding: 2px 6px; font-size: 11pt; min-height: 26px;
    selection-background-color: {t['accent']}; selection-color: {t['on_accent']}; }}
QCalendarWidget QAbstractItemView {{ background: {t['surface1']}; border: none; outline: 0;
    selection-background-color: transparent; selection-color: {t['text']}; }}
QWidget#auroraCalendarFooter {{ background: {t['surface1']}; border-top: 1px solid {t['border']}; }}
QPushButton#calendarToday {{ background: {tm.color('accent', 40).name(QColor.HexArgb)}; color: {t['accent']};
    border: 1px solid {t['accent']}; border-radius: 8px; padding: 5px 16px; font-weight: 600; min-height: 16px; }}
QPushButton#calendarToday:hover {{ background: {t['accent']}; color: {t['on_accent']}; }}
QPushButton#calendarToday:disabled {{ background: transparent; color: {t['disabled_text']}; border-color: {t['border']}; }}
""")
        if self.prev_btn is not None:
            self.prev_btn.setIcon(_arrow_icon("back", tm.color("text")))
        if self.next_btn is not None:
            self.next_btn.setIcon(_arrow_icon("arrow_right", tm.color("text")))
        head = QTextCharFormat()
        head.setForeground(QBrush(tm.color("muted")))
        head.setBackground(QBrush(tm.color("surface1")))
        f = tm.font("caption")
        head.setFont(f)
        self.setHeaderTextFormat(head)
        plain = QTextCharFormat()  # stop Qt's default red weekend headers
        plain.setForeground(QBrush(tm.color("muted")))
        for day in (Qt.Saturday, Qt.Sunday):
            self.setWeekdayTextFormat(day, plain)
        if self.view is not None:
            self.view.viewport().update()

    # ------------------------------------------------------------ hover
    def eventFilter(self, obj, e):
        if self.view is not None and obj is self.view.viewport():
            if e.type() == QEvent.MouseMove:
                pos = QPointF(e.position())
                hit = next((d for d, r in self._cells.items() if r.contains(pos)), None)
                if hit != self._hover:
                    self._hover = hit
                    obj.update()
            elif e.type() == QEvent.Leave and self._hover is not None:
                self._hover = None
                obj.update()
        return super().eventFilter(obj, e)

    # ------------------------------------------------------------ painting
    def paintCell(self, p, rect, d):  # noqa: N802 (Qt override)
        tm = theme()
        self._cells[d] = QRectF(rect)
        if len(self._cells) > 60:  # keep only the visible page
            self._cells = {k: v for k, v in self._cells.items()
                           if abs(k.daysTo(d)) <= 45}
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(rect, tm.color("surface1"))
        in_month = d.month() == self.monthShown() and d.year() == self.yearShown()
        enabled = self.minimumDate() <= d <= self.maximumDate()
        selected = d == self.selectedDate()
        today = d == QDate.currentDate()
        hover = d == self._hover and enabled and not selected

        s = min(rect.width(), rect.height()) - 6
        cell = QRectF(rect.center().x() - s / 2 + 0.5, rect.center().y() - s / 2 + 0.5, s, s)
        if selected and enabled:
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("accent"))
            p.drawEllipse(cell)
        elif hover:
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("surface3"))
            p.drawEllipse(cell)
        if today and not selected:
            p.setPen(tm.color("accent"))
            p.setBrush(Qt.NoBrush)
            pen = p.pen()
            pen.setWidthF(1.6)
            p.setPen(pen)
            p.drawEllipse(cell.adjusted(1, 1, -1, -1))

        font = tm.font("body_strong" if (selected or today) else "body")
        p.setFont(font)
        if selected and enabled:
            color = tm.color("on_accent")
        elif not enabled:
            color = tm.color("disabled_text")
        elif not in_month:
            color = tm.color("muted")
        elif today:
            color = tm.color("accent")
        elif d.dayOfWeek() in (6, 7):
            color = tm.color("text2")
        else:
            color = tm.color("text")
        p.setPen(color)
        p.drawText(cell, Qt.AlignCenter, str(d.day()))
        if today and selected:  # small dot keeps "today" visible when it is also selected
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("on_accent"))
            p.drawEllipse(QPointF(cell.center().x(), cell.bottom() - 6), 2, 2)
        p.restore()


def beautify(date_edit):
    """Give a QDateEdit the AuroraCalendar popup (keeps its date range)."""
    lo, hi = date_edit.minimumDate(), date_edit.maximumDate()
    cal = AuroraCalendar()
    date_edit.setCalendarPopup(True)
    date_edit.setCalendarWidget(cal)
    date_edit.setDateRange(lo, hi)
    cal._sync_today_btn()
    return date_edit
