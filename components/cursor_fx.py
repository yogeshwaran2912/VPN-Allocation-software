"""Interactive "network" cursor (Advantage Pro: Networking with success).

- Focus brackets: four glowing corner brackets frame the pointer. Over a
  button / clickable item they glide out and LOCK onto its edges.
- Network trail: moving the mouse drops small diamond nodes linked by thin
  lines, like a network map, that fade away.
- Data packets: each click fires light-dashes outward and the brackets pulse.
- Uses the theme colours, so it changes with the colour sets.

It is a click-through transparent window lying over the app window (the
normal arrow stays). It repaints only the area that changed and only while
something moves, so it costs nothing when the mouse is still.
"""
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from design.theme import theme

FPS_MS = 16              # ~60 frames a second
NODE_GAP = 22            # px of movement between trail nodes
NODE_LIFE = 0.045        # life lost per frame (about 0.35 s)
MAX_NODES = 16
LINK_DIST = 80           # nodes closer than this get a mesh link
REST = 11                # half size of the brackets around the bare pointer


def clickable_widget(w):
    """The button / clickable widget under the pointer, or None."""
    while w is not None:
        if isinstance(w, QAbstractButton) and w.isEnabled():
            return w
        if w.testAttribute(Qt.WA_SetCursor) and w.cursor().shape() == Qt.PointingHandCursor:
            return w
        if w.isWindow():
            break
        w = w.parentWidget()
    return None


def is_clickable(w):
    return clickable_widget(w) is not None


def _lerp(a, b, t):
    return a + (b - a) * t


