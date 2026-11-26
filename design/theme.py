"""AURORA FUSION design system.

Every colour, font size, spacing value, radius and animation duration used by
the UI comes from here. Screens never hard-code colours: they ask the
ThemeManager, and repaint when its `changed` signal fires.
"""
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QFont

# ----------------------------------------------------------------- palettes
# "Lavender Night": dark lavender glassmorphism (sample6 reference).
# Cards are translucent glass: "glass_alpha" is how much of the card colour
# covers the glowing background behind it (0-255). Nothing is ever white.
DARK = {
    "bg": "#100D1B", "bg_deep": "#0B0914", "bg_slate": "#171329",
    "sidebar": "#1C1530",
    "surface1": "#211A38", "surface2": "#2A2145", "surface3": "#352A57",
    "border": "#3A2F5C", "border_strong": "#5A4A8A",
    "input_bg": "#171329", "input_border": "#41356A",
    "teal": "#8FD3E8", "teal_deep": "#5FB3CC",
    "violet": "#B69AFF", "violet_soft": "#C9A7FF",
    "pink": "#9575E8", "cyan": "#9DB7FF",
    "gold": "#FFD580",
    "text": "#F5F0FF", "text2": "#B8ACD5", "muted": "#8A7EB0",
    "success": "#65E6B1", "warning": "#FFD580", "error": "#FF7FA8", "info": "#9DB7FF",
    "on_accent": "#1A1230", "selection": "#3B2E66", "table_alt": "#1D1733",
    "disabled_text": "#5E557F", "disabled_bg": "#1A1530",
    "aurora_a": "#7B5CE0", "aurora_b": "#4B3A9E", "aurora_c": "#A57BF0",
    "aurora_alpha": 58, "shadow_alpha": 170,
    "glass_alpha": 150, "glass_edge": 46, "stars": 1,
}

# "Lavender Dusk": the second mode. A softer, lighter lavender glass, but
# still dark: the app never shows white screens.
LIGHT = {
    "bg": "#1E1835", "bg_deep": "#151027", "bg_slate": "#272042",
    "sidebar": "#2A2248",
    "surface1": "#30274F", "surface2": "#3A3060", "surface3": "#463A70",
    "border": "#4A3E78", "border_strong": "#6C5CA6",
    "input_bg": "#231C3E", "input_border": "#54478A",
    "teal": "#8FD3E8", "teal_deep": "#5FB3CC",
    "violet": "#C2A8FF", "violet_soft": "#D4B8FF",
    "pink": "#A084F0", "cyan": "#A9C1FF",
    "gold": "#FFD580",
    "text": "#FAF6FF", "text2": "#CFC4EA", "muted": "#9E92C4",
    "success": "#6FEBBB", "warning": "#FFD98C", "error": "#FF8AB0", "info": "#A9C1FF",
    "on_accent": "#1A1230", "selection": "#4A3C7E", "table_alt": "#2B2348",
    "disabled_text": "#6E6592", "disabled_bg": "#251E40",
    "aurora_a": "#8E6CF0", "aurora_b": "#5C4AB8", "aurora_c": "#B48CFF",
    "aurora_alpha": 70, "shadow_alpha": 150,
    "glass_alpha": 165, "glass_edge": 54, "stars": 1,
}

def _variant(**over):
    """A colour set built on Lavender Night: same glass and layout, new colours."""
    p = dict(DARK)
    p.update(over)
    return p


# Extra colour sets (all dark glass, never white). "violet" is the main
# highlight colour, "pink" its partner, "cyan" the third chart colour.
AURORA = _variant(  # teal + violet on deep navy, like the sample6 reference
    bg="#0A0E1C", bg_deep="#060912", bg_slate="#111830", sidebar="#111A30",
    surface1="#152038", surface2="#1C2946", surface3="#263557",
    border="#2A3A5E", border_strong="#3F5684", input_bg="#0E1528", input_border="#33466F",
    violet="#5EE6D8", violet_soft="#8FF3E8", pink="#9B87F5", cyan="#A78BFA", teal="#5EE6D8",
    text="#EEF6FF", text2="#A9BCD8", muted="#7488AA", info="#7CC4FF",
    selection="#1F3A55", table_alt="#121B30", disabled_bg="#111A2C", disabled_text="#4E5F80",
    aurora_a="#1FA2B8", aurora_b="#6A4FD8", aurora_c="#2B6FD6", on_accent="#04211F")
