"""V3 phone-first booking flow:

SearchHomePage  ->  BookingStatusPage  (phone already holds an open slot)
                ->  BookingFormPage -> SlotSelectionPage -> BookingStatusPage (confirmed)
"""
from datetime import date, timedelta

from PySide6.QtCore import QDate, QRectF, QRegularExpression, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLineEdit,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

import config
from components.branding import draw_logo, has_logo
from components.icons import draw_icon
from components.widgets import (
    AuroraButton, DetailGrid, EmptyState, PremiumCard, SearchBar, StatusBadge, StepIndicator, Text, _mix,
)
from design.theme import RADIUS, theme
from services import date_utils
from services.booking_service import (
    BOOKING_DAYS, ActiveBookingError, BookingRequest, ending_date_for,
)
from services.validation import ConflictError, ValidationError, normalize_whitespace, validate_gmail
from ui.widgets import QT_DISPLAY_DATE, from_qdate, to_qdate

fmt = date_utils.format_display_date


def _page():
    w = QWidget()
    w.setObjectName("page")
    return w


def _scroll(inner):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner.setObjectName("scrollContent")
    area.setWidget(inner)
    return area


def _header(title, subtitle, back_handler):
    row = QHBoxLayout()
    row.setSpacing(14)
    back = AuroraButton("Back", "ghost", icon="back")
    back.setToolTip("Back to search (Esc)")
    back.setShortcut(Qt.Key_Escape)
    back.clicked.connect(back_handler)
    col = QVBoxLayout()
    col.setSpacing(2)
    t = Text(title, "title")
    s = Text(subtitle, "body", "muted", wrap=True)
    col.addWidget(t)
    col.addWidget(s)
    row.addWidget(back, 0, Qt.AlignTop)
    row.addLayout(col, 1)
    return row, t, s


