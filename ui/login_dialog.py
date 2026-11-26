"""Sign-in screen, shown at start-up once at least one staff account exists."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QDialog, QLineEdit, QVBoxLayout, QWidget

import config
from components.branding import app_icon, draw_logo, has_logo
from components.widgets import AuroraBackground, AuroraButton, PremiumCard, Text
from services import activity_service, session, user_service


class _Logo(QWidget):
    def __init__(self, size):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_logo(p, QRectF(self.rect()))


class LoginDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.user = None
        self.attempts = 0
        self.setWindowTitle(f"{config.COMPANY_NAME} · Sign in")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(460, 560)
        bg = AuroraBackground(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(36, 30, 36, 30)
        root.addStretch(1)
        card = PremiumCard(accent="accent")
        root.addWidget(card)
        root.addStretch(1)
        body = card.body
        body.setSpacing(12)
        if has_logo():
            body.addWidget(_Logo(96), 0, Qt.AlignHCenter)
        title = Text(config.COMPANY_NAME, "title")
        title.setAlignment(Qt.AlignCenter)
        body.addWidget(title)
        sub = Text("VPN Allocation · please sign in", "body", "muted")
        sub.setAlignment(Qt.AlignCenter)
        body.addWidget(sub)
        body.addSpacing(6)
        body.addWidget(Text("Username", "caption", "text2"))
        self.username = QLineEdit()
        self.username.setPlaceholderText("Your username")
        body.addWidget(self.username)
        body.addWidget(Text("Password", "caption", "text2"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Your password")
        body.addWidget(self.password)
        self.error = Text("", "body_strong", "error", wrap=True)
        body.addWidget(self.error)
        self.button = AuroraButton("Sign in", "primary", icon="lock")
        self.button.clicked.connect(self.sign_in)
        body.addWidget(self.button)
        forgot = Text("Forgot your password? Ask the Admin to reset it in Settings → Staff & Activity.",
                      "small", "muted", wrap=True)
        forgot.setAlignment(Qt.AlignCenter)
        body.addWidget(forgot)
        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.sign_in)
        self.username.setFocus()

    def sign_in(self):
        user = user_service.authenticate(self.db, self.username.text(), self.password.text())
        if user is None:
            self.attempts += 1
            self.error.setText("Wrong username or password, or the account is disabled.")
            self.password.selectAll()
            self.password.setFocus()
            return
        self.user = user
        session.set_user(user)
        activity_service.log_now(self.db, "Signed in", details=user.full_name)
        self.accept()
