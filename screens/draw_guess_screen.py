# screens/draw_guess_screen.py - Draw & Guess: a LAN game. One player hosts, friends join
# with the host's address; each round one person draws a secret word and the rest guess
# it in the chat box. Logic and network: core/draw_guess_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

import app_data
from core import draw_guess_core as core
from core import theme
from core.jsonio import read_json, write_json_atomic
from screens.scaffold import ToolScreen

COLORS = [(0.08, 0.08, 0.1, 1), (0.9, 0.2, 0.2, 1), (0.95, 0.55, 0.1, 1), (0.95, 0.85, 0.2, 1),
          (0.25, 0.7, 0.3, 1), (0.2, 0.5, 0.95, 1), (0.6, 0.3, 0.8, 1), (0.55, 0.35, 0.2, 1)]
WIDTHS = [2, 4, 8, 14]
NOTE = (0.62, 0.66, 0.75, 1)


def _settings_path():
    import os
    return os.path.join(app_data.get_data_dir(), "draw_guess", "settings.json")


def _label(text, size=13, color=theme.TEXT, height=None, markup=False, halign="left"):
    lab = Label(text=text, font_size=sp(size), color=color, markup=markup, halign=halign,
                valign="middle", size_hint_y=None, height=height or dp(26))
    lab.bind(size=lambda w, v: setattr(w, "text_size", v))
    return lab


class DrawBoard(Widget):
    """White canvas. Points are stored 0..1 so every device draws the same picture."""

    def __init__(self, on_stroke=None, **kw):
        super().__init__(**kw)
        self.on_stroke = on_stroke          # called with (points, color_idx, width_idx, new)
        self.enabled = False
        self.color_idx, self.width_idx = 0, 1
        self.strokes = []                   # [(color_idx, width_idx, [(x, y), ...])]
        self._pending, self._first = [], True
        self.bind(pos=self.redraw, size=self.redraw)

    # drawing from the touch screen
    def _norm(self, touch):
        return ((touch.x - self.x) / max(self.width, 1), (touch.y - self.y) / max(self.height, 1))

    def on_touch_down(self, touch):
        if not (self.enabled and self.collide_point(*touch.pos)):
            return False
        touch.grab(self)
        p = self._norm(touch)
        self.strokes.append((self.color_idx, self.width_idx, [p]))
        self._pending, self._first = [list(p)], True
        self.redraw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self or not self.strokes:
            return False
        p = self._norm(touch)
        p = (min(1.0, max(0.0, p[0])), min(1.0, max(0.0, p[1])))
        self.strokes[-1][2].append(p)
        self._pending.append(list(p))
        if len(self._pending) >= 6:
            self._flush()
        self.redraw()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        self._flush()
        return True

    def _flush(self):
        if self._pending and self.on_stroke:
            self.on_stroke(self._pending, self.color_idx, self.width_idx, self._first)
        self._pending, self._first = self._pending[-1:], False

    # strokes from other players
    def remote_stroke(self, pts, color_idx, width_idx, new):
        pts = [tuple(p) for p in pts]
        if new or not self.strokes:
            self.strokes.append((color_idx, width_idx, pts))
        else:
            self.strokes[-1][2].extend(pts)
        self.redraw()

    def clear(self):
        self.strokes = []
        self._pending = []
        self.redraw()

    def redraw(self, *a):
        self.canvas.clear()
        with self.canvas:
            Color(1, 1, 1, 1)
            Rectangle(pos=self.pos, size=self.size)
            for ci, wi, pts in self.strokes:
                Color(*COLORS[ci % len(COLORS)])
                flat = []
                for x, y in pts:
                    flat += [self.x + x * self.width, self.y + y * self.height]
                if len(flat) == 2:
                    flat += flat
                Line(points=flat, width=dp(WIDTHS[wi % len(WIDTHS)]) / 2.0,
                     cap="round", joint="round")