class Field(QWidget):
    """Label + input + inline validation message."""

    def __init__(self, label, widget, required=False, hint=""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = Text(label + ("  *" if required else ""), "caption", "text2")
        lay.addWidget(head)
        lay.addWidget(widget)
        self.widget = widget
        self.message = Text(hint, "small", "muted", wrap=True)
        self.hint = hint
        lay.addWidget(self.message)

    def set_error(self, text):
        self.widget.setProperty("invalid", bool(text))
        self.widget.style().unpolish(self.widget)
        self.widget.style().polish(self.widget)
        self.message.setText(text or self.hint)
        self.message.set_color("error" if text else "muted")


# =================================================================== search
HOW_IT_WORKS = (
    ("search", "1. Type the phone number", "Indian: the 10-digit mobile number. Other countries: + and the "
                                           "country code first (e.g. +971 50 123 4567). Press Enter."),
    ("user", "2. Fill in the details", "Name, Gmail ID, course and starting date. The ending date fills itself."),
    ("machines", "3. Pick a free machine", "Click any green tile, then Confirm. Email and WhatsApp go out automatically."),
)


class SearchHomePage(QWidget):
    search_requested = Signal(str)
    help_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(2)
        col = QVBoxLayout()
        col.setSpacing(14)
        col.setAlignment(Qt.AlignHCenter)
        self.steps = StepIndicator(0)
        col.addWidget(self.steps, 0, Qt.AlignHCenter)
        col.addSpacing(10)
        if has_logo():
            self.logo = QWidget()
            self.logo.setFixedSize(84, 84)
            self.logo.setToolTip(f"{config.COMPANY_NAME}: {config.COMPANY_TAGLINE}")
            self.logo.paintEvent = lambda e, w=self.logo: self._paint_logo(w)
            col.addWidget(self.logo, 0, Qt.AlignHCenter)
        self.kicker = Text(f"{config.COMPANY_NAME.upper()}  ·  LAB SLOT BOOKING", "caption", "accent")
        self.kicker.setAlignment(Qt.AlignCenter)
        title = Text("Search by phone number", "display")
        title.setAlignment(Qt.AlignCenter)
        sub = Text("Type a phone number to see an existing booking, or to book a new slot.", "body", "muted",
                   wrap=True)
        sub.setAlignment(Qt.AlignCenter)
        title.setWordWrap(True)
        self.search = SearchBar()
        self.search.submitted.connect(self._submit)
        self.search.edit.textChanged.connect(self._update_counter)
        self.counter = Text("", "body_strong", "muted")
        self.counter.setAlignment(Qt.AlignCenter)
        self.error = Text("", "body_strong", "error", wrap=True)
        self.error.setAlignment(Qt.AlignCenter)
        self.error.hide()  # only takes space when there is a message
        # Wrapping labels get the full width (text is centred inside), so their
        # second line is never cut off.
        col.addWidget(self.kicker, 0, Qt.AlignHCenter)
        col.addWidget(title)
        col.addWidget(sub)
        self.gap = col.addSpacing(18)
        col.addWidget(self.search, 0, Qt.AlignHCenter)
        col.addWidget(self.counter, 0, Qt.AlignHCenter)
        col.addWidget(self.error)
        self.hint = Text("Enter = search   ·   Ctrl+K = back to this search   ·   F1 = help", "small", "muted",
                         wrap=True)
        self.hint.setAlignment(Qt.AlignCenter)
        col.addWidget(self.hint)
        outer.addLayout(col)
        outer.addSpacing(24)
        self.compact = False

        # ---- "How it works" strip, so first-time users know the whole flow
        how = QHBoxLayout()
        how.setSpacing(14)
        how.addStretch(1)
        self.how_cards = []
        for icon, head, text in HOW_IT_WORKS:
            card = PremiumCard(padding=theme().space("lg"))
            card.setMinimumWidth(200)
            card.setMaximumWidth(280)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            top = QHBoxLayout()
            top.setSpacing(10)
            badge = QWidget()
            badge.setFixedSize(30, 30)
            badge.paintEvent = lambda e, w=badge, ic=icon: self._paint_badge(w, ic)
            top.addWidget(badge)
            top.addWidget(Text(head, "body_strong", wrap=True), 1)
            card.body.addLayout(top)
            card.body.addWidget(Text(text, "small", "text2", wrap=True))
            how.addWidget(card)
            self.how_cards.append(card)
        how.addStretch(1)
        outer.addLayout(how)
        guide_row = QHBoxLayout()
        guide_row.addStretch(1)
        self.guide_button = AuroraButton("New here? Open the step-by-step guide", "ghost", icon="help")
        self.guide_button.clicked.connect(self.help_requested.emit)
        guide_row.addWidget(self.guide_button)
        guide_row.addStretch(1)
        outer.addLayout(guide_row)
        outer.addStretch(3)
        self._update_counter("")

    @staticmethod
    def _paint_logo(w):
        p = QPainter(w)
        p.setRenderHint(QPainter.Antialiasing)
        draw_logo(p, QRectF(w.rect()))

    @staticmethod
    def _paint_badge(w, icon):
        tm = theme()
        p = QPainter(w)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("accent", 34))
        p.drawEllipse(QRectF(w.rect()).adjusted(1, 1, -1, -1))
        draw_icon(p, icon, QRectF(7, 7, 16, 16), tm.color("accent"))

    def _update_counter(self, text):
        from services.validation import INTL_MAX, INTL_MIN, normalize_phone, validate_phone
        phone = normalize_phone(text)
        digits = sum(ch.isdigit() for ch in phone)
        if not text:
            self.counter.setText("India: 10 digits   ·   Other countries: + and country code (e.g. +971…)")
            self.counter.set_color("muted")
        elif phone.startswith("+"):
            if validate_phone(phone) is None:
                self.counter.setText(f"✓  International number ({digits} digits). Press Enter to search")
                self.counter.set_color("success")
            else:
                self.counter.setText(f"International number: {digits} digits typed  ·  "
                                     f"needs {INTL_MIN} to {INTL_MAX} after +")
                self.counter.set_color("text2")
        elif digits < 10:
            self.counter.setText(f"{digits} of 10 digits typed  ·  {10 - digits} more to go")
            self.counter.set_color("text2")
        elif digits == 10:
            self.counter.setText("✓  10 digits. Press Enter to search")
            self.counter.set_color("success")
        else:
            self.counter.setText("More than 10 digits: for another country, start with + and the country code")
            self.counter.set_color("warning")
        if text:
            self._set_error("")

    def _set_error(self, text):
        self.error.setText(text)
        self.error.setVisible(bool(text))

    # ------------------------------------------------------- responsive
    def set_compact(self, compact):
        """Short screens: hide the logo and the 'How it works' strip so the
        search stays in the middle without squashing anything."""
        self.compact = compact
        self._apply_layout()

    def _apply_layout(self):
        w = self.width()
        roomy = not self.compact
        if hasattr(self, "logo"):
            self.logo.setVisible(roomy)
        self.kicker.setVisible(roomy)
        cards = roomy and w >= 720
        for c in self.how_cards:
            c.setVisible(cards)
        self.hint.setVisible(w >= 520)

    def resizeEvent(self, e):
        w = self.width()
        self.search.setFixedWidth(min(720, max(300, w - 64)))
        self.steps.setFixedWidth(min(640, max(380, w - 64)))
        super().resizeEvent(e)
        self._apply_layout()

    def reset(self):
        self.search.setText("")
        self._set_error("")
        self.search.edit.setFocus()

    def show_error(self, text):
        self._set_error(text)
        self.search.edit.setFocus()
        self.search.edit.selectAll()

    def _submit(self, phone):
        self._set_error("")
        from services.validation import normalize_phone, validate_phone
        if not phone:
            self.show_error("Please type the candidate's phone number first.")
            return
        error = validate_phone(normalize_phone(phone))
        if error:
            self.show_error(error)
            return
        self.search_requested.emit(normalize_phone(phone))


