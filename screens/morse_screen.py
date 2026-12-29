# screens/converted/morse_screen.py
# Improved: copy button, conversion history, cleaner layout, punctuation support
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
import collections
import re
import time

MORSE = {
    'A': '.-',    'B': '-...',  'C': '-.-.',  'D': '-..',
    'E': '.',     'F': '..-.',  'G': '--.',   'H': '....',
    'I': '..',    'J': '.---',  'K': '-.-',   'L': '.-..',
    'M': '--',    'N': '-.',    'O': '---',   'P': '.--.',
    'Q': '--.-',  'R': '.-.',   'S': '...',   'T': '-',
    'U': '..-',   'V': '...-',  'W': '.--',   'X': '-..-',
    'Y': '-.--',  'Z': '--..',
    '0': '-----', '1': '.----', '2': '..---', '3': '...--',
    '4': '....-', '5': '.....', '6': '-....', '7': '--...',
    '8': '---..', '9': '----.',
    '.': '.-.-.-', ',': '--..--', '?': '..--..', "'": '.----.',
    '!': '-.-.--', '/': '-..-.',  '(': '-.--.',  ')': '-.--.-',
    '&': '.-...',  ':': '---...', ';': '-.-.-.',  '=': '-...-',
    '+': '.-.-.',  '-': '-....-', '_': '..--.-',  '"': '.-..-.',
    '$': '...-..-','@': '.--.-.',  ' ': '/',
}
REVERSE = {v: k for k, v in MORSE.items()}
SPEEDS = {"slow": 0.3, "normal": 0.2, "fast": 0.12}    # seconds: a hold this long is a dash


def decode(raw):
    """Morse to text: letters apart by spaces, words by "/"."""
    words = re.split(r"\s*/\s*", raw.strip())
    return " ".join("".join(REVERSE.get(l, "?") for l in w.split()) for w in words).strip()
HISTORY_MAX = 30


class MorseScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._history = collections.deque(maxlen=HISTORY_MAX)

        root = BoxLayout(orientation="vertical", padding=10, spacing=8)

        root.add_widget(Label(
            text="[b]Morse Code Converter[/b]", markup=True,
            size_hint_y=None, height=dp(34), font_size=sp(18),
        ))

        # ── input ──
        root.add_widget(Label(text="Input (text or morse):",
                              size_hint_y=None, height=dp(22), font_size=sp(13)))
        self.input = TextInput(
            hint_text="Type here…",
            size_hint_y=None, height=dp(80),
            background_color=(0.12, 0.12, 0.14, 1),
            foreground_color=(0.9, 0.9, 0.9, 1),
        )
        root.add_widget(self.input)

        # ── morse typer keypad ──
        # Taps go straight into the input box. Stop for a moment and the letter ends
        # by itself; stop longer and the word ends.
        keys = BoxLayout(size_hint_y=None, height=dp(42), spacing=6)
        for label, ins in (("letter gap", " "), ("word gap /", " / ")):
            kb = Button(text=label, font_size=sp(13))
            kb.bind(on_release=lambda w, t=ins: self._gap(t))
            keys.add_widget(kb)
        bs = Button(text="Delete", font_size=sp(13))
        bs.bind(on_release=lambda *a: self._delete())
        keys.add_widget(bs)
        root.add_widget(keys)

        opts = BoxLayout(size_hint_y=None, height=dp(38), spacing=6)
        self.mode_btn = Button(text="Keys: dot + dash", font_size=sp(13))
        self.mode_btn.bind(on_release=lambda *a: self.toggle_mode())
        self.speed_btn = Button(text="Timing: slow", font_size=sp(13))
        self.speed_btn.bind(on_release=lambda *a: self.next_speed())
        opts.add_widget(self.mode_btn)
        opts.add_widget(self.speed_btn)
        root.add_widget(opts)

        # never wider than two thumbs need, however wide the window is
        self.pad = BoxLayout(size_hint=(None, None), height=dp(130), spacing=6,
                             pos_hint={"center_x": 0.5})
        root.bind(width=lambda w, v: setattr(self.pad, "width", min(v - 2 * w.padding[0], dp(400))))
        root.add_widget(self.pad)
        self.one_key, self.speed, self._down, self._waits = False, "slow", 0.0, []
        self._build_pad()

        # ── buttons ──
        btn_row = BoxLayout(size_hint_y=None, height=dp(46), spacing=8)
        t2m = Button(text="Text > Morse", font_size=sp(14))
        m2t = Button(text="Morse > Text", font_size=sp(14))
        clr = Button(text="Clear", size_hint_x=None, width=dp(70), font_size=sp(13))
        t2m.bind(on_release=self._text_to_morse)
        m2t.bind(on_release=self._morse_to_text)
        clr.bind(on_release=lambda *a: (
            setattr(self.input, "text", ""),
            setattr(self.output, "text", ""),
        ))
        btn_row.add_widget(t2m)
        btn_row.add_widget(m2t)
        btn_row.add_widget(clr)
        root.add_widget(btn_row)

        # ── output ──
        root.add_widget(Label(text="Output:",
                              size_hint_y=None, height=dp(22), font_size=sp(13)))
        self.output = TextInput(
            text="", readonly=True,
            size_hint_y=None, height=dp(80),
            background_color=(0.10, 0.10, 0.12, 1),
            foreground_color=(0.85, 0.95, 0.85, 1),
        )
        root.add_widget(self.output)

        copy_btn = Button(text="Copy Output", size_hint_y=None, height=dp(40))
        copy_btn.bind(on_release=lambda *a: Clipboard.copy(self.output.text))
        root.add_widget(copy_btn)

        # ── history ──
        root.add_widget(Label(text="History:", size_hint_y=None, height=dp(22),
                              font_size=sp(13)))
        sv = ScrollView(size_hint=(1, 0.25))
        self.hist_grid = GridLayout(cols=1, spacing=2, size_hint_y=None)
        self.hist_grid.bind(minimum_height=self.hist_grid.setter("height"))
        sv.add_widget(self.hist_grid)
        root.add_widget(sv)

        back = Button(text="< Back", size_hint_y=None, height=dp(44))
        back.bind(on_release=lambda *a: setattr(self.manager, "current", "dashboard"))
        root.add_widget(back)

        # a short window scrolls instead of pushing the title off the top
        page = ScrollView(do_scroll_x=False, bar_width=dp(3))
        root.size_hint_y = None
        fit = lambda *a: setattr(root, "height", max(page.height, dp(800)))
        page.bind(height=fit)
        fit()
        page.add_widget(root)
        self.add_widget(page)

    def _type(self, text):
        self.input.focus = False   # keep the on-screen keyboard out of the way
        self.input.text += text          # always at the end: that is where tapping goes

    def _build_pad(self):
        self.pad.clear_widgets()
        if self.one_key:
            key = Button(text="Tap: short = dot, hold = dash", font_size=sp(15))
            key.bind(on_press=lambda *a: self.key_down(), on_release=lambda *a: self.key_up())
            self.pad.add_widget(key)
            return
        for label, mark in (("•", "."), ("—", "-")):
            b = Button(text=label, font_size=sp(40))
            b.bind(on_press=lambda w: self._stop_waits(), on_release=lambda w, m=mark: self.mark(m))
            self.pad.add_widget(b)

    def toggle_mode(self):
        self.one_key = not self.one_key
        self.mode_btn.text = "Keys: one key" if self.one_key else "Keys: dot + dash"
        self._build_pad()

    def next_speed(self):
        names = list(SPEEDS)
        self.speed = names[(names.index(self.speed) + 1) % len(names)]
        self.speed_btn.text = f"Timing: {self.speed}"

    def key_down(self):
        self._stop_waits()
        self._down = time.monotonic()

    def key_up(self):
        self.mark("-" if time.monotonic() - self._down >= SPEEDS[self.speed] else ".")

    def mark(self, mark):
        """A dot or dash, then wait to see whether the letter and the word are over."""
        self._stop_waits()
        self._type(mark)
        unit = SPEEDS[self.speed]
        self._waits = [Clock.schedule_once(lambda dt: self._end_letter(), unit * 3),
                       Clock.schedule_once(lambda dt: self._end_word(), unit * 8)]

    def _end_letter(self):
        self._type(" ")
        self._live()

    def _end_word(self):
        self._type("/ ")

    def _stop_waits(self):
        for wait in self._waits:
            wait.cancel()
        self._waits = []

    def _gap(self, text):
        """The gap buttons: never two gaps after each other."""
        self._stop_waits()
        kept = self.input.text.rstrip(" /")
        self.input.text = kept + text if kept else ""
        self.input.cursor = self.input.get_cursor_from_index(len(self.input.text))
        self._live()

    def _delete(self):
        self._stop_waits()
        self.input.text = self.input.text[:-1]

    def _live(self):
        """Show what has been tapped so far, as text."""
        self.output.text = decode(self.input.text)

    def on_leave(self, *a):
        self._stop_waits()

    # ── conversion ──────────────────────────────────────────────────────────
    def _text_to_morse(self, *a):
        text = self.input.text.upper()
        parts = []
        unknown = []
        for ch in text:
            code = MORSE.get(ch)
            if code:
                parts.append(code)
            else:
                parts.append("?")
                if ch not in unknown:
                    unknown.append(ch)
        result = " ".join(parts)
        self.output.text = result
        note = f"  [unknown: {', '.join(unknown)}]" if unknown else ""
        self._push_history(f"T→M: {self.input.text[:30]}{note}")

    def _morse_to_text(self, *a):
        result = decode(self.input.text)
        self.output.text = result
        self._push_history(f"M→T: {result[:40]}")

    # ── history ─────────────────────────────────────────────────────────────
    def _push_history(self, entry: str):
        self._history.appendleft(entry)
        self.hist_grid.clear_widgets()
        for e in self._history:
            lbl = Label(text=e, size_hint_y=None, height=dp(24),
                        font_size=sp(11), halign="left")
            lbl.bind(size=lbl.setter("text_size"))
            self.hist_grid.add_widget(lbl)
