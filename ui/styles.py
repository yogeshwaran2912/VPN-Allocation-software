"""Bridges the AURORA FUSION tokens (design/theme.py) to Qt.

Custom components paint themselves with QPainter from the tokens. Stock Qt
widgets that cannot be fully painted by hand without re-implementing them
(QComboBox popups, QTableWidget headers, QCalendarWidget, QTabWidget) get a
palette plus a small rule set generated from the same tokens, so there is
still one source of colour truth.
"""
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPixmap

from design.theme import theme

DEFAULT_THEME = "Aurora Dark"
THEMES = {"Aurora Dark": "dark", "Aurora Light": "light"}
LEGACY_NAMES = {"Black & Gold": "Aurora Dark", "Classic Light": "Aurora Light"}
ACCENTS = ["gold", "ruby", "emerald", "sapphire"]


def normalize_theme_name(name):
    name = LEGACY_NAMES.get(name, name)
    return name if name in THEMES else DEFAULT_THEME


def theme_colors(name=None):
    """Legacy colour keys (used by History / Reports row tinting).

    Always reflects the live ThemeManager state; `name` is accepted only for
    V2 call compatibility and never switches the theme."""
    t = theme().tokens

    def tint(key, alpha):
        base, bg = QColor(t[key]), QColor(t["surface1"])
        a = alpha / 255
        mix = QColor(int(base.red() * a + bg.red() * (1 - a)),
                     int(base.green() * a + bg.green() * (1 - a)),
                     int(base.blue() * a + bg.blue() * (1 - a)))
        return mix.name()

    return {
        "bg": t["bg"], "surface": t["surface1"], "surface_alt": t["surface2"], "raised": t["surface3"],
        "header_bg": t["bg_deep"], "border": t["border"], "input_bg": t["input_bg"],
        "input_border": t["input_border"], "readonly_bg": t["surface2"],
        "primary": t["accent"], "primary_hover": t["accent_hover"], "primary_text": t["on_accent"],
        "text": t["text"], "heading": t["text"], "muted": t["muted"], "text2": t["text2"],
        "selection": t["selection"], "table_alt": t["table_alt"], "header_section": t["surface2"],
        "ruby_bg": tint("error", 40), "ruby_border": t["error"], "ruby_text": t["error"],
        "emerald_bg": tint("success", 36), "emerald_border": t["success"], "emerald_text": t["success"],
        "sapphire_bg": tint("info", 36), "sapphire_border": t["info"], "sapphire_text": t["info"],
        "gold": t["gold"], "ruby": t["error"], "emerald": t["success"], "sapphire": t["info"],
        "disabled_text": t["disabled_text"], "disabled_bg": t["disabled_bg"],
        # Translucent "glass" versions (rgba) for surfaces inside the window.
        "glass": theme().glass_rgba("surface1"), "glass_alt": theme().glass_rgba("surface2", -30),
        "glass_raised": theme().glass_rgba("surface3", -20), "glass_input": theme().glass_rgba("input_bg", 20),
        "glass_header": theme().glass_rgba("surface2", -10), "glass_row": theme().glass_rgba("surface3", -95),
        "glass_border": _rgba(t["violet_soft"], 46), "glass_border_strong": _rgba(t["violet_soft"], 80),
        "glass_disabled": theme().glass_rgba("disabled_bg", -40),
    }


def _rgba(hex_color, alpha):
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


