"""Window shell in the style of the sample designs (Nebula):

- Sidebar: logo + company at the top, grouped sections (GENERAL / RECORDS /
  SUPPORT), a glowing gradient pill for the selected page, a help card at the
  bottom, and a collapse button.
- Top bar: page title, a quick phone-search pill, a green "live" status chip,
  help / theme / bell (with badge) buttons, the signed-in user's avatar, name
  and role, and the window buttons.
"""
import getpass

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QRegularExpression, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFontMetrics, QLinearGradient, QPainter, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

import config
from components.branding import draw_logo, has_logo
from components.icons import draw_icon
from components.widgets import AuroraButton, IconButton, StatusBadge, Text
from design.theme import theme

NAV = [("home", "Home", "home"), ("today", "Today", "calendar"), ("dashboard", "Dashboard", "dashboard"),
       ("machines", "Machines", "machines"), ("history", "Allocation History", "history"),
       ("reports", "Reports", "reports"), ("settings", "Settings", "settings"),
       ("help", "Help & Guide", "help")]
# Today and Machines are not in the menu (user request); their pages stay
# reachable from the Dashboard buttons.
SECTIONS = [("GENERAL", ["home", "dashboard"]),
            ("RECORDS", ["history", "reports"]),
            ("SUPPORT", ["settings", "help"])]
TITLES = {key: text for key, text, _ in NAV}


