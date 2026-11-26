"""Today board: the morning check on one screen.

Who starts today, who ends today, exams today, who starts tomorrow, machines
under repair, and the WhatsApp reminders waiting to be sent (one click each).
Email reminders go out automatically; their count is shown here."""
from datetime import date, datetime, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from components.widgets import AuroraButton, FlowGrid, KPIWidget, PremiumCard, StatusBadge, Text, card_header
from services import date_utils, maintenance_service, reminder_service
from services.email_service import load_email_settings
from ui import actions
from ui.pages.booking_pages import _scroll

fmt = date_utils.format_display_date


class _Row(QWidget):
    def __init__(self, title, subtitle, buttons=(), badge=None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(Text(title, "body_strong", wrap=True))
        col.addWidget(Text(subtitle, "small", "muted", wrap=True))
        lay.addLayout(col, 1)
        if badge:
            lay.addWidget(StatusBadge(*badge), 0, Qt.AlignVCenter)
        self.buttons = []
        for text, variant, icon, handler in buttons:
            b = AuroraButton(text, variant, icon=icon)
            b.clicked.connect(handler)
            lay.addWidget(b, 0, Qt.AlignVCenter)
            self.buttons.append(b)


class _Section(PremiumCard):
    def __init__(self, title, empty_text, accent=None, icon="calendar", key="accent"):
        super().__init__(accent=accent)
        head = card_header(icon, title, key=key)
        self.title = head.title
        self.count = StatusBadge("0", "muted")
        head.right.addWidget(self.count, 0, Qt.AlignVCenter)
        self.body.addWidget(head)
        self.note = Text("", "small", "muted", wrap=True)
        self.note.hide()
        self.body.addWidget(self.note)
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        self.body.addLayout(self.list)
        self.empty_text = empty_text
        self.rows = []

    def set_rows(self, rows, tone="accent"):
        while self.list.count():
            w = self.list.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = rows
        for r in rows:
            self.list.addWidget(r)
        if not rows:
            self.list.addWidget(Text(self.empty_text, "body", "muted"))
        self.count.set(str(len(rows)), tone if rows else "muted")


class TodayPage(QWidget):
    open_booking = Signal(str)      # phone -> Allocation History search
    message = Signal(str, str)      # text, tone (toast)

    def __init__(self, db, service, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = service
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(18)
        outer.addWidget(_scroll(inner))

        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        self.heading = Text("Today", "display")
        self.subheading = Text("", "body", "muted")
        col.addWidget(self.heading)
        col.addWidget(self.subheading)
        head.addLayout(col, 1)
        refresh = AuroraButton("Refresh", "secondary", icon="history")
        refresh.clicked.connect(self.refresh)
        head.addWidget(refresh, 0, Qt.AlignBottom)
        body.addLayout(head)

        self.k_start = KPIWidget("Starting today", accent="success", icon="user")
        self.k_end = KPIWidget("Ending today", accent="gold", icon="calendar")
        self.k_exam = KPIWidget("Exams today", accent="pink", icon="check")
        self.k_free = KPIWidget("Free right now", accent="cyan", icon="machines")
        self.k_repair = KPIWidget("Under repair", accent="error", icon="alert")
        body.addWidget(FlowGrid((self.k_start, self.k_end, self.k_exam, self.k_free, self.k_repair),
                                min_width=175, spacing=14))

        self.reminders = _Section("WhatsApp reminders to send",
                                  "Nothing to send. All reminders are done.", accent="success",
                                  icon="chat", key="success")
        body.addWidget(self.reminders)

        self.s_start = _Section("Starting today", "No slots start today.", icon="user", key="success")
        self.s_end = _Section("Ending today", "No slots end today.", icon="calendar", key="gold")
        self.s_exam = _Section("Exams today", "No exams today.", icon="check", key="pink")
        self.s_tomorrow = _Section("Starting tomorrow", "No slots start tomorrow.", icon="arrow", key="cyan")
        # Two columns on wide screens, one column on narrow ones.
        body.addWidget(FlowGrid((self.s_start, self.s_end, self.s_exam, self.s_tomorrow), min_width=420))
        self.s_repair = _Section("Machines under repair today", "All machines are working.",
                                 icon="alert", key="error")
        body.addWidget(self.s_repair)
        body.addStretch(1)

    # -------------------------------------------------------------- rows
    def _booking_row(self, a, extra=""):
        sub = f"{a.course} · {a.pc_label} {a.ip_address} · {a.shift_label}"
        if extra:
            sub += f" · {extra}"
        return _Row(f"{a.candidate_name}  ·  {a.phone}", sub, [
            ("WhatsApp", "ghost", "chat", lambda _=False, x=a: self._whatsapp(x)),
            ("Open", "ghost", "history", lambda _=False, p=a.phone: self.open_booking.emit(p)),
        ])

    def _reminder_row(self, r):
        a = r.allocation
        return _Row(f"{a.candidate_name}  ·  {a.phone}", f"{r.title} · {a.course} · {a.ip_address} · {a.shift_label}", [
            ("Send on WhatsApp", "primary", "chat", lambda _=False, x=r: self._send_reminder(x)),
            ("Done", "ghost", "check", lambda _=False, x=r: self._mark_reminder(x)),
        ])

    # ----------------------------------------------------------- actions
    def _whatsapp(self, a):
        self.message.emit(actions.open_whatsapp(self.db, a), "success")

    def _send_reminder(self, r):
        from PySide6.QtCore import QUrl
        from services import whatsapp_web
        text = whatsapp_web.reminder_message(r.allocation, r.kind, actions.company(self.db))
        # Reminders are free text, so they always go through WhatsApp Web / Desktop
        # (Cloud API free text only reaches numbers that messaged in the last 24 h).
        mode = whatsapp_web.get_mode(self.db)
        link_mode = whatsapp_web.MODE_APP if mode == whatsapp_web.MODE_APP else whatsapp_web.MODE_WEB
        url = whatsapp_web.chat_url(r.allocation.phone, text, whatsapp_web.country_code(self.db), link_mode,
                                    whatsapp_web.get_web_url(self.db))
        actions._opener(QUrl(url))
        self._mark_reminder(r, quiet=True)
        self.message.emit(f"WhatsApp opened for {r.allocation.phone}. Press Enter there to send.", "success")

    def _mark_reminder(self, r, quiet=False):
        reminder_service.mark(self.db, r.allocation.id, r.kind, reminder_service.CH_WHATSAPP,
                              reminder_service.SENT if quiet else reminder_service.SKIPPED)
        self.refresh()

    # ------------------------------------------------------------ refresh
    def refresh(self, today=None):
        today = today or date.today()
        tomorrow = today + timedelta(days=1)
        self.subheading.setText(datetime.now().strftime("%A, %d %B %Y") if today == date.today()
                                else today.strftime("%A, %d %B %Y"))
        live = self.service.search_allocations(include_cancelled=False, date_from=today, date_to=tomorrow)
        starting = [a for a in live if a.starting_date == today]
        ending = [a for a in live if a.ending_date == today]
        exams = [a for a in live if a.exam_date == today]
        tomorrow_list = [a for a in live if a.starting_date == tomorrow]
        repairs = maintenance_service.under_repair_on(self.db, today)

        stats = self.service.get_dashboard_stats(today)
        shifts = len(self.service.list_shifts())
        self.k_start.set_value(len(starting), "Give them their machine login")
        self.k_end.set_value(len(ending), "Last day of their slot")
        self.k_exam.set_value(len(exams), "Wish them luck!")
        self.k_free.set_value(max(stats["free_today"] - len(repairs) * shifts, 0),
                              f"of {stats['total_slots']} machine-shifts")
        self.k_repair.set_value(len(repairs), "Not bookable today" if repairs else "All machines working")

        self.s_start.set_rows([self._booking_row(a, f"ends {fmt(a.ending_date)}") for a in starting], "success")
        self.s_end.set_rows([self._booking_row(a) for a in ending], "warning")
        self.s_exam.set_rows([self._booking_row(a) for a in exams], "accent")
        self.s_tomorrow.set_rows([self._booking_row(a) for a in tomorrow_list], "info")
        self.s_repair.set_rows([
            _Row(f"{m.pc_label} · {m.ip_address}  ({m.category_name})",
                 f"Under repair {fmt(m.from_date)} → {fmt(m.to_date)}" + (f" · {m.reason}" if m.reason else ""))
            for m in repairs.values()], "error")

        pending = reminder_service.pending(self.db, reminder_service.CH_WHATSAPP, today)
        if not reminder_service.enabled(self.db):
            pending = []
            note = "Reminders are switched off (Settings → Email)."
        elif not load_email_settings(self.db).ready:
            note = "Email reminders are off until Gmail is set up in Settings → Email."
        else:
            n = reminder_service.sent_today(self.db, reminder_service.CH_EMAIL, today)
            note = f"Email reminders go out automatically ({n} sent today)."
        self.reminders.note.setText(note + "  WhatsApp reminders below: click Send, then press Enter in WhatsApp.")
        self.reminders.note.show()
        self.reminders.set_rows([self._reminder_row(r) for r in pending], "success")
