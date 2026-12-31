# screens/board_screen.py - Case Board: cards on a wall, joined by strings, the way
# a detective (or a planner) lays things out.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
import uuid

from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import (ClearBuffers, ClearColor, Color, Ellipse, Fbo, Line, PopMatrix,
                           PushMatrix, Rectangle, Scale, Translate)
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.stencilview import StencilView
from kivy.uix.textinput import TextInput

import app_data
from core import android_media
from core import android_storage
from core import board_core as core
from core import theme
from screens.scaffold import ToolScreen

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ
PICTURES = ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp", "*.gif"]
PICTURE_SIDE = 800              # a photo is kept at most this big
EXPORT_LIMIT = 4096             # longest side of an exported picture
_TEXT = 2                       # text is drawn this much bigger, so zooming stays sharp


def _folder():
    return os.path.join(app_data.get_data_dir(), "board")


class Painter:
    """Draws one board into the canvas that is active, in board units."""

    def __init__(self):
        self._labels, self._pictures = {}, {}

    def text(self, text, size, colour, x, top, width, height, bold=False, centre=True):
        """Wrapped text inside a box whose top is `top`; returns the height used."""
        if not text or height < size:
            return 0
        key = (text, size, colour, width, height, bold, centre)
        texture = self._labels.get(key)
        if texture is None:
            label = CoreLabel(text=text, font_size=size * _TEXT, bold=bold,
                              text_size=(width * _TEXT, None),
                              halign="center" if centre else "left")
            label.refresh()
            texture = label.texture
            if texture.height > height * _TEXT:          # what does not fit is cut off
                texture = texture.get_region(0, 0, texture.width, int(height * _TEXT))
            if len(self._labels) > 600:
                self._labels.clear()
            self._labels[key] = texture
        w, h = texture.width / _TEXT, texture.height / _TEXT
        Color(*colour, 1)
        Rectangle(texture=texture, pos=(x - w / 2, top - h), size=(w, h))
        return h

    def picture(self, path, x, y, width, height):
        """The picture filling the box (its edges are cut, never squeezed)."""
        if path not in self._pictures:
            try:
                self._pictures[path] = CoreImage(path).texture if os.path.isfile(path) else None
            except Exception:
                self._pictures[path] = None
        texture = self._pictures[path]
        if texture is None:
            return False
        tw, th = texture.size
        scale = max(width / tw, height / th)
        cw, ch = width / scale, height / scale
        part = texture.get_region((tw - cw) / 2, (th - ch) / 2, cw, ch)
        Color(1, 1, 1, 1)
        Rectangle(texture=part, pos=(x, y), size=(width, height))
        return True

    def _silhouette(self, x, y, w, h, style):
        Color(*style["faint"], 0.35)
        Rectangle(pos=(x, y), size=(w, h))
        Color(*style["ink"], 0.75)
        Ellipse(pos=(x + w * 0.30, y + h * 0.44), size=(w * 0.40, w * 0.40))
        Ellipse(pos=(x + w * 0.10, y - h * 0.34), size=(w * 0.80, h * 0.72),
                angle_start=-90, angle_end=90)

    def _picture_path(self, card):
        return os.path.join(_folder(), "photos", card["image"]) if card["image"] else ""

    def card(self, card, style, chosen):
        _name, w, h = core.KINDS[card["kind"]]
        x, y = card["x"] - w / 2, card["y"] - h / 2
        top, inner = y + h, w - 14
        Color(0, 0, 0, 0.22)
        Rectangle(pos=(x + 4, y - 4), size=(w, h))
        kind = card["kind"]
        Color(*style["tag" if kind == "tag" else "paper"], 1)
        Rectangle(pos=(x, y), size=(w, h))
        if kind == "tag":
            self.text(card["title"] or "???", 15, style["tag_ink"], card["x"], top - 19,
                      inner, h - 20, bold=True)
        elif kind == "note":
            used = self.text(card["title"], 14, style["ink"], card["x"], top - 20, inner, 36,
                             bold=True)
            self.text(card["text"], 11, style["ink"], card["x"], top - 26 - used, inner,
                      h - 32 - used)
        elif kind == "clipping":
            used = self.text(card["title"], 16, style["ink"], card["x"], top - 18, inner, 40,
                             bold=True)
            line = top - 24 - used
            Color(*style["faint"], 1)
            Line(points=[x + 8, line, x + w - 8, line], width=1)
            used_text = self.text(card["text"], 11, style["ink"], card["x"], line - 6, inner,
                                  line - y - 24, centre=False)
            Color(*style["faint"], 0.7)
            row = line - 12 - used_text
            while row > y + 8:                          # the rest of the column: print lines
                Rectangle(pos=(x + 10, row), size=(w - 20 - (int(row) % 3) * 9, 3))
                row -= 9
        else:                                           # person, photo
            caption = 42 if kind == "person" else 30
            px, py, pw, ph = x + 8, y + caption, w - 16, h - caption - 18
            if not self.picture(self._picture_path(card), px, py, pw, ph):
                self._silhouette(px, py, pw, ph, style)
            used = self.text(card["title"], 12, style["ink"], card["x"], y + caption - 4,
                             inner, 30, bold=True)
            if kind == "person":
                self.text(card["text"], 9, style["ink"], card["x"], y + caption - 6 - used,
                          inner, caption - 8 - used)
        if chosen:
            Color(*theme.ACCENT[:3], 1)
            Line(rectangle=(x - 3, y - 3, w + 6, h + 6), width=2)

    def background(self, board, left, bottom, right, top):
        style = core.STYLES[board.style]
        Color(*style["back"], 1)
        Rectangle(pos=(left, bottom), size=(right - left, top - bottom))
        step = 40
        while (right - left) / step > 90 or (top - bottom) / step > 90:
            step *= 2                                   # zoomed far out: fewer of them
        first_x, first_y = int(left // step), int(bottom // step)
        if style["grid"]:
            Color(*style["grid"], 1)
            for i in range(first_x, int(right // step) + 1):
                Line(points=[i * step, bottom, i * step, top], width=1)
            for j in range(first_y, int(top // step) + 1):
                Line(points=[left, j * step, right, j * step], width=1)
        if style["speck"]:                              # cork grain, the same every time
            Color(*style["speck"], 1)
            for i in range(first_x, int(right // step) + 1):
                for j in range(first_y, int(top // step) + 1):
                    grain = random.Random(i * 7919 + j)
                    for _ in range(3):
                        Ellipse(pos=(i * step + grain.random() * step,
                                     j * step + grain.random() * step),
                                size=(2 + grain.random() * 3, 2 + grain.random() * 2))

    def board(self, board, chosen=None, chosen_link=None):
        style = core.STYLES[board.style]
        for card in board.cards:
            self.card(card, style, card["id"] == chosen)
        for link in board.links:                        # strings lie over the cards
            a, b = board.card(link["a"]), board.card(link["b"])
            (ax, ay), (bx, by) = board.pin(a), board.pin(b)
            if link is chosen_link:
                Color(*theme.ACCENT[:3], 0.8)
                Line(points=[ax, ay, bx, by], width=4)
            Color(0, 0, 0, 0.18)
            Line(points=[ax + 3, ay - 4, bx + 3, by - 4], width=1.3)
            Color(*(core.COLOURS[link["colour"]] or style["string"]), 1)
            Line(points=[ax, ay, bx, by], width=1.3)
        for card in board.cards:
            px, py = board.pin(card)
            Color(0, 0, 0, 0.25)
            Ellipse(pos=(px - 4, py - 9), size=(12, 12))
            Color(*style["pin"], 1)
            Ellipse(pos=(px - 6, py - 6), size=(12, 12))
            Color(1, 1, 1, 0.55)
            Ellipse(pos=(px - 3, py), size=(4, 4))
        for link in board.links:
            if link["label"]:
                (ax, ay), (bx, by) = (board.pin(board.card(link["a"])),
                                      board.pin(board.card(link["b"])))
                mx, my = (ax + bx) / 2, (ay + by) / 2
                wide = min(140, 12 + len(link["label"]) * 6.5)
                Color(*style["tag"], 1)
                Rectangle(pos=(mx - wide / 2, my - 9), size=(wide, 18))
                self.text(link["label"], 11, style["tag_ink"], mx, my + 7, wide - 4, 16)


class BoardView(StencilView):
    """The wall itself: drag cards, drag the wall, pinch or scroll to zoom."""

    def __init__(self, screen, **kw):
        super().__init__(**kw)
        self.screen = screen
        self.painter = Painter()
        self.zoom, self.cx, self.cy = 1.0, 0.0, 0.0     # the board point in the middle
        self._touches, self._drag = [], None
        self.auto_fit = True                    # until the view is moved by hand
        self.bind(pos=self.draw, size=self._resized)

    def _resized(self, *a):
        if self.auto_fit and self.screen.board and self.width > dp(100):
            self.fit()
        else:
            self.draw()

    # ── screen <-> board
    def scale(self):
        return self.zoom * dp(1)

    def to_board(self, x, y):
        s = self.scale()
        return (self.cx + (x - self.x - self.width / 2) / s,
                self.cy + (y - self.y - self.height / 2) / s)

    def to_screen(self, x, y):
        s = self.scale()
        return (self.x + self.width / 2 + (x - self.cx) * s,
                self.y + self.height / 2 + (y - self.cy) * s)

    def zoom_at(self, factor, x, y):
        """Zoom, keeping the board point under (x, y) where it is."""
        bx, by = self.to_board(x, y)
        self.auto_fit = False
        self.zoom = max(0.15, min(3.0, self.zoom * factor))
        s = self.scale()
        self.cx = bx - (x - self.x - self.width / 2) / s
        self.cy = by - (y - self.y - self.height / 2) / s
        self.draw()

    def fit(self):
        """Every card in view."""
        left, bottom, right, top = self.screen.board.bounds()
        self.cx, self.cy = (left + right) / 2, (bottom + top) / 2
        self.zoom = max(0.15, min(1.2, min(self.width / (right - left),
                                           self.height / (top - bottom)) / dp(1)))
        self.draw()

    def draw(self, *a):
        board = self.screen.board
        self.canvas.clear()
        if not board or self.width < 2 or self.height < 2:
            return
        s = self.scale()
        left, bottom = self.to_board(self.x, self.y)
        right, top = self.to_board(self.right, self.top)
        with self.canvas:
            PushMatrix()
            Translate(self.x + self.width / 2, self.y + self.height / 2, 0)
            Scale(s, s, 1)
            Translate(-self.cx, -self.cy, 0)
            self.painter.background(board, left, bottom, right, top)
            self.painter.board(board, self.screen.chosen, self.screen.chosen_link)
            PopMatrix()
            frame = core.STYLES[board.style]["frame"]
            if frame:
                Color(*frame, 1)
                t = dp(7)
                for pos, size in (((self.x, self.y), (self.width, t)),
                                  ((self.x, self.top - t), (self.width, t)),
                                  ((self.x, self.y), (t, self.height)),
                                  ((self.right - t, self.y), (t, self.height))):
                    Rectangle(pos=pos, size=size)

    # ── touch
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        button = getattr(touch, "button", "") or ""   # fingers may have none
        if button.startswith("scroll"):
            if button in ("scrollup", "scrolldown"):     # scrolldown = wheel away = closer
                self.zoom_at(1.15 if button == "scrolldown" else 1 / 1.15, *touch.pos)
            return True
        touch.grab(self)
        self._touches.append(touch)
        if len(self._touches) > 1:                       # two fingers: zoom, nothing moves
            self._drag = None
            return True
        board = self.screen.board
        bx, by = self.to_board(*touch.pos)
        card = board.card_at(bx, by)
        if card:
            was = self.screen.chosen
            self.screen.tap_card(card["id"])
            board.remember()
            self._drag = (card["id"], card["x"] - bx, card["y"] - by)
            if touch.is_double_tap and was == card["id"]:
                self._drag = None
                self.screen.edit_chosen()
        else:
            link = board.link_at(bx, by, reach=12 / self.zoom)
            self.screen.tap_link(link)
            self._drag = None if link else "wall"
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        if len(self._touches) == 2:
            other = self._touches[0] if self._touches[1] is touch else self._touches[1]
            before = ((touch.px - other.x) ** 2 + (touch.py - other.y) ** 2) ** 0.5
            after = ((touch.x - other.x) ** 2 + (touch.y - other.y) ** 2) ** 0.5
            if before > dp(10):
                self.zoom_at(after / before, (touch.x + other.x) / 2, (touch.y + other.y) / 2)
        elif self._drag == "wall":
            self.auto_fit = False
            self.cx -= touch.dx / self.scale()
            self.cy -= touch.dy / self.scale()
            self.draw()
        elif self._drag:
            card_id, ox, oy = self._drag
            bx, by = self.to_board(*touch.pos)
            self.screen.board.move(card_id, bx + ox, by + oy)
            self.draw()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        if touch in self._touches:
            self._touches.remove(touch)
        if not self._touches:
            if self._drag and self._drag != "wall":
                self.screen.save()
            self._drag = None
        return True

    def export(self, path):
        """The whole board as a picture, at twice the size where that fits."""
        board = self.screen.board
        left, bottom, right, top = board.bounds()
        s = min(2.0, EXPORT_LIMIT / max(right - left, top - bottom))
        fbo = Fbo(size=(max(2, int((right - left) * s)), max(2, int((top - bottom) * s))))
        with fbo:
            ClearColor(0, 0, 0, 1)
            ClearBuffers()
            Scale(s, s, 1)
            Translate(-left, -bottom, 0)
            self.painter.background(board, left, bottom, right, top)
            self.painter.board(board)
        fbo.draw()
        fbo.texture.save(path, flipped=False)


class BoardScreen(ToolScreen):
    title = "Case Board"

    def __init__(self, **kw):
        super().__init__(**kw)
        # a wall wants the whole window, not the usual reading width
        self._holder_box.bind(width=lambda w, v: setattr(self.body, "width", v))
        self.store = None
        self.board = None
        self.chosen, self.chosen_link = None, None
        self.linking, self._link_from = False, None
        self._popup = None

        top = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self.boards = Spinner(font_size=sp(13))
        self.boards.bind(text=lambda w, name: self.open_board(name))
        top.add_widget(self.boards)
        for text, act, width in (("New", self.ask_new, 58), ("Rename", self.ask_rename, 72),
                                 ("Delete", self.ask_delete, 68)):
            b = Button(text=text, size_hint_x=None, width=dp(width), font_size=sp(12))
            b.bind(on_release=lambda w, act=act: act())
            top.add_widget(b)
        self.body.add_widget(top)

        self.status = Label(size_hint_y=None, height=dp(20), font_size=sp(12), color=theme.MUTED,
                            halign="center", valign="middle", shorten=True)
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self.view = BoardView(self)
        self.body.add_widget(self.view)

        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
        add = Button(text="+ Add", font_size=sp(13), background_color=theme.ACCENT)
        add.bind(on_release=lambda *a: self.ask_add())
        self.link_btn = Button(text="Link", font_size=sp(13))
        self.link_btn.bind(on_release=lambda *a: self.toggle_link())
        self.edit_btn = Button(text="Edit", font_size=sp(13))
        self.edit_btn.bind(on_release=lambda *a: self.edit_chosen())
        self.remove_btn = Button(text="Remove", font_size=sp(13))
        self.remove_btn.bind(on_release=lambda *a: self.remove_chosen())
        undo = Button(text="Undo", font_size=sp(13))
        undo.bind(on_release=lambda *a: self.undo())
        for b in (add, self.link_btn, self.edit_btn, self.remove_btn, undo):
            row.add_widget(b)
        self.body.add_widget(row)

        low = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(4))
        self.style_pick = Spinner(values=[s["label"] for s in core.STYLES.values()],
                                  font_size=sp(12))
        self.style_pick.bind(text=lambda w, label: self.set_style(label))
        low.add_widget(self.style_pick)
        for text, act in (("Fit all", lambda: self.view.fit()), ("Save picture", self.export)):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=lambda w, act=act: act())
            low.add_widget(b)
        self.body.add_widget(low)

    # ── state
    def on_pre_enter(self, *a):
        if self.store is None:
            self.store = core.Store(_folder())
            self._show_board()
        Window.bind(on_key_down=self._key)

    def on_leave(self, *a):
        Window.unbind(on_key_down=self._key)

    def save(self):
        try:
            self.store.save()
        except OSError as e:
            self.say(f"Could not save: {e}")

    def say(self, text=None):
        if text is None:
            if self.linking:
                text = ("Now tap the card to tie it to." if self._link_from
                        else "Tap two cards to tie them with a string.")
            elif self.chosen_link:
                text = "String chosen: Edit names or colours it."
            elif self.chosen:
                text = "Drag to move. Double-tap to edit."
            else:
                text = "Drag the wall to look around; pinch or scroll to zoom."
        self.status.text = text

    def refresh(self):
        picked = bool(self.chosen or self.chosen_link)
        self.edit_btn.disabled = self.remove_btn.disabled = not picked
        self.link_btn.text = "Done" if self.linking else "Link"
        self.view.draw()
        self.say()

    def _show_board(self):
        self.board = self.store.current
        self.chosen = self.chosen_link = self._link_from = None
        self.linking = False
        self.boards.values = self.store.names()
        self.boards.text = self.board.name
        self.style_pick.text = core.STYLES[self.board.style]["label"]
        self.view.auto_fit = True
        self.view._resized()
        self.refresh()

    def open_board(self, name):
        if self.store and self.board and name != self.board.name and self.store.open(name):
            self._show_board()
            self.save()

    def new_board(self, preset):
        self.store.new(preset)
        self._show_board()
        self.save()

    def delete_board(self):
        self.store.delete()
        self._show_board()
        self.save()

    def set_style(self, label):
        key = next((k for k, s in core.STYLES.items() if s["label"] == label), None)
        if self.board and key and key != self.board.style:
            self.board.style = key
            self.view.draw()
            self.save()

    # ── cards and strings
    def tap_card(self, card_id):
        self.chosen, self.chosen_link = card_id, None
        if self.linking:
            if self._link_from and self._link_from != card_id:
                self.board.link(self._link_from, card_id)
                self._link_from = None
                self.save()
            else:
                self._link_from = card_id
        self.board.raise_card(card_id)
        self.refresh()

    def tap_link(self, link):
        self.chosen, self.chosen_link, self._link_from = None, link, None
        self.refresh()

    def toggle_link(self):
        self.linking = not self.linking
        # a card already chosen is the first end
        self._link_from = self.chosen if self.linking else None
        self.refresh()

    def add_card(self, kind, image=""):
        # in the middle of what is on screen, a little off the last one
        shift = (len(self.board.cards) % 5 - 2) * 14
        title = {"tag": "???", "clipping": "HEADLINE", "photo": "", "person": "Name"}.get(kind,
                                                                                    "Note")
        card = self.board.add(kind, self.view.cx + shift, self.view.cy - shift, title, "", image)
        self.chosen, self.chosen_link = card["id"], None
        self.save()
        self.refresh()
        return card

    def remove_chosen(self):
        if self.chosen_link:
            self.board.unlink(self.chosen_link["a"], self.chosen_link["b"])
        elif self.chosen:
            self.board.remove(self.chosen)
        else:
            return
        self.chosen = self.chosen_link = self._link_from = None
        self.save()
        self.refresh()

    def undo(self):
        if self.board.undo():
            self.chosen = self.chosen_link = self._link_from = None
            self.save()
            self.refresh()
        else:
            self.say("Nothing to undo.")

    def import_picture(self, path):
        """A smaller copy of the picture, so the board keeps it if the file goes."""
        from PIL import Image, ImageOps
        try:
            with Image.open(path) as picture:
                picture = ImageOps.exif_transpose(picture)
                picture.thumbnail((PICTURE_SIDE, PICTURE_SIDE))
                folder = os.path.join(_folder(), "photos")
                os.makedirs(folder, exist_ok=True)
                name = uuid.uuid4().hex[:12] + ".png"
                picture.convert("RGBA").save(os.path.join(folder, name))
                return name
        except Exception as e:                          # not a picture, or unreadable
            self.say(f"Could not use that picture: {e}")
            return ""

    def choose_picture(self, then):
        from screens.vault_screen import pick_files

        def picked(paths):
            name = self.import_picture(paths[0]) if paths else ""
            if name:
                then(name)
        pick_files("Choose a picture", "Use", picked, filters=PICTURES, multi=False)

    # ── popups
    def _open(self, title, content, height):
        popup = Popup(title=title, content=content, size_hint=(0.9, None), height=height)
        popup.bind(on_dismiss=lambda *a: setattr(self, "_popup", None))
        self._popup = popup
        popup.open()
        return popup

    def _choices(self, title, choices):
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        popup = self._open(title, box, dp(80) + dp(50) * len(choices))
        for text, act in choices:
            b = Button(text=text, font_size=sp(14))
            b.bind(on_release=lambda w, act=act: (popup.dismiss(), act()))
            box.add_widget(b)
        return popup

    def ask_add(self):
        def photo():
            self.choose_picture(lambda name: self.add_card("photo", name))
        return self._choices("Add to the board", [
            (label, photo if kind == "photo" else lambda kind=kind: self.add_card(kind))
            for kind, (label, _w, _h) in core.KINDS.items()])

    def ask_new(self):
        return self._choices("New board", [
            (preset[0], lambda key=key: self.new_board(key))
            for key, preset in core.PRESETS.items()])

    def ask_delete(self):
        return self._choices(f"Delete \"{self.board.name}\"?", [
            ("Delete it", self.delete_board), ("Keep it", lambda: None)])

    def _form(self, title, fields, on_ok, extra=()):
        """fields: (hint, text, many lines). on_ok gets the texts."""
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        inputs, height = [], dp(130)
        for hint, text, many in fields:
            line = TextInput(text=text, hint_text=hint, multiline=many, size_hint_y=None,
                             height=dp(110) if many else dp(42), font_size=sp(14))
            inputs.append(line)
            box.add_widget(line)
            height += line.height + dp(6)
        for widget in extra:
            box.add_widget(widget)
            height += widget.height + dp(6)
        ok = Button(text="OK", size_hint_y=None, height=dp(44))
        box.add_widget(ok)
        popup = self._open(title, box, height)
        ok.bind(on_release=lambda *a: (on_ok(*[i.text for i in inputs]), popup.dismiss()))
        popup.inputs, popup.ok = inputs, ok
        return popup

    def ask_rename(self):
        def done(name):
            self.store.rename(name)
            self._show_board()
            self.save()
        return self._form("Rename the board", [("Name", self.board.name, False)], done)

    def edit_chosen(self):
        if self.chosen_link:
            link = self.chosen_link
            colour = Spinner(text=link["colour"] or "style colour", size_hint_y=None,
                             height=dp(42), values=[c or "style colour" for c in core.COLOURS])

            def done_link(label):
                picked = "" if colour.text == "style colour" else colour.text
                self.chosen_link = self.board.edit_link(link["a"], link["b"], label, picked)
                self.save()
                self.refresh()
            return self._form("The string", [("Label (may be empty)", link["label"], False)],
                              done_link, [colour])
        card = self.board.card(self.chosen) if self.chosen else None
        if not card:
            return None
        kind = card["kind"]
        fields = [("Text on it" if kind == "tag" else "Title", card["title"], False)]
        if kind != "tag" and kind != "photo":
            fields.append(("More about it", card["text"], True))

        def done(title, text=None):
            changes = {"title": title} if text is None else {"title": title, "text": text}
            self.board.edit(card["id"], **changes)
            self.save()
            self.refresh()
        extra = []
        if kind in ("person", "photo"):
            change = Button(text="Choose a picture...", size_hint_y=None, height=dp(42))

            def use(name):
                self.board.edit(card["id"], image=name)
                self.save()
                self.refresh()
            change.bind(on_release=lambda *a: self.choose_picture(use))
            extra.append(change)
        return self._form(core.KINDS[kind][0], fields, done, extra)

    # ── out
    def export(self):
        from core.export_core import export_dir
        safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in self.board.name).strip()
        folder = os.path.join(export_dir(), "Srboli", "Boards")
        path = os.path.join(folder, f"{safe or 'board'}.png")
        try:
            os.makedirs(folder, exist_ok=True)
            n = 2
            while os.path.exists(path):
                path, n = os.path.join(folder, f"{safe or 'board'} {n}.png"), n + 1
            self.view.export(path)
        except Exception as e:
            self.say(f"Could not save the picture: {e}")
            return ""
        if ON_ANDROID:
            android_media.scan_file(path)
        self.say(f"Saved {android_storage.friendly(path)}")
        return path

    def _key(self, window, key, scancode, codepoint, modifiers):
        if self._popup or (self.manager and self.manager.current != self.name):
            return False
        if key in (127, 8):                             # Delete, Backspace
            self.remove_chosen()
        elif codepoint == "z" and "ctrl" in modifiers:
            self.undo()
        else:
            return False
        return True
