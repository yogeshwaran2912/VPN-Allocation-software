"""Built-in Help & Guide: plain-language, step-by-step instructions for every
task, a keyboard shortcut list and a "Problems & answers" section.

The text lives in HELP_TOPICS so it is easy to update without touching layout
code. Each topic: key, icon, title, intro, steps (numbered) and tips."""
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget,
)

from components.icons import draw_icon
from components.widgets import AuroraButton, EmptyState, PremiumCard, Text
from design.theme import theme

HELP_TOPICS = [
    {
        "key": "start", "icon": "home", "title": "Start here: what this software does",
        "intro": "This software books lab machines (PCs) for candidates. One booking gives one candidate "
                 "one machine at one shift time, every day for 11 days (the starting date plus 10 days). "
                 "The candidate gets the machine IP, username and password on Gmail and WhatsApp: "
                 "both open with the message already written, you just click Send.",
        "steps": [
            "Use the <b>menu on the left</b> to move between pages. The ☰ button at the bottom "
            "makes the menu smaller.",
            "<b>Home</b>: book a new slot, or check a booking, using the candidate's phone number. "
            "A booking shows one glowing PC per day; a day that is over gets a glowing X.",
            "<b>Dashboard</b>: today's numbers at a glance (active bookings, free slots, exams this week). "
            "Its <b>Today</b> button opens the morning check.",
            "<b>Allocation History</b>: double-click a person to see all their details and slot days; "
            "change, cancel, resend or print a booking.",
            "<b>Reports</b>: the monthly summary (bookings and machine usage) and detailed reports, saved to Excel.",
            "<b>Settings</b>: one-time setup (machines, courses, shift times, email, WhatsApp, backups, staff).",
        ],
        "tips": ["Press <b>F1</b> on any page to open the help for that page.",
                 "The welcome tour can be opened again with the <b>Show welcome tour</b> button above."],
    },
    {
        "key": "book", "icon": "search", "title": "Book a new slot (most common task)",
        "intro": "Booking takes 4 short steps. The step tracker at the top of the screen always shows "
                 "where you are.",
        "steps": [
            "Click <b>Home</b> in the menu (or press <b>Ctrl+K</b>).",
            "Type the candidate's mobile number and press <b>Enter</b>. <b>India</b>: the 10 digits "
            "(+91 in front is also fine). <b>Other countries</b>: type <b>+</b> and the country code first, "
            "for example <b>+971 50 123 4567</b> (UAE), <b>+1 415 555 2671</b> (USA), "
            "<b>+44 7911 123456</b> (UK). Spaces and dashes are fine.",
            "The <b>New booking</b> form opens. Type the <b>candidate name</b> and <b>Gmail ID</b> and "
            "choose the <b>course</b>. If this phone booked before, name and Gmail are filled in already. "
            "Please check them.",
            "Choose the <b>Starting date</b>. The <b>Ending date</b> fills itself (10 days later). "
            "Tick <b>Schedule an exam date</b> only if the exam date is already known.",
            "Click <b>Next: choose slot</b>. You see only machines that are free on every day of the "
            "booking (machines under repair are left out), grouped by shift time.",
            "Click one machine tile (a tick appears on it), then click <b>Confirm booking</b>.",
            "The screen shows <b>Slot booked successfully</b>. Gmail opens in the browser with the email "
            "already written. Click <b>Send</b> there (or use <b>Send on Gmail</b>).",
            "Click <b>Send on WhatsApp</b>. WhatsApp Web opens with the whole message typed in. "
            "Just press <b>Enter</b> there. Use <b>Booking slip (PDF)</b> to print a slip.",
            "<b>VPN document</b>: the course's VPN document (RH199 / RH358 / DO374 VPN Connection) is "
            "copied for you. Press <b>Ctrl+V</b> in the WhatsApp chat and in the Gmail email to attach it, "
            "then send. Lost it? Click <b>VPN document</b> to copy it again (File Explorer also shows it).",
        ],
        "tips": ["No free machines? Click <b>Find next free date</b> and the software finds the next "
                 "date with a free machine for you.",
                 "One phone number can have only <b>one open booking</b> at a time.",
                 "Shortcuts: <b>Ctrl+Enter</b> = Next / Confirm booking, <b>Esc</b> = Back.",
                 "<b>Many PCs / offices</b>: when Settings → <b>Shared Database</b> is connected, every PC "
                 "shows the same bookings. Others' bookings appear within about 5 seconds. The top bar shows "
                 "<b>Live · Shared with all PCs</b>, or <b>Offline</b> when there is no internet (then you can "
                 "look, but new bookings are not saved)."],
    },
    {
        "key": "check", "icon": "user", "title": "Check a candidate's booking",
        "intro": "Use this when a candidate calls and asks about their slot.",
        "steps": [
            "On <b>Home</b>, type the phone number and press <b>Enter</b>.",
            "If the phone has a booking, you see <b>Booking found</b> with the machine and IP, shift, "
            "starting and ending dates, days remaining, and <b>Next booking from</b> (the first date a "
            "new slot can start).",
            "Scroll down to <b>Slot days</b>: one PC per day of the slot. Days that are over show a "
            "glowing <b>X</b> (for example 3 days over = 3 PCs with X).",
            "To change or cancel it, click <b>Open in Allocation History</b>. The booking is "
            "searched for you.",
        ],
        "tips": ["A new slot for the same phone can be booked only after the current slot ends."],
    },
    {
        "key": "today", "icon": "calendar", "title": "Today board and reminders",
        "intro": "Open Today every morning. Everything that needs attention today is on one screen.",
        "steps": [
            "Open <b>Dashboard</b> and click its <b>Today</b> button.",
            "The top shows how many slots start today, end today, exams today, free machines and "
            "machines under repair.",
            "<b>WhatsApp reminders to send</b>: for each candidate click <b>Send on WhatsApp</b>, then press "
            "<b>Enter</b> in WhatsApp. Click <b>Done</b> to skip one.",
            "Lists below show who starts today, ends today, has an exam today and starts tomorrow. "
            "<b>WhatsApp</b> sends them the booking details; <b>Open</b> shows the booking in Allocation History.",
        ],
        "tips": ["Each reminder is sent only once."],
    },
    {
        "key": "change", "icon": "calendar", "title": "Change a booking (extend, shift, machine)",
        "intro": "No need to cancel and book again. Every change is checked for clashes first.",
        "steps": [
            "In <b>Allocation History</b>, select the booking and click <b>Change…</b> "
            "(or click <b>Change booking</b> on the booking screen).",
            "<b>Extend</b>: choose how many extra days. It shows straight away if the machine is free.",
            "<b>Change shift</b>: free shifts have a ✓. Busy ones say who has them. Pick one and click Change shift.",
            "<b>Move machine</b>: free machines for the same course are listed first. Pick one and click Move.",
        ],
        "tips": ["After a change, use <b>Email (Gmail)</b> and <b>WhatsApp</b> in Allocation History to send "
                 "the new details.",
                 "Every change is written in the activity log with the staff member's name."],
    },
    {
        "key": "repair", "icon": "alert", "title": "Machine under repair",
        "intro": "Stop a broken machine from being booked for some days.",
        "steps": [
            "Go to <b>Settings → PCs & IP Addresses</b> and click <b>Under Repair…</b>.",
            "Choose the machine, the <b>From</b> and <b>To</b> dates and a reason, then click "
            "<b>Mark under repair</b>.",
            "If candidates are already booked on it, you are shown their names. Move them with "
            "<b>Change… → Move machine</b>.",
            "When it is fixed, select it in the list and click <b>Repair finished</b>.",
        ],
        "tips": ["Machines under repair are left out of the free machines when you book."],
    },
    {
        "key": "machines", "icon": "machines", "title": "Machines page and what the colours mean",
        "intro": "See every machine and its 4 shifts for any date.",
        "steps": [
            "The Machines page is not in the menu any more. For booking, Home shows only free machines. "
            "If it is open, choose the <b>Category</b> at the top right.",
            "Pick a date, or click <b>Today</b>. Each machine is shown with Shift 1 to Shift 4.",
            "<b>Green</b> = free.  <b>Red</b> = booked, starting within 10 days or running now.  "
            "<b>Blue</b> = booked in advance (starts 10 or more days later).",
            "Click a booked shift to see who booked it.",
        ],
        "tips": ["For new bookings, Home is easier: it shows only machines free for all 11 days."],
    },
    {
        "key": "history", "icon": "history", "title": "Edit, cancel or resend (Allocation History)",
        "intro": "Every booking ever made is kept here.",
        "steps": [
            "Click <b>Allocation History</b>.",
            "Type a name, phone, email, course or IP in the search box. Use the filters (Category, PC, "
            "Course, Shift, Status, dates) to narrow the list. <b>Clear Filters</b> shows everything again.",
            "Double-click a person (or click <b>View Details</b>) to see <b>all their details</b>: candidate, "
            "machine and login, slot, messages and record. Scroll down for <b>Slot days</b>: one PC per day, "
            "a glowing X for each day that is over. This view cannot change anything.",
            "To change details click <b>Edit Allocation</b> (in that window or at the bottom of the list). "
            "<b>Cancel Allocation</b> frees the machine but keeps the record. <b>Email (Gmail)</b> opens Gmail "
            "with the details written. <b>Delete Permanently</b> removes the booking for ever.",
        ],
        "tips": ["Use <b>Cancel</b> rather than Delete: cancelled bookings stay in history and reports.",
                 "Delete Permanently cannot be undone."],
    },
    {
        "key": "reports", "icon": "reports", "title": "Monthly report and Excel",
        "intro": "Two tabs: Monthly summary (bookings and usage at a glance) and Detailed reports.",
        "steps": [
            "Click <b>Reports</b>. The <b>Monthly summary</b> opens for this month. Use ‹ › to change month.",
            "It shows new bookings, cancellations, machine usage %, the busiest shift, "
            "usage by category, the busiest shifts and the most booked courses.",
            "Click <b>Export to Excel</b> to save the month (summary sheet + list of bookings).",
            "For other reports open <b>Detailed reports</b>: choose the report type, dates, category, PC or "
            "candidate, click <b>Generate Report</b>, then <b>Export to Excel</b>.",
        ],
        "tips": [],
    },
    {
        "key": "setup", "icon": "settings", "title": "First-time setup (Settings)",
        "intro": "Do this once when the software is installed. Each item is a tab in Settings.",
        "steps": [
            "<b>PCs & IP Addresses</b>: choose a category, type the IP and click <b>Add PC</b>. "
            "Use <b>Set Login…</b> to save the machine username and password that are sent to candidates.",
            "<b>Courses</b>: <b>Add Course</b> or <b>Remove Course</b> for each category.",
            "<b>Shift Timings</b>: change the times and click <b>Save Shift Timings</b>. "
            "Only new bookings use the new times.",
            "<b>Email</b>: type your office Gmail ID (see the next topic).",
            "<b>WhatsApp</b>: check the WhatsApp Web link (https://web.whatsapp.com) and the country code "
            "(91), click <b>Save WhatsApp Settings</b>, then <b>Send Test Message</b>. Keep WhatsApp Web "
            "logged in in your browser.",
            "<b>Staff & Activity</b>: add staff accounts and see who did what (see the Staff topic).",
            "<b>Appearance</b>: choose a colour (Lavender, Aurora, Royal Gold, Ocean, Emerald Night, Rose Quartz) "
            "or let the colours change by themselves every minute; also size and animations. "
            "Click <b>Apply Appearance</b>.",
            "<b>Import Candidate Details</b>: bring in the old Candidate Details Excel sheet. "
            "You see a preview before anything is saved.",
        ],
        "tips": ["The colours change by themselves every minute, one after another. The ☀ button at the top "
                 "right jumps to the next colour at once. Turn the automatic change off in Settings → Appearance.",
                 "The network cursor: corner brackets follow the mouse and lock onto buttons, moving leaves "
                 "a fading network trail, and a click sends out data packets. "
                 "Switch it off with <b>Glowing cursor effect</b> in Settings → Appearance."],
    },
    {
        "key": "email", "icon": "mail", "title": "Set up Gmail sending (one time)",
        "intro": "Only your Gmail ID is needed. No password, no server settings. Gmail opens in your "
                 "browser with the email already written, and you click Send.",
        "steps": [
            "In your browser, sign in to the office Gmail and keep it signed in.",
            "In <b>Settings → Email</b>, type <b>Your Gmail ID</b> and the sender name.",
            "Keep <b>Open Gmail automatically after each booking</b> ticked and click <b>Save Gmail Settings</b>.",
            "Click <b>Test: open Gmail</b>. Gmail opens with a test email; click Send there.",
        ],
        "tips": ["Any time later, <b>Email (Gmail)</b> in Allocation History opens the email for a booking again.",
                 "The PDF slip is not attached automatically: use <b>Booking slip (PDF)</b> and attach it in Gmail "
                 "if you want."],
    },
    {
        "key": "staff", "icon": "user", "title": "Staff logins and the activity log",
        "intro": "Give each staff member their own login, and see who booked, changed or cancelled what.",
        "steps": [
            "Open <b>Settings → Staff & Activity</b> and click <b>Add First Admin…</b>. "
            "This turns login on.",
            "Add the other staff with <b>Add Account…</b>. Choose <b>Admin</b> (can do everything) or "
            "<b>Front desk</b> (bookings only: no Settings, no permanent delete).",
            "From the next start everyone signs in with their username and password. The 🔒 button at the "
            "top right signs out / switches user.",
            "The <b>Activity log</b> lists every booking, change, cancellation, deletion and sign-in with "
            "the time and the staff name. Use the search box to find one.",
        ],
        "tips": ["Forgotten password? An Admin selects the account and clicks <b>Reset Password…</b>.",
                 "While there are no accounts, login stays off and everything works as before."],
    },
    {
        "key": "backup", "icon": "lock", "title": "Keep your data safe (Backup)",
        "intro": "All bookings are stored in one database file on this PC. The software backs it up "
                 "automatically every time it closes, and once a day while it stays open.",
        "steps": [
            "Open <b>Settings → Backup & Restore</b>.",
            "Click <b>Change Folder…</b> and choose a folder inside <b>Google Drive</b> (install Google Drive "
            "for desktop first). Automatic backups then go to Google Drive too.",
            "Under <b>Automatic backup</b>, keep the box ticked and choose how many backups to keep (30 is good).",
            "Click <b>Back Up Now</b> any time for an extra backup.",
            "If something goes wrong, click <b>Restore from Backup…</b> and choose a backup file "
            "(automatic ones are in the \"Automatic backups\" folder). A safety copy is saved first.",
        ],
        "tips": ["Every backup is checked before it is kept. Old automatic backups are removed by themselves.",
                 "<b>Daily bookings file</b>: in the same tab, choose a folder inside Google Drive and tick "
                 "<b>Make the daily file</b>. Every day a file \"Bookings yyyy-mm-dd.xlsx\" holds only the people "
                 "booked that day. It updates every hour, after each booking and on close."],
    },
    {
        "key": "shortcuts", "icon": "dashboard", "title": "Keyboard shortcuts",
        "intro": "Everything works with the mouse. These keys are just faster.",
        "steps": [
            "<b>Ctrl+K</b>: go to the phone search on Home.",
            "<b>Ctrl+1</b> … <b>Ctrl+6</b>: open the pages in the menu, in order "
            "(Home, Dashboard, History, Reports, Settings, Help).",
            "<b>Enter</b>: search the phone number, or move to the next field in the form.",
            "<b>Ctrl+Enter</b>: Next: choose slot / Confirm booking.",
            "<b>Esc</b>: go back.",
            "<b>F1</b>: help for the current page.   <b>F11</b>: full screen on/off.",
        ],
        "tips": [],
    },
    {
        "key": "faq", "icon": "alert", "title": "Problems & answers",
        "intro": "The most common messages, and what to do.",
        "steps": [
            "<b>“An Indian number needs exactly 10 digits.”</b> Type the 10 digits without a leading 0. "
            "If the number is from another country, start with <b>+</b> and the country code "
            "(e.g. +971…). WhatsApp then uses that country code automatically.",
            "<b>“You have already booked 1 slot.”</b> This phone has an open booking. A new one can start "
            "only after it ends. Check the date under <b>Next booking from</b>.",
            "<b>“No free slots for this period.”</b> Click <b>Find next free date</b>, or go Back and "
            "choose another starting date.",
            "<b>“Starting date cannot be in the past.”</b> Pick today or a later date.",
            "<b>“Slot No Longer Free.”</b> Someone booked it a moment ago on another PC. The list "
            "refreshes, so pick another machine.",
            "<b>Gmail opens the wrong account</b>, or asks to sign in. Sign in to the office Gmail in the "
            "browser, check <b>Your Gmail ID</b> in Settings → Email, then use <b>Email (Gmail)</b> in "
            "Allocation History. The booking itself is always saved.",
            "<b>WhatsApp opens but no chat appears.</b> Open web.whatsapp.com in the browser and scan the QR "
            "code with the office phone once. Then try again.",
            "<b>“Under repair … Choose another machine or dates.”</b> That machine is marked for repair. "
            "Pick another one, or finish the repair in Settings → PCs → Under Repair….",
            "<b>Settings is missing from the menu.</b> You are signed in as Front desk. Ask an Admin.",
            "<b>“The database could not be opened.”</b> Restart the PC. If it still fails, restore the "
            "latest backup from Settings → Backup & Restore.",
        ],
        "tips": [],
    },
]