def _stylesheet(t):
    h = theme().control_height
    accent_rules = "".join(
        f'QLabel#statValue[accent="{a}"] {{ color: {t[a]}; }}\n'
        f'QLabel#cardBadge[accent="{a}"] {{ color: {t[a]}; border: 1px solid {t[a]}; }}\n'
        for a in ACCENTS)
    return f"""
QWidget {{ font-family: "Segoe UI"; font-size: 10pt; color: {t['text']}; }}
QDialog, QMessageBox, QInputDialog {{ background: {t['surface']}; }}
QWidget#page, QWidget#scrollContent {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QToolTip {{ background: {t['surface_alt']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px 8px; }}

QLabel#pageTitle {{ font-size: 18pt; font-weight: 600; color: {t['heading']}; }}
QLabel#sectionTitle {{ font-size: 12pt; font-weight: 600; color: {t['heading']}; }}
QLabel#muted {{ color: {t['muted']}; }}
QLabel#hint {{ color: {t['muted']}; font-size: 9pt; }}
QLabel#okText {{ color: {t['emerald_text']}; font-weight: 600; }}
QLabel#errorText {{ color: {t['ruby_text']}; font-weight: 600; }}
QLabel#advanceText {{ color: {t['sapphire_text']}; font-weight: 600; }}
QLabel#imminentText {{ color: {t['ruby_text']}; font-weight: 600; }}
QLabel#fieldLabel {{ color: {t['text2']}; font-weight: 600; font-size: 9pt; }}

QPushButton {{
    background: {t['glass_alt']}; color: {t['text']}; border: 1px solid {t['glass_border_strong']};
    border-radius: 10px; padding: 8px 18px; min-height: 18px;
}}
QPushButton:hover {{ border-color: {t['primary']}; background: {t['glass_raised']}; }}
QPushButton:pressed {{ background: {t['raised']}; }}
QPushButton:disabled {{ color: {t['disabled_text']}; background: {t['glass_disabled']}; border-color: {t['glass_border']}; }}
QPushButton[primary="true"] {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['primary']}, stop:1 {t['primary_hover']});
    color: {t['primary_text']}; border: 1px solid {t['primary']}; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['primary_hover']}, stop:1 {t['primary']}); }}
QPushButton[primary="true"]:disabled {{ background: {t['glass_disabled']}; color: {t['disabled_text']}; border-color: {t['glass_border']}; }}
QPushButton[danger="true"] {{ color: {t['ruby_text']}; border-color: {t['ruby_border']}; }}
QPushButton[danger="true"]:hover {{ background: {t['ruby_bg']}; }}

QFrame#sidebar, QFrame#panel, QFrame#categoryCard, QFrame#statTile {{
    background: {t['glass']}; border: 1px solid {t['glass_border']}; border-radius: 18px; }}
QLabel#cardTitle {{ font-size: 15pt; font-weight: 600; color: {t['heading']}; }}
QLabel#cardLink {{ color: {t['primary']}; font-weight: 600; }}
QLabel#cardBadge {{ background: {t['raised']}; border-radius: 9px; padding: 2px 10px; font-weight: 600; font-size: 8.5pt; }}
QLabel#statValue {{ font-size: 20pt; font-weight: 700; }}
QLabel#statLabel {{ color: {t['muted']}; font-size: 9pt; }}
QFrame#pcCard {{ background: {t['glass']}; border: 1px solid {t['glass_border']}; border-radius: 18px; }}
QFrame#pcCard:hover {{ border: 1px solid {t['primary']}; }}
QLabel#pcIp {{ font-size: 13pt; font-weight: 600; color: {t['heading']}; }}
QLabel#pcLabel {{ color: {t['primary']}; font-weight: 600; }}

QPushButton#shiftButton {{ text-align: left; padding: 6px 12px; border-radius: 8px; min-height: 36px; }}
QPushButton#shiftButton[status="available"] {{ background: {t['emerald_bg']}; border: 1px solid {t['emerald_border']}; color: {t['emerald_text']}; }}
QPushButton#shiftButton[status="allocated"] {{ background: {t['ruby_bg']}; border: 1px solid {t['ruby_border']}; color: {t['ruby_text']}; font-weight: 600; }}
QPushButton#shiftButton[status="booked_advance"] {{ background: {t['sapphire_bg']}; border: 1px solid {t['sapphire_border']}; color: {t['sapphire_text']}; font-weight: 600; }}
QPushButton#shiftButton[status="repair"] {{ background: {t['disabled_bg']}; border: 1px dashed {t['ruby_border']}; color: {t['muted']}; }}
QLabel#repairBanner {{ background: {t['ruby_bg']}; border: 1px solid {t['ruby_border']}; color: {t['ruby_text']}; border-radius: 6px; padding: 4px 8px; font-weight: 600; }}
QLabel#legendAvailable {{ background: {t['emerald_bg']}; border: 1px solid {t['emerald_border']}; color: {t['emerald_text']}; border-radius: 6px; padding: 2px 8px; }}
QLabel#legendAllocated {{ background: {t['ruby_bg']}; border: 1px solid {t['ruby_border']}; color: {t['ruby_text']}; border-radius: 6px; padding: 2px 8px; }}
QLabel#legendAdvance {{ background: {t['sapphire_bg']}; border: 1px solid {t['sapphire_border']}; color: {t['sapphire_text']}; border-radius: 6px; padding: 2px 8px; }}

QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {{
    background: {t['glass_input']}; color: {t['text']}; border: 1px solid {t['glass_border_strong']};
    border-radius: 12px; padding: 0 12px; min-height: {h - 2}px;
    selection-background-color: {t['primary']}; selection-color: {t['primary_text']};
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus {{ border: 1px solid {t['primary']}; }}
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled {{ color: {t['disabled_text']}; background: {t['glass_disabled']}; }}
QLineEdit[readOnly="true"], QDateEdit[readOnly="true"] {{ background: {t['glass_alt']}; color: {t['primary']}; font-weight: 600; }}
QLineEdit[invalid="true"], QComboBox[invalid="true"] {{ border: 1px solid {t['ruby_border']}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none; background: transparent; }}
QComboBox QAbstractItemView {{ background: {t['surface_alt']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 4px;
    selection-background-color: {t['selection']}; selection-color: {t['text']}; outline: 0; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {t['surface_alt']}; }}
QCalendarWidget QToolButton {{ color: {t['text']}; background: transparent; border: none; font-weight: 600; padding: 4px 8px; }}
QCalendarWidget QAbstractItemView {{ background: {t['surface']}; color: {t['text']};
    selection-background-color: {t['primary']}; selection-color: {t['primary_text']}; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {t['disabled_text']}; }}

QTableWidget, QTreeWidget, QListWidget, QTextEdit, QPlainTextEdit, QTextBrowser {{
    background: {t['glass']}; color: {t['text']}; border: 1px solid {t['glass_border']}; border-radius: 18px;
    gridline-color: transparent; alternate-background-color: {t['glass_row']};
    selection-background-color: {t['selection']}; selection-color: {t['text']}; outline: 0;
}}
QTableWidget::item {{ padding: 6px 10px; border-bottom: 1px solid {t['glass_border']}; }}
QTableWidget::item:hover, QTreeWidget::item:hover {{ background: {t['glass_raised']}; }}
QTableCornerButton::section {{ background: {t['glass_header']}; border: none; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {t['glass_header']}; color: {t['text2']}; padding: 9px 10px; border: none;
    border-bottom: 1px solid {t['glass_border_strong']}; font-weight: 600; font-size: 9pt; }}

QTabWidget::pane {{ border: 1px solid {t['glass_border']}; background: {t['glass']}; border-radius: 18px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; border: 1px solid transparent; border-radius: 12px;
    padding: 8px 18px; margin: 4px 4px 6px 0; font-weight: 600; }}
QTabBar::tab:hover {{ color: {t['text']}; background: {t['glass_raised']}; }}
QTabBar::tab:selected {{ color: {t['primary_text']}; border: 1px solid {t['primary']};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['primary']}, stop:1 {t['primary_hover']}); }}
QTabWidget::tab-bar {{ left: 6px; }}
QTabBar {{ qproperty-drawBase: 0; background: transparent; }}
QTabWidget[documentMode="true"]::pane {{ border: none; background: transparent; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {t['glass_border_strong']}; border-radius: 5px; background: {t['glass_input']}; }}
QCheckBox::indicator:checked {{ background: {t['primary']}; border-color: {t['primary']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {t['raised']}; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {t['primary']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QStatusBar {{ background: transparent; color: {t['muted']}; }}
QMenu {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['selection']}; }}
{accent_rules}
"""