ROYAL_GOLD = _variant(  # champagne gold on plum-black
    bg="#120D14", bg_deep="#0B080D", bg_slate="#1C1420", sidebar="#1E1522",
    surface1="#241A28", surface2="#2E2233", surface3="#3A2C40",
    border="#43334A", border_strong="#6A5070", input_bg="#18111B", input_border="#4A3A50",
    violet="#E8C47C", violet_soft="#F3D9A4", pink="#C98AA8", cyan="#B89AD8", teal="#E8C47C",
    text="#FBF5EC", text2="#D2C2B4", muted="#9C8A90", info="#B9A6E8", gold="#E8C47C",
    selection="#3E2E2A", table_alt="#1D1520", disabled_bg="#1A131C", disabled_text="#5E4E60",
    aurora_a="#8A5A2E", aurora_b="#6B2E5A", aurora_c="#A07840", on_accent="#2A1A05")
OCEAN = _variant(  # sky blue + aqua on deep navy
    bg="#08111F", bg_deep="#050B15", bg_slate="#0F1C30", sidebar="#0F1D33",
    surface1="#14243D", surface2="#1A2E4C", surface3="#243B5E",
    border="#28426A", border_strong="#3C5E92", input_bg="#0C1828", input_border="#2F4C78",
    violet="#7CC4FF", violet_soft="#A6D8FF", pink="#5ED6E6", cyan="#8FA8FF", teal="#5ED6E6",
    text="#EEF5FF", text2="#A8C0DE", muted="#7690B4", info="#8FA8FF",
    selection="#1E3A60", table_alt="#10203A", disabled_bg="#0F1B2E", disabled_text="#4C6488",
    aurora_a="#1E64C8", aurora_b="#0E8FA8", aurora_c="#3A4FC0", on_accent="#05203A")
EMERALD = _variant(  # green + mint on very dark green
    bg="#08130F", bg_deep="#050C09", bg_slate="#0E1E18", sidebar="#0F2019",
    surface1="#13281F", surface2="#1A3328", surface3="#234133",
    border="#284A3B", border_strong="#3B6A55", input_bg="#0B1913", input_border="#2E5444",
    violet="#5EE6A8", violet_soft="#93F2C6", pink="#7FD8E0", cyan="#E8D27C", teal="#5EE6A8",
    text="#EFFBF5", text2="#A9CFBE", muted="#75A08E", info="#7FD8E0",
    selection="#1C4434", table_alt="#10231B", disabled_bg="#0F1E18", disabled_text="#4A6E5E",
    aurora_a="#11875A", aurora_b="#0E6E7A", aurora_c="#4E8A2A", on_accent="#04261A")
ROSE = _variant(  # rose pink + lilac on dark wine
    bg="#150C14", bg_deep="#0D070C", bg_slate="#20121E", sidebar="#221420",
    surface1="#2A1828", surface2="#342032", surface3="#422A40",
    border="#4C3048", border_strong="#74506E", input_bg="#1A0F18", input_border="#55384F",
    violet="#FF9EC4", violet_soft="#FFC2DA", pink="#C3A0FF", cyan="#FFB38A", teal="#FF9EC4",
    text="#FFF2F7", text2="#DDB8CB", muted="#A88397", info="#C3A0FF",
    selection="#4A2440", table_alt="#21121F", disabled_bg="#1C101A", disabled_text="#644A5C",
    aurora_a="#B8336E", aurora_b="#6E3AB8", aurora_c="#C05A4A", on_accent="#3A0A20")

