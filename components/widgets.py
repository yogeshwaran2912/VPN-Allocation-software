"""Reusable AURORA FUSION components, painted with QPainter from theme tokens."""
from PySide6.QtCore import (  # noqa: F401
    QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QRegularExpression, QSize, Qt,
    QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QBrush, QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
    QRadialGradient, QRegularExpressionValidator,
)
from PySide6.QtWidgets import (  # noqa: F401
    QAbstractButton, QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from components.icons import draw_icon
from design.theme import RADIUS, theme

# What a phone box accepts while typing: optional leading +, digits, spaces, dashes.
PHONE_INPUT_RE = r"\+?[0-9][0-9 \-]{0,20}|\+"


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t), int(a.alpha() + (b.alpha() - a.alpha()) * t))


class Themed:
    """Mixin: repaint (and optionally restyle) when the theme changes."""

    def _bind_theme(self):
        theme().changed.connect(self._on_theme_changed)

    def _on_theme_changed(self):
        self.update()


# --------------------------------------------------------------- background
class AuroraBackground(QWidget, Themed):
    """Deep lavender night: soft violet light fields plus faint stars, so the
    translucent glass cards above it have something to glow over."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, False)
        import random
        rnd = random.Random(7)  # fixed seed: the same calm star field every time
        self._stars = [(rnd.random(), rnd.random(), rnd.choice((0.6, 0.8, 1.0, 1.3)), rnd.randint(30, 110))
                       for _ in range(140)]
        self._bind_theme()

    def paintEvent(self, _event):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        grad.setColorAt(0, tm.color("bg"))
        grad.setColorAt(1, tm.color("bg_deep"))
        p.fillRect(r, grad)
        alpha = tm.tokens["aurora_alpha"]
        for key, fx, fy, fr in (("aurora_a", 0.22, 0.0, 0.6), ("aurora_b", 0.95, 0.25, 0.55),
                                ("aurora_c", 0.6, 1.08, 0.5)):
            c = tm.color(key, alpha)
            radius = max(r.width(), r.height()) * fr
            g = QRadialGradient(QPointF(r.width() * fx, r.height() * fy), radius)
            g.setColorAt(0, c)
            g.setColorAt(1, tm.color(key, 0))
            p.fillRect(r, g)
        if tm.tokens.get("stars"):
            p.setPen(Qt.NoPen)
            for x, y, size, a in self._stars:
                p.setBrush(tm.color("violet_soft", a))
                p.drawEllipse(QPointF(x * r.width(), y * r.height()), size, size)


# --------------------------------------------------------------------- card
class PremiumCard(QFrame, Themed):
    """Layered surface with optional accent edge and a subtle hover lift."""
    clicked = Signal()

    def __init__(self, parent=None, accent=None, level=1, hoverable=False, padding=None):
        super().__init__(parent)
        self.accent = accent
        self.level = level
        self.hoverable = hoverable
        self._hover = 0.0
        self.setAttribute(Qt.WA_Hover, hoverable)
        if hoverable:
            self.setCursor(Qt.PointingHandCursor)
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0)
        self._anim.valueChanged.connect(self._set_hover)
        pad = padding if padding is not None else theme().space("xl")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(pad, pad, pad, pad)
        self.body.setSpacing(theme().space("md"))
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, theme().tokens["shadow_alpha"] // 3))
        self.setGraphicsEffect(shadow)
        self._shadow = shadow
        self._bind_theme()

    def _on_theme_changed(self):
        self._shadow.setColor(QColor(0, 0, 0, theme().tokens["shadow_alpha"] // 3))
        self.update()

    def _set_hover(self, v):
        self._hover = v
        self.update()

    def _animate(self, forward):
        if not theme().animations_enabled:
            self._set_hover(1.0 if forward else 0.0)
            return
        self._anim.stop()
        self._anim.setDuration(theme().duration("fast"))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0 if forward else 0.0)
        self._anim.start()

    def enterEvent(self, e):
        if self.hoverable:
            self._animate(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self.hoverable:
            self._animate(False)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.hoverable and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = RADIUS["xl"]
        level = min(max(self.level, 1), 3)
        surface = f"surface{level}"
        # Frosted glass: a translucent lavender body (the glowing background
        # shows through), brighter at the top-left like light on glass.
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, tm.glass("surface3", int(10 + 40 * self._hover)))
        g.setColorAt(0.5, tm.glass(surface))
        g.setColorAt(1, tm.glass("bg_slate", -20))
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        p.fillPath(path, g)
        # Sheen: a soft diagonal highlight across the top of the glass.
        sheen = QLinearGradient(r.topLeft(), QPointF(r.left() + r.width() * 0.45, r.top() + r.height() * 0.6))
        sheen.setColorAt(0, tm.color("violet_soft", tm.tokens["glass_edge"] // 2))
        sheen.setColorAt(1, tm.color("violet_soft", 0))
        p.fillPath(path, sheen)
        glow = QRadialGradient(QPointF(r.left() + r.width() * 0.12, r.top()), max(r.width(), 1) * 0.55)
        glow.setColorAt(0, tm.color(self.accent or "accent", 30 + int(24 * self._hover)))
        glow.setColorAt(1, tm.color("accent", 0))
        p.fillPath(path, glow)
        # Thin translucent border: brightest along the top edge.
        bg = QLinearGradient(r.topLeft(), r.bottomLeft())
        edge = tm.tokens["glass_edge"]
        top = tm.color("violet_soft", int(edge * 2.2 + 90 * self._hover))
        bg.setColorAt(0, top)
        bg.setColorAt(1, tm.color("violet_soft", edge))
        p.setPen(QPen(QBrush(bg), 1))
        p.drawPath(path)
        if self.accent:
            p.setClipPath(path)
            line = QLinearGradient(r.topLeft(), r.topRight())
            line.setColorAt(0, tm.color(self.accent, 0))
            line.setColorAt(0.5, tm.color(self.accent))
            line.setColorAt(1, tm.color(self.accent, 0))
            p.fillRect(QRectF(r.left(), r.top(), r.width(), 2), line)


# ------------------------------------------------------------------- button
class AuroraButton(QAbstractButton, Themed):
    """variant: primary | secondary | ghost | danger. Supports a loading state."""

    def __init__(self, text="", variant="primary", icon=None, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.variant = variant
        self.icon_name = icon
        self._hover = 0.0
        self._loading = False
        self._spin = 0
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFont(theme().font("body_strong"))
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_hover", v), self.update()))
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._tick)
        self._bind_theme()

    def font(self):  # token font, immune to the global stylesheet
        return theme().font("body_strong")

    def _tick(self):
        self._spin = (self._spin + 9) % 360
        self.update()

    def set_loading(self, loading, text=None):
        self._loading = loading
        if text is not None:
            self.setText(text)
        self.setEnabled(not loading)
        (self._timer.start if loading else self._timer.stop)()
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self.text()) + 44 + (24 if self.icon_name else 0)
        return QSize(max(w, 96), theme().control_height + 4)

    def _fade(self, to):
        if not theme().animations_enabled:
            self._hover = to
            self.update()
            return
        self._anim.stop()
        self._anim.setDuration(theme().duration("fast"))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(to)
        self._anim.start()

    def enterEvent(self, e):
        self._fade(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._fade(0.0)
        super().leaveEvent(e)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rad = RADIUS["md"]
        enabled = self.isEnabled() or self._loading
        down = self.isDown()
        if self.variant == "primary":
            # Neon gradient pill with a soft glow (sample designs).
            if self.isEnabled() or self._loading:
                for i, a in ((6, 18), (3, 34)):
                    p.setPen(Qt.NoPen)
                    p.setBrush(tm.color("accent", int(a * (0.6 + 0.4 * self._hover))))
                    p.drawRoundedRect(r.adjusted(-i / 2, -i / 4, i / 2, i / 2), rad + 2, rad + 2)
            bg = QLinearGradient(r.topLeft(), r.topRight())
            bg.setColorAt(0, _mix(tm.color("accent"), tm.color("accent_hover"), 0.15 * self._hover))
            bg.setColorAt(1, _mix(tm.color("accent_hover"), tm.color("accent"), 0.35 - 0.25 * self._hover))
            bg = QBrush(bg)
            fg, border = tm.color("on_accent"), Qt.NoPen
        elif self.variant == "danger":
            bg = tm.color("error", int(30 + 50 * self._hover))
            fg, border = tm.color("error"), QPen(tm.color("error"), 1)
        elif self.variant == "ghost":
            bg = tm.color("surface3", int(170 * self._hover))
            fg, border = _mix(tm.color("text2"), tm.color("text"), self._hover), Qt.NoPen
        else:
            bg = _mix(tm.glass("surface2"), tm.glass("surface3", 40), self._hover)
            fg = tm.color("text")
            border = QPen(_mix(tm.color("violet_soft", 70), tm.color("accent"), self._hover * 0.7), 1)
        if not enabled:
            bg, fg = tm.color("disabled_bg"), tm.color("disabled_text")
            border = QPen(tm.color("border"), 1) if self.variant != "ghost" else Qt.NoPen
        if down and isinstance(bg, QColor):
            bg = bg.darker(112)
        elif down:
            p.setOpacity(0.85)
        p.setPen(border)
        p.setBrush(bg)
        p.drawRoundedRect(r, rad, rad)
        if self.hasFocus() and self.variant == "primary":
            p.setPen(QPen(tm.color("accent", 90), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-0.5, -0.5, 0.5, 0.5), rad, rad)

        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self.text())
        lead = 22 if (self.icon_name or self._loading) else 0
        x = r.center().x() - (tw + lead) / 2
        if self._loading:
            p.setPen(QPen(fg, 2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(x, r.center().y() - 7, 14, 14), -self._spin * 16, 270 * 16)
        elif self.icon_name:
            draw_icon(p, self.icon_name, QRectF(x - 1, r.center().y() - 8, 16, 16), fg)
        p.setPen(fg)
        p.setFont(self.font())
        p.drawText(QRectF(x + lead, r.top(), tw + 2, r.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class IconButton(QAbstractButton, Themed):
    """Square icon-only button with hover surface and tooltip."""

    def __init__(self, icon, tooltip="", size=34, parent=None, danger_hover=False):
        super().__init__(parent)
        self.icon_name = icon
        self.danger_hover = danger_hover
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or icon)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._bind_theme()

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover = self.underMouse()
        fg = tm.color("text2")
        if hover:
            bg = tm.color("error") if self.danger_hover else tm.color("surface3")
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 8, 8)
            fg = QColor("#FFFFFF") if self.danger_hover else tm.color("text")
        if self.isChecked():
            fg = tm.color("accent")
        s = self.width() * 0.48
        draw_icon(p, self.icon_name, QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s), fg)


# --------------------------------------------------------------- search bar
class SearchBar(QWidget, Themed):
    """Large centred phone-number search with an animated focus ring."""
    submitted = Signal(str)

    def __init__(self, placeholder="Phone number  (other countries: + code, e.g. +971…)", parent=None):
        super().__init__(parent)
        self._focus = 0.0
        self.setMinimumHeight(68)
        self.setMaximumWidth(720)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(58, 10, 10, 10)
        lay.setSpacing(10)
        self.edit = QLineEdit()
        self.edit.setObjectName("bareInput")
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFrame(False)
        # Indian 10 digits, or + country code and number (spaces / dashes allowed).
        self.edit.setMaxLength(22)
        self.edit.setValidator(QRegularExpressionValidator(QRegularExpression(PHONE_INPUT_RE), self.edit))
        self.edit.setAccessibleName("Phone number search")
        self.edit.returnPressed.connect(self._submit)
        self.edit.installEventFilter(self)
        self.button = AuroraButton("Search", "primary", icon="search")
        self.button.setFixedHeight(48)
        self.button.clicked.connect(self._submit)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.button)
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_focus", v), self.update()))
        self._restyle()
        self._bind_theme()

    def _restyle(self):
        tm = theme()
        f = tm.font("title")
        f.setWeight(f.Weight.Normal)
        self.edit.setFont(f)
        self.edit.setStyleSheet(
            f"QLineEdit#bareInput {{ background: transparent; border: none; padding: 0; min-height: 40px;"
            f" font-size: {f.pointSizeF() * 0.85:.1f}pt;"
            f" color: {tm.hex('text')}; selection-background-color: {tm.hex('accent')}; }}")

    def _on_theme_changed(self):
        self._restyle()
        self.update()

    def eventFilter(self, obj, event):
        if obj is self.edit and event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            to = 1.0 if event.type() == event.Type.FocusIn else 0.0
            self._anim.stop()
            self._anim.setDuration(max(theme().duration("normal"), 1))
            self._anim.setStartValue(self._focus)
            self._anim.setEndValue(to)
            self._anim.start()
        return super().eventFilter(obj, event)

    def text(self):
        return self.edit.text().strip()

    def setText(self, value):
        self.edit.setText(value)

    def _submit(self):
        self.submitted.emit(self.text())

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        rad = r.height() / 2
        if self._focus > 0:
            p.setPen(QPen(tm.color("accent", int(70 * self._focus)), 6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, rad, rad)
        p.setPen(QPen(_mix(tm.color("violet_soft", 80), tm.color("accent"), self._focus), 1.2))
        p.setBrush(tm.glass("surface1"))
        p.drawRoundedRect(r, rad, rad)
        draw_icon(p, "search", QRectF(r.left() + 20, r.center().y() - 11, 22, 22),
                  _mix(tm.color("muted"), tm.color("accent"), self._focus), 2.0)


# ------------------------------------------------------------------- badges
class StatusBadge(QWidget, Themed):
    """Pill with a coloured dot. tone: success | warning | error | info | accent | muted."""

    def __init__(self, text="", tone="info", parent=None):
        super().__init__(parent)
        self._text, self.tone = text, tone
        self.setFont(theme().font("caption"))
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._bind_theme()

    def set(self, text, tone=None):
        self._text = text
        if tone:
            self.tone = tone
        self.updateGeometry()
        self.update()

    def text(self):
        return self._text

    def font(self):
        return theme().font("caption")

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self._text) + 34, 26)

    def paintEvent(self, _e):
        tm = theme()
        key = self.tone if self.tone != "muted" else "muted"
        c = tm.color(key)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(tm.color(key, 110), 1))
        p.setBrush(tm.color(key, 34))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(r.left() + 13, r.center().y()), 3.5, 3.5)
        p.setPen(c)
        p.setFont(self.font())
        p.drawText(r.adjusted(22, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self._text)


# ------------------------------------------------------------ text helpers
class Text(QLabel, Themed):
    """Label whose font and colour come from the type scale and tokens."""

    def __init__(self, text="", role="body", color="text", parent=None, wrap=False):
        super().__init__(text, parent)
        self.role, self.color_key = role, color
        self.setWordWrap(wrap)
        self._apply()
        theme().changed.connect(self._apply)

    def set_color(self, key):
        self.color_key = key
        self._apply()

    def _apply(self):
        tm = theme()
        f = tm.font(self.role)
        self.setFont(f)
        # The global QSS sets font and colour on every QWidget; a per-widget
        # rule built from the same tokens wins over it.
        weight = getattr(f.weight(), "value", f.weight())
        self.setStyleSheet(f"color: {tm.hex(self.color_key)}; background: transparent;"
                           f" font-size: {f.pointSizeF():.1f}pt; font-weight: {int(weight)};")


class DetailGrid(QWidget):
    """Two-column label/value grid for record details."""

    def __init__(self, columns=2, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(theme().space("xxl"))
        self.grid.setVerticalSpacing(theme().space("lg"))
        self.values = {}

    def set_items(self, items):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.values = {}
        for i, (label, value, *rest) in enumerate(items):
            color = rest[0] if rest else "text"
            cell = QVBoxLayout()
            cell.setSpacing(3)
            box = QWidget()
            box.setLayout(cell)
            cell.setContentsMargins(0, 0, 0, 0)
            cell.addWidget(Text(label.upper(), "caption", "muted"))
            v = Text(str(value), "body_strong", color)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            cell.addWidget(v)
            self.values[label] = v
            self.grid.addWidget(box, i // self.columns, i % self.columns)
        for c in range(self.columns):
            self.grid.setColumnStretch(c, 1)


# ------------------------------------------------------------------- empty
class EmptyState(QWidget):
    def __init__(self, icon="search", title="", message="", parent=None):
        super().__init__(parent)
        self.icon_name = icon
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(8)
        lay.addSpacing(72)
        self.title = Text(title, "section", "text")
        self.title.setAlignment(Qt.AlignCenter)
        self.message = Text(message, "body", "muted", wrap=True)
        self.message.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.title)
        lay.addWidget(self.message)
        theme().changed.connect(self.update)

    def set_text(self, title, message):
        self.title.setText(title)
        self.message.setText(message)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("accent", 26))
        p.drawEllipse(c, 32, 32)
        draw_icon(p, self.icon_name, QRectF(c.x() - 15, c.y() - 15, 30, 30), tm.color("accent"), 2)


# ------------------------------------------------------------------- toast
class Toast(QWidget):
    """Transient notification sliding in at the bottom-right of its parent."""

    def __init__(self, parent, text, tone="success", ms=3800):
        super().__init__(parent)
        self.tone, self._text = tone, text
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFont(theme().font("body_strong"))
        fm = QFontMetrics(self.font())
        w = min(max(fm.horizontalAdvance(text) + 76, 280), max(parent.width() - 48, 280))
        self.resize(w, 56)
        end = QPoint(parent.width() - w - 24, parent.height() - 56 - 24)
        self.move(end + QPoint(0, 24))
        eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(eff)
        self.show()
        self.raise_()
        d = max(theme().duration("normal"), 1)
        self._a1 = QPropertyAnimation(self, b"pos", self, duration=d, endValue=end,
                                      easingCurve=QEasingCurve.OutCubic)
        self._a2 = QPropertyAnimation(eff, b"opacity", self, duration=d, startValue=0.0, endValue=1.0)
        self._a1.start()
        self._a2.start()
        QTimer.singleShot(ms, self._fade_out)

    def font(self):
        return theme().font("body_strong")

    def _fade_out(self):
        eff = self.graphicsEffect()
        self._a3 = QPropertyAnimation(eff, b"opacity", self, duration=max(theme().duration("normal"), 1),
                                      startValue=1.0, endValue=0.0)
        self._a3.finished.connect(self.deleteLater)
        self._a3.start()

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(tm.color(self.tone, 150), 1))
        p.setBrush(tm.color("surface3"))
        p.drawRoundedRect(r, 12, 12)
        p.setBrush(tm.color(self.tone))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(r.left() + 10, r.top() + 14, 4, r.height() - 28), 2, 2)
        icon = {"success": "check", "error": "alert", "warning": "alert"}.get(self.tone, "bell")
        draw_icon(p, icon, QRectF(r.left() + 24, r.center().y() - 9, 18, 18), tm.color(self.tone), 2)
        p.setPen(tm.color("text"))
        p.setFont(self.font())
        p.drawText(r.adjusted(52, 0, -14, 0), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextSingleLine,
                   QFontMetrics(self.font()).elidedText(self._text, Qt.ElideRight, int(r.width() - 66)))


# ---------------------------------------------------------- animated stack
class PageScroller(QScrollArea):
    """Holds one page. The page fills the space when there is room, and the
    area scrolls when the window is smaller than the page needs, so pages are
    never cut off or squashed and the window can always fit the screen."""

    def __init__(self, page, parent=None):
        super().__init__(parent)
        self.page = page
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setObjectName("pageScroller")
        self.setStyleSheet("QScrollArea#pageScroller { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        self.setWidget(page)
        compact_inputs(page)


def compact_inputs(root):
    """Let drop-downs shrink below their longest entry (they show the full
    text when opened), so filter rows fit on smaller screens."""
    from PySide6.QtWidgets import QComboBox

    def fit_popup(combo):
        fm = combo.view().fontMetrics()
        widest = max((fm.horizontalAdvance(combo.itemText(i)) for i in range(combo.count())), default=80)
        combo.view().setMinimumWidth(widest + 40)

    for combo in root.findChildren(QComboBox):
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(min(max(combo.minimumContentsLength(), 6), 12))
        combo.setMinimumWidth(0)
        fit_popup(combo)
        model = combo.model()
        for sig in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.dataChanged):
            sig.connect(lambda *_, c=combo: fit_popup(c))


class AnimatedStack(QStackedWidget):
    """Page stack with a short fade transition. Each page is wrapped in a
    PageScroller; the public API still works with the pages themselves."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._areas = {}

    def addWidget(self, page):  # noqa: N802 (Qt API)
        area = PageScroller(page)
        self._areas[page] = area
        return super().addWidget(area)

    def area_for(self, page):
        return self._areas.get(page, page)

    def currentWidget(self):  # noqa: N802
        w = super().currentWidget()
        return w.page if isinstance(w, PageScroller) else w

    def widget(self, index):
        w = super().widget(index)
        return w.page if isinstance(w, PageScroller) else w

    def indexOf(self, page):  # noqa: N802
        return super().indexOf(self.area_for(page))

    def setCurrentWidget(self, page):  # noqa: N802
        target = self.area_for(page)
        if target is super().currentWidget() or not theme().animations_enabled or not self.isVisible():
            super().setCurrentWidget(target)
            return
        super().setCurrentWidget(target)
        eff = QGraphicsOpacityEffect(target)
        target.setGraphicsEffect(eff)
        d = theme().duration("normal")
        self._fade = QPropertyAnimation(eff, b"opacity", self, duration=d, startValue=0.0, endValue=1.0,
                                        easingCurve=QEasingCurve.OutCubic)
        self._fade.finished.connect(lambda: target.setGraphicsEffect(None))
        self._fade.start()


