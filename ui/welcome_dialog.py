"""First-run welcome tour: four short slides explaining how the software
works. Shown once at start-up (until "Don't show again"), and any time from
Help & Guide → Show welcome tour."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

import config
from components.branding import draw_logo, has_logo
from components.widgets import AuroraBackground, AuroraButton, StepIndicator, Text

WELCOME_SEEN_KEY = "welcome_tour_seen"

SLIDES = [
    ("Welcome to {company}",
     "This software books lab machines for candidates and sends them the login details "
     "automatically. This short tour shows you how it works. It takes less than a minute.",
     []),
    ("Book a slot in 4 easy steps",
     "Everything starts on the Home page with the candidate's phone number.",
     ["Type the phone number and press Enter (India: 10 digits; other countries: + and the "
      "country code, e.g. +971 50 123 4567).",
      "Fill in name, Gmail ID, course and starting date. The ending date fills itself.",
      "Click a free machine, then Confirm booking.",
      "Done. Email and WhatsApp with the machine IP, username and password go out automatically."]),
    ("Find and manage bookings",
     "Use the menu on the left.",
     ["Machines: green = free, red = booked soon or running now, blue = booked in advance.",
      "Allocation History: search any booking to edit, cancel or resend the email.",
      "Reports: make a report and save it to Excel in two clicks.",
      "Settings: one-time setup of machines, courses, Gmail, WhatsApp and backups."]),
    ("Help is always one key away",
     "You never have to remember everything.",
     ["Press F1 on any page for help on that page.",
      "Open Help & Guide in the menu for step-by-step instructions and answers to common problems.",
      "Press Ctrl+K at any time to go back to the phone search.",
      "First time? Set up Gmail in Settings → Email so candidates get their details."]),
]


class _Logo(QWidget):
    def __init__(self, size, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_logo(p, QRectF(self.rect()))


class WelcomeDialog(QDialog):
    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(f"Welcome to {config.COMPANY_NAME}")
        self.setModal(True)
        self.setMinimumSize(720, 540)
        bg = AuroraBackground(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(36, 28, 36, 24)
        root.setSpacing(16)

        self.steps = StepIndicator(0, ["Welcome", "Booking", "Managing", "Help"])
        self.steps.setMinimumWidth(420)
        self.steps.setMaximumWidth(480)
        root.addWidget(self.steps, 0, Qt.AlignHCenter)

        self.stack = QStackedWidget()
        for i, (title, intro, points) in enumerate(SLIDES):
            self.stack.addWidget(self._slide(i, title.format(company=config.COMPANY_NAME), intro, points))
        root.addWidget(self.stack, 1)

        bar = QHBoxLayout()
        self.dont_show = QCheckBox("Don't show this again")
        self.dont_show.setChecked(True)
        bar.addWidget(self.dont_show)
        bar.addStretch(1)
        self.skip = AuroraButton("Skip tour", "ghost")
        self.skip.clicked.connect(self.finish)
        self.back = AuroraButton("Back", "secondary", icon="back")
        self.back.clicked.connect(lambda: self.go(self.stack.currentIndex() - 1))
        self.next = AuroraButton("Next", "primary", icon="arrow")
        self.next.clicked.connect(self._next)
        for b in (self.skip, self.back, self.next):
            bar.addWidget(b)
        root.addLayout(bar)
        self.go(0)

    def _slide(self, index, title, intro, points):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setSpacing(12)
        col.setContentsMargins(0, 0, 0, 0)
        if index == 0 and has_logo():
            col.addSpacing(6)
            col.addWidget(_Logo(170), 0, Qt.AlignHCenter)
            tag = Text(config.COMPANY_TAGLINE.upper(), "caption", "accent")
            tag.setAlignment(Qt.AlignCenter)
            col.addWidget(tag)
        t = Text(title, "title", wrap=True)
        t.setAlignment(Qt.AlignCenter)
        col.addWidget(t)
        s = Text(intro, "body", "text2", wrap=True)
        s.setAlignment(Qt.AlignCenter)
        col.addWidget(s)
        col.addSpacing(8)
        for n, point in enumerate(points, start=1):
            row = QHBoxLayout()
            row.setSpacing(12)
            num = Text(str(n), "section", "accent")
            num.setFixedWidth(22)
            row.addWidget(num, 0, Qt.AlignTop)
            row.addWidget(Text(point, "body", "text", wrap=True), 1)
            col.addLayout(row)
        col.addStretch(1)
        return w

    def go(self, index):
        index = max(0, min(index, self.stack.count() - 1))
        self.stack.setCurrentIndex(index)
        self.steps.set_current(index)
        last = index == self.stack.count() - 1
        self.back.setVisible(index > 0)
        self.skip.setVisible(not last)
        self.next.setText("Start using the software" if last else "Next")
        self.next.icon_name = "check" if last else "arrow"
        self.next.updateGeometry()
        self.next.update()
        self.next.setFocus()

    def _next(self):
        if self.stack.currentIndex() == self.stack.count() - 1:
            self.finish()
        else:
            self.go(self.stack.currentIndex() + 1)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Right:
            self._next()
        elif e.key() == Qt.Key_Left:
            self.go(self.stack.currentIndex() - 1)
        else:
            super().keyPressEvent(e)

    def finish(self):
        if self.settings is not None and self.dont_show.isChecked():
            self.settings.set(WELCOME_SEEN_KEY, "1")
        self.accept()

    def reject(self):  # Esc / window close count as "skip"
        if self.settings is not None and self.dont_show.isChecked():
            self.settings.set(WELCOME_SEEN_KEY, "1")
        super().reject()


def should_show_welcome(settings):
    return settings.get(WELCOME_SEEN_KEY) != "1"