# Which help topic F1 opens for each page.
PAGE_TOPIC = {"home": "book", "today": "today", "dashboard": "start", "machines": "machines", "history": "history",
              "reports": "reports", "settings": "setup", "help": "start"}


class TopicButton(QAbstractButton):
    def __init__(self, title, icon, parent=None):
        super().__init__(parent)
        self.setText(title)
        self.icon_name = icon
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(40)
        self.setAccessibleName(title)
        theme().changed.connect(self.update)

    def sizeHint(self):
        return QSize(240, 40)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 2, 0, -2)
        on, hover = self.isChecked(), self.underMouse()
        if on or hover:
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("accent", 34) if on else tm.color("surface3", 150))
            p.drawRoundedRect(r, 9, 9)
        fg = tm.color("accent") if on else (tm.color("text") if hover else tm.color("text2"))
        draw_icon(p, self.icon_name, QRectF(r.left() + 10, r.center().y() - 9, 18, 18), fg)
        p.setPen(fg)
        p.setFont(tm.font("body_strong" if on else "body"))
        fm = p.fontMetrics()
        p.drawText(QRectF(r.left() + 38, r.top(), r.width() - 42, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   fm.elidedText(self.text(), Qt.ElideRight, int(r.width() - 42)))


class NumberBadge(QWidget):
    def __init__(self, number, parent=None):
        super().__init__(parent)
        self.number = number
        self.setFixedSize(26, 26)
        theme().changed.connect(self.update)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("accent", 40))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.setPen(tm.color("accent"))
        p.setFont(tm.font("body_strong"))
        p.drawText(self.rect(), Qt.AlignCenter, str(self.number))


