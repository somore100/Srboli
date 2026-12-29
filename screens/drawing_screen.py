# screens/drawing_screen.py - Drawing: a simple sketchpad. Brush, eraser, line, rectangle,
# oval, colours, size, undo/redo, background, pages, save as PNG or PDF. Shift+click (or the
# Straight button) draws a straight line from the last point; Ctrl keeps it to 15 degree
# steps (and makes boxes square). Pictures can be put on a page, moved and resized. The
# rarely used controls are behind "More". Draw a shape and hold still to have it made clean
# (core/shape_assist.py). The pages are kept from one start to the next.
# Logic: core/drawing_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math
import os
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.stencilview import StencilView
from kivy.uix.textinput import TextInput

import app_data
from core import color_core
from core import drawing_core as core
from core import shape_assist
from core.jsonio import read_json, write_json_atomic
from core import theme
from core.sliders import typable
from screens.scaffold import ToolScreen

OFF = (0.25, 0.25, 0.25, 1)
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")
HOLD = 0.6              # seconds still at the end of a stroke: "make this a clean shape"
TOOL_LABELS = {"brush": "Brush", "eraser": "Eraser", "line": "Line", "rect": "Box", "oval": "Oval",
               "move": "Move"}


class DrawCanvas(StencilView):
    """Shows a Drawing and turns touches into strokes. A StencilView, so nothing (a
    stroke dragged past the edge, a zoomed picture) is ever painted outside the panel."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.drawing = core.Drawing()
        self.tool = "brush"
        self.color = (0, 0, 0)
        self.brush = 6
        self.filled = False
        self.on_change = lambda: None
        self._touch = None
        self.zoom = 1.0
        self.pan = (0.0, 0.0)           # picture's top-left, in panel pixels (y down)
        self.hand = False               # one finger moves the picture instead of drawing
        self._last = None
        self.straight = False           # the button: what Shift does, for touch screens
        self._straight = False          # this stroke is a straight line
        self.assist = True              # smooth lines, hold to tidy a shape
        self.on_shape = lambda kind: None
        self._hold = None               # the pending "held still" timer
        self._hold_at = (0, 0)
        self._shaped = False            # this stroke was made into a shape: it is finished
        self.selected = None            # the id of the picture being moved or resized
        self.on_select = lambda: None
        self._grab = None               # (how, start point, start corners) of that drag
        self._textures = {}
        self.bind(pos=self.redraw, size=self.redraw)

    # coordinates: widget (y up) <-> picture (y down from the top), through the zoom view
    def to_pic(self, x, y):
        return ((x - self.x - self.pan[0]) / self.zoom,
                (self.height - (y - self.y) - self.pan[1]) / self.zoom)

    def to_widget(self, px, py):
        return (self.x + self.pan[0] + px * self.zoom,
                self.y + self.height - (self.pan[1] + py * self.zoom))

    def set_zoom(self, z):
        self.pan, self.zoom = core.zoom_about(self.pan, (self.width, self.height),
                                              self.zoom, z)
        self.redraw()

    def fit(self):
        self.zoom, self.pan = 1.0, (0.0, 0.0)
        self.redraw()

    def redraw(self, *a):
        self.drawing.size = (max(1, int(self.width)), max(1, int(self.height)))
        self.canvas.clear()
        with self.canvas:
            Color(*(v / 255 for v in self.drawing.bg), 1)
            Rectangle(pos=self.pos, size=self.size)   # (the stencil clips to the panel)
            shown = self.drawing.visible(live=True)
            for s in shown:
                self._paint(s)
            for s in shown:
                if s["tool"] == "image" and s["id"] == self.selected:
                    self._outline(s)

    def _corner(self, x, y):
        return self.to_widget(x, y)

    def _outline(self, s):
        x, y, w, h = core.box(s["points"])
        left, bottom = self._corner(x, y + h)
        Color(0.25, 0.6, 1, 1)
        Line(rectangle=(left, bottom, w * self.zoom, h * self.zoom), width=dp(1.2))
        hx, hy = self._corner(x + w, y + h)             # the handle: bottom right
        Rectangle(pos=(hx - dp(9), hy - dp(9)), size=(dp(18), dp(18)))

    def _texture(self, name):
        path = os.path.join(self.drawing.picture_dir, name)
        if path not in self._textures:
            try:
                self._textures[path] = CoreImage(path).texture
            except Exception:
                self._textures[path] = None
        return self._textures[path]

    def _paint(self, s):
        if s["tool"] == "image":
            x, y, w, h = core.box(s["points"])
            tex = self._texture(s["file"])
            Color(1, 1, 1, 1) if tex else Color(0.6, 0.6, 0.6, 1)
            Rectangle(pos=self._corner(x, y + h), size=(w * self.zoom, h * self.zoom),
                      texture=tex)
            return
        col = self.drawing.bg if s["color"] is None else s["color"]
        Color(*(v / 255 for v in col), 1)
        w = s["width"] * self.zoom
        pts = s["points"]
        wp = [c for p in pts for c in self.to_widget(*p)]
        t = s["tool"]
        if t in ("brush", "eraser", "line"):
            if len(pts) > 1:
                Line(points=wp, width=w, cap="round", joint="round")
            x, y = wp[0], wp[1]
            Ellipse(pos=(x - w / 2, y - w / 2), size=(w, w))
            if len(pts) > 1:
                Ellipse(pos=(wp[-2] - w / 2, wp[-1] - w / 2), size=(w, w))
        elif len(pts) > 1:
            (x0, y0), (x1, y1) = pts
            x, y = min(x0, x1), min(y0, y1)
            bw, bh = abs(x1 - x0) * self.zoom, abs(y1 - y0) * self.zoom
            wx, wy = self.to_widget(x, y + abs(y1 - y0))   # lower-left in widget space
            if s["filled"]:
                (Rectangle if t == "rect" else Ellipse)(pos=(wx, wy), size=(bw, bh))
            elif t == "rect":
                Line(rectangle=(wx, wy, bw, bh), width=w, joint="miter")
            else:
                Line(ellipse=(wx, wy, bw, bh), width=w)

    # ----- touches -----
    def on_touch_down(self, touch):
        if self._touch is not None or not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        self._touch = touch
        touch.grab(self)
        if self.hand:
            self._last = touch.pos
            return True
        point = self.to_pic(*touch.pos)
        if self.tool == "move":
            self._pick_up(point)
            return True
        line_tool = self.tool in ("brush", "eraser", "line")
        self._straight = line_tool and (self.straight or "shift" in self._keys())
        anchor = self.drawing.last_point() if self._straight else None
        self.drawing.begin(self.tool, self.color, self.brush, self.filled, anchor or point)
        if anchor:
            self._move(point)
        self._shaped = False
        self._wait_for_hold(touch.pos)
        self.redraw()
        return True

    # ----- pictures -----
    def select(self, ident):
        self.selected = ident
        self.on_select()
        self.redraw()

    def _pick_up(self, point):
        """A touch with the Move tool: the corner handle resizes, the picture moves."""
        self._grab = None
        current = self.drawing.picture(self.selected) if self.selected else None
        if current:
            x, y, w, h = core.box(current["points"])
            if math.dist(point, (x + w, y + h)) <= dp(24) / self.zoom:
                self._grab = ("size", point, current["points"])
                return
        ident = self.drawing.picture_at(point)
        if ident != self.selected:
            self.select(ident)
        if ident is not None:
            self._grab = ("move", point, self.drawing.picture(ident)["points"])

    def _drag_picture(self, point):
        if self._grab is None:
            return
        how, start, corners = self._grab
        x, y, w, h = core.box(corners)
        dx, dy = point[0] - start[0], point[1] - start[1]
        if how == "move":
            x, y = x + dx, y + dy
        else:                                           # keeps its shape
            k = max(core.MIN_PICTURE / max(1, min(w, h)),
                    ((w + dx) / w + (h + dy) / h) / 2)
            w, h = w * k, h * k
        self.drawing.place(self.selected, [(x, y), (x + w, y + h)])

    # ----- the shape assistant -----
    def _wait_for_hold(self, pos):
        self._stop_waiting()
        self._hold_at = tuple(pos)
        if self.assist and self.tool == "brush" and not self._straight:
            self._hold = Clock.schedule_once(lambda dt: self.tidy_shape(), HOLD)

    def _stop_waiting(self):
        if self._hold is not None:
            self._hold.cancel()
            self._hold = None

    def tidy_shape(self):
        """Swap the stroke being drawn for the shape it looks like."""
        live = self.drawing.live
        if live is None or self._shaped:
            return False
        found = shape_assist.recognise(live["points"])
        if not found:
            return False
        live.update(tool=found["tool"], points=found["points"],
                    filled=self.filled and found["tool"] in ("rect", "oval"))
        self._shaped = True
        self.redraw()
        self.on_shape(found["kind"])
        return True

    def on_touch_move(self, touch):
        if touch is self._touch and self.hand:
            dx, dy = touch.pos[0] - self._last[0], touch.pos[1] - self._last[1]
            self._last = touch.pos
            self.pan = core.clamp_pan((self.pan[0] + dx, self.pan[1] - dy),
                                      (self.width, self.height), self.zoom)
            self.redraw()
            return True
        if touch is self._touch and self.tool == "move":
            self._drag_picture(self.to_pic(*touch.pos))
            self.redraw()
            return True
        if touch is self._touch:
            if self._shaped:
                return True
            self._move(self.to_pic(*touch.pos))
            if math.dist(touch.pos, self._hold_at) > dp(6):
                self._wait_for_hold(touch.pos)
            self.redraw()
            return True
        return super().on_touch_move(touch)

    def _keys(self):
        return getattr(Window, "modifiers", None) or []

    def _move(self, point):
        live = self.drawing.live
        if live and "ctrl" in self._keys():
            start = live["points"][0]
            if self._straight or live["tool"] == "line":
                point = core.snap_angle(start, point)
            elif live["tool"] in ("rect", "oval"):
                point = core.square(start, point)
        self.drawing.move(point, self._straight)

    def on_touch_up(self, touch):
        if touch is self._touch:
            touch.ungrab(self)
            self._touch = None
            if self.hand:
                return True
            self._stop_waiting()
            live = self.drawing.live
            if (self.assist and live and live["tool"] == "brush" and not self._shaped
                    and not self._straight):
                live["points"] = shape_assist.smooth(live["points"])
            self.drawing.end()
            self.redraw()
            self.on_change()
            return True
        return super().on_touch_up(touch)


class DrawingScreen(ToolScreen):
    title = "Drawing"

    def __init__(self, **kw):
        super().__init__(**kw)
        tools = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(3))
        self.tool_btns = {}
        for t in core.TOOLS + ("move",):
            b = Button(text=TOOL_LABELS[t], font_size=sp(12))
            b.bind(on_release=lambda *a, k=t: self.set_tool(k))
            tools.add_widget(b)
            self.tool_btns[t] = b
        self.body.add_widget(tools)

        # the everyday row: colour, size (or "Remove" for a picture), a picture, the rest
        bar = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(3))
        self.color_btn = Button(text="", background_normal="", size_hint_x=None,
                                width=dp(40), background_color=(0, 0, 0, 1))
        self.color_btn.bind(on_release=lambda *a: self.pick_colour())
        bar.add_widget(self.color_btn)
        self.middle = BoxLayout(spacing=dp(3))
        self.size_row = BoxLayout(spacing=dp(3))
        self.size_label = Label(text="", font_size=sp(12), size_hint_x=None, width=dp(56))
        self.size_slider = Slider(min=core.MIN_WIDTH, max=40, step=1, value=6)
        self.size_slider.bind(value=lambda *a: self._sync_size())
        typable(self.size_label, self.size_slider, "Brush size")
        self.size_row.add_widget(self.size_label)
        self.size_row.add_widget(self.size_slider)
        self.remove_btn = Button(text="Remove picture", font_size=sp(12))
        self.remove_btn.bind(on_release=lambda *a: self.remove_picture())
        self.middle.add_widget(self.size_row)
        bar.add_widget(self.middle)
        add = Button(text="+ Picture", font_size=sp(12), size_hint_x=None, width=dp(76))
        add.bind(on_release=lambda *a: self.choose_picture())
        bar.add_widget(add)
        self.more_btn = Button(text="More", font_size=sp(12), size_hint_x=None, width=dp(56))
        self.more_btn.bind(on_release=lambda *a: self.show_more(not self.more_open))
        bar.add_widget(self.more_btn)
        self.body.add_widget(bar)

        # ----- behind "More" -----
        self.more = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        self.more.bind(minimum_height=self.more.setter("height"))
        cols = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(3))
        self.swatches = []
        for h in core.PALETTE:
            b = Button(text="", background_normal="",
                       background_color=(*(v / 255 for v in core.hex_rgb(h)), 1))
            b.bind(on_release=lambda *a, c=h: self.set_color(core.hex_rgb(c)))
            cols.add_widget(b)
            self.swatches.append(b)
        other = Button(text="...", size_hint_x=None, width=dp(40), font_size=sp(14))
        other.bind(on_release=lambda *a: self.custom_color())
        cols.add_widget(other)
        self.more.add_widget(cols)

        view = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(3))
        self.zoom_label = Label(text="100%", font_size=sp(12), size_hint_x=None,
                                width=dp(44))
        view.add_widget(self.zoom_label)
        for text, fn in (("-", lambda: self.zoom_by(1 / core.ZOOM_STEP)),
                         ("+", lambda: self.zoom_by(core.ZOOM_STEP)),
                         ("Fit", lambda: self.zoom_fit())):
            b = Button(text=text, font_size=sp(13), size_hint_x=0.55)
            b.bind(on_release=lambda *a, f=fn: f())
            view.add_widget(b)
        self.hand_btn = Button(text="Pan: off", font_size=sp(12))
        self.hand_btn.bind(on_release=lambda *a: self.toggle_hand())
        view.add_widget(self.hand_btn)
        self.straight_btn = Button(text="Straight", font_size=sp(12))
        self.straight_btn.bind(on_release=lambda *a: self.toggle_straight())
        view.add_widget(self.straight_btn)
        self.assist_btn = Button(text="Assist: on", font_size=sp(12),
                                 background_color=theme.ACCENT)
        self.assist_btn.bind(on_release=lambda *a: self.toggle_assist())
        view.add_widget(self.assist_btn)
        self.more.add_widget(view)

        page = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(3))
        self.fill_btn = Button(text="Fill: off", font_size=sp(12))
        self.fill_btn.bind(on_release=lambda *a: self.toggle_fill())
        self.bg_sp = Spinner(text="White", values=list(core.BACKGROUNDS), font_size=sp(12))
        self.bg_sp.bind(text=lambda *a: self.set_bg(self.bg_sp.text))
        page.add_widget(self.fill_btn)
        page.add_widget(self.bg_sp)
        new = Button(text="New page", font_size=sp(12))
        new.bind(on_release=lambda *a: self.new_page())
        page.add_widget(new)
        self.delete_btn = Button(text="Delete page", font_size=sp(12))
        self.delete_btn.bind(on_release=lambda *a: self.delete_page())
        page.add_widget(self.delete_btn)
        self.more.add_widget(page)

        out = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(3))
        for text, fn in (("Clear", self.clear), ("Save PNG", self.save),
                         ("Save PDF", self.save_pdf)):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=lambda *a, f=fn: f())
            out.add_widget(b)
        self.more.add_widget(out)

        self.canvas_w = DrawCanvas()
        self.canvas_w.on_change = self._changed
        self.canvas_w.on_select = self._sync_selected
        self.canvas_w.on_shape = lambda kind: setattr(
            self.status, "text", f"Made a clean {kind}. Lift to keep it; Undo removes it.")
        kept = core.load_pages(self._file())
        self.canvas_w.drawing.picture_dir = core.pictures_dir(self._file())
        self.pages, self.page = kept or ([self.canvas_w.drawing], 0)
        self.canvas_w.drawing = self.pages[self.page]
        self._dirty = False
        self._save_soon = Clock.create_trigger(lambda dt: self.keep(), 1.0)
        app = App.get_running_app()
        if app is not None:                     # nothing returned: the app carries on
            app.bind(on_pause=lambda *a: self.keep(), on_stop=lambda *a: self.keep())
        self.body.add_widget(self.canvas_w)

        act = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(3))
        self.undo_btn = Button(text="Undo", font_size=sp(13))
        self.redo_btn = Button(text="Redo", font_size=sp(13))
        self.undo_btn.bind(on_release=lambda *a: self.undo())
        self.redo_btn.bind(on_release=lambda *a: self.redo())
        act.add_widget(self.undo_btn)
        act.add_widget(self.redo_btn)
        self.page_label = Label(text="Page 1/1", font_size=sp(12), size_hint_x=None,
                                width=dp(68))
        for text, fn, width in (("<", lambda: self.show_page(self.page - 1), 36),
                                (None, None, 0),
                                (">", self.next_page, 36)):
            if text is None:
                act.add_widget(self.page_label)
                continue
            b = Button(text=text, font_size=sp(12), size_hint_x=None, width=dp(width))
            b.bind(on_release=lambda *a, f=fn: f())
            act.add_widget(b)
        self.body.add_widget(act)
        self.status = Label(text="", font_size=sp(11), color=theme.MUTED, size_hint_y=None,
                            height=dp(30), halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self.status.text = "Draw a shape and hold still to clean it up."
        self.more_open = False
        self.set_tool("brush")
        self._sync_size()
        self.show_page(self.page)
        if (read_json(self._view_file(), {}) or {}).get("more"):
            self.show_more(True, remember=False)
        self._dirty = False

    # ----- keeping the pages -----
    def _file(self):
        return os.path.join(app_data.subdir("drawings"), "notebook.json")

    def _touched(self):
        self._dirty = True
        self._save_soon()

    def keep(self):
        """Write the pages, if something changed since they were last written."""
        if not self._dirty:
            return
        try:
            core.save_pages(self._file(), self.pages, self.page)
            self._dirty = False
        except (OSError, ValueError) as e:
            self.status.text = f"Could not keep your pages: {e}"
            self.status.color = theme.DANGER

    def on_leave(self, *a):
        self.keep()

    def toggle_assist(self):
        c = self.canvas_w
        c.assist = not c.assist
        self.assist_btn.text = "Assist: on" if c.assist else "Assist: off"
        self.assist_btn.background_color = theme.ACCENT if c.assist else OFF

    # ----- tools -----
    def set_tool(self, t):
        self.canvas_w.tool = t
        for k, b in self.tool_btns.items():
            b.background_color = theme.ACCENT if k == t else OFF
        if t != "move" and self.canvas_w.selected is not None:
            self.canvas_w.select(None)
        moving = "Tap a picture. Drag it to move, drag its corner to resize."
        if t == "move":
            self.status.text = moving
        elif hasattr(self, "status") and self.status.text == moving:
            self.status.text = ""

    # ----- "More" -----
    def _view_file(self):
        return os.path.join(app_data.subdir("drawings"), "view.json")

    def show_more(self, open_it, remember=True):
        if open_it != self.more_open:
            if open_it:                                 # just above the picture
                self.body.add_widget(self.more,
                                     index=self.body.children.index(self.canvas_w) + 1)
            else:
                self.body.remove_widget(self.more)
            self.more_open = open_it
        self.more_btn.text = "Less" if open_it else "More"
        if remember:
            try:
                write_json_atomic(self._view_file(), {"more": open_it})
            except OSError:
                pass

    # ----- pictures -----
    def choose_picture(self):
        start = os.path.expanduser("~")
        try:
            from core.android_storage import shared_storage_root
            start = shared_storage_root() or start
        except Exception:
            pass
        folder = os.path.join(start, "Pictures")
        chooser = FileChooserIconView(
            path=folder if os.path.isdir(folder) else start,
            filters=[lambda f, name: os.path.isdir(os.path.join(f, name))
                     or name.lower().endswith(PICTURES)])
        lay = BoxLayout(orientation="vertical", spacing=dp(4))
        lay.add_widget(chooser)
        use = Button(text="Put it on the page", size_hint_y=None, height=dp(44))
        lay.add_widget(use)
        pop = Popup(title="Pick a picture", content=lay, size_hint=(0.95, 0.95))

        def _use(*a):
            chosen = [p for p in chooser.selection if os.path.isfile(p)]
            if chosen:
                pop.dismiss()
                self.add_pictures(chosen)

        use.bind(on_release=_use)
        pop.open()

    def add_pictures(self, paths):
        """Copy these pictures onto the page; the last one is left ready to move."""
        c = self.canvas_w
        if c.width <= 100:                              # just opened: not laid out yet
            Clock.schedule_once(lambda dt: self.add_pictures(paths), 0.2)
            return
        d = c.drawing
        d.size = (int(c.width), int(c.height))
        ident, step = None, 0
        for path in paths:
            try:
                name, size = core.import_picture(path, d.picture_dir)
            except Exception as e:
                self.status.text = f"Could not open {os.path.basename(path)}: {e}"
                self.status.color = theme.DANGER
                continue
            mx, my = c.to_pic(c.x + c.width / 2, c.y + c.height / 2)
            ident = d.add_picture(name, size, (mx + step, my + step))
            step += 20
        if ident is not None:
            self.set_tool("move")
            c.select(ident)
            self._sync_buttons()
            self._touched()

    def remove_picture(self):
        c = self.canvas_w
        if c.selected is not None and c.drawing.remove_picture(c.selected):
            c.select(None)
            self.status.text = "Removed. Undo brings it back."
            self._sync_buttons()
            self._touched()

    def _sync_selected(self):
        want = self.size_row if self.canvas_w.selected is None else self.remove_btn
        if want.parent is None:
            self.middle.clear_widgets()
            self.middle.add_widget(want)

    def pick_colour(self):
        grid = GridLayout(cols=5, spacing=dp(6), padding=dp(6))
        lay = BoxLayout(orientation="vertical", spacing=dp(6))
        pop = Popup(title="Colour", content=lay, size_hint=(0.85, None), height=dp(240))
        for h in core.PALETTE:
            b = Button(text="", background_normal="",
                       background_color=(*(v / 255 for v in core.hex_rgb(h)), 1))
            b.bind(on_release=lambda *a, c=h: (pop.dismiss(), self.set_color(core.hex_rgb(c))))
            grid.add_widget(b)
        other = Button(text="Another colour...", size_hint_y=None, height=dp(44))
        other.bind(on_release=lambda *a: (pop.dismiss(), self.custom_color()))
        lay.add_widget(grid)
        lay.add_widget(other)
        pop.open()

    def toggle_straight(self):
        self.canvas_w.straight = not self.canvas_w.straight
        on = self.canvas_w.straight
        self.straight_btn.background_color = theme.ACCENT if on else OFF
        if on:
            self.status.text = "Each tap joins to the last point with a straight line."

    # ----- pages -----
    def next_page(self):
        """The arrow: past the last page that has something on it, a fresh one."""
        if self.page == len(self.pages) - 1 and not self.canvas_w.drawing.is_empty():
            self.new_page()
        else:
            self.show_page(self.page + 1)

    def show_page(self, n):
        self.canvas_w.select(None)
        self.page = max(0, min(len(self.pages) - 1, n))
        self.canvas_w.drawing = d = self.pages[self.page]
        self.page_label.text = f"Page {self.page + 1}/{len(self.pages)}"
        self.delete_btn.text = "Delete page"
        self.bg_sp.text = next(k for k, v in core.BACKGROUNDS.items() if v == d.bg)
        self.canvas_w.redraw()
        self._sync_buttons()
        self._touched()

    def new_page(self):
        """A blank page after this one, with the same background."""
        now = self.canvas_w.drawing
        blank = core.Drawing(size=now.size, bg=now.bg)
        blank.picture_dir = now.picture_dir
        self.pages.insert(self.page + 1, blank)
        self.show_page(self.page + 1)

    def delete_page(self):
        """Asks by changing the button first when there is something on the page."""
        d = self.canvas_w.drawing
        if len(self.pages) == 1:
            self.clear()
            return
        if not d.is_empty() and self.delete_btn.text == "Delete page":
            self.delete_btn.text = "Tap again"
            return
        del self.pages[self.page]
        self.show_page(self.page)

    def save_pdf(self):
        if all(d.is_empty() for d in self.pages):
            self.status.text = "Nothing drawn yet."
            return
        try:
            path = os.path.join(app_data.subdir("drawings"),
                                time.strftime("drawing-%Y%m%d-%H%M%S.pdf"))
            first, *rest = [d.render() for d in self.pages]
            first.save(path, "PDF", save_all=True, append_images=rest)
            self.status.text = f"Saved {len(self.pages)} page(s): {path}"
            self.status.color = theme.SUCCESS
        except Exception as e:
            self.status.text = f"Could not save: {e}"
            self.status.color = theme.DANGER

    def zoom_by(self, k):
        self.canvas_w.set_zoom(self.canvas_w.zoom * k)
        self._sync_zoom()

    def zoom_fit(self):
        self.canvas_w.fit()
        self._sync_zoom()

    def toggle_hand(self):
        self.canvas_w.hand = not self.canvas_w.hand
        self.hand_btn.text = "Pan: on" if self.canvas_w.hand else "Pan: off"
        self.hand_btn.background_color = theme.ACCENT if self.canvas_w.hand else OFF

    def _sync_zoom(self):
        self.zoom_label.text = f"{round(self.canvas_w.zoom * 100)}%"

    def toggle_fill(self):
        self.canvas_w.filled = not self.canvas_w.filled
        self.fill_btn.text = "Fill: on" if self.canvas_w.filled else "Fill: off"

    def set_color(self, rgb):
        self.canvas_w.color = tuple(rgb)
        self.color_btn.background_color = (*(v / 255 for v in rgb), 1)
        if self.canvas_w.tool in ("eraser", "move"):
            self.set_tool("brush")

    def custom_color(self):
        inp = TextInput(text="#", multiline=False, size_hint_y=None, height=dp(40),
                        font_size=sp(16))
        ok = Button(text="Use this colour", size_hint_y=None, height=dp(44))
        msg = Label(text="Type #RRGGBB or rgb(1, 2, 3)", size_hint_y=None, height=dp(24),
                    font_size=sp(11), color=theme.MUTED)
        lay = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        for w in (msg, inp, ok):
            lay.add_widget(w)
        pop = Popup(title="Custom colour", content=lay, size_hint=(0.85, None), height=dp(220))

        def use(*a):
            c = color_core.parse_color(inp.text)
            if c:
                pop.dismiss()
                self.set_color(c)
            else:
                msg.text = "Not a colour."

        ok.bind(on_release=use)
        pop.open()

    def _sync_size(self):
        self.canvas_w.brush = int(self.size_slider.value)
        self.size_label.text = f"Size {int(self.size_slider.value)}"

    def set_bg(self, name):
        self.canvas_w.drawing.set_background(core.BACKGROUNDS[name])
        self.canvas_w.redraw()
        self._touched()

    # ----- history -----
    def undo(self):
        self.canvas_w.drawing.undo()
        if self.canvas_w.selected and not self.canvas_w.drawing.picture(self.canvas_w.selected):
            self.canvas_w.select(None)
        self.canvas_w.redraw()
        self._sync_buttons()
        self._touched()

    def redo(self):
        self.canvas_w.drawing.redo()
        if self.canvas_w.selected and not self.canvas_w.drawing.picture(self.canvas_w.selected):
            self.canvas_w.select(None)
        self.canvas_w.redraw()
        self._sync_buttons()
        self._touched()

    def clear(self):
        if not self.canvas_w.drawing.is_empty():
            self.canvas_w.drawing.clear()
            self.canvas_w.redraw()
            self.status.text = "Cleared. Undo brings it back."
            self._sync_buttons()
            self._touched()

    def _changed(self):
        self._sync_buttons()
        self._touched()

    def _sync_buttons(self):
        d = self.canvas_w.drawing
        self.undo_btn.disabled = not d.strokes
        self.redo_btn.disabled = not d.redo_list

    def save(self):
        d = self.canvas_w.drawing
        if d.is_empty():
            self.status.text = "Nothing drawn yet."
            return
        try:
            path = d.save(os.path.join(app_data.subdir("drawings"),
                                       time.strftime("drawing-%Y%m%d-%H%M%S.png")))
            self.status.text = f"Saved: {path}"
            self.status.color = theme.SUCCESS
        except Exception as e:
            self.status.text = f"Could not save: {e}"
            self.status.color = theme.DANGER