# ================================================================== status
class BookingStatusPage(QWidget):
    back_requested = Signal()
    history_requested = Signal()
    whatsapp_requested = Signal()
    gmail_requested = Signal()
    copy_requested = Signal()
    slip_requested = Signal()
    change_requested = Signal()
    vpn_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.phone = ""
        self.allocation_id = None
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        outer.setSpacing(20)
        head, self.title, self.subtitle = _header("Booking found", "", self.back_requested.emit)
        outer.addLayout(head)
        self.steps = StepIndicator(3)
        outer.addWidget(self.steps, 0, Qt.AlignHCenter)

        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(18)

        # ---- category 1: slot lock notice
        self.notice = PremiumCard(accent="warning")
        top = QHBoxLayout()
        self.notice_badge = StatusBadge("1 slot booked", "warning")
        top.addWidget(self.notice_badge)
        top.addStretch(1)
        self.notice.body.addLayout(top)
        self.notice_title = Text("", "section", wrap=True)
        self.notice_text = Text("", "body", "text2", wrap=True)
        self.notice.body.addWidget(self.notice_title)
        self.notice.body.addWidget(self.notice_text)
        dates = QHBoxLayout()
        dates.setSpacing(36)
        self.end_value = self._metric(dates, "SLOT ENDS ON", "gold")
        self.days_value = self._metric(dates, "DAYS REMAINING", "accent")
        self.next_value = self._metric(dates, "NEXT BOOKING FROM", "text")
        dates.addStretch(1)
        self.notice.body.addLayout(dates)
        body.addWidget(self.notice)

        # ---- category 2: details
        self.details_card = PremiumCard()
        row = QHBoxLayout()
        row.addWidget(Text("Candidate & slot details", "section"))
        row.addStretch(1)
        self.status_badge = StatusBadge("Active", "success")
        row.addWidget(self.status_badge)
        self.details_card.body.addLayout(row)
        self.details = DetailGrid(columns=3)
        self.details_card.body.addWidget(self.details)
        body.addWidget(self.details_card)

        # ---- slot days: one glowing PC per day, X = day completed
        from components.widgets import DayTrackerCard
        self.days_card = DayTrackerCard("Slot days")
        body.addWidget(self.days_card)

        # ---- send / print / change
        self.send_card = PremiumCard(accent="success")
        srow = QHBoxLayout()
        scol = QVBoxLayout()
        scol.setSpacing(2)
        scol.addWidget(Text("Send to candidate", "section"))
        self.send_hint = Text("", "small", "muted", wrap=True)
        scol.addWidget(self.send_hint)
        srow.addLayout(scol, 1)
        self.whatsapp_button = AuroraButton("Send on WhatsApp", "primary", icon="chat")
        self.whatsapp_button.setToolTip("Opens WhatsApp with the message already typed. Press Enter there.")
        self.whatsapp_button.clicked.connect(self.whatsapp_requested.emit)
        self.gmail_button = AuroraButton("Send on Gmail", "secondary", icon="mail")
        self.gmail_button.setToolTip("Opens Gmail with the email already written. Click Send there.")
        self.gmail_button.clicked.connect(self.gmail_requested.emit)
        self.copy_button = AuroraButton("Copy message", "secondary", icon="mail")
        self.copy_button.clicked.connect(self.copy_requested.emit)
        self.vpn_button = AuroraButton("VPN document", "secondary", icon="reports")
        self.vpn_button.setToolTip("Copies the course's VPN document and shows it in File Explorer.\n"
                                   "Press Ctrl+V in the WhatsApp chat or Gmail email to attach it.")
        self.vpn_button.clicked.connect(self.vpn_requested.emit)
        self.slip_button = AuroraButton("Booking slip (PDF)", "secondary", icon="reports")
        self.slip_button.setToolTip("Opens a printable PDF slip with the logo")
        self.slip_button.clicked.connect(self.slip_requested.emit)
        self.change_button = AuroraButton("Change booking", "secondary", icon="calendar")
        self.change_button.setToolTip("Extend, change shift or move machine")
        self.change_button.clicked.connect(self.change_requested.emit)
        # Buttons on their own wrapping row so they fit small laptop screens.
        from components.widgets import FlowGrid
        self.send_buttons = FlowGrid([self.whatsapp_button, self.gmail_button, self.vpn_button,
                                      self.copy_button, self.slip_button, self.change_button], min_width=180, spacing=10)
        self.send_card.body.addLayout(srow)
        self.send_card.body.addWidget(self.send_buttons)
        body.addWidget(self.send_card)

        self.delivery = Text("", "small", "muted", wrap=True)
        body.addWidget(self.delivery)
        body.addStretch(1)
        outer.addWidget(_scroll(inner), 1)

        # ---- clear next steps, so nobody has to hunt for what to do now
        actions = QHBoxLayout()
        self.next_hint = Text("", "body", "muted", wrap=True)
        actions.addWidget(self.next_hint, 1)
        self.history_button = AuroraButton("Open in Allocation History", "secondary", icon="history")
        self.history_button.setToolTip("Edit, cancel or resend the email for this booking")
        self.history_button.clicked.connect(self.history_requested.emit)
        self.new_button = AuroraButton("Book next candidate", "primary", icon="search")
        self.new_button.setToolTip("Go back to the phone search (Ctrl+K)")
        self.new_button.clicked.connect(self.back_requested.emit)
        actions.addWidget(self.history_button)
        actions.addWidget(self.new_button)
        outer.addLayout(actions)

    @staticmethod
    def _metric(row, label, color):
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(Text(label, "caption", "muted"))
        value = Text("", "title", color)
        col.addWidget(value)
        row.addLayout(col)
        return value

    def show_booking(self, a, confirmed=False, today=None):
        today = today or date.today()
        upcoming = a.starting_date > today
        left = a.days_left(today)
        self.phone = a.phone
        self.allocation_id = a.id
        self.send_hint.setText(
            "Click Send on WhatsApp, then press Enter in WhatsApp. Gmail opens with the email written: "
            "click Send there (or use Send on Gmail). The VPN document is copied for you: press Ctrl+V "
            "in the WhatsApp chat and in the Gmail email to attach it." if confirmed else
            "Send the booking details again, print the slip, or change the booking.")
        self.steps.setVisible(confirmed)
        if confirmed:
            self.new_button.setText("Book next candidate")
            self.next_hint.setText("All done. Tell the candidate to check WhatsApp and Gmail for the login details.")
        else:
            self.new_button.setText("Search another phone")
            self.next_hint.setText("This phone already has a slot. To change or cancel it, "
                                   "open it in Allocation History.")
        self.new_button.updateGeometry()
        if confirmed:
            self.title.setText("Slot booked successfully")
            self.subtitle.setText("Send the machine login to the candidate on WhatsApp and Gmail below.")
            self.notice.accent = "success"
            self.notice_badge.set("Booking confirmed", "success")
            self.notice_title.setText(f"{a.candidate_name}, your slot on {a.pc_label} is confirmed.")
        else:
            self.title.setText("Booking found")
            self.subtitle.setText(f"Phone {a.phone}")
            self.notice.accent = "warning"
            self.notice_badge.set("1 slot booked", "warning")
            self.notice_title.setText("You have already booked 1 slot.")
        self.notice_text.setText(
            "After completing this slot only you can book another slot. "
            f"This slot runs from {fmt(a.starting_date)} to {fmt(a.ending_date)}.")
        self.notice.update()
        self.end_value.setText(fmt(a.ending_date))
        self.days_value.setText(f"{left} day{'s' if left != 1 else ''}"
                                + (f"  (starts in {(a.starting_date - today).days})" if upcoming else ""))
        self.next_value.setText(fmt(a.ending_date + timedelta(days=1)))
        self.status_badge.set("Upcoming" if upcoming else "Active", "info" if upcoming else "success")

        self.details.set_items([
            ("Name", a.candidate_name), ("Phone", a.phone), ("Gmail ID", a.gmail),
            ("Course", a.course), ("Category", a.category_name), ("Booking ID", f"#{a.id}"),
            ("Allocated system", f"{a.pc_label}  ·  {a.ip_address}", "accent"),
            ("Username", a.pc_username or "Not set"), ("Shift", a.shift_label),
            ("Starting date", fmt(a.starting_date)), ("Ending date", fmt(a.ending_date)),
            ("Exam date", fmt(a.exam_date) if a.exam_date else "Not scheduled"),
            ("Days remaining", str(left), "accent"),
            ("Total days", str((a.ending_date - a.starting_date).days + 1)),
            ("Booked on", a.created_at[:16]),
        ])
        self.days_card.set_booking(a.starting_date, a.ending_date, today)
        self.delivery.setText(
            f"Email: {a.email_status or 'Not sent'}   ·   WhatsApp: {a.whatsapp_status or 'Not sent'}")


