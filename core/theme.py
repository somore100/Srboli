# core/theme.py - colours, spacing and one flat look for every widget.
#
# theme.install() (called from main.py before any screen is built) sets the
# window colour and loads global KV rules: every Button / TextInput / Popup in
# the app gets the flat look without touching the screens. A colour a screen
# passes in Python (background_color=...) still wins over the rule's value.
# Themes are presets of the colour tokens below. The chosen one (Settings ->
# "theme") is applied once at startup by install(), before any screen is
# built, so a change needs a restart.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from kivy.lang import Builder
from kivy.metrics import dp, sp

BG       = (0.08, 0.09, 0.11, 1)
SURFACE  = (0.13, 0.14, 0.17, 1)
SURFACE2 = (0.19, 0.20, 0.24, 1)
TEXT     = (0.93, 0.94, 0.96, 1)
MUTED    = (0.62, 0.65, 0.71, 1)
ACCENT   = (0.30, 0.62, 0.95, 1)
DANGER   = (0.80, 0.28, 0.28, 1)
SUCCESS  = (0.28, 0.66, 0.42, 1)

PRESETS = {
    "dark": {"label": "Dark (default)", "BG": BG, "SURFACE": SURFACE,
             "SURFACE2": SURFACE2, "TEXT": TEXT, "MUTED": MUTED,
             "ACCENT": ACCENT, "DANGER": DANGER, "SUCCESS": SUCCESS},
    "blue": {"label": "Blue", "BG": (0.05, 0.09, 0.16, 1),
             "SURFACE": (0.09, 0.15, 0.26, 1), "SURFACE2": (0.14, 0.23, 0.38, 1),
             "TEXT": (0.92, 0.95, 1.0, 1), "MUTED": (0.60, 0.69, 0.83, 1),
             "ACCENT": (0.35, 0.72, 1.0, 1), "DANGER": DANGER, "SUCCESS": SUCCESS},
    "light": {"label": "Yellow & white", "BG": (0.99, 0.97, 0.88, 1),
              "SURFACE": (1.0, 1.0, 1.0, 1), "SURFACE2": (0.96, 0.88, 0.55, 1),
              "TEXT": (0.13, 0.12, 0.10, 1), "MUTED": (0.42, 0.40, 0.33, 1),
              "ACCENT": (0.80, 0.55, 0.0, 1), "DANGER": (0.78, 0.20, 0.20, 1),
              "SUCCESS": (0.20, 0.55, 0.30, 1)},
}
DEFAULT_THEME = "dark"
current = DEFAULT_THEME

# ── custom colours ───────────────────────────────────────────────────────────
# Five colours the user picks ("#rrggbb"); the muted text colour is mixed from text and
# background, danger / success stay as they are.
CUSTOM_FIELDS = [("BG", "Background"), ("SURFACE", "Panels"), ("SURFACE2", "Buttons"),
                 ("TEXT", "Text"), ("ACCENT", "Accent")]