# ------------------------------------------------------------ step tracker
class StepIndicator(QWidget, Themed):
    """Numbered progress tracker: done steps get a tick, the current step is
    highlighted, later steps are dimmed. When the last step is current, every
    step shows as done."""
    BOOKING_STEPS = ("Enter phone", "Candidate details", "Choose slot", "Done")

    def __init__(self, current=0, steps=None, parent=None):
        super().__init__(parent)
        self.steps = list(steps or self.BOOKING_STEPS)
        self.current = 0
        self.setFixedHeight(58)
        self.setMinimumWidth(95 * len(self.steps))
        self.setMaximumWidth(760)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._bind_theme()
        self.set_current(current)

    def set_current(self, index):
        self.current = max(0, min(index, len(self.steps) - 1))
        self.setAccessibleName(f"Step {self.current + 1} of {len(self.steps)}: {self.steps[self.current]}")
        self.setToolTip(self.accessibleName())
        self.update()

    def is_done(self, index):
        last = len(self.steps) - 1
        return index < self.current or (self.current == last and index == last)

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = len(self.steps)
        seg = self.width() / n
        cy, rad = 16.0, 13.0
        for i in range(n - 1):  # connectors first, circles on top
            x1, x2 = seg * (i + 0.5) + rad + 4, seg * (i + 1.5) - rad - 4
            p.setPen(QPen(tm.color("accent") if i < self.current else tm.color("border_strong"), 2,
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x1, cy), QPointF(x2, cy))
        for i, label in enumerate(self.steps):
            c = QPointF(seg * (i + 0.5), cy)
            done, now = self.is_done(i), i == self.current
            if done:
                p.setPen(Qt.NoPen)
                p.setBrush(tm.color("accent"))
            elif now:
                p.setPen(QPen(tm.color("accent"), 2))
                p.setBrush(tm.color("accent", 40))
            else:
                p.setPen(QPen(tm.color("border_strong"), 1.5))
                p.setBrush(tm.color("surface2"))
            p.drawEllipse(c, rad, rad)
            if done:
                draw_icon(p, "check", QRectF(c.x() - 7, c.y() - 7, 14, 14), tm.color("on_accent"), 2.2)
            else:
                p.setPen(tm.color("accent") if now else tm.color("muted"))
                p.setFont(tm.font("body_strong"))
                p.drawText(QRectF(c.x() - rad, c.y() - rad, rad * 2, rad * 2), Qt.AlignCenter, str(i + 1))
            f = tm.font("body_strong" if now and seg >= 130 else "small")
            p.setFont(f)
            p.setPen(tm.color("text") if now else (tm.color("text2") if done else tm.color("muted")))
            text = QFontMetrics(f).elidedText(label, Qt.ElideRight, int(seg - 6))
            p.drawText(QRectF(c.x() - seg / 2, cy + rad + 6, seg, 20), Qt.AlignCenter, text)