class CursorFX(QWidget):
    def __init__(self, host):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                 | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        super().__init__(None, flags)
        self.host = host
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.enabled = True
        self.cursor_pt = QPointF()          # pointer, window coordinates
        self.frame = QRectF()               # current bracket rectangle
        self.locked = 0.0                   # 0 free .. 1 locked on a button
        self.pulse = 0.0                    # click pulse 1 -> 0
        self.nodes = []                     # [x, y, life]
        self.packets = []                   # [x, y, angle, age]
        self._last_node = None
        self._was_down = False
        self._dirty_prev = QRect()
        self._timer = QTimer(self, interval=FPS_MS)
        self._timer.timeout.connect(self.tick)

    # ------------------------------------------------------------ control
    def set_enabled(self, on):
        self.enabled = bool(on)
        if self.enabled:
            self._timer.start()
        else:
            self._timer.stop()
            self.hide()

    def _active(self, gpos):
        h = self.host
        return (self.enabled and h.isVisible() and not h.isMinimized()
                and QApplication.activeWindow() is h and h.frameGeometry().contains(gpos))

    def _reset(self):
        self.nodes.clear()
        self.packets.clear()
        self._last_node = None
        self.frame = QRectF()
        self.pulse = 0.0

    # -------------------------------------------------------------- frame
    def tick(self):
        gpos = QCursor.pos()
        if not self._active(gpos):
            if self.isVisible():
                self.hide()
                self._reset()
            return
        geo = self.host.geometry()
        if self.geometry() != geo:
            self.setGeometry(geo)
        if not self.isVisible():
            self.show()

        p = QPointF(self.mapFromGlobal(gpos))
        moved = p != self.cursor_pt
        self.cursor_pt = p

        # network trail: a node every NODE_GAP px of movement
        if self._last_node is None or math.hypot(p.x() - self._last_node.x(),
                                                 p.y() - self._last_node.y()) >= NODE_GAP:
            if self._last_node is not None:
                self.nodes.append([p.x(), p.y(), 1.0])
                self.nodes = self.nodes[-MAX_NODES:]
            self._last_node = QPointF(p)
        for n in self.nodes:
            n[2] -= NODE_LIFE
        self.nodes = [n for n in self.nodes if n[2] > 0]

        # brackets: lock onto the clickable widget, else frame the pointer
        target_w = clickable_widget(QApplication.widgetAt(gpos))
        if target_w is not None:
            tl = self.mapFromGlobal(target_w.mapToGlobal(target_w.rect().topLeft()))
            target = QRectF(tl.x(), tl.y(), target_w.width(), target_w.height()).adjusted(-5, -4, 5, 4)
            self.locked = _lerp(self.locked, 1.0, 0.3)
        else:
            target = QRectF(p.x() - REST, p.y() - REST, REST * 2, REST * 2)
            self.locked = _lerp(self.locked, 0.0, 0.3)
        if self.frame.isNull():
            self.frame = QRectF(target)
        else:
            k = 0.32
            self.frame = QRectF(_lerp(self.frame.left(), target.left(), k), _lerp(self.frame.top(), target.top(), k),
                                _lerp(self.frame.width(), target.width(), k),
                                _lerp(self.frame.height(), target.height(), k))

        # click: data packets + pulse
        down = bool(QGuiApplication.mouseButtons() & Qt.LeftButton)
        if down and not self._was_down:
            self.pulse = 1.0
            for i in range(8):
                self.packets.append([p.x(), p.y(), i * math.pi / 4 + math.pi / 8, 0.0])
        self._was_down = down
        self.pulse = max(0.0, self.pulse - 0.08)
        for k in self.packets:
            k[3] += 0.05
        self.packets = [k for k in self.packets if k[3] < 1.0]

        busy = (moved or self.nodes or self.packets or self.pulse > 0
                or abs(self.frame.width() - target.width()) > 0.5 or abs(self.frame.left() - target.left()) > 0.5)
        if busy:
            dirty = self._dirty_rect()
            self.update(dirty.united(self._dirty_prev))
            self._dirty_prev = dirty

    def _dirty_rect(self):
        r = self.frame.adjusted(-24, -24, 24, 24)
        for x, y, _ in self.nodes:
            r = r.united(QRectF(x - 12, y - 12, 24, 24))
        for x, y, _, age in self.packets:
            r = r.united(QRectF(x - 80, y - 80, 160, 160))
        return r.toAlignedRect()

    # -------------------------------------------------------------- paint
    def paintEvent(self, e):
        tm = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(e.rect())
        self._paint_trail(p, tm)
        self._paint_packets(p, tm)
        self._paint_brackets(p, tm)

    def _paint_trail(self, p, tm):
        nodes = self.nodes + ([[self.cursor_pt.x(), self.cursor_pt.y(), 1.0]] if self.nodes else [])
        # mesh links (non-neighbours close together), then the main chain
        for i, (x1, y1, l1) in enumerate(nodes):
            for x2, y2, l2 in nodes[i + 2:]:
                d = math.hypot(x2 - x1, y2 - y1)
                if d < LINK_DIST:
                    p.setPen(QPen(tm.color("pink", int(70 * min(l1, l2) * (1 - d / LINK_DIST))), 1))
                    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        for (x1, y1, l1), (x2, y2, l2) in zip(nodes, nodes[1:]):
            p.setPen(QPen(tm.color("accent", int(150 * min(l1, l2))), 1.3))
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        p.setPen(Qt.NoPen)
        for x, y, life in self.nodes:   # glowing diamonds
            s = 2.0 + 2.5 * life
            for grow, alpha in ((2.2, 50), (1.0, 230)):
                path = QPainterPath()
                path.moveTo(x, y - s * grow)
                path.lineTo(x + s * grow, y)
                path.lineTo(x, y + s * grow)
                path.lineTo(x - s * grow, y)
                path.closeSubpath()
                p.setBrush(tm.color("violet_soft", int(alpha * life)))
                p.drawPath(path)

    def _paint_packets(self, p, tm):
        for x, y, ang, age in self.packets:
            dist = 10 + 70 * (1 - (1 - age) ** 2)        # fast then slowing
            dx, dy = math.cos(ang), math.sin(ang)
            a = QPointF(x + dx * dist, y + dy * dist)
            b = QPointF(x + dx * (dist - 12 * (1 - age)), y + dy * (dist - 12 * (1 - age)))
            p.setPen(QPen(tm.color("accent", int(90 * (1 - age))), 5, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, b)
            p.setPen(QPen(tm.color("violet_soft", int(255 * (1 - age))), 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, b)

    def _paint_brackets(self, p, tm):
        if self.frame.isNull():
            return
        r = self.frame.adjusted(-6 * self.pulse, -6 * self.pulse, 6 * self.pulse, 6 * self.pulse)
        lock = self.locked
        if lock > 0.05:  # faint glass highlight inside a locked button
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("accent", int(26 * lock)))
            p.drawRoundedRect(r, 10, 10)
        arm = max(4.0, min(r.width(), r.height()) * (0.3 - 0.06 * lock))
        corners = ((r.topLeft(), 1, 1), (r.topRight(), -1, 1), (r.bottomLeft(), 1, -1), (r.bottomRight(), -1, -1))
        for width, alpha in ((6, int(60 + 40 * lock)), (2, 255)):
            p.setPen(QPen(tm.color("accent" if width > 2 else "violet_soft", alpha), width,
                          Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            for c, sx, sy in corners:
                p.drawPolyline([QPointF(c.x(), c.y() + sy * arm), c, QPointF(c.x() + sx * arm, c.y())])
        # centre spark on the bare pointer
        if lock < 0.5:
            p.setPen(Qt.NoPen)
            p.setBrush(tm.color("violet_soft", int(220 * (1 - lock))))
            c = self.cursor_pt
            path = QPainterPath()
            path.moveTo(c.x(), c.y() - 2.6)
            path.lineTo(c.x() + 2.6, c.y())
            path.lineTo(c.x(), c.y() + 2.6)
            path.lineTo(c.x() - 2.6, c.y())
            path.closeSubpath()
            p.drawPath(path)