class DrawGuessScreen(ToolScreen):
    title = "Draw & Guess"

    def __init__(self, **kw):
        super().__init__(**kw)
        st = read_json(_settings_path(), {}) or {}
        self.server = None
        self.client = None
        self.my_id = None
        self.host_id = None
        self.drawer = None
        self.phase = "lobby"
        self.players = []
        self.secret = ""
        self.remaining = 0
        self.round_text = ""
        root = self.body

        # --- connect panel: host, or pick a game found on the network
        box = self.connect_box = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        def big(text, fn, color=None):
            btn = Button(text=text, size_hint_y=None, height=dp(46), font_size=sp(14))
            if color:
                btn.background_color = color
            btn.bind(on_release=lambda *a: fn())
            box.add_widget(btn)
            return btn

        def field(value, hint):
            ti = TextInput(text=value, hint_text=hint, multiline=False, size_hint_y=None,
                           height=dp(42), font_size=sp(14))
            box.add_widget(ti)
            return ti

        box.add_widget(_label("Play with friends on the same Wi-Fi. One of you starts a game, "
                              "the others find it here.", 12, NOTE, dp(40)))
        self.name_in = field(st.get("name", ""), "Your name")
        big("Start a game (others join you)", self.host_game, theme.ACCENT)
        self.find_btn = big("Find games nearby", self.find)
        self.found_box = BoxLayout(orientation="vertical", spacing=dp(4), size_hint_y=None)
        self.found_box.bind(minimum_height=self.found_box.setter("height"))
        box.add_widget(self.found_box)
        box.add_widget(_label("Game not listed? Type the address shown on the host's screen:",
                              11, NOTE, dp(30)))
        self.addr_in = field(st.get("addr", ""), "for example 192.168.1.20")
        big("Join by address", self.join_game)
        root.add_widget(box)

        # --- lobby / game
        self.status = _label("", 13, NOTE, dp(64))
        self.status.size_hint_y = None
        root.add_widget(self.status)

        self.top_row = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
        self.word_lbl = _label("", 18, theme.TEXT, dp(30), markup=True)
        self.time_lbl = _label("", 14, NOTE, dp(30), halign="right")
        self.time_lbl.size_hint_x = None
        self.time_lbl.width = dp(60)
        self.top_row.add_widget(self.word_lbl)
        self.top_row.add_widget(self.time_lbl)

        self.board = DrawBoard(on_stroke=self._send_stroke)
        self.tools = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(3))
        for i, c in enumerate(COLORS):
            b = Button(text="", background_normal="", background_color=c)
            b.bind(on_release=lambda w, i=i: setattr(self.board, "color_idx", i))
            self.tools.add_widget(b)
        for i, name in enumerate(("thin", "mid", "thick", "fat")):
            b = Button(text=str(i + 1), font_size=sp(12), size_hint_x=None, width=dp(30))
            b.bind(on_release=lambda w, i=i: setattr(self.board, "width_idx", i))
            self.tools.add_widget(b)
        clr = Button(text="Clear", font_size=sp(11), size_hint_x=None, width=dp(50))
        clr.bind(on_release=lambda *a: self._clear())
        self.tools.add_widget(clr)

        self.chat = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(1))
        self.chat.bind(minimum_height=self.chat.setter("height"))
        self.chat_sv = ScrollView(size_hint_y=None, height=dp(90), do_scroll_x=False)
        self.chat_sv.add_widget(self.chat)
        self.guess_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self.guess_in = TextInput(hint_text="Type your guess", multiline=False, font_size=sp(14))
        self.guess_in.bind(on_text_validate=lambda *a: self.send_guess())
        go = Button(text="Guess", size_hint_x=None, width=dp(72), font_size=sp(13),
                    background_color=theme.ACCENT)
        go.bind(on_release=lambda *a: self.send_guess())
        self.guess_row.add_widget(self.guess_in)
        self.guess_row.add_widget(go)

        self.score_lbl = _label("", 12, NOTE, dp(36), markup=True)
        self.start_btn = Button(text="Start game", size_hint_y=None, height=dp(46),
                                font_size=sp(14), background_color=theme.ACCENT)
        self.start_btn.bind(on_release=lambda *a: self._send({"t": "start"}))
        self.leave_btn = Button(text="Leave game", size_hint_y=None, height=dp(38), font_size=sp(12))
        self.leave_btn.bind(on_release=lambda *a: self.disconnect())
        self._tick_ev = Clock.schedule_interval(self._tick, 0.5)
        self._relayout()

    # ── views: one function lays the screen out for the current state
    def _relayout(self):
        body = self.body
        body.clear_widgets()
        if self.client is None and self.server is None:
            order = [self.connect_box, self.status]
        elif self.phase in ("drawing", "between"):
            order = [self.status, self.top_row, self.board, self.tools, self.chat_sv,
                     self.guess_row, self.score_lbl, self.leave_btn]
        else:
            order = [self.status, self.score_lbl, self.start_btn, self.leave_btn]
        for w in order:
            body.add_widget(w)
        i_draw = self.phase == "drawing" and self.drawer == self.my_id
        self.board.enabled = i_draw
        self.tools.opacity = 1 if i_draw else 0
        self.tools.disabled = not i_draw
        self.tools.height = dp(38) if i_draw else 0
        self.guess_row.disabled = i_draw or self.phase != "drawing"
        self.start_btn.disabled = self.my_id != self.host_id or len(self.players) < 2

    def _show_connect(self):
        self._relayout()

    # ── connecting
    def _save(self):
        try:
            write_json_atomic(_settings_path(), {"name": self.name_in.text.strip(),
                                                 "addr": self.addr_in.text.strip()})
        except OSError:
            pass

    def host_game(self):
        self._save()
        try:
            self.server = core.Server.open_any().start()
        except OSError as e:
            self.status.text = f"Couldn't start a game: {e}"
            return
        listed = self.server.announce(self.name_in.text.strip() or "Player")
        ip = core.local_ip()
        addr = ip + ("" if self.server.port == core.PORT else f":{self.server.port}")
        how = "Friends on the same Wi-Fi tap [b]Find games nearby[/b]." if listed else ""
        if ip:
            how += f"\n{'Not listed? They' if listed else 'Friends'} can type  [b]{addr}[/b]"
        else:
            how += "\nThis device isn't on a network yet - connect to Wi-Fi first."
        self._connect("127.0.0.1", self.server.port, note=how)

    def find(self):
        self.find_btn.disabled = True
        self.find_btn.text = "Looking..."
        self.found_box.clear_widgets()

        def work():
            try:
                games = core.find_games()
            except OSError:
                games = []
            Clock.schedule_once(lambda dt: self._found(games), 0)
        threading.Thread(target=work, daemon=True).start()

    def _found(self, games):
        self.find_btn.disabled = False
        self.find_btn.text = "Find games nearby"
        self.found_box.clear_widgets()
        if not games:
            self.found_box.add_widget(_label("No games found. Check you're both on the same Wi-Fi "
                                             "and the host has started one.", 12, NOTE, dp(40)))
        for g in games:
            state = f"{g['players']} in the room" if g["open"] else "already playing"
            b = Button(text=f"Join {g['name']}'s game  ({state})", size_hint_y=None, height=dp(44),
                       font_size=sp(13), disabled=not g["open"])
            b.bind(on_release=lambda w, g=g: self.join_found(g))
            self.found_box.add_widget(b)

    def join_found(self, game):
        self._save()
        self._connect(game["host"], game["port"])

    def join_game(self):
        self._save()
        addr = self.addr_in.text.strip()
        if not addr:
            self.status.text = "Type the host's address first."
            return
        host, _, port = addr.partition(":")
        self._connect(host, int(port) if port.isdigit() else core.PORT)

    def _connect(self, host, port, note=""):
        client = core.Client(None)
        client.on_msg = lambda m: Clock.schedule_once(
            lambda dt: self.client is client and self.on_msg(m), 0)
        client.on_close = lambda: Clock.schedule_once(
            lambda dt: self.client is client and self._lost(), 0)
        self.client = client
        self.status.markup = True
        self.status.text = note or "Connecting..."

        name = self.name_in.text.strip() or "Player"

        def work():
            try:
                client.connect(host, port, name)
            except (OSError, ValueError) as e:
                why = str(e)
                Clock.schedule_once(lambda dt: self.client is client and self._failed(why), 0)
        threading.Thread(target=work, daemon=True).start()
        self._note = note
        self.phase = "lobby"
        self.players = []
        self._relayout()

    def _failed(self, why):
        self.disconnect()
        self.status.text = f"Couldn't connect: {why}"

    def _lost(self):
        if self.client:
            self.disconnect()
            self.status.text = "Disconnected from the game."

    def disconnect(self):
        if self.client:
            self.client.close()
            self.client = None
        if self.server:
            self.server.close()
            self.server = None
        self.my_id = self.host_id = self.drawer = None
        self.phase = "lobby"
        self.board.clear()
        self._show_connect()

    def on_leave(self, *a):
        self.disconnect()

    # ── messages
    def _send(self, msg):
        if self.client:
            self.client.send(msg)

    def _send_stroke(self, pts, c, w, new):
        self._send({"t": "stroke", "pts": pts, "c": c, "w": w, "new": new})

    def _clear(self):
        self.board.clear()
        self._send({"t": "clear"})

    def send_guess(self):
        text = self.guess_in.text.strip()
        if text:
            self._send({"t": "guess", "text": text})
        self.guess_in.text = ""

    def _say(self, text, color=theme.TEXT):
        lab = _label(text, 12, color, dp(18))
        self.chat.add_widget(lab)
        if len(self.chat.children) > 60:
            self.chat.remove_widget(self.chat.children[-1])
        Clock.schedule_once(lambda dt: setattr(self.chat_sv, "scroll_y", 0), 0.05)

    def on_msg(self, m):
        t = m.get("t")
        if t == "welcome":
            self.my_id = m["id"]
        elif t == "players":
            self.players, self.host_id, self.phase = m["list"], m["host"], m["phase"]
            self._scores()
            self._relayout()
            if self.phase == "lobby":
                self.status.text = (getattr(self, "_note", "") + "\n" if getattr(self, "_note", "") else "") + \
                    f"{len(self.players)} player(s) in the room. " + \
                    ("Press Start when everyone is in." if self.my_id == self.host_id
                     else "Waiting for the host to start.")
        elif t == "round":
            self.phase, self.drawer = "drawing", m["drawer"]
            self.board.clear()
            self.chat.clear_widgets()
            self.remaining = m["secs"]
            name = next((p["name"] for p in self.players if p["id"] == m["drawer"]), "Someone")
            self.round_text = f"Round {m['n']}/{m['of']}"
            if m["drawer"] == self.my_id:
                self.secret = m.get("word", "")
                self.word_lbl.text = f"Draw:  [b]{self.secret}[/b]"
                self.status.text = f"{self.round_text} - you are drawing!"
            else:
                self.word_lbl.text = f"[b]{m['mask']}[/b]"
                self.status.text = f"{self.round_text} - {name} is drawing. Guess the word!"
            self._relayout()
        elif t == "hint":
            if self.drawer != self.my_id:
                self.word_lbl.text = f"[b]{m['mask']}[/b]"
        elif t == "stroke":
            self.board.remote_stroke(m["pts"], m.get("c", 0), m.get("w", 1), m.get("new"))
        elif t == "clear":
            self.board.clear()
        elif t == "chat":
            self._say(f"{m['name']}: {m['text']}")
        elif t == "correct":
            who = "You" if m["id"] == self.my_id else m["name"]
            self._say(f"{who} guessed it! +{m['pts']}", (0.5, 0.86, 0.58, 1))
        elif t == "round_end":
            self.phase = "between"
            self.word_lbl.text = f"The word was  [b]{m['word']}[/b]"
            self.status.text = m.get("why", "")
            self.remaining = 0
            self._relayout()
        elif t == "game_over":
            self.phase = "lobby"
            lines = "   ".join(f"{i + 1}. {p['name']} {p['score']}" for i, p in enumerate(m["ranking"]))
            self.status.text = f"Game over!  {lines}"
            self._relayout()
        elif t == "error":
            self.status.text = m.get("text", "")

    def _scores(self):
        self.score_lbl.text = "   ".join(
            f"{'[b]' if p['id'] == self.my_id else ''}{p['name']} {p['score']}"
            f"{'[/b]' if p['id'] == self.my_id else ''}" for p in self.players)

    def _tick(self, dt):
        if self.phase == "drawing" and self.remaining > 0:
            self.remaining = max(0, self.remaining - dt)
            self.time_lbl.text = f"{int(self.remaining)}s"
        else:
            self.time_lbl.text = ""