# ------------------------------------------------------------ drawing helpers
def icon_tile(p, rect, icon, key="accent"):
    """Rounded-square icon tile with a tinted glow (card headers, KPI tiles)."""
    tm = theme()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, tm.color(key, 70))
    g.setColorAt(1, tm.color(key, 22))
    p.setPen(QPen(tm.color(key, 120), 1))
    p.setBrush(g)
    p.drawRoundedRect(rect, 10, 10)
    s = rect.width() * 0.5
    draw_icon(p, icon, QRectF(rect.center().x() - s / 2, rect.center().y() - s / 2, s, s), tm.color(key), 1.9)
    p.restore()


def smooth_path(points):
    """Catmull-Rom style smooth curve through points."""
    path = QPainterPath(points[0])
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6, p1.y() + (p2.y() - p0.y()) / 6)
        c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6, p2.y() - (p3.y() - p1.y()) / 6)
        path.cubicTo(c1, c2, p2)
    return path


def draw_area(p, rect, values, key="accent", line_width=2.2, dots=False, glow_last=True):
    """Smooth neon area chart of `values` inside rect. Returns the points."""
    tm = theme()
    if not values:
        return []
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    n = len(values)
    pts = [QPointF(rect.left() + (rect.width() * i / (n - 1) if n > 1 else rect.width() / 2),
                   rect.bottom() - (v - lo) / span * rect.height()) for i, v in enumerate(values)]
    if n == 1:
        pts = [QPointF(rect.left(), pts[0].y()), QPointF(rect.right(), pts[0].y())]
    line = smooth_path(pts)
    fill = QPainterPath(line)
    fill.lineTo(pts[-1].x(), rect.bottom())
    fill.lineTo(pts[0].x(), rect.bottom())
    fill.closeSubpath()
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, tm.color(key, 95))
    g.setColorAt(1, tm.color(key, 0))
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.fillPath(fill, g)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(tm.color(key, 60), line_width + 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(line)
    stroke = QLinearGradient(rect.topLeft(), rect.topRight())
    stroke.setColorAt(0, tm.color(key))
    stroke.setColorAt(1, _mix(tm.color(key), tm.color("pink"), 0.55))
    p.setPen(QPen(QBrush(stroke), line_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(line)
    if dots:
        for pt in pts:
            p.setPen(QPen(tm.color(key), 1.6))
            p.setBrush(tm.color("surface1"))
            p.drawEllipse(pt, 3.2, 3.2)
    if glow_last:
        last = pts[-1]
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color(key, 70))
        p.drawEllipse(last, 7, 7)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(last, 3, 3)
    p.restore()
    return pts


def card_header(icon, title, subtitle="", key="accent"):
    """Card title row in the style of the samples: icon tile + title + subtitle."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(12)
    tile = QWidget()
    tile.setFixedSize(38, 38)
    tile.paintEvent = lambda e, w=tile: _paint_tile(w, icon, key)
    lay.addWidget(tile, 0, Qt.AlignTop)
    col = QVBoxLayout()
    col.setSpacing(1)
    box.title = Text(title, "section")
    col.addWidget(box.title)
    box.subtitle = Text(subtitle, "small", "muted", wrap=True)
    box.subtitle.setVisible(bool(subtitle))
    col.addWidget(box.subtitle)
    lay.addLayout(col, 1)
    box.right = lay
    theme().changed.connect(tile.update)
    return box


def _paint_tile(w, icon, key):
    p = QPainter(w)
    icon_tile(p, QRectF(w.rect()).adjusted(1, 1, -1, -1), icon, key)


# --------------------------------------------------------------- flow grid
class FlowGrid(QWidget):
    """Puts cards side by side, and wraps them onto more rows when the window
    is too narrow (e.g. 5 KPI cards → 3 + 2 on a laptop)."""

    def __init__(self, widgets, min_width=200, spacing=16, parent=None):
        super().__init__(parent)
        self.items = list(widgets)
        self.min_width = min_width
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(spacing)
        self._cols = 0
        for wdg in self.items:
            wdg.setMinimumWidth(0)
            wdg.setSizePolicy(QSizePolicy.Ignored, wdg.sizePolicy().verticalPolicy())
        self._reflow(len(self.items))

    def minimumSizeHint(self):
        return QSize(self.min_width, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        sp = self.grid.spacing()
        self._reflow(max(1, min(len(self.items), (self.width() + sp) // (self.min_width + sp))))

    def _reflow(self, cols):
        if cols == self._cols:
            return
        self._cols = cols
        for wdg in self.items:
            self.grid.removeWidget(wdg)
        for i, wdg in enumerate(self.items):
            self.grid.addWidget(wdg, i // cols, i % cols)
        for c in range(max(self.grid.columnCount(), len(self.items))):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)


# ---------------------------------------------------------------- KPI tile
class KPIWidget(PremiumCard):
    """KPI card: icon tile, label, big value, caption and an optional sparkline."""

    def __init__(self, label, value="0", caption="", accent="accent", icon="dashboard", parent=None):
        super().__init__(parent, accent=None, padding=theme().space("lg"))
        self.accent_key, self.icon_name = accent, icon
        self.trend = []
        head = QHBoxLayout()
        head.setContentsMargins(48, 0, 0, 0)
        self.label = Text(label, "body_strong", "text2", wrap=True)
        head.addWidget(self.label, 1)
        self.body.addLayout(head)
        self.body.addSpacing(6)
        self.value_label = Text(str(value), "kpi", "text")
        self.caption = Text(caption, "small", "muted", wrap=True)
        self.body.addWidget(self.value_label)
        self.body.addWidget(self.caption)
        self.setMinimumHeight(138)

    def set_value(self, value, caption=None):
        self.value_label.setText(str(value))
        if caption is not None:
            self.caption.setText(caption)

    def set_trend(self, values):
        self.trend = list(values or [])
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pad = theme().space("lg")
        icon_tile(p, QRectF(pad, pad - 6, 36, 36), self.icon_name, self.accent_key)
        if len(self.trend) >= 2 and any(self.trend):
            # Beside the big number, above the caption (like the sample KPI cards).
            w = self.width() * 0.48
            top = self.value_label.geometry().top() + 4
            draw_area(p, QRectF(self.width() - w - pad, top, w, max(self.value_label.height() - 8, 24)),
                      self.trend, self.accent_key, line_width=2.0)


# ------------------------------------------------------------- ring gauge
class RingGauge(QWidget, Themed):
    """Glowing gradient ring (270°) with tick marks and a big centre value."""

    def __init__(self, parent=None, size=220):
        super().__init__(parent)
        self.value, self.text, self.caption = 0.0, "0%", ""
        self.setMinimumSize(size, size)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._shown = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_shown", v), self.update()))
        self._bind_theme()

    def set_value(self, fraction, text=None, caption=""):
        self.value = max(0.0, min(float(fraction), 1.0))
        self.text = text if text is not None else f"{round(self.value * 100)}%"
        self.caption = caption
        if theme().animations_enabled and self.isVisible():
            self._anim.stop()
            self._anim.setDuration(theme().duration("slow") * 2)
            self._anim.setEasingCurve(QEasingCurve.OutCubic)
            self._anim.setStartValue(self._shown)
            self._anim.setEndValue(self.value)
            self._anim.start()
        else:
            self._shown = self.value
            self.update()

    def paintEvent(self, _e):
        import math
        from PySide6.QtGui import QConicalGradient
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 16
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        c = r.center()
        # Tick marks around the ring.
        p.setPen(QPen(tm.color("border_strong"), 1.4, Qt.SolidLine, Qt.RoundCap))
        for i in range(31):
            a = math.radians(225 - 270 * i / 30)
            r1, r2 = side / 2 + 2, side / 2 + (8 if i % 5 == 0 else 5)
            p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() - r1 * math.sin(a)),
                       QPointF(c.x() + r2 * math.cos(a), c.y() - r2 * math.sin(a)))
        ring = r.adjusted(16, 16, -16, -16)
        width = max(side * 0.075, 10)
        p.setPen(QPen(tm.color("surface3"), width, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, 225 * 16, -270 * 16)
        span = 270 * self._shown
        if span > 0.5:
            stops = tm.gradient_colors()
            g = QConicalGradient(c, 225)
            g.setColorAt(0, stops[0])
            g.setColorAt(0.4, stops[1] if len(stops) > 1 else stops[0])
            g.setColorAt(0.75, stops[2] if len(stops) > 2 else stops[-1])
            g.setColorAt(1, stops[0])
            for extra, alpha in ((14, 26), (7, 50)):
                glow = QPen(stops[0], width + extra, Qt.SolidLine, Qt.RoundCap)
                col = QColor(stops[0])
                col.setAlpha(alpha)
                glow.setColor(col)
                p.setPen(glow)
                p.drawArc(ring, 225 * 16, int(-span * 16))
            p.setPen(QPen(QBrush(g), width, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 225 * 16, int(-span * 16))
        inner = ring.adjusted(width * 1.6, width * 1.6, -width * 1.6, -width * 1.6)
        p.setPen(QPen(tm.color("border"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(inner)
        f = tm.font("kpi")
        f.setPointSizeF(max(14.0, side / 9))
        p.setFont(f)
        p.setPen(tm.color("text"))
        p.drawText(QRectF(inner.left(), c.y() - side * 0.14, inner.width(), side * 0.18), Qt.AlignCenter, self.text)
        p.setFont(tm.font("small"))
        p.setPen(tm.color("muted"))
        p.drawText(QRectF(inner.left() + 6, c.y() + side * 0.05, inner.width() - 12, side * 0.16),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.caption)


# ------------------------------------------------------------- area chart
class AreaChart(QWidget, Themed):
    """Smooth neon area chart with grid lines, axis labels and glowing dots."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.points = []  # [(label, value)]
        self.setMinimumHeight(220)
        self._bind_theme()

    def set_points(self, points):
        self.points = list(points)
        self.update()

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.points:
            p.setPen(tm.color("muted"))
            p.drawText(self.rect(), Qt.AlignCenter, "No data yet")
            return
        values = [v for _, v in self.points]
        top = max(max(values), 1)
        step = max(1, -(-top // 4))
        top = step * 4
        plot = QRectF(36, 10, self.width() - 48, self.height() - 40)
        p.setFont(tm.font("small"))
        for i in range(5):
            y = plot.bottom() - plot.height() * i / 4
            p.setPen(QPen(tm.color("border"), 1, Qt.DashLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(tm.color("muted"))
            p.drawText(QRectF(0, y - 9, 30, 18), Qt.AlignRight | Qt.AlignVCenter, str(step * i))
        n = len(values)
        real = [QPointF(plot.left() + (plot.width() * i / (n - 1) if n > 1 else plot.width() / 2),
                        plot.bottom() - v / top * plot.height()) for i, v in enumerate(values)]
        self._draw_real(p, plot, real)
        every = max(1, n // 7)
        p.setPen(tm.color("muted"))
        last_x = -1e9
        for i, (label, _) in enumerate(self.points):
            x = real[i].x()
            if (i % every == 0 or i == n - 1) and x - last_x >= 64:
                p.drawText(QRectF(x - 30, plot.bottom() + 6, 60, 18), Qt.AlignCenter, label)
                last_x = x

    def _draw_real(self, p, plot, real):
        tm = theme()
        if len(real) == 1:
            real = [QPointF(plot.left(), real[0].y()), QPointF(plot.right(), real[0].y())]
        line = smooth_path(real)
        fill = QPainterPath(line)
        fill.lineTo(real[-1].x(), plot.bottom())
        fill.lineTo(real[0].x(), plot.bottom())
        fill.closeSubpath()
        g = QLinearGradient(plot.topLeft(), plot.bottomLeft())
        g.setColorAt(0, tm.color("accent", 110))
        g.setColorAt(1, tm.color("accent", 0))
        p.fillPath(fill, g)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(tm.color("accent", 55), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)
        stroke = QLinearGradient(plot.topLeft(), plot.topRight())
        stroke.setColorAt(0, tm.color("cyan"))
        stroke.setColorAt(0.5, tm.color("accent"))
        stroke.setColorAt(1, tm.color("pink"))
        p.setPen(QPen(QBrush(stroke), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)
        for pt in real:
            p.setPen(QPen(tm.color("accent_hover"), 1.8))
            p.setBrush(tm.color("surface1"))
            p.drawEllipse(pt, 3.4, 3.4)
        last = real[-1]
        p.setPen(Qt.NoPen)
        p.setBrush(tm.color("pink", 80))
        p.drawEllipse(last, 8, 8)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(last, 3.2, 3.2)


# --------------------------------------------------------------- bar chart
class BarChart(QWidget, Themed):
    """Horizontal comparison bars: [(label, value, max_value)]."""

    def __init__(self, parent=None, show_total=True):
        super().__init__(parent)
        self.rows = []
        self.show_total = show_total
        self.setMinimumHeight(160)
        self._bind_theme()

    def set_rows(self, rows):
        self.rows = rows
        self.setMinimumHeight(max(160, 44 * len(rows) + 8))
        self.update()

    def paintEvent(self, _e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.rows:
            p.setPen(tm.color("muted"))
            p.drawText(self.rect(), Qt.AlignCenter, "No data yet")
            return
        label_w = int(max(80, min(150, self.width() * 0.32)))
        y = 4
        pairs = [("violet", "pink"), ("cyan", "violet"), ("pink", "gold"), ("info", "cyan"), ("success", "cyan")]
        for i, (label, value, total) in enumerate(self.rows):
            p.setFont(tm.font("small"))
            p.setPen(tm.color("text2"))
            p.drawText(QRectF(0, y, label_w - 10, 30), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(label, Qt.ElideRight, label_w - 12))
            value_w = 62 if self.show_total else 34
            track = QRectF(label_w, y + 9, max(self.width() - label_w - value_w - 8, 20), 12)
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("surface3"))
            p.drawRoundedRect(track, 6, 6)
            frac = min((value / total) if total else 0, 1)
            bar = QRectF(track.left(), track.top(), max(track.width() * frac, 6 if value else 0), 12)
            a, b = pairs[i % len(pairs)]
            g = QLinearGradient(bar.topLeft(), bar.topRight())
            g.setColorAt(0, tm.color(a))
            g.setColorAt(1, tm.color(b))
            if value:
                p.setBrush(tm.color(a, 50))
                p.drawRoundedRect(bar.adjusted(-1, -3, 2, 3), 8, 8)
            p.setBrush(g)
            p.drawRoundedRect(bar, 6, 6)
            p.setFont(tm.font("body_strong"))
            p.setPen(tm.color("text"))
            p.drawText(QRectF(track.right() + 8, y, value_w, 30), Qt.AlignVCenter | Qt.AlignLeft,
                       f"{value}/{total}" if self.show_total else str(value))
            y += 44


# -------------------------------------------------------------- day tracker
def slot_days(starting_date, ending_date, today=None, cancelled=False):
    """(total, completed) for the PC-day tracker.

    One PC per booked day, so it always matches "Total days" (a normal booking,
    start + 10 days, has 11). A day becomes "completed" (X mark) once it has
    fully passed: on day 4 of the slot, 3 PCs show X."""
    from datetime import date as _date
    today = today or _date.today()
    total = max((ending_date - starting_date).days + 1, 1)
    done = min(max((today - starting_date).days, 0), total)
    return total, done


class DayTracker(QWidget, Themed):
    """One small glowing PC icon per booked day. Completed days get a glowing
    X mark; remaining days glow lavender. Wraps onto more rows when needed."""

    CELL, GAP = 40, 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.total, self.done, self.cancelled = 10, 0, False
        self.start = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._bind_theme()

    def set_booking(self, starting_date, ending_date, today=None, cancelled=False):
        self.start = starting_date
        self.total, self.done = slot_days(starting_date, ending_date, today, cancelled)
        self.cancelled = cancelled
        self.setToolTip(self.summary())
        self.updateGeometry()
        self.update()

    def summary(self):
        if self.cancelled:
            return f"Cancelled · {self.done} of {self.total} days were completed"
        left = self.total - self.done
        if left == 0:
            return f"All {self.total} days completed"
        return f"{self.done} of {self.total} days completed  ·  {left} to go"

    def _per_row(self, width=None):
        width = width or self.width() or 480
        return max(1, (width + self.GAP) // (self.CELL + self.GAP))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        rows = -(-self.total // self._per_row(w))
        return rows * (self.CELL + 18 + self.GAP)

    def sizeHint(self):
        return QSize(10 * (self.CELL + self.GAP), self.heightForWidth(10 * (self.CELL + self.GAP)))

    def minimumSizeHint(self):
        return QSize(self.CELL * 3, self.heightForWidth(self.CELL * 3 + self.GAP * 2))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def paintEvent(self, _e):
        from datetime import timedelta as _td
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        per = self._per_row()
        for i in range(self.total):
            row, col = divmod(i, per)
            x = col * (self.CELL + self.GAP)
            y = row * (self.CELL + 18 + self.GAP)
            cell = QRectF(x, y, self.CELL, self.CELL)
            done = i < self.done
            key = "error" if done else ("muted" if self.cancelled else "accent")
            # glow halo
            halo = QRadialGradient(cell.center(), self.CELL * 0.75)
            halo.setColorAt(0, tm.color(key, 70 if done else 55))
            halo.setColorAt(1, tm.color(key, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(cell.center(), self.CELL * 0.75, self.CELL * 0.75)
            # glass tile
            p.setBrush(tm.glass("surface2", -20))
            p.setPen(QPen(tm.color(key, 170), 1.2))
            p.drawRoundedRect(cell.adjusted(1, 1, -1, -1), 10, 10)
            draw_icon(p, "machines", cell.adjusted(9, 8, -9, -10), tm.color(key, 120 if done else 255), 1.8)
            if done:  # glowing X
                c = cell.center()
                s = self.CELL * 0.26
                for width, alpha in ((6, 70), (2.6, 255)):
                    p.setPen(QPen(tm.color("error", alpha), width, Qt.SolidLine, Qt.RoundCap))
                    p.drawLine(QPointF(c.x() - s, c.y() - s), QPointF(c.x() + s, c.y() + s))
                    p.drawLine(QPointF(c.x() + s, c.y() - s), QPointF(c.x() - s, c.y() + s))
            # day number under the PC
            p.setPen(tm.color("error" if done else "text2"))
            f = tm.font("caption")
            p.setFont(f)
            label = f"Day {i + 1}"
            if self.start is not None:
                label = (self.start + _td(days=i)).strftime("%d %b")
            p.drawText(QRectF(x - 6, y + self.CELL + 2, self.CELL + 12, 16), Qt.AlignCenter, label)


class DayTrackerCard(PremiumCard):
    """Card: title, a one-line summary and the DayTracker."""

    def __init__(self, title="Slot days", parent=None):
        super().__init__(parent, accent="accent")
        head = QHBoxLayout()
        head.addWidget(Text(title, "section"))
        head.addStretch(1)
        self.badge = StatusBadge("", "accent")
        head.addWidget(self.badge)
        self.body.addLayout(head)
        self.caption = Text("Each PC is one day of the slot. A glowing X means that day is completed.",
                            "small", "muted", wrap=True)
        self.body.addWidget(self.caption)
        self.tracker = DayTracker()
        self.body.addWidget(self.tracker)

    def set_booking(self, starting_date, ending_date, today=None, cancelled=False):
        self.tracker.set_booking(starting_date, ending_date, today, cancelled)
        t = self.tracker
        tone = "muted" if cancelled else ("success" if t.done >= t.total else "accent")
        self.badge.set(t.summary(), tone)
