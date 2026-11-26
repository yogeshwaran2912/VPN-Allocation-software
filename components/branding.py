"""Company logo helpers. The logo is a round badge, so it is cropped to a
circle (its square corners are hidden) and scaled smoothly for any size.
Everything degrades gracefully if logo.png is missing."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPixmap

import config

_cache = {}


def _source():
    if "src" not in _cache:
        path = config.resource_path(config.LOGO_FILENAME)
        pm = QPixmap(str(path)) if path.exists() else QPixmap()
        _cache["src"] = None if pm.isNull() else pm
    return _cache["src"]


def has_logo():
    return _source() is not None


def logo_pixmap(size, device_ratio=1.0):
    """Circular, anti-aliased logo `size` x `size` logical pixels, or None."""
    src = _source()
    if src is None:
        return None
    key = (int(size), round(device_ratio, 2))
    if key not in _cache:
        px = max(1, int(size * device_ratio))
        out = QPixmap(px, px)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addEllipse(QRectF(0, 0, px, px).adjusted(0.5, 0.5, -0.5, -0.5))
        p.setClipPath(clip)
        p.drawPixmap(0, 0, src.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        p.end()
        out.setDevicePixelRatio(device_ratio)
        _cache[key] = out
    return _cache[key]


def app_icon():
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = logo_pixmap(s)
        if pm is not None:
            icon.addPixmap(pm)
    return icon


def draw_logo(p: QPainter, rect: QRectF):
    """Paint the logo into `rect`; returns False if there is no logo."""
    pm = logo_pixmap(min(rect.width(), rect.height()), p.device().devicePixelRatioF())
    if pm is None:
        return False
    p.drawPixmap(rect.topLeft(), pm)
    return True