# ==================================================================== form
class BookingFormPage(QWidget):
    back_requested = Signal()
    next_requested = Signal(object)  # BookingRequest

    def __init__(self, booking_service, parent=None):
        super().__init__(parent)
        self.booking = booking_service
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        outer.setSpacing(20)
        head, _, _ = _header("New booking",
                             "Fill in the candidate's details. Fields marked * must be filled.",
                             self.back_requested.emit)
        outer.addLayout(head)
        self.steps = StepIndicator(1)
        outer.addWidget(self.steps, 0, Qt.AlignHCenter)

        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 0, 8, 0)
        card = PremiumCard(accent="accent")
        card.setMaximumWidth(980)
        centre = QHBoxLayout()
        centre.addStretch(1)
        centre.addWidget(card, 20)
        centre.addStretch(1)
        body.addLayout(centre)
        body.addStretch(1)
        outer.addWidget(_scroll(inner), 1)

        self.phone = QLineEdit()
        self.phone.setReadOnly(True)
        self.phone.setFocusPolicy(Qt.NoFocus)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Full name as per ID")
        self.name.setMaxLength(80)
        self.gmail = QLineEdit()
        self.gmail.setPlaceholderText("name@gmail.com")
        self.gmail.setMaxLength(120)
        self.gmail.setValidator(QRegularExpressionValidator(QRegularExpression(r"\S*"), self.gmail))
        self.course = QComboBox()
        self.start = self._date_edit()
        self.end = QLineEdit()
        self.end.setReadOnly(True)
        self.end.setFocusPolicy(Qt.NoFocus)
        self.exam_enabled = QCheckBox("Schedule an exam date (optional)")
        self.exam = self._date_edit()
        self.exam.setEnabled(False)

        self.f_phone = Field("Phone number", self.phone, hint="From your search (cannot be changed here)")
        self.f_name = Field("Candidate name", self.name, required=True,
                            hint="Shown in the email and WhatsApp message")
        self.f_gmail = Field("Gmail ID", self.gmail, required=True,
                             hint="The machine login details are sent to this address")
        self.f_course = Field("Course", self.course, required=True,
                              hint="The next screen shows only machines for this course")
        self.f_start = Field("Starting date", self.start, required=True,
                             hint="First day of the slot. Today or later. Click the arrow for a calendar")
        self.f_end = Field("Ending date", self.end, hint=f"Calculated automatically: start + {BOOKING_DAYS} days")
        exam_box = QWidget()
        eb = QVBoxLayout(exam_box)
        eb.setContentsMargins(0, 0, 0, 0)
        eb.setSpacing(8)
        eb.addWidget(self.exam_enabled)
        eb.addWidget(self.exam)
        self.f_exam = Field("Exam date", exam_box, hint="Not compulsory")

        card.body.addWidget(Text("Candidate", "section"))
        g1 = QGridLayout()
        g1.setHorizontalSpacing(20)
        g1.setVerticalSpacing(10)
        g1.addWidget(self.f_phone, 0, 0)
        g1.addWidget(self.f_name, 0, 1)
        g1.addWidget(self.f_gmail, 1, 0)
        g1.addWidget(self.f_course, 1, 1)
        card.body.addLayout(g1)
        card.body.addSpacing(8)
        card.body.addWidget(Text("Booking period", "section"))
        g2 = QGridLayout()
        g2.setHorizontalSpacing(20)
        g2.setVerticalSpacing(10)
        g2.addWidget(self.f_start, 0, 0)
        g2.addWidget(self.f_end, 0, 1)
        g2.addWidget(self.f_exam, 1, 0, 1, 2)
        for g in (g1, g2):
            g.setColumnStretch(0, 1)
            g.setColumnStretch(1, 1)
        card.body.addLayout(g2)

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = AuroraButton("Cancel", "secondary")
        cancel.clicked.connect(self.back_requested.emit)
        self.next_button = AuroraButton("Next: choose slot", "primary", icon="arrow")
        self.next_button.setToolTip("Go to the free machines (Ctrl+Enter)")
        self.next_button.setShortcut("Ctrl+Return")
        self.next_button.clicked.connect(self.submit)
        actions.addWidget(cancel)
        actions.addWidget(self.next_button)
        card.body.addSpacing(6)
        card.body.addLayout(actions)

        self.start.dateChanged.connect(self._update_end)
        self.exam_enabled.toggled.connect(self.exam.setEnabled)
        self.name.returnPressed.connect(self.gmail.setFocus)
        self.gmail.returnPressed.connect(self._gmail_done)
        self.name.textEdited.connect(lambda _: self.f_name.set_error(""))
        self.gmail.textEdited.connect(lambda _: self.f_gmail.set_error(""))
        self.course.currentIndexChanged.connect(lambda _: self.f_course.set_error(""))

    def _gmail_done(self):
        self.course.setFocus()
        if self.course.currentData() is None:
            self.course.showPopup()

    @staticmethod
    def _date_edit():
        from PySide6.QtWidgets import QDateEdit
        from components.calendar import beautify
        d = QDateEdit()
        d.setCalendarPopup(True)
        d.setDisplayFormat(QT_DISPLAY_DATE)
        return beautify(d)

    def start_new(self, phone, known=None, today=None):
        today = today or date.today()
        self.phone.setText(phone)
        name, gmail = known or ("", "")
        self.name.setText(name)
        self.gmail.setText(gmail)
        self.course.clear()
        self.course.addItem("Select a course", None)
        for opt in self.booking.course_options():
            self.course.addItem(opt.label, opt.course)
        self.start.setMinimumDate(to_qdate(today))
        self.start.setDate(to_qdate(today))
        self.exam_enabled.setChecked(False)
        self._update_end()
        for f in (self.f_name, self.f_gmail, self.f_course, self.f_start, self.f_exam):
            f.set_error("")
        self.name.setFocus()

    def _update_end(self):
        start = from_qdate(self.start.date())
        self.end.setText(fmt(ending_date_for(start)))
        self.exam.setMinimumDate(self.start.date())
        if self.exam.date() < self.start.date():
            self.exam.setDate(QDate(self.start.date()).addDays(BOOKING_DAYS))

    def request(self):
        return BookingRequest(
            phone=self.phone.text(), name=normalize_whitespace(self.name.text()),
            gmail=self.gmail.text().strip(), course=self.course.currentData(),
            starting_date=from_qdate(self.start.date()),
            exam_date=from_qdate(self.exam.date()) if self.exam_enabled.isChecked() else None)

    def validate(self):
        r = self.request()
        errors = {
            self.f_name: "" if r.name else "Candidate name is required.",
            self.f_gmail: validate_gmail(r.gmail) or "",
            self.f_course: "" if r.course else "Please select a course.",
            self.f_start: "" if r.starting_date >= date.today() else "Starting date cannot be in the past.",
            self.f_exam: ("" if r.exam_date is None or r.exam_date >= r.starting_date
                          else "Exam date cannot be before the starting date."),
        }
        for f, msg in errors.items():
            f.set_error(msg)
        bad = [f for f, m in errors.items() if m]
        if bad:
            bad[0].widget.setFocus()
            return None
        return r

    def submit(self):
        r = self.validate()
        if r is not None:
            self.next_requested.emit(r)