# "dark" / "light" keep their old keys so saved settings still work.
PALETTES = {"dark": DARK, "light": LIGHT, "aurora": AURORA, "gold_royal": ROYAL_GOLD,
            "ocean": OCEAN, "emerald": EMERALD, "rose": ROSE}
# Order used by the automatic colour change (one after another).
ROTATION = ["dark", "aurora", "gold_royal", "ocean", "emerald", "rose"]

# Accent choices: (main, hover/deep) keys inside the palette.
# "nebula" = violet with a pink partner, the look of the sample designs.
ACCENTS = {"nebula": ("violet", "pink"), "teal": ("teal", "teal_deep"),
           "violet": ("violet", "violet_soft"), "gold": ("gold", "warning")}
ACCENT_NAMES = {"nebula": "Lavender (recommended)", "teal": "Frost Blue",
                "violet": "Soft Lilac", "gold": "Champagne Gold"}
MODE_NAMES = {"dark": "Lavender", "light": "Lavender Dusk", "aurora": "Aurora (teal + violet)",
              "gold_royal": "Royal Gold", "ocean": "Ocean (sky blue)", "emerald": "Emerald Night",
              "rose": "Rose Quartz"}
DESIGN_KEY, DESIGN_VERSION = "ui_design", "lavender-glass-1"

# Soft lavender gradient used by gauges, charts and primary buttons.
GRADIENT = ("violet", "pink", "cyan")

# ---------------------------------------------------------------- typography
FONT_FAMILY = "Segoe UI"
FONT_DISPLAY = "Segoe UI Semibold"
TYPE_SCALE = {          # role: (point size, weight)
    "display": (26, QFont.DemiBold),
    "title": (18, QFont.DemiBold),
    "section": (12.5, QFont.DemiBold),
    "kpi": (24, QFont.Bold),
    "body": (10, QFont.Normal),
    "body_strong": (10, QFont.DemiBold),
    "small": (9, QFont.Normal),
    "caption": (8.5, QFont.DemiBold),
}

# ------------------------------------------------------------------- spacing
SPACING = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
RADIUS = {"sm": 6, "md": 10, "lg": 14, "xl": 20, "pill": 999}
DENSITY = {"comfortable": {"scale": 1.0, "control_h": 40},
           "compact": {"scale": 0.8, "control_h": 34}}

# ---------------------------------------------------------------- animation
ANIMATION = {"off": 0.0, "subtle": 0.6, "full": 1.0}
DURATION = {"fast": 140, "normal": 240, "slow": 420}

# ---------------------------------------------------------- settings keys
KEY_MODE, KEY_ACCENT, KEY_DENSITY, KEY_ANIM = (
    "ui_mode", "ui_accent", "ui_density", "ui_animation")
# Automatic colour change: on by default, every 10 seconds (user request; 5 s is the fastest allowed).
KEY_ROTATE, KEY_ROTATE_SECONDS = "ui_color_rotate", "ui_color_rotate_seconds"
ROTATE_DEFAULT_SECONDS = 10
ROTATE_MIN_SECONDS = 5
KEY_CURSOR_FX = "ui_cursor_fx"  # glowing interactive cursor, on by default