# ------------------------------------------------------------------ sidebar
class NavItem(QAbstractButton):
    def __init__(self, text, icon, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon
        self.collapsed = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(42)
        self.setToolTip(text)
        self.setAccessibleName(text)
        theme().changed.connect(self.update)

    def sizeHint(self):
        return QSize(200, 42)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(10, 2, -10, -2)
        on, hover = self.isChecked(), self.underMouse()
        if on:
            for grow, alpha in ((8, 16), (4, 30)):  # soft lavender glow
                p.setPen(Qt.NoPen)
                p.setBrush(tm.color("accent", alpha))
                p.drawRoundedRect(r.adjusted(-grow / 2, -grow / 3, grow / 2, grow / 3), 14, 14)
            g = QLinearGradient(r.topLeft(), r.topRight())  # lavender glass pill
            g.setColorAt(0, tm.color("accent", 95))
            g.setColorAt(1, tm.color("pink", 35))
            p.setBrush(g)
            p.setPen(QPen(tm.color("violet_soft", 150), 1))
            p.drawRoundedRect(r, 12, 12)
            p.setPen(Qt.NoPen)  # small glowing marker on the left edge
            p.setBrush(tm.color("violet_soft"))
            p.drawRoundedRect(QRectF(r.left() + 3, r.top() + 10, 3, r.height() - 20), 1.5, 1.5)
        elif hover:
            p.setPen(QPen(tm.color("violet_soft", 40), 1))
            p.setBrush(tm.glass("surface3", -40))
            p.drawRoundedRect(r, 12, 12)
        fg = tm.color("text") if on or hover else tm.color("text2")
        x = r.center().x() - 10 if self.collapsed else r.left() + 12
        draw_icon(p, self.icon_name, QRectF(x, r.center().y() - 10, 20, 20), fg, 1.9)
        if not self.collapsed:
            p.setPen(fg)
            p.setFont(tm.font("body_strong" if on else "body"))
            p.drawText(QRectF(r.left() + 44, r.top(), r.width() - 48, r.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, self.text())


class HelpCard(QWidget):
    """Bottom card in the sidebar (like the promo card in the sample)."""

    def __init__(self, on_click, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(150)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 54, 16, 14)
        lay.setSpacing(8)
        lay.addWidget(Text("Need help? Every task step by step.", "small", "text2", wrap=True))
        self.button = AuroraButton("Open the guide", "primary", icon="help")
        self.button.clicked.connect(on_click)
        lay.addWidget(self.button)
        theme().changed.connect(self.update)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, tm.color("accent", 55))
        g.setColorAt(0.6, tm.glass("surface2"))
        g.setColorAt(1, tm.color("pink", 40))
        p.setPen(QPen(tm.color("violet_soft", 70), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, 16, 16)
        c = QPointF(r.left() + 34, r.top() + 30)
        for rad, a in ((20, 40), (14, 90)):
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("accent", a))
            p.drawEllipse(c, rad, rad)
        draw_icon(p, "help", QRectF(c.x() - 10, c.y() - 10, 20, 20), QColor("#FFFFFF"), 2)


class Sidebar(QWidget):
    EXPANDED, COLLAPSED = 248, 76

    def __init__(self, on_help=None, parent=None):
        super().__init__(parent)
        self.setFixedWidth(self.EXPANDED)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 16, 6, 14)
        lay.setSpacing(2)

        # ---- brand
        brand = QHBoxLayout()
        brand.setContentsMargins(12, 0, 6, 8)
        brand.setSpacing(10)
        self.logo = QWidget()
        self.logo.setFixedSize(42, 42)
        self.logo.setToolTip(f"{config.COMPANY_NAME}: {config.COMPANY_TAGLINE}")
        self.logo.paintEvent = self._paint_logo
        brand.addWidget(self.logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.company = Text(config.COMPANY_NAME, "body_strong")
        self.product = Text("VPN Allocation · V3", "small", "muted")
        names.addWidget(self.company)
        names.addWidget(self.product)
        brand.addLayout(names, 1)
        self.toggle = IconButton("menu", "Collapse sidebar", 32)
        self.toggle.clicked.connect(self.toggle_collapsed)
        brand.addWidget(self.toggle)
        lay.addLayout(brand)
        lay.addSpacing(6)

        # ---- grouped navigation (scrolls on very short screens, never cut off)
        self.items, self.captions = {}, []
        lookup = {k: (t, i) for k, t, i in NAV}
        nav = QWidget()
        nav.setObjectName("scrollContent")
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(0, 0, 0, 0)
        nav_lay.setSpacing(2)
        for caption, keys in SECTIONS:
            cap = Text(caption, "caption", "muted")
            cap.setContentsMargins(22, 10, 0, 4)
            nav_lay.addWidget(cap)
            self.captions.append(cap)
            for key in keys:
                text, icon = lookup[key]
                item = NavItem(text, icon)
                nav_lay.addWidget(item)
                self.items[key] = item
        nav_lay.addStretch(1)
        self.nav_area = QScrollArea()
        self.nav_area.setObjectName("navArea")
        self.nav_area.setWidgetResizable(True)
        self.nav_area.setFrameShape(QFrame.NoFrame)
        self.nav_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_area.setStyleSheet("QScrollArea#navArea { background: transparent; border: none; }")
        self.nav_area.viewport().setAutoFillBackground(False)
        self.nav_area.setWidget(nav)
        lay.addWidget(self.nav_area, 1)
        self.help_card = HelpCard(on_help or (lambda: None))
        card_row = QHBoxLayout()
        card_row.setContentsMargins(10, 0, 10, 8)
        card_row.addWidget(self.help_card)
        lay.addLayout(card_row)
        self.footer = Text(f"© {config.COMPANY_NAME}", "small", "muted")
        self.footer.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.footer)
        self.collapsed = False
        # Never force the window taller than the screen: the menu scrolls instead.
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Ignored)
        theme().changed.connect(self.update)

    NEEDS_FOR_CARD = 760  # px of height needed to also show the help card

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self):
        roomy = self.height() >= self.NEEDS_FOR_CARD and not self.collapsed
        self.help_card.setVisible(roomy)
        self.footer.setVisible(roomy)

    def _paint_logo(self, _e):
        tm = theme()
        p = QPainter(self.logo)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.logo.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("accent", 60))
        p.drawEllipse(r)
        if has_logo():
            draw_logo(p, r.adjusted(2, 2, -2, -2))
        else:
            draw_icon(p, "logo", r.adjusted(6, 6, -6, -6), tm.color("accent"), 2)

    def toggle_collapsed(self):
        self.collapsed = not self.collapsed
        target = self.COLLAPSED if self.collapsed else self.EXPANDED
        for w in [self.company, self.product] + self.captions:
            w.setVisible(not self.collapsed)
        self.logo.setVisible(not self.collapsed)
        self._fit()
        for item in self.items.values():
            item.collapsed = self.collapsed
            item.update()
        self.toggle.setToolTip("Expand sidebar" if self.collapsed else "Collapse sidebar")
        if theme().animations_enabled:
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self._a = QPropertyAnimation(self, b"maximumWidth", self, duration=theme().duration("normal"),
                                         startValue=self.width(), endValue=target,
                                         easingCurve=QEasingCurve.OutCubic)
            self._a.finished.connect(lambda: self.setFixedWidth(target))
            self._a.start()
        else:
            self.setFixedWidth(target)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # Floating glass panel with rounded corners (sidebar colour #1C1530).
        r = QRectF(self.rect()).adjusted(4.5, 4.5, -6.5, -4.5)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, tm.color("sidebar", 200))
        g.setColorAt(1, tm.color("sidebar", 165))
        p.setBrush(g)
        edge = QLinearGradient(r.topLeft(), r.bottomLeft())
        edge.setColorAt(0, tm.color("violet_soft", 90))
        edge.setColorAt(1, tm.color("violet_soft", 30))
        p.setPen(QPen(QBrush(edge), 1))
        p.drawRoundedRect(r, 20, 20)
        sheen = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + 220))
        sheen.setColorAt(0, tm.color("violet_soft", 26))
        sheen.setColorAt(1, tm.color("violet_soft", 0))
        p.setPen(Qt.NoPen)
        p.setBrush(sheen)
        p.drawRoundedRect(r, 20, 20)