# =================================================================== slots
class SlotTile(QAbstractButton):
    def __init__(self, slot, parent=None):
        super().__init__(parent)
        self.slot = slot
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(96)
        self.setMinimumWidth(210)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{slot.pc_label}  ·  {slot.ip_address}\n{slot.shift_label}\nClick to select")
        self.setAccessibleName(f"{slot.pc_label} {slot.ip_address} shift {slot.shift_number}")
        theme().changed.connect(self.update)

    def sizeHint(self):
        return QSize(230, 96)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        checked, hover = self.isChecked(), self.underMouse()
        bg = tm.color("surface2") if not checked else _mix(tm.color("surface2"), tm.color("accent"), 0.16)
        border = tm.color("accent") if checked else (tm.color("border_strong") if hover else tm.color("border"))
        p.setPen(QPen(border, 1.6 if checked else 1))
        p.setBrush(bg)
        p.drawRoundedRect(r, RADIUS["md"], RADIUS["md"])
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("success"))
        p.drawEllipse(QRectF(r.left() + 16, r.top() + 20, 8, 8))
        p.setFont(tm.font("body_strong"))
        p.setPen(tm.color("text"))
        p.drawText(QRectF(r.left() + 32, r.top() + 12, r.width() - 70, 24), Qt.AlignVCenter, self.slot.pc_label)
        p.setFont(tm.font("section"))
        p.setPen(tm.color("accent") if checked else tm.color("text"))
        p.drawText(QRectF(r.left() + 16, r.top() + 36, r.width() - 32, 26), Qt.AlignVCenter, self.slot.ip_address)
        p.setFont(tm.font("small"))
        p.setPen(tm.color("muted"))
        p.drawText(QRectF(r.left() + 16, r.top() + 62, r.width() - 32, 22), Qt.AlignVCenter,
                   f"{self.slot.category_name}  ·  Free")
        if checked:
            c = QRectF(r.right() - 34, r.top() + 12, 22, 22)
            p.setBrush(tm.color("accent"))
            p.drawEllipse(c)
            draw_icon(p, "check", c.adjusted(4, 4, -4, -4), tm.color("on_accent"), 2.2)