class ThemeManager(QObject):
    """Singleton holding the active theme. Emits `changed` after any update."""
    changed = Signal()
    _instance = None

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        super().__init__()
        self.mode = "dark"
        self.accent = "nebula"
        self.density = "comfortable"
        self.animation = "full"
        self.rotate = True
        self.rotate_seconds = ROTATE_DEFAULT_SECONDS
        self.cursor_fx = True
        self._tokens = self._build()

    def next_mode(self):
        """The colour after the current one in the automatic order."""
        order = ROTATION
        i = order.index(self.mode) if self.mode in order else -1
        return order[(i + 1) % len(order)]

    # ----------------------------------------------------------- state
    def _build(self):
        t = dict(PALETTES[self.mode])
        main, deep = ACCENTS.get(self.accent, ACCENTS["nebula"])
        t["accent"] = t[main]
        t["accent_hover"] = t[deep]
        # Lavender / gold / blue accents are light, so text on them is deep plum.
        t["on_accent"] = "#231703" if self.accent == "gold" else (
            "#03222A" if self.accent == "teal" else "#1A1230")
        return t

    def glass(self, name="surface1", extra=0):
        """Translucent card colour: the glowing background shows through."""
        return self.color(name, min(255, self._tokens["glass_alpha"] + extra))

    def glass_rgba(self, name="surface1", extra=0):
        """Same as glass(), as a CSS rgba() string for style sheets."""
        c = self.glass(name, extra)
        return f"rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()})"

    def gradient_colors(self):
        """Neon gradient stops (accent first), for gauges / charts / buttons."""
        a = self.color("accent")
        rest = [self.color(k) for k in GRADIENT if self._tokens[k] != self._tokens["accent"]]
        return [a] + rest[:2]

    def configure(self, mode=None, accent=None, density=None, animation=None, emit=True):
        if mode in PALETTES:
            self.mode = mode
        if accent in ACCENTS:
            self.accent = accent
        if density in DENSITY:
            self.density = density
        if animation in ANIMATION:
            self.animation = animation
        self._tokens = self._build()
        if emit:
            self.changed.emit()

    def load(self, settings):
        if settings.get(DESIGN_KEY) != DESIGN_VERSION:
            # One-time switch to the Lavender Glass design (changeable in Settings).
            settings.set(KEY_ACCENT, "nebula")
            settings.set(KEY_MODE, "dark")
            settings.set(DESIGN_KEY, DESIGN_VERSION)
        self.configure(settings.get(KEY_MODE, "dark"), settings.get(KEY_ACCENT, "nebula"),
                       settings.get(KEY_DENSITY, "comfortable"),
                       settings.get(KEY_ANIM, "full"), emit=False)
        self.rotate = settings.get(KEY_ROTATE, "1") == "1"
        self.cursor_fx = settings.get(KEY_CURSOR_FX, "1") == "1"
        try:
            self.rotate_seconds = max(ROTATE_MIN_SECONDS,
                                      int(settings.get(KEY_ROTATE_SECONDS, ROTATE_DEFAULT_SECONDS)))
        except (TypeError, ValueError):
            self.rotate_seconds = ROTATE_DEFAULT_SECONDS

    def save(self, settings):
        for key, value in ((KEY_MODE, self.mode), (KEY_ACCENT, self.accent),
                           (KEY_DENSITY, self.density), (KEY_ANIM, self.animation),
                           (KEY_ROTATE, "1" if self.rotate else "0"),
                           (KEY_CURSOR_FX, "1" if self.cursor_fx else "0"),
                           (KEY_ROTATE_SECONDS, str(self.rotate_seconds))):
            settings.set(key, value)

    # --------------------------------------------------------- lookups
    @property
    def tokens(self):
        return self._tokens

    def hex(self, name):
        return self._tokens[name]

    def color(self, name, alpha=None):
        c = QColor(self._tokens[name])
        if alpha is not None:
            c.setAlpha(alpha)
        return c

    def font(self, role="body"):
        size, weight = TYPE_SCALE[role]
        f = QFont(FONT_FAMILY)
        f.setPointSizeF(size * (0.94 if self.density == "compact" and role != "body" else 1.0))
        f.setWeight(weight)
        return f

    def space(self, key):
        return int(SPACING[key] * DENSITY[self.density]["scale"])

    @property
    def control_height(self):
        return DENSITY[self.density]["control_h"]

    def duration(self, key="normal"):
        return int(DURATION[key] * ANIMATION[self.animation])

    @property
    def animations_enabled(self):
        return ANIMATION[self.animation] > 0


def theme():
    return ThemeManager.instance()
