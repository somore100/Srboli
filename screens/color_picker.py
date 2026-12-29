# screens/color_picker.py - a colour chooser popup: tap a swatch, or move the
# three sliders. Nobody should have to type #rrggbb.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import colorsys

from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider

from core import theme
from core.sliders import number_label

PALETTE = ["#000000", "#14171c", "#21242b", "#30333d", "#6b7280", "#d1d5db", "#edf0f5", "#ffffff",
           "#7f1d1d", "#dc2626", "#f97316", "#facc15", "#fef3c7", "#a16207", "#78350f", "#fcd34d",
           "#14532d", "#16a34a", "#4ade80", "#0f766e", "#14b8a6", "#0c4a6e", "#0ea5e9", "#4c9ef2",
           "#1e3a8a", "#2563eb", "#4c1d95", "#7c3aed", "#c084fc", "#9d174d", "#ec4899", "#fbcfe8"]


def hsv_of(hex_text):
    rgb = theme.parse_hex(hex_text) or (0.5, 0.5, 0.5, 1)
    h, s, v = colorsys.rgb_to_hsv(*rgb[:3])
    return h * 360, s * 100, v * 100


def hex_of(h, s, v):
    return theme.to_hex(colorsys.hsv_to_rgb(h / 360, s / 100, v / 100))


class Swatch(Button):
    def __init__(self, hex_text, **kw):
        super().__init__(text="", background_normal="", background_down="",
                         background_color=theme.parse_hex(hex_text), **kw)
        self.hex = hex_text


def pick_color(title, current, on_pick):
    """Open the chooser; on_pick('#rrggbb') when the user presses Use this colour."""
    h, s, v = hsv_of(current)
    box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
    preview = Label(text="", size_hint_y=None, height=dp(52), font_size=sp(15))
    with preview.canvas.before:
        tint = Color(1, 1, 1, 1)
        fill = Rectangle()
    preview.bind(pos=lambda w, p: setattr(fill, "pos", p),
                 size=lambda w, p: setattr(fill, "size", p))
    box.add_widget(preview)
    sliders = {}
    busy = [False]

    def show(*a):
        text = hex_of(sliders["h"].value, sliders["s"].value, sliders["v"].value)
        c = theme.parse_hex(text)
        tint.rgba = c
        preview.text = text
        preview.color = (0, 0, 0, 1) if theme._lum(c) > 0.4 else (1, 1, 1, 1)
        return text

    for key, name, top, start in (("h", "Colour", 360, h), ("s", "Strength", 100, s),
                                  ("v", "Light", 100, v)):
        row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(8))
        row.add_widget(Label(text=name, size_hint_x=None, width=dp(72), font_size=sp(13)))
        sl = Slider(min=0, max=top, value=start)
        sl.bind(value=show)
        sliders[key] = sl
        row.add_widget(sl)
        row.add_widget(number_label(sl, name))
        box.add_widget(row)

    grid = GridLayout(cols=8, spacing=dp(4), size_hint_y=None)
    grid.bind(minimum_height=grid.setter("height"))
    for hx in PALETTE:
        sw = Swatch(hx, size_hint_y=None, height=dp(36))

        def chosen(w):
            for key, value in zip("hsv", hsv_of(w.hex)):
                sliders[key].value = value
        sw.bind(on_release=chosen)
        grid.add_widget(sw)
    box.add_widget(grid)
    box.add_widget(Label())

    pop = Popup(title=title, content=box, size_hint=(0.94, 0.86))
    row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
    use = Button(text="Use this colour")
    cancel = Button(text="Cancel")
    use.bind(on_release=lambda *a: (pop.dismiss(), on_pick(show())))
    cancel.bind(on_release=pop.dismiss)
    row.add_widget(use)
    row.add_widget(cancel)
    box.add_widget(row)
    show()
    pop.open()
    return pop