class TileGrid(QWidget):
    """Responsive grid that re-flows its tiles to the available width."""

    def __init__(self, tiles, parent=None):
        super().__init__(parent)
        self.tiles = tiles
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        self._cols = 0
        self._reflow()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow()

    def _reflow(self):
        cols = max(1, (self.width() + 12) // (230 + 12)) if self.width() > 0 else 4
        if cols == self._cols:
            return
        self._cols = cols
        for t in self.tiles:
            self.grid.removeWidget(t)
        for i, t in enumerate(self.tiles):
            self.grid.addWidget(t, i // cols, i % cols)
        for c in range(max(cols, self.grid.columnCount())):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)


class SlotSelectionPage(QWidget):
    back_requested = Signal()
    booked = Signal(int)
    start_changed = Signal(object)  # date: "Find next free date" moved the start

    def __init__(self, booking_service, parent=None):
        super().__init__(parent)
        self.booking = booking_service
        self.request = None
        self.tiles = []
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        outer.setSpacing(16)
        head, self.title, self.subtitle = _header("Choose a free slot", "", self.back_requested.emit)
        outer.addLayout(head)
        self.steps = StepIndicator(2)
        outer.addWidget(self.steps, 0, Qt.AlignHCenter)
        self.notice = Text("", "body_strong", "info", wrap=True)
        self.notice.hide()
        outer.addWidget(self.notice)

        self.summary = PremiumCard(padding=theme().space("lg"))
        srow = QHBoxLayout()
        self.summary_items = DetailGrid(columns=5)
        srow.addWidget(self.summary_items, 1)
        self.summary.body.addLayout(srow)
        outer.addWidget(self.summary)

        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 8, 0)
        self.content_layout.setSpacing(14)
        outer.addWidget(_scroll(self.content), 1)

        bar = QHBoxLayout()
        self.selection_text = Text(self.PICK_TEXT, "body", "muted", wrap=True)
        bar.addWidget(self.selection_text, 1)
        self.confirm_button = AuroraButton("Confirm booking", "primary", icon="check")
        self.confirm_button.setToolTip("Book the selected machine (Ctrl+Enter)")
        self.confirm_button.setShortcut("Ctrl+Return")
        self.confirm_button.setEnabled(False)
        self.confirm_button.clicked.connect(self.confirm)
        bar.addWidget(self.confirm_button)
        outer.addLayout(bar)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.group.buttonToggled.connect(self._selection_changed)

    PICK_TEXT = "Click a machine below to choose it, then press Confirm booking"

    def load(self, request, notice=""):
        self.request = request
        self.notice.setText(notice)
        self.notice.setVisible(bool(notice))
        end = ending_date_for(request.starting_date)
        self.subtitle.setText("Every machine shown is free for the whole period. "
                              "Pick the shift time that suits the candidate.")
        self.summary_items.set_items([
            ("Candidate", request.name), ("Course", request.course, "accent"),
            ("Starting date", fmt(request.starting_date)), ("Ending date", fmt(end)),
            ("Exam date", fmt(request.exam_date) if request.exam_date else "Not scheduled"),
        ])
        self.refresh()

    def refresh(self):
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for t in self.tiles:
            self.group.removeButton(t)
        self.tiles = []
        self.confirm_button.setEnabled(False)
        self.selection_text.setText(self.PICK_TEXT)
        self.selection_text.set_color("muted")
        slots = self.booking.free_slots(self.request.course, self.request.starting_date)
        if not slots:
            self.content_layout.addWidget(EmptyState(
                "calendar", "No free slots for this period",
                f"Every {self.request.course} machine is booked for at least one day between "
                f"{fmt(self.request.starting_date)} and {fmt(ending_date_for(self.request.starting_date))}. "
                "Click the button below and the software will find the next date that has a free machine."))
            row = QHBoxLayout()
            row.addStretch(1)
            self.find_button = AuroraButton("Find next free date", "primary", icon="calendar")
            self.find_button.clicked.connect(self.find_next_free)
            row.addWidget(self.find_button)
            row.addStretch(1)
            box = QWidget()
            box.setLayout(row)
            self.content_layout.addWidget(box)
            self.content_layout.addStretch(1)
            return
        by_shift = {}
        for s in slots:
            by_shift.setdefault(s.shift_number, []).append(s)
        for number, items in sorted(by_shift.items()):
            head = QHBoxLayout()
            head.addWidget(Text(f"Shift {number}", "section"))
            head.addWidget(Text(items[0].timing_text, "body", "muted"))
            head.addStretch(1)
            head.addWidget(StatusBadge(f"{len(items)} free", "success"))
            box = QWidget()
            box.setLayout(head)
            head.setContentsMargins(0, 6, 0, 0)
            self.content_layout.addWidget(box)
            tiles = [SlotTile(s) for s in items]
            for t in tiles:
                self.group.addButton(t)
            self.tiles += tiles
            self.content_layout.addWidget(TileGrid(tiles))
        self.content_layout.addStretch(1)

    def refresh_keep_selection(self):
        """Another PC booked something: redraw the free machines, keeping the
        staff's choice if that machine is still free."""
        if getattr(self, "request", None) is None:
            return
        chosen = self.selected_slot()
        self.refresh()
        if chosen is not None:
            for t in self.tiles:
                if (t.slot.pc_id, t.slot.shift_number) == (chosen.pc_id, chosen.shift_number):
                    t.setChecked(True)
                    break
            else:
                self.notice.setText(f"{chosen.pc_label} · {chosen.shift_label} was just booked from another "
                                    "PC. Please pick another machine.")
                self.notice.setVisible(True)

    def find_next_free(self):
        from ui.widgets import show_errors
        day = self.booking.next_free_start(self.request.course, self.request.starting_date)
        if day is None:
            show_errors(self, "No Free Dates Found",
                        [f"No {self.request.course} machine is free in the next 60 days.",
                         "Add more machines in Settings → PCs & IP Addresses, or cancel an old booking."])
            return
        old = self.request.starting_date
        self.request.starting_date = day
        notice = f"Starting date moved from {fmt(old)} to {fmt(day)}, the first date with a free machine."
        if self.request.exam_date is not None and self.request.exam_date < day:
            self.request.exam_date = None
            notice += " The exam date was before the new start, so it was cleared. Go Back to set it again."
        self.start_changed.emit(day)
        self.load(self.request, notice)

    def _selection_changed(self, button, checked):
        if checked:
            s = button.slot
            self.selection_text.setText(f"Selected: {s.pc_label}  ·  {s.ip_address}  ·  {s.shift_label}"
                                        "   →  now press Confirm booking")
            self.selection_text.set_color("text")
            self.confirm_button.setEnabled(True)

    def selected_slot(self):
        b = self.group.checkedButton()
        return b.slot if b else None

    def confirm(self):
        from ui.widgets import show_errors
        slot = self.selected_slot()
        if slot is None:
            return
        self.confirm_button.set_loading(True, "Booking…")
        try:
            allocation_id = self.booking.book(self.request, slot)
        except ActiveBookingError as exc:
            show_errors(self, "Slot Already Booked", exc.errors)
            self.confirm_button.set_loading(False, "Confirm booking")
            return
        except ConflictError as exc:
            show_errors(self, "Slot No Longer Free",
                        [c.describe() for c in exc.conflicts] + ["The list has been refreshed. Pick another machine."])
            self.confirm_button.set_loading(False, "Confirm booking")
            self.refresh()
            return
        except ValidationError as exc:
            show_errors(self, "Cannot Book", exc.errors)
            self.confirm_button.set_loading(False, "Confirm booking")
            return
        except Exception as exc:
            from database.shared import SharedDatabaseError
            if not isinstance(exc, SharedDatabaseError):
                raise
            show_errors(self, "Not Saved: No Internet",
                        [str(exc), "The booking was NOT saved. Check the internet and press Confirm booking again."])
            self.confirm_button.set_loading(False, "Confirm booking")
            return
        self.confirm_button.set_loading(False, "Confirm booking")
        self.booked.emit(allocation_id)