# ------------------------------------------------------------------ top bar
class LiveClock(QWidget):
    """Top-centre clock.

    Line 1: the time with seconds, ticking live ("10:42:07 AM").
    Line 2: the date, with a small animated sand clock beside it (decoration
    only): sand drains for 8 s, then the glass flips with a glow and a sparkle.
    """
    DRAIN_MS, FLIP_MS, FRAME_MS = 8000, 700, 33

    def __init__(self, parent=None):
        super().__init__(parent)
        from datetime import datetime
        self._now = datetime.now()
        self._phase = 0          # ms into the drain + flip cycle
        self.setFixedSize(200, 50)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        from PySide6.QtCore import QTimer
        self._sec = QTimer(self, interval=1000)
        self._sec.timeout.connect(self._tick_second)
        self._sec.start()
        self._anim = QTimer(self, interval=self.FRAME_MS)
        self._anim.timeout.connect(self._tick_frame)
        self._sync_anim()
        theme().changed.connect(self._sync_anim)

    def _sync_anim(self):
        (self._anim.start if theme().animations_enabled else self._anim.stop)()
        self.update()

    def _tick_second(self):
        from datetime import datetime
        self._now = datetime.now()
        self.update()

    def _tick_frame(self):
        self._phase = (self._phase + self.FRAME_MS) % (self.DRAIN_MS + self.FLIP_MS)
        self.update(self._glass_rect().toAlignedRect().adjusted(-8, -8, 8, 8))

    def time_text(self):
        return self._now.strftime("%I:%M:%S"), self._now.strftime("%p")

    def date_text(self):
        return self._now.strftime("%a, %d %b %Y")

    # ------------------------------------------------------------ layout
    def _date_metrics(self):
        f = theme().font("small")
        f.setWeight(f.Weight.DemiBold)
        return f, QFontMetrics(f).horizontalAdvance(self.date_text())

    def _glass_rect(self):
        _, dw = self._date_metrics()
        total = dw + 8 + 14
        x = (self.width() - total) / 2
        return QRectF(x + dw + 8, 29, 14, 19)

    # ------------------------------------------------------------- paint
    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hms, ampm = self.time_text()
        # line 1: big digits with a soft accent glow, AM/PM small
        f = tm.font("title")
        f.setPointSizeF(f.pointSizeF() * 0.95)
        f.setWeight(f.Weight.Bold)
        fm = QFontMetrics(f)
        digit_w = max(fm.horizontalAdvance(d) for d in "0123456789")
        colon_w = fm.horizontalAdvance(":")
        small = tm.font("caption")
        tw = digit_w * 6 + colon_w * 2 + 4 + QFontMetrics(small).horizontalAdvance(ampm)
        x = (self.width() - tw) / 2
        base = 24
        p.setFont(f)
        for ch in hms:  # fixed-width digits so the clock never jiggles
            w = colon_w if ch == ":" else digit_w
            if ch == ":":  # blinking colon glow
                p.setPen(tm.color("accent", 255 if self._now.second % 2 == 0 else 140))
            else:
                p.setPen(tm.color("accent", 60))
                p.drawText(QRectF(x - 1, 0, w + 2, base + 6), Qt.AlignHCenter | Qt.AlignBottom, ch)
                p.setPen(tm.color("text"))
            p.drawText(QRectF(x, 0, w, base + 5), Qt.AlignHCenter | Qt.AlignBottom, ch)
            x += w
        p.setFont(small)
        p.setPen(tm.color("accent"))
        p.drawText(QRectF(x + 4, 0, 30, base + 3), Qt.AlignLeft | Qt.AlignBottom, ampm)
        # line 2: date + sand clock
        df, dw = self._date_metrics()
        g = self._glass_rect()
        p.setFont(df)
        p.setPen(tm.color("text2"))
        p.drawText(QRectF(g.left() - 8 - dw, 29, dw, 19), Qt.AlignVCenter | Qt.AlignLeft, self.date_text())
        self._paint_glass(p, tm, g)

    def _paint_glass(self, p, tm, r):
        import math
        phase = self._phase
        flipping = phase >= self.DRAIN_MS
        t = min(phase / self.DRAIN_MS, 1.0)                 # sand drained 0..1
        flip = (phase - self.DRAIN_MS) / self.FLIP_MS if flipping else 0.0
        c = r.center()
        # glow behind (stronger while flipping)
        from PySide6.QtGui import QRadialGradient
        glow = QRadialGradient(c, 16)
        glow.setColorAt(0, tm.color("accent", int(70 + 90 * math.sin(math.pi * flip))))
        glow.setColorAt(1, tm.color("accent", 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, 16, 16)
        p.save()
        p.translate(c)
        ease = 1 - (1 - flip) ** 3
        p.rotate(180 * ease)
        w, h = r.width() / 2, r.height() / 2
        neck = 1.4
        # glass outline: two bulbs meeting at the neck
        from PySide6.QtGui import QPainterPath
        glass = QPainterPath()
        glass.moveTo(-w + 2, -h + 2)
        glass.cubicTo(-w + 2, -2, -neck, -1.5, -neck, 0)
        glass.cubicTo(-neck, 1.5, -w + 2, 2, -w + 2, h - 2)
        glass.lineTo(w - 2, h - 2)
        glass.cubicTo(w - 2, 2, neck, 1.5, neck, 0)
        glass.cubicTo(neck, -1.5, w - 2, -2, w - 2, -h + 2)
        glass.closeSubpath()
        p.setBrush(tm.color("violet_soft", 30))
        p.setPen(QPen(tm.color("violet_soft", 200), 1.1))
        p.drawPath(glass)
        # sand: top heap shrinks, bottom heap grows (frozen while flipping)
        sand = tm.color("gold")
        p.setPen(Qt.NoPen)
        p.setBrush(sand)
        top_left = 1.0 - t
        if top_left > 0.02:
            ty = -1.5 - (h - 4) * top_left
            path = QPainterPath()
            path.moveTo(-(w - 3) * top_left - 0.8, ty)
            path.lineTo((w - 3) * top_left + 0.8, ty)
            path.lineTo(0, -1)
            path.closeSubpath()
            p.drawPath(path)
        if t > 0.02:
            by = h - 2.5 - (h - 4) * t
            path = QPainterPath()
            path.moveTo(-(w - 3), h - 2.5)
            path.lineTo(w - 3, h - 2.5)
            path.lineTo(0, by)
            path.closeSubpath()
            p.drawPath(path)
        # falling grains through the neck
        if not flipping and t < 0.98:
            for i in range(3):
                gy = ((phase / 90.0 + i * 2.3) % 7) - 0.5
                p.setBrush(tm.color("gold", 200))
                p.drawEllipse(QPointF(0, gy), 0.55, 0.55)
        # caps
        p.setPen(QPen(tm.color("accent"), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-w, -h + 0.5), QPointF(w, -h + 0.5))
        p.drawLine(QPointF(-w, h - 0.5), QPointF(w, h - 0.5))
        p.restore()
        # anime sparkle during the flip
        if flipping:
            s = 4.5 * math.sin(math.pi * flip)
            sx, sy = r.right() + 4, r.top() + 1
            star = QPainterPath()
            star.moveTo(sx, sy - s)
            star.quadTo(sx, sy, sx + s, sy)
            star.quadTo(sx, sy, sx, sy + s)
            star.quadTo(sx, sy, sx - s, sy)
            star.quadTo(sx, sy, sx, sy - s)
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("violet_soft", 240))
            p.drawPath(star)