def parse_hex(text):
    """'#rgb' / '#rrggbb' (the # is optional) -> (r, g, b, 1) floats, or None."""
    t = str(text or "").strip().lstrip("#")
    if len(t) == 3:
        t = "".join(c * 2 for c in t)
    if len(t) != 6:
        return None
    try:
        v = [int(t[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    except ValueError:
        return None
    return (v[0], v[1], v[2], 1)


def to_hex(rgba):
    return "#" + "".join(f"{round(max(0, min(1, c)) * 255):02x}" for c in rgba[:3])


def mix(a, b, t):
    """Colour a moved fraction t of the way to colour b."""
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3)) + (1,)


def _lum(c):
    def f(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def contrast(a, b):
    """WCAG contrast ratio, 1 (none) to 21."""
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def clean_custom(d):
    """Only valid colours, stored as lowercase '#rrggbb'."""
    out = {}
    for key, _label in CUSTOM_FIELDS:
        c = parse_hex((d or {}).get(key)) if isinstance(d, dict) else None
        if c:
            out[key] = to_hex(c)
    return out


def custom_preset(hexes):
    base = PRESETS["dark"]
    hexes = clean_custom(hexes)
    p = dict(base)
    for key, _label in CUSTOM_FIELDS:
        if key in hexes:
            p[key] = parse_hex(hexes[key])
    p["MUTED"] = mix(p["TEXT"], p["BG"], 0.4)
    p["label"] = "Custom colours"
    return p


def set_custom(hexes):
    PRESETS["custom"] = custom_preset(hexes)

def fit_text(button, floor=9):
    """Shrink a button's text (down to `floor` sp) when it is wider than the button, so
    a label never runs past the edge on a narrow phone. A label that would get hard to
    read goes onto two lines instead, if the button is tall enough. Buttons that wrap,
    shorten or hold other widgets are left alone."""
    if getattr(button, "_fitting", False) or button.children:
        return
    text = getattr(button, "text", "")
    if not isinstance(text, str) or not text or button.width < 20:
        return
    if getattr(button, "_wrapped", False):          # wrapped by us: judge it afresh
        button._wrapped = False
        button.text_size = (None, None)
    if getattr(button, "shorten", False) or getattr(button, "text_size", (None, None))[0]:
        return
    button._fitting = True
    try:
        base = getattr(button, "_base_font", None)
        if base is None or getattr(button, "_font_set", None) != button.font_size:
            base = button._base_font = button.font_size      # the size the screen asked for
        button.font_size = base
        button.texture_update()
        pad = getattr(button, "padding", None)          # [left, top, right, bottom]
        sides = pad[0] + pad[2] if pad else 2 * dp(4)
        room = button.width - sides - dp(4)
        wide = button.texture_size[0]
        if wide > room > 0:
            fitted = base * room / wide * 0.97
            if fitted < sp(10.5) and " " in text and button.height >= dp(34) \
                    and _wrap_label(button, min(base, sp(11)), room):
                button._font_set = button.font_size
                return
            button.font_size = max(sp(floor), fitted)
        button._font_set = button.font_size
    finally:
        button._fitting = False


def _wrap_label(button, size, room):
    """True when the text fits the button on two lines."""
    button.font_size = size
    button.halign, button.valign = "center", "middle"
    button.text_size = (room, None)
    button.texture_update()
    if button.texture_size[1] <= button.height:
        button._wrapped = True
        return True
    button.text_size = (None, None)
    return False


# Rounded buttons: a white rounded-rectangle picture, tinted by each button's
# background_color (so screens that pass their own colour stay rounded).
ROUND_PNG = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "round.png")
BTN_IMG = ""            # set by apply_shape()
BTN_BORDER = (0, 0, 0, 0)
BTN_RADIUS = 0
POPUP_IMG = "atlas://data/images/defaulttheme/modalview-background"
POPUP_BORDER = (16, 16, 16, 16)
POPUP_TINT = (1, 1, 1, 1)
rounded = True

# The look changes shapes and surfaces, not only colours. Colours stay with the theme.
LOOKS = {"classic": "Classic", "modern": "Modern", "glass": "Liquid glass"}
GLASS_PNG = os.path.join(os.path.dirname(ROUND_PNG), "glass.png")
look = "classic"
EDGE, SHEEN, BTN_LIFT = 0.0, 0.0, 0.0       # outline and top shine of a button


def apply_shape(on, style="classic"):
    """Rounded (True) or flat square (False) buttons; the Modern and Liquid glass looks
    are always rounded."""
    global BTN_IMG, BTN_BORDER, BTN_RADIUS, POPUP_IMG, POPUP_BORDER, rounded
    global look, EDGE, SHEEN, BTN_LIFT
    look = style if style in LOOKS else "classic"
    rounded = (bool(on) or look != "classic") and os.path.isfile(ROUND_PNG)
    image = GLASS_PNG if look == "glass" and os.path.isfile(GLASS_PNG) else ROUND_PNG
    BTN_IMG = image if rounded else ""
    BTN_BORDER = (18, 18, 18, 18) if rounded else (0, 0, 0, 0)
    BTN_RADIUS = dp(10) if rounded else 0
    POPUP_IMG = ROUND_PNG if rounded else "atlas://data/images/defaulttheme/modalview-background"
    POPUP_BORDER = (18, 18, 18, 18) if rounded else (16, 16, 16, 16)
    EDGE, SHEEN = {"classic": (0.0, 0.0), "modern": (0.14, 0.0), "glass": (0.34, 0.09)}[look]
    BTN_LIFT = 0.16 if look == "glass" else 0.0      # see-through surfaces need a lighter tint
    return rounded


def field_edge():
    """The outline that says "you can type here"."""
    return mix(SURFACE2, TEXT, 0.28)


def header_colour():
    """The tint of a section heading that is a button. Plain Kivy's grey picture turns
    the panel colour black, so there it is only a shade darker than the other buttons."""
    return (0.6, 0.6, 0.6, 1) if legacy == "kivy" else SURFACE


def button_colour():
    return mix(SURFACE2, TEXT, BTN_LIFT)


# ── old looks (Settings > Legacy) ────────────────────────────────────────────
# Chosen once at start-up like the theme. The home screen reads `legacy` too: names
# only on the tiles and the six categories of the 5.x releases.
LEGACY = {"": "Current", "5.54": "5.54", "5.6": "5.6", "kivy": "Plain Kivy"}
LEGACY_NOTES = {
    "": "How Srboli looks now.",
    "5.54": "Rounded buttons, names only on the tiles, the old six categories.",
    "5.6": "Square buttons, names only, the old six categories and a narrower page.",
    "kivy": "Grey Kivy buttons as they come, names only, the old six categories. "
            "Text boxes stay dark so they can be read.",
}
legacy = ""


def saved_legacy():
    try:
        from screens.settings_screen import _raw_settings
        value = _raw_settings().get("legacy", "")
    except Exception:
        return ""
    return value if value in LEGACY else ""


def saved_look():
    try:
        from screens.settings_screen import _raw_settings
        return _raw_settings().get("look", "classic")
    except Exception:
        return "classic"


_backdrop = None


def glass_backdrop(window, size=96):
    """Soft colour glows behind everything, so the glass has something to show."""
    global _backdrop
    from kivy.graphics import Color, Rectangle
    from kivy.graphics.texture import Texture
    glows = ((0.12, 0.88, ACCENT), (0.95, 0.55, mix(ACCENT, DANGER, 0.7)),
             (0.35, 0.05, mix(ACCENT, SUCCESS, 0.8)))
    pixels = bytearray()
    for y in range(size):
        for x in range(size):
            c = BG
            for gx, gy, glow in glows:
                near = max(0.0, 1 - ((x / size - gx) ** 2 + (y / size - gy) ** 2) ** 0.5 / 0.75)
                c = mix(c, glow, 0.34 * near * near)
            pixels += bytes(int(v * 255) for v in c[:3])
    texture = Texture.create(size=(size, size), colorfmt="rgb")
    texture.blit_buffer(bytes(pixels), colorfmt="rgb", bufferfmt="ubyte")
    texture.mag_filter = "linear"
    with window.canvas.before:
        Color(1, 1, 1, 1)
        _backdrop = Rectangle(texture=texture, pos=(0, 0), size=window.size)
    window.bind(size=lambda w, s: setattr(_backdrop, "size", s))


def saved_rounded():
    try:
        from screens.settings_screen import _raw_settings
        return bool(_raw_settings().get("rounded", True))
    except Exception:
        return True


def apply(name):
    """Switch the colour tokens to preset `name` (unknown -> default)."""
    global current
    if name not in PRESETS:
        name = DEFAULT_THEME
    g = globals()
    for key, value in PRESETS[name].items():
        if key != "label":
            g[key] = value
    current = name
    return name


def saved_custom():
    try:
        from screens.settings_screen import _raw_settings
        return clean_custom(_raw_settings().get("custom_colors"))
    except Exception:
        return {}


def saved_name():
    try:
        from screens.settings_screen import _raw_settings
        return _raw_settings().get("theme", DEFAULT_THEME)
    except Exception:
        return DEFAULT_THEME


PAD   = {"xs": dp(4), "s": dp(8), "m": dp(12), "l": dp(16), "xl": dp(24)}
FONT  = {"small": sp(12), "body": sp(14), "title": sp(18), "h1": sp(26)}
MAX_CONTENT_W = dp(1500)     # wide windows get more tile columns, not empty margins

KV = """
#:import T core.theme
<Label>:
    color: T.TEXT

<Button>:
    on_size: T.fit_text(self)
    on_text: T.fit_text(self)
    background_normal: T.BTN_IMG
    background_down: T.BTN_IMG
    background_disabled_normal: T.BTN_IMG
    border: T.BTN_BORDER
    background_color: T.button_colour()
    color: T.TEXT
    canvas.after:
        Color:
            rgba: (1, 1, 1, 0.10 if self.state == 'down' else 0)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [T.BTN_RADIUS]
        Color:
            rgba: (1, 1, 1, T.SHEEN)
        RoundedRectangle:
            pos: self.x + dp(2), self.y + self.height * 0.55
            size: max(0, self.width - dp(4)), max(0, self.height * 0.45 - dp(2))
            radius: [(T.BTN_RADIUS, T.BTN_RADIUS), (T.BTN_RADIUS, T.BTN_RADIUS), (dp(3), dp(3)), (dp(3), dp(3))]
        Color:
            rgba: (1, 1, 1, T.EDGE)
        Line:
            rounded_rectangle: (self.x + 1, self.y + 1, max(0, self.width - 2), max(0, self.height - 2), T.BTN_RADIUS)

<TextInput>:
    background_normal: T.BTN_IMG
    background_disabled_normal: T.BTN_IMG
    background_active: T.BTN_IMG
    border: T.BTN_BORDER
    background_color: T.BG
    foreground_color: T.TEXT
    hint_text_color: T.MUTED
    disabled_foreground_color: list(T.MUTED)[:3] + [0.85]      # a greyed box's hint too
    cursor_color: T.ACCENT
    padding: [T.PAD['m'], T.PAD['s']]
    # darker than what is around it and outlined, so it can't be taken for plain text
    canvas.after:
        Color:
            rgba: (T.ACCENT if self.focus else T.field_edge())[:3] + (1 if self.background_color[3] > 0.5 else 0,)
        Line:
            width: dp(1.1)
            rounded_rectangle: (self.x + 1, self.y + 1, max(0, self.width - 2), max(0, self.height - 2), T.BTN_RADIUS)

<CheckBox>:
    color: (2.2, 2.2, 2.2, 1) if T.current != 'light' else (1, 1, 1, 1)

<Popup>:
    background: T.POPUP_IMG
    border: T.POPUP_BORDER
    background_color: T.SURFACE if T.rounded else (1, 1, 1, 1)
    separator_color: T.ACCENT
    title_size: T.FONT['title']
"""

# "Plain Kivy": none of the flat look, only what keeps the screens readable
PLAIN_KV = """
#:import T core.theme
<Button>:
    on_size: T.fit_text(self)
    on_text: T.fit_text(self)

<TextInput>:
    background_color: T.BG if self.disabled else T.SURFACE2
    foreground_color: T.TEXT
    hint_text_color: T.MUTED
    cursor_color: T.ACCENT
"""

DESKTOP_KV = """
<ScrollView>:
    bar_width: dp(11)
    scroll_type: ['bars', 'content']
    bar_color: (0.62, 0.66, 0.74, 0.95)
    bar_inactive_color: (0.62, 0.66, 0.74, 0.55)
"""

_installed = False


def install():
    global _installed, legacy, MAX_CONTENT_W
    if _installed:
        return
    legacy = saved_legacy()
    set_custom(saved_custom())
    apply(DEFAULT_THEME if legacy == "kivy" else saved_name())
    from kivy.core.window import Window
    if legacy == "kivy":
        apply_shape(False)
        Builder.load_string(PLAIN_KV)
    else:
        if legacy:                                  # an old look picks its own shapes
            apply_shape(legacy == "5.54")
        else:
            apply_shape(saved_rounded(), saved_look())
        Window.clearcolor = BG
        if look == "glass":
            glass_backdrop(Window)
        Builder.load_string(KV)
    if legacy == "5.6":
        MAX_CONTENT_W = dp(900)
    # Kivy lets a page be dragged past its end and springs it back; on a phone that felt
    # like being snapped around, with blank space above Settings, Morse and popups
    Builder.load_string('<ScrollView>:\n    effect_cls: "ScrollEffect"\n')
    from kivy.utils import platform
    if platform != "android":       # a mouse needs a bar wide enough to grab and drag
        Builder.load_string(DESKTOP_KV)
    from core import sliders
    sliders.install()
    from core import textfit
    textfit.install()
    _installed = True


PRESETS["custom"] = custom_preset({})