def _plain(html):
    import re
    return re.sub(r"<[^>]+>", "", html).lower()


class HelpPage(QWidget):
    tour_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        outer.setSpacing(16)

        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(Text("Help & Guide", "title"))
        col.addWidget(Text("Simple step-by-step instructions for everything in this software.",
                           "body", "muted", wrap=True))
        head.addLayout(col, 1)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Type a question, e.g. cancel, email, backup")
        self.filter.setClearButtonEnabled(True)
        self.filter.setMinimumWidth(320)
        self.filter.textChanged.connect(self.apply_filter)
        head.addWidget(self.filter, 0, Qt.AlignVCenter)
        tour = AuroraButton("Show welcome tour", "secondary", icon="help")
        tour.clicked.connect(self.tour_requested.emit)
        head.addWidget(tour, 0, Qt.AlignVCenter)
        outer.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(20)
        nav_box = QWidget()
        nav_box.setObjectName("scrollContent")
        nav = QVBoxLayout(nav_box)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(2)
        self.buttons = {}
        for t in HELP_TOPICS:
            b = TopicButton(t["title"], t["icon"])
            b.setFixedWidth(260)
            b.clicked.connect(lambda _=False, k=t["key"]: self.show_topic(k))
            nav.addWidget(b)
            self.buttons[t["key"]] = b
        nav.addStretch(1)
        nav_area = QScrollArea()  # the topic list scrolls on short screens
        nav_area.setObjectName("helpNav")
        nav_area.setWidgetResizable(True)
        nav_area.setFrameShape(QScrollArea.NoFrame)
        nav_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_area.setStyleSheet("QScrollArea#helpNav { background: transparent; border: none; }")
        nav_area.viewport().setAutoFillBackground(False)
        nav_area.setFixedWidth(272)
        nav_area.setWidget(nav_box)
        row.addWidget(nav_area)

        inner = QWidget()
        inner.setObjectName("scrollContent")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 8, 0)
        self.body.setSpacing(16)
        self.cards = {}
        self._search_text = {}
        for t in HELP_TOPICS:
            self.cards[t["key"]] = self._build_card(t)
            self.body.addWidget(self.cards[t["key"]])
            self._search_text[t["key"]] = _plain(" ".join([t["title"], t["intro"], *t["steps"], *t["tips"]]))
        self.no_match = EmptyState("search", "Nothing found",
                                   "Try a simpler word, such as book, cancel, email, colour or backup.")
        self.no_match.hide()
        self.body.addWidget(self.no_match)
        self.body.addStretch(1)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setWidget(inner)
        row.addWidget(self.area, 1)
        outer.addLayout(row, 1)
        self.buttons["start"].setChecked(True)

    def _build_card(self, t):
        card = PremiumCard(accent="accent")
        top = QHBoxLayout()
        top.setSpacing(10)
        icon = QWidget()
        icon.setFixedSize(30, 30)
        icon.paintEvent = lambda e, w=icon, ic=t["icon"]: self._paint_icon(w, ic)
        top.addWidget(icon)
        top.addWidget(Text(t["title"], "section", wrap=True), 1)
        card.body.addLayout(top)
        card.body.addWidget(Text(t["intro"], "body", "text2", wrap=True))
        for i, step in enumerate(t["steps"], start=1):
            line = QHBoxLayout()
            line.setSpacing(12)
            line.addWidget(NumberBadge(i), 0, Qt.AlignTop)
            label = Text(step, "body", "text", wrap=True)
            label.setTextFormat(Qt.RichText)
            line.addWidget(label, 1)
            card.body.addLayout(line)
        for tip in t["tips"]:
            label = Text("💡  " + tip, "body", "accent", wrap=True)
            label.setTextFormat(Qt.RichText)
            card.body.addWidget(label)
        return card

    @staticmethod
    def _paint_icon(w, icon):
        tm = theme()
        p = QPainter(w)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("accent", 34))
        p.drawEllipse(QRectF(w.rect()).adjusted(1, 1, -1, -1))
        draw_icon(p, icon, QRectF(7, 7, 16, 16), tm.color("accent"))

    # ------------------------------------------------------------ actions
    def show_topic(self, key):
        key = key if key in self.cards else "start"
        if self.filter.text():
            self.filter.clear()
        self.buttons[key].setChecked(True)
        card = self.cards[key]
        bar = self.area.verticalScrollBar()
        self.body.activate()
        bar.setValue(min(card.y(), bar.maximum()))

    def topic_for_page(self, page_key):
        return PAGE_TOPIC.get(page_key, "start")

    def apply_filter(self, text):
        words = [w for w in text.lower().split() if w]
        shown = 0
        for key, card in self.cards.items():
            match = all(w in self._search_text[key] for w in words)
            card.setVisible(match)
            self.buttons[key].setVisible(match)
            shown += match
        self.no_match.setVisible(shown == 0)
        self.area.verticalScrollBar().setValue(0)

    def visible_topics(self):
        return [k for k, c in self.cards.items() if not c.isHidden()]