class BadgeButton(IconButton):
    """Icon button with a small red count badge (notifications)."""

    def __init__(self, icon, tooltip="", size=36):
        super().__init__(icon, tooltip, size)
        self.count = 0

    def set_count(self, n):
        self.count = n
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.count:
            return
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        text = "9+" if self.count > 9 else str(self.count)
        r = QRectF(self.width() - 17, 2, 15, 15)
        p.setPen(QPen(tm.color("bg"), 1.5))
        p.setBrush(tm.color("error"))
        p.drawEllipse(r)
        f = tm.font("caption")
        f.setPointSizeF(6.5)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(r, Qt.AlignCenter, text)


class SearchPill(QWidget):
    """Compact phone search in the top bar: type the number, press Enter."""

    def __init__(self, on_submit, parent=None):
        super().__init__(parent)
        self.setFixedHeight(38)
        self.setMinimumWidth(170)
        self.setMaximumWidth(320)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(38, 0, 12, 0)
        self.edit = QLineEdit()
        self.edit.setObjectName("pillInput")
        self.edit.setFrame(False)
        self.edit.setPlaceholderText("Search phone number…")
        from components.widgets import PHONE_INPUT_RE
        self.edit.setMaxLength(22)
        self.edit.setValidator(QRegularExpressionValidator(QRegularExpression(PHONE_INPUT_RE), self.edit))
        self.edit.setToolTip("Indian number: 10 digits. Other countries: + and the country code "
                             "(e.g. +971 50 123 4567). Press Enter.")
        self.edit.returnPressed.connect(lambda: (on_submit(self.edit.text().strip()), self.edit.clear()))
        lay.addWidget(self.edit)
        self._style()
        theme().changed.connect(self._style)

    def _style(self):
        tm = theme()
        self.edit.setStyleSheet(f"QLineEdit#pillInput {{ background: transparent; border: none; padding: 0;"
                                f" min-height: 30px; color: {tm.hex('text')}; }}")
        self.update()

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        focus = self.edit.hasFocus()
        p.setPen(QPen(tm.color("accent") if focus else tm.color("violet_soft", 70), 1))
        p.setBrush(tm.glass("input_bg"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        draw_icon(p, "search", QRectF(13, r.center().y() - 8, 16, 16), tm.color("muted"), 1.8)


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setFixedHeight(64)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 0, 8, 0)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.crumb = Text(config.COMPANY_NAME.upper(), "caption", "muted")
        self.page_title = Text("", "title")
        col.addStretch(1)
        col.addWidget(self.crumb)
        col.addWidget(self.page_title)
        col.addStretch(1)
        lay.addLayout(col)
        lay.addStretch(1)
        self.clock = LiveClock()               # time with seconds + date + sand clock
        lay.addWidget(self.clock)
        lay.addStretch(1)
        self.search = SearchPill(window.quick_search)
        lay.addWidget(self.search)
        lay.addSpacing(6)
        self.status_chip = StatusBadge("Live · ready", "success")
        self.status_chip.setToolTip("Email / WhatsApp status")
        lay.addWidget(self.status_chip)
        self.help_btn = IconButton("help", "Help for this page (F1)", 36)
        self.help_btn.clicked.connect(window.open_help)
        self.theme_btn = IconButton("sun", "Next colour (colours also change by themselves every minute)", 36)
        self.theme_btn.clicked.connect(window.toggle_mode)
        self.bell = BadgeButton("bell", "Notifications", 36)
        self.bell.clicked.connect(lambda: window.navigate("history"))
        for b in (self.help_btn, self.theme_btn, self.bell):
            lay.addWidget(b)
        lay.addSpacing(6)
        self.avatar = QWidget()
        self.avatar.setFixedSize(36, 36)
        self.avatar.paintEvent = lambda e: self._paint_avatar()
        lay.addWidget(self.avatar)
        who = QVBoxLayout()
        who.setSpacing(0)
        who.addStretch(1)
        self.user = Text(getpass.getuser(), "body_strong")
        self.role = Text("Administrator", "small", "muted")
        who.addWidget(self.user)
        who.addWidget(self.role)
        who.addStretch(1)
        lay.addLayout(who)
        self.signout_btn = IconButton("lock", "Sign out / switch user", 34)
        self.signout_btn.clicked.connect(window.sign_out)
        lay.addWidget(self.signout_btn)
        lay.addSpacing(8)
        self.min_btn = IconButton("min", "Minimize", 40)
        self.max_btn = IconButton("max", "Maximize", 40)
        self.close_btn = IconButton("close", "Close", 40, danger_hover=True)
        self.min_btn.clicked.connect(window.showMinimized)
        self.max_btn.clicked.connect(window.toggle_maximized)
        self.close_btn.clicked.connect(window.close)
        for b in (self.min_btn, self.max_btn, self.close_btn):
            lay.addWidget(b)
        self.user.setMaximumWidth(180)
        self.role.setMaximumWidth(180)
        # Never force the window wider than the screen; extras hide instead (see _fit).
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        theme().changed.connect(self._sync)
        self._sync()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self):
        """Hide the least important items first as the window gets narrower."""
        w = self.width()
        self.search.setFixedWidth(260 if w >= 1250 else 200)
        self.clock.setVisible(w >= 760)
        self.status_chip.setVisible(w >= 1400)
        self.crumb.setVisible(w >= 900)
        for x in (self.user, self.role):
            x.setVisible(w >= 1020)
        self.search.setVisible(w >= 820)
        self.help_btn.setVisible(w >= 640)

    def _sync(self):
        self.theme_btn.icon_name = "sun" if theme().mode != "light" else "moon"
        self.update()

    def set_user(self, name, role):
        self.user.setText(name)
        self.role.setText(role)
        self.avatar.update()

    def set_status(self, text, tone):
        self.status_chip.set(text, tone)

    def _paint_avatar(self):
        tm = theme()
        p = QPainter(self.avatar)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.avatar.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, tm.color("accent"))
        g.setColorAt(1, tm.color("cyan"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(r)
        initials = "".join(w[0] for w in self.user.text().split()[:2] if w).upper() or "U"
        f = tm.font("body_strong")
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(r, Qt.AlignCenter, QFontMetrics(f).elidedText(initials, Qt.ElideRight, int(r.width())))
        p.setBrush(tm.color("success"))
        p.setPen(QPen(tm.color("bg"), 2))
        p.drawEllipse(QPointF(r.right() - 4, r.bottom() - 4), 4.5, 4.5)

    def set_notifications(self, count):
        self.bell.set_count(count)
        self.bell.setToolTip(f"{count} failed notification(s): open Allocation History"
                             if count else "No failed notifications")

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, tm.color("violet_soft", 0))
        g.setColorAt(0.5, tm.color("violet_soft", 90))
        g.setColorAt(1, tm.color("violet_soft", 0))
        p.setPen(QPen(g, 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.win.toggle_maximized()
