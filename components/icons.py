"""Line icons drawn with QPainter (no image files, crisp at any DPI)."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen


def draw_icon(p: QPainter, name, rect: QRectF, color, width=1.8):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = min(rect.width(), rect.height())
    x, y = rect.center().x() - s / 2, rect.center().y() - s / 2

    def P(fx, fy):
        return QPointF(x + fx * s, y + fy * s)

    def R(fx, fy, fw, fh):
        return QRectF(x + fx * s, y + fy * s, fw * s, fh * s)

    if name == "search":
        p.drawEllipse(R(0.14, 0.14, 0.52, 0.52))
        p.drawLine(P(0.58, 0.58), P(0.86, 0.86))
    elif name == "home":
        path = QPainterPath(P(0.14, 0.48))
        for pt in (P(0.5, 0.16), P(0.86, 0.48)):
            path.lineTo(pt)
        p.drawPath(path)
        p.drawPolyline([P(0.24, 0.42), P(0.24, 0.84), P(0.76, 0.84), P(0.76, 0.42)])
        p.drawRect(R(0.42, 0.6, 0.16, 0.24))
    elif name == "dashboard":
        for fx, fy, fw, fh in ((0.14, 0.14, 0.32, 0.4), (0.54, 0.14, 0.32, 0.24),
                               (0.14, 0.62, 0.32, 0.24), (0.54, 0.46, 0.32, 0.4)):
            p.drawRoundedRect(R(fx, fy, fw, fh), 2, 2)
    elif name == "machines":
        p.drawRoundedRect(R(0.12, 0.18, 0.76, 0.48), 3, 3)
        p.drawLine(P(0.36, 0.82), P(0.64, 0.82))
        p.drawLine(P(0.5, 0.66), P(0.5, 0.82))
    elif name == "history":
        p.drawArc(R(0.14, 0.14, 0.72, 0.72), 100 * 16, 300 * 16)
        p.drawPolyline([P(0.5, 0.32), P(0.5, 0.52), P(0.64, 0.6)])
        p.drawPolyline([P(0.1, 0.3), P(0.2, 0.42), P(0.32, 0.32)])
    elif name == "reports":
        p.drawLine(P(0.16, 0.84), P(0.84, 0.84))
        for fx, top in ((0.22, 0.56), (0.42, 0.3), (0.62, 0.46)):
            p.drawRoundedRect(QRectF(P(fx, top), P(fx + 0.14, 0.84)), 2, 2)
    elif name == "settings":
        c = rect.center()
        r1, r2 = s * 0.34, s * 0.26
        path = QPainterPath()
        for i in range(16):
            a = math.pi * 2 * i / 16
            r = r1 if i % 2 == 0 else r2
            pt = QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(c, s * 0.1, s * 0.1)
    elif name == "user":
        p.drawEllipse(R(0.34, 0.14, 0.32, 0.32))
        p.drawArc(R(0.18, 0.56, 0.64, 0.6), 0, 180 * 16)
    elif name == "bell":
        path = QPainterPath(P(0.22, 0.7))
        path.cubicTo(P(0.3, 0.6), P(0.26, 0.2), P(0.5, 0.18))
        path.cubicTo(P(0.74, 0.2), P(0.7, 0.6), P(0.78, 0.7))
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(P(0.44, 0.82), P(0.56, 0.82))
    elif name == "calendar":
        p.drawRoundedRect(R(0.14, 0.2, 0.72, 0.64), 3, 3)
        p.drawLine(P(0.14, 0.4), P(0.86, 0.4))
        p.drawLine(P(0.34, 0.12), P(0.34, 0.26))
        p.drawLine(P(0.66, 0.12), P(0.66, 0.26))
    elif name == "lock":
        p.drawRoundedRect(R(0.2, 0.44, 0.6, 0.42), 3, 3)
        p.drawArc(R(0.32, 0.16, 0.36, 0.5), 0, 180 * 16)
    elif name == "check":
        p.drawPolyline([P(0.2, 0.52), P(0.42, 0.72), P(0.8, 0.3)])
    elif name == "alert":
        path = QPainterPath(P(0.5, 0.14))
        path.lineTo(P(0.88, 0.82))
        path.lineTo(P(0.12, 0.82))
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(P(0.5, 0.38), P(0.5, 0.58))
        p.drawPoint(P(0.5, 0.7))
    elif name == "back":
        p.drawPolyline([P(0.58, 0.22), P(0.3, 0.5), P(0.58, 0.78)])
    elif name == "arrow_right":
        p.drawPolyline([P(0.42, 0.22), P(0.7, 0.5), P(0.42, 0.78)])
    elif name == "arrow":
        p.drawLine(P(0.2, 0.5), P(0.8, 0.5))
        p.drawPolyline([P(0.56, 0.26), P(0.8, 0.5), P(0.56, 0.74)])
    elif name == "sun":
        p.drawEllipse(R(0.34, 0.34, 0.32, 0.32))
        c = rect.center()
        for i in range(8):
            a = math.pi * 2 * i / 8
            p.drawLine(QPointF(c.x() + s * 0.26 * math.cos(a), c.y() + s * 0.26 * math.sin(a)),
                       QPointF(c.x() + s * 0.38 * math.cos(a), c.y() + s * 0.38 * math.sin(a)))
    elif name == "moon":
        path = QPainterPath()
        path.addEllipse(R(0.16, 0.16, 0.66, 0.66))
        cut = QPainterPath()
        cut.addEllipse(R(0.36, 0.06, 0.6, 0.6))
        p.drawPath(path.subtracted(cut))
    elif name == "menu":
        for fy in (0.3, 0.5, 0.7):
            p.drawLine(P(0.2, fy), P(0.8, fy))
    elif name == "min":
        p.drawLine(P(0.28, 0.5), P(0.72, 0.5))
    elif name == "max":
        p.drawRect(R(0.28, 0.28, 0.44, 0.44))
    elif name == "restore":
        p.drawRect(R(0.26, 0.36, 0.38, 0.38))
        p.drawPolyline([P(0.38, 0.36), P(0.38, 0.24), P(0.76, 0.24), P(0.76, 0.62), P(0.64, 0.62)])
    elif name == "close":
        p.drawLine(P(0.3, 0.3), P(0.7, 0.7))
        p.drawLine(P(0.7, 0.3), P(0.3, 0.7))
    elif name == "mail":
        p.drawRoundedRect(R(0.12, 0.24, 0.76, 0.52), 3, 3)
        p.drawPolyline([P(0.14, 0.28), P(0.5, 0.56), P(0.86, 0.28)])
    elif name == "chat":
        p.drawRoundedRect(R(0.14, 0.18, 0.72, 0.5), 8, 8)
        p.drawPolyline([P(0.3, 0.68), P(0.26, 0.84), P(0.46, 0.68)])
    elif name == "help":
        p.drawEllipse(R(0.12, 0.12, 0.76, 0.76))
        path = QPainterPath(P(0.38, 0.4))
        path.cubicTo(P(0.38, 0.26), P(0.62, 0.26), P(0.62, 0.4))
        path.cubicTo(P(0.62, 0.5), P(0.5, 0.5), P(0.5, 0.6))
        p.drawPath(path)
        p.drawPoint(P(0.5, 0.72))
    elif name == "logo":
        # Aurora ring with a teal-violet core.
        p.drawEllipse(R(0.1, 0.1, 0.8, 0.8))
        p.drawArc(R(0.26, 0.26, 0.48, 0.48), 30 * 16, 240 * 16)
        p.drawPoint(P(0.5, 0.5))
    p.restore()