def _draw_chevron(path, color):
    pixmap = QPixmap(24, 16)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(color), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawPolyline([QPointF(6, 5), QPointF(12, 11), QPointF(18, 5)])
    painter.end()
    pixmap.save(str(path), "PNG")


def build_stylesheet(theme_name=None, asset_dir=None):
    t = theme_colors(theme_name)
    sheet = _stylesheet(t)
    if asset_dir is not None:
        asset_dir = Path(asset_dir)
        asset_dir.mkdir(parents=True, exist_ok=True)
        tm = theme()
        chevron = asset_dir / f"chevron_{tm.mode}_{tm.accent}.png"
        _draw_chevron(chevron, t["muted"])
        sheet += (f'QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url("{chevron.as_posix()}"); '
                  "width: 12px; height: 8px; }\n")
    return sheet


def build_palette(theme_name=None):
    t = theme_colors(theme_name)
    p = QPalette()
    for role, key in [(QPalette.Window, "bg"), (QPalette.WindowText, "text"), (QPalette.Base, "input_bg"),
                      (QPalette.AlternateBase, "table_alt"), (QPalette.Text, "text"),
                      (QPalette.Button, "surface_alt"), (QPalette.ButtonText, "text"),
                      (QPalette.Highlight, "primary"), (QPalette.HighlightedText, "primary_text"),
                      (QPalette.ToolTipBase, "surface_alt"), (QPalette.ToolTipText, "text"),
                      (QPalette.PlaceholderText, "muted"), (QPalette.Link, "primary")]:
        p.setColor(role, QColor(t[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(t["disabled_text"]))
    return p


def apply_theme(app, theme_name=None, asset_dir=None):
    """Apply a named theme (or the ThemeManager's current state when None)."""
    if theme_name is not None:
        theme().configure(mode=THEMES[normalize_theme_name(theme_name)], emit=False)
    app.setPalette(build_palette())
    try:
        app.setStyleSheet(build_stylesheet(None, asset_dir))
    except OSError:
        app.setStyleSheet(build_stylesheet(None))
    theme().changed.emit()
