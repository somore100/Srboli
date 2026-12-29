# screens/converted/randomizer.py
# Upgraded: class is now UtilityToolsScreen (matches main.py import)
# Added: result history, password strength indicator, dice roller, coin flip
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import random
import string
import collections
import time

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.checkbox import CheckBox
from core.tickbox import TickBox
from core import help_texts
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp

DEFAULT_SYMBOLS = "!@#$%^&*()-_=+[]{}|;:,.<>?"

# Built-in words for passwords (used when no wordlist was imported).
_BUILTIN_WORDS = [
    'gorilla', 'money', 'tiger', 'river', 'storm', 'eagle', 'cloud', 'frost',
    'flame', 'arrow', 'silver', 'golden', 'iron', 'stone', 'forest', 'ocean',
    'mountain', 'thunder', 'shadow', 'falcon', 'dragon', 'panda', 'koala', 'monkey',
    'zebra', 'rabbit', 'turtle', 'dolphin', 'penguin', 'walrus', 'otter', 'badger',
    'beaver', 'lizard', 'parrot', 'raven', 'swan', 'crane', 'heron', 'cobra',
    'viper', 'python', 'wolf', 'fox', 'bear', 'lion', 'leopard', 'jaguar',
    'lynx', 'moose', 'bison', 'camel', 'llama', 'alpaca', 'donkey', 'pony',
    'horse', 'goat', 'sheep', 'cow', 'pig', 'duck', 'goose', 'chicken',
    'apple', 'banana', 'cherry', 'grape', 'lemon', 'mango', 'melon', 'orange',
    'peach', 'pear', 'plum', 'berry', 'candy', 'cookie', 'cake', 'bread',
    'cheese', 'butter', 'honey', 'sugar', 'pepper', 'garlic', 'onion', 'carrot',
    'potato', 'tomato', 'pizza', 'burger', 'noodle', 'rice', 'soup', 'salad',
    'coffee', 'tea', 'juice', 'milk', 'water', 'fire', 'earth', 'wind',
    'snow', 'rain', 'sun', 'moon', 'star', 'comet', 'planet', 'rocket',
    'galaxy', 'orbit', 'meteor', 'sky', 'dawn', 'dusk', 'night', 'day',
    'winter', 'summer', 'spring', 'autumn', 'breeze', 'blizzard', 'desert', 'jungle',
    'island', 'valley', 'canyon', 'meadow', 'harbor', 'castle', 'tower', 'bridge',
    'garden', 'window', 'door', 'table', 'chair', 'lamp', 'clock', 'mirror',
    'pencil', 'paper', 'book', 'candle', 'blanket', 'pillow', 'basket', 'bucket',
    'hammer', 'wrench', 'anchor', 'compass', 'lantern', 'engine', 'pixel', 'turbo',
    'laser', 'cyber', 'robot', 'ninja', 'pirate', 'wizard', 'knight', 'viking',
    'hunter', 'ranger', 'sailor', 'pilot', 'artist', 'writer', 'driver', 'maker',
    'runner', 'jumper', 'swift', 'brave', 'quiet', 'happy', 'lucky', 'mighty',
    'clever', 'gentle', 'bright', 'rapid', 'silent', 'crimson', 'violet', 'amber',
    'indigo', 'scarlet', 'cobalt', 'ivory', 'ebony', 'copper', 'bronze', 'marble',
    'crystal', 'velvet', 'cotton', 'wooden', 'rusty', 'dusty', 'fuzzy', 'cosmic',
    'atomic', 'magic', 'secret', 'hidden', 'ancient', 'modern',
]

# Passwords must come from the OS CSPRNG, not the default Mersenne Twister.
_rng = random.SystemRandom()
HISTORY_MAX = 500


def _home():
    # Android: "~" resolves to "/" (read-only, empty). Start in shared storage.
    try:
        from core.android_storage import shared_storage_root
        return shared_storage_root()
    except Exception:
        return os.path.expanduser("~")


# ── password strength ─────────────────────────────────────────────────────────
def _password_strength(pw: str) -> tuple[int, str]:
    """Returns (score 0-4, label)."""
    score = 0
    if len(pw) >= 8:  score += 1
    if len(pw) >= 14: score += 1
    if any(c.isdigit() for c in pw):      score += 1
    if any(c in DEFAULT_SYMBOLS for c in pw): score += 1
    labels = ["Very Weak", "Weak", "Fair", "Strong", "Very Strong"]
    return score, labels[score]


class StrengthBar(BoxLayout):
    def __init__(self, **kw):
        super().__init__(size_hint_y=None, height=dp(18), **kw)
        self._score = 0
        self.bind(pos=self._draw, size=self._draw)

    def set_score(self, score: int):
        self._score = max(0, min(4, score))
        self._draw()

    def _draw(self, *a):
        self.canvas.clear()
        with self.canvas:
            w = self.width
            h = self.height
            seg = w / 4
            colours = [
                (0.8, 0.15, 0.15),
                (0.85, 0.50, 0.10),
                (0.80, 0.75, 0.10),
                (0.30, 0.75, 0.25),
                (0.10, 0.85, 0.35),
            ]
            # background
            Color(0.20, 0.20, 0.22, 1)
            Rectangle(pos=self.pos, size=(w, h))
            # filled segments
            r, g, b = colours[self._score]
            Color(r, g, b, 1)
            Rectangle(pos=self.pos, size=(seg * self._score + (seg if self._score else 0), h))


def _page(tab, layout):
    """Put a tab's rows at the top of the tab, scrolling when there are too many."""
    layout.size_hint_y = None
    layout.bind(minimum_height=layout.setter("height"))
    view = ScrollView(do_scroll_x=False, bar_width=dp(3))
    view.add_widget(layout)
    tab.add_widget(view)


def _result_box(height):
    return TextInput(text="—", readonly=True, size_hint_y=None, height=dp(height),
                     font_size=sp(16), background_color=(0.12, 0.12, 0.14, 1),
                     foreground_color=(0.92, 0.92, 0.95, 1))


def _fold(layout, widgets, button, title):
    """A button that shows or hides `widgets`, which follow it in the layout."""
    def toggle(*a):
        hidden = widgets[0].parent is None
        at = layout.children.index(button)
        for w in widgets:
            if hidden:
                layout.add_widget(w, index=at)
                at = layout.children.index(w)
            else:
                layout.remove_widget(w)
        button.text = f"Hide {title}" if hidden else title.capitalize()
    button.bind(on_release=toggle)
    toggle()


MAX_LINES = 100_000


def sequence(start, stop, step, formula="x"):
    """f(x) for x = start, start+step, ... up to stop, as text lines. It always ends."""
    from core.safe_math import arith
    if step == 0:
        raise ValueError("The step cannot be 0.")
    step = abs(step) if stop >= start else -abs(step)
    count = int((stop - start) / step + 1e-9) + 1
    if count > MAX_LINES:
        raise ValueError(f"That is {count:,} lines; {MAX_LINES:,} at most.")
    import re
    out = []
    for i in range(count):
        x = start + i * step
        value = arith(re.sub(r"\bx\b", f"({x!r})", formula.replace("^", "**")))
        out.append(f"{value:.12g}")
    return out


def save_text(name, text):
    """A new file in the Download / Documents folder; returns the path in plain words."""
    from core import android_storage, export_core, safe_write
    path = safe_write.unique_path(export_core.export_dir(), name)
    with open(path, "x", encoding="utf-8") as f:
        f.write(text)
    if "ANDROID_ARGUMENT" in os.environ:
        from core import android_media
        android_media.scan_file(path)
    return android_storage.friendly(path)


# ── main screen ──────────────────────────────────────────────────────────────
class UtilityToolsScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._history = collections.deque(maxlen=HISTORY_MAX)
        self._items = []        # list picker
        self._word_list = []    # password wordlist

        self._times = collections.deque(maxlen=HISTORY_MAX)
        root = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))

        self.tabs = TabbedPanel(do_default_tab=False, tab_height=dp(42),
                                background_color=(0, 0, 0, 0))
        self.tabs.add_widget(self._build_number_tab())
        self.tabs.add_widget(self._build_password_tab())
        self.tabs.add_widget(self._build_list_tab())
        self.tabs.add_widget(self._build_dice_tab())
        self.tabs.add_widget(self._build_wheel_tab())
        self.tabs.add_widget(self._build_history_tab())
        root.add_widget(self.tabs)

        back = Button(text="< Back", size_hint_y=None, height=dp(44))
        back.bind(on_release=lambda *a: setattr(self.manager, "current", "dashboard"))
        ask = Button(text="?", size_hint_x=None, width=dp(48), font_size=sp(16))
        ask.bind(on_release=lambda *a: help_texts.show("random_tools"))
        foot = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        back.size_hint_y = 1
        foot.add_widget(back)
        foot.add_widget(ask)
        root.add_widget(foot)

        self.add_widget(root)

    # ── shared helpers ────────────────────────────────────────────────────────
    def _record(self, category: str, value: str):
        self._history.appendleft(f"[{category}]  {value}")
        self._times.appendleft(time.strftime("%Y-%m-%d %H:%M:%S"))
        self._refresh_history()

    def _copy_popup(self, value: str):
        Clipboard.copy(value)

    def _popup(self, title, msg):
        Popup(title=title, content=Label(text=msg),
              size_hint=(0.75, 0.38)).open()

    # ── Wheel tab (Wheel of Names, built on first open) ───────────────────────
    def _build_wheel_tab(self):
        tab = TabbedPanelItem(text=" Wheel")
        self.wheel_tab = tab
        self.wheel_panel = None
        holder = BoxLayout()
        tab.add_widget(holder)

        def _open(t, state):
            if state == "down" and self.wheel_panel is None:
                from screens.spin_screen import WheelPanel
                self.wheel_panel = WheelPanel()
                holder.add_widget(self.wheel_panel)
        tab.bind(state=_open)
        return tab

    def show_tab(self, key):
        """Open a tab by name: number, password, list, dice, wheel, history."""
        names = {"number": "Number", "password": "Password", "list": "Pick list",
                 "dice": "Dice", "wheel": "Wheel", "history": "History"}
        want = names.get(key, key)
        for t in self.tabs.tab_list:
            if t.text.strip() == want:
                self.tabs.switch_to(t)
                return True
        return False

    # ── Number tab ────────────────────────────────────────────────────────────
    def _build_number_tab(self):
        tab = TabbedPanelItem(text=" Number")
        layout = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        from kivy.uix.spinner import Spinner
        self.num_kind = Spinner(text="Random numbers", values=("Random numbers", "Counted list"),
                                size_hint_y=None, height=dp(38), font_size=sp(13))
        self.num_kind.bind(text=lambda *a: self._num_mode())
        layout.add_widget(self.num_kind)

        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(Label(text="From:", size_hint_x=None, width=dp(46)))
        self.num_min = TextInput(text="1", multiline=False, input_filter="int")
        row.add_widget(self.num_min)
        row.add_widget(Label(text="To:", size_hint_x=None, width=dp(32)))
        self.num_max = TextInput(text="100", multiline=False, input_filter="int")
        row.add_widget(self.num_max)
        layout.add_widget(row)

        # one row, two uses: how many random numbers, or the step and formula of a list
        self.num_row2 = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self.num_count = TextInput(text="1", multiline=False, input_filter="int")
        self.num_unique_cb = TickBox("Unique", width=dp(96))
        self.num_step = TextInput(text="1", multiline=False, input_filter="float",
                                  size_hint_x=None, width=dp(64))
        self.num_formula = TextInput(text="x", multiline=False, hint_text="x+1, x*x, 2^x")
        layout.add_widget(self.num_row2)

        gen_btn = Button(text="Generate", size_hint_y=None, height=dp(46), font_size=sp(15))
        gen_btn.bind(on_release=self._gen_numbers)
        layout.add_widget(gen_btn)

        self.num_result = _result_box(180)
        layout.add_widget(self.num_result)

        row3 = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        copy_btn = Button(text="Copy")
        copy_btn.bind(on_release=lambda *a: self._copy_popup(self.num_result.text))
        save_btn = Button(text="Save to file")
        save_btn.bind(on_release=lambda *a: self.save_file("numbers.txt", self.num_result.text))
        row3.add_widget(copy_btn)
        row3.add_widget(save_btn)
        layout.add_widget(row3)

        self._num_mode()
        _page(tab, layout)
        return tab

    def _num_mode(self):
        self.num_row2.clear_widgets()
        if self.num_kind.text == "Counted list":
            widgets = (Label(text="Step:", size_hint_x=None, width=dp(46)), self.num_step,
                       Label(text="f(x):", size_hint_x=None, width=dp(40)), self.num_formula)
        else:
            widgets = (Label(text="How many:", size_hint_x=None, width=dp(84)), self.num_count,
                       self.num_unique_cb)
        for w in widgets:
            self.num_row2.add_widget(w)

    def save_file(self, name, text):
        if not text.strip() or text == "—":
            return self._popup("Nothing yet", "Generate something first.")
        try:
            self._popup("Saved", save_text(name, text))
        except OSError as e:
            self._popup("Error", str(e))

    def _gen_numbers(self, *a):
        try:
            lo, hi = int(self.num_min.text), int(self.num_max.text)
            if self.num_kind.text == "Counted list":
                lines = sequence(lo, hi, float(self.num_step.text), self.num_formula.text)
                self.num_result.text = "\n".join(lines)
                self.num_result.cursor = (0, 0)
                return self._record("List", f"{len(lines)} lines of {self.num_formula.text}, "
                                            f"{lo} to {hi}")
            count = max(1, int(self.num_count.text))
        except (ValueError, ZeroDivisionError, OverflowError, SyntaxError) as e:
            return self._popup("Error", str(e) or "Enter valid numbers.")
        if lo > hi:
            lo, hi = hi, lo
        span = range(lo, hi + 1)
        unique = self.num_unique_cb.active
        if count > MAX_LINES:
            return self._popup("Error", f"{MAX_LINES:,} numbers at most.")
        if unique and count > hi - lo + 1:
            return self._popup("Error", f"Can't pick {count} unique numbers from {hi - lo + 1}.")
        nums = random.sample(span, count) if unique else [random.randint(lo, hi)
                                                          for _ in range(count)]
        result = ", ".join(str(n) for n in nums)
        self.num_result.text = result
        self._record("Number", result)

    # ── Password tab ─────────────────────────────────────────────────────────
    def _build_password_tab(self):
        tab = TabbedPanelItem(text=" Password")
        layout = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(5))

        opts = []
        # ── mode ──
        mode_row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        mode_row.add_widget(Label(text="Mode:", size_hint_x=None,
                                  width=dp(50), font_size=sp(13)))
        from kivy.uix.spinner import Spinner as _Spinner
        self._pw_mode = _Spinner(
            text="Character",
            values=("Character", "Simple (word+num+sym)", "Words (passphrase)", "Base64"),
            font_size=sp(13),
        )
        self._pw_mode.bind(text=self._on_pw_mode_change)
        mode_row.add_widget(self._pw_mode)
        opts.append(mode_row)

        # ── length / word count (shared row, label swaps) ──
        len_row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        self._pw_len_label = Label(text="Length:", size_hint_x=None,
                                   width=dp(70), font_size=sp(13))
        len_row.add_widget(self._pw_len_label)
        self.pw_length = TextInput(text="16", multiline=False,
                                   input_filter="int",
                                   size_hint_x=None, width=dp(60))
        len_row.add_widget(self.pw_length)
        len_row.add_widget(Label(text="How many:", font_size=sp(13)))
        self.pw_count = TextInput(text="1", multiline=False, input_filter="int",
                                  size_hint_x=None, width=dp(60))
        len_row.add_widget(self.pw_count)
        opts.append(len_row)

        # ── character options ──
        self._char_opts = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        self.pw_letters = TickBox("A-Z", active=True, width=dp(70))
        self.pw_numbers = TickBox("0-9", active=True, width=dp(70))
        self.pw_symbols = TickBox("!@#", active=False, width=dp(70))
        for cb in (self.pw_letters, self.pw_numbers, self.pw_symbols):
            self._char_opts.add_widget(cb)
        # custom symbols
        custom_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        custom_row.add_widget(Label(text="Custom:", size_hint_x=None,
                                    width=dp(60), font_size=sp(12)))
        self._custom_sym = TextInput(text="", multiline=False,
                                     hint_text="extra chars", font_size=sp(12))
        custom_row.add_widget(self._custom_sym)
        opts.append(self._char_opts)
        opts.append(custom_row)

        # ── include words (Character mode) ──
        self._pw_words_row = BoxLayout(size_hint_y=None, height=dp(38),
                                       spacing=dp(6))
        self._pw_words_lbl = Label(text="Include words:", size_hint_x=None, width=dp(110),
                                   font_size=sp(13))
        self._pw_words_row.add_widget(self._pw_words_lbl)
        self._pw_nwords = _Spinner(text="0", values=("0", "1", "2"),
                                   size_hint_x=None, width=dp(60),
                                   font_size=sp(13))
        self._pw_words_row.add_widget(self._pw_nwords)
        self._pw_cap = TickBox("Capitalize", active=False, width=dp(110))
        self._pw_words_row.add_widget(self._pw_cap)
        self._pw_words_row.add_widget(Label())
        opts.append(self._pw_words_row)

        # ── generate button ──
        gen_btn = Button(text=" Generate", size_hint_y=None, height=dp(46),
                         font_size=sp(15))
        gen_btn.bind(on_release=self._gen_password)
        layout.add_widget(gen_btn)

        # ── result (editable so user can paste their own to check strength) ──
        layout.add_widget(Label(text="Result / paste to check strength:",
                                size_hint_y=None, height=dp(22), font_size=sp(12)))
        self.pw_result = TextInput(
            text="", multiline=True,
            size_hint_y=None, height=dp(48), font_size=sp(15),
            background_color=(0.12, 0.12, 0.14, 1),
            foreground_color=(0.9, 0.9, 0.9, 1),
        )
        self.pw_result.bind(text=self._on_pw_result_change)
        layout.add_widget(self.pw_result)

        self.pw_strength_bar = StrengthBar()
        layout.add_widget(self.pw_strength_bar)
        self.pw_strength_label = Label(text="", size_hint_y=None,
                                       height=dp(22), font_size=sp(12))
        layout.add_widget(self.pw_strength_label)

        # ── copy + wordlist import ──
        bot = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
        copy_btn = Button(text="Copy", font_size=sp(13))
        copy_btn.bind(on_release=lambda *a: self._copy_popup(self.pw_result.text))
        import_btn = Button(text="Import Wordlist .txt", font_size=sp(12))
        import_btn.bind(on_release=self._import_wordlist)
        wl_lbl = Label(font_size=sp(11), text=f"built-in: {len(_BUILTIN_WORDS)} words")
        self._wl_label = wl_lbl
        bot.add_widget(copy_btn)
        bot.add_widget(import_btn)
        bot.add_widget(wl_lbl)
        layout.add_widget(bot)

        more = Button(size_hint_y=None, height=dp(40), font_size=sp(13))
        layout.add_widget(more)
        for w in opts:
            layout.add_widget(w)
        _fold(layout, opts, more, "options")
        _page(tab, layout)
        return tab

    def _on_pw_mode_change(self, spinner, text):
        is_words = text == "Words (passphrase)"
        # only Character mode mixes words into the letters; the other choices stay usable
        for w in (self._pw_words_lbl, self._pw_nwords):
            w.opacity = 1 if text == "Character" else 0
            w.disabled = text != "Character"
        self._pw_len_label.text = "Words:" if is_words or "Simple" in text else "Length:"
        self.pw_length.text = {"Words (passphrase)": "4", "Base64": "24",
                               "Simple (word+num+sym)": "2"}.get(text, "16")

    def _on_pw_result_change(self, inst, val):
        """Live strength check when user types/pastes into result box."""
        if val:
            score, label = _password_strength(val.split("\n")[0])
            self.pw_strength_bar.set_score(score)
            self.pw_strength_label.text = f"Strength: {label}"

    def _gen_password(self, *a):
        try:
            many = max(1, min(1000, int(self.pw_count.text)))
        except ValueError:
            many = 1
        made = [self._one_password() for _ in range(many)]
        self.pw_result.height = dp(48 if many == 1 else 160)
        self.pw_result.text = "\n".join(made)
        self.pw_result.cursor = (0, 0)
        score, label = _password_strength(made[0])
        self.pw_strength_bar.set_score(score)
        self.pw_strength_label.text = f"Strength: {label}"
        self._record("Password", ", ".join(made))

    def _one_password(self):
        mode = self._pw_mode.text

        if mode == "Simple (word+num+sym)":
            # Pattern: word(s) + 2-digit number + optional symbol
            # e.g. catfish55X  truckeat55!  bluerain42#
            try:
                word_count = max(1, min(3, int(self.pw_length.text)))
            except ValueError:
                word_count = 2

            # word bank — imported wordlist, else the built-in one
            bank = self._word_list if self._word_list else _BUILTIN_WORDS
            words = [_rng.choice(bank).lower() for _ in range(word_count)]
            if self._pw_cap.active:
                words = [w.capitalize() for w in words]
            combined = "".join(words)

            num = str(_rng.randint(10, 99)) if self.pw_numbers.active else ""

            # optional suffix: uppercase letter or symbol
            if self.pw_symbols.active or self._custom_sym.text:
                suffix = _rng.choice((DEFAULT_SYMBOLS if self.pw_symbols.active else "")
                                     + self._custom_sym.text)
            elif self.pw_letters.active:
                suffix = _rng.choice(string.ascii_uppercase)
            else:
                suffix = ""

            pw = combined + num + suffix

        elif mode == "Base64":
            import base64 as _b64, os as _os
            try:
                byte_count = max(6, int(self.pw_length.text) * 3 // 4)
            except ValueError:
                byte_count = 18
            pw = _b64.urlsafe_b64encode(_os.urandom(byte_count)).decode()[:int(self.pw_length.text) if self.pw_length.text.isdigit() else 24]

        elif mode == "Words (passphrase)":
            try:
                word_count = max(2, min(12, int(self.pw_length.text)))
            except ValueError:
                word_count = 4
            bank = self._word_list if self._word_list else _BUILTIN_WORDS
            words = [_rng.choice(bank) for _ in range(word_count)]
            if self._pw_cap.active:
                words = [w.capitalize() for w in words]
            sep = _rng.choice(["-", "_", ".", ""])
            num = str(_rng.randint(10, 99)) if self.pw_numbers.active else ""
            extra = (DEFAULT_SYMBOLS if self.pw_symbols.active else "") + self._custom_sym.text
            pw  = sep.join(words) + num + (_rng.choice(extra) if extra else "")

        else:  # Character mode
            try:
                length = max(4, min(256, int(self.pw_length.text)))
            except ValueError:
                length = 16
            charset = ""
            if self.pw_letters.active: charset += string.ascii_letters
            if self.pw_numbers.active: charset += string.digits
            if self.pw_symbols.active: charset += DEFAULT_SYMBOLS
            extra = self._custom_sym.text
            if extra:
                charset += extra
            if not charset:
                charset = string.ascii_letters + string.digits

            try:
                n_words = max(0, min(2, int(self._pw_nwords.text)))
            except ValueError:
                n_words = 0
            if n_words:
                # words first, then random characters, e.g. gorillamoney2341.
                # The words already supply letters, so when digits/symbols
                # are enabled the tail uses only those.
                bank = self._word_list if self._word_list else _BUILTIN_WORDS
                picked = [_rng.choice(bank).strip().lower()
                          for _ in range(n_words)]
                if self._pw_cap.active:
                    picked = [w.capitalize() for w in picked]
                head = "".join(picked)
                tail_set = "".join(c for c in charset
                                   if c not in string.ascii_letters) or charset
                tail_len = max(4, length - len(head))   # never fewer than 4
                pw = head + "".join(_rng.choice(tail_set)
                                    for _ in range(tail_len))
            else:
                pw = "".join(_rng.choice(charset) for _ in range(length))

        return pw

    def _import_wordlist(self, *a):
        chooser = FileChooserIconView(path=_home(), filters=["*.txt"],
                                      multiselect=False)
        btn = Button(text="Import", size_hint_y=None, height=dp(44))
        layout = BoxLayout(orientation="vertical")
        layout.add_widget(chooser)
        layout.add_widget(btn)
        popup = Popup(title="Import Wordlist", content=layout,
                      size_hint=(0.9, 0.9))

        def _do(inst):
            if chooser.selection:
                try:
                    with open(chooser.selection[0], encoding="utf-8") as f:
                        lines = [l.strip() for l in f if l.strip()]
                    self._word_list = lines
                    self._wl_label.text = f"{len(lines)} words"
                    self._popup("Imported", f"{len(lines)} words loaded.")
                except Exception as e:
                    self._popup("Error", str(e))
            popup.dismiss()

        btn.bind(on_release=_do)
        popup.open()

    # ── List picker tab ───────────────────────────────────────────────────────
    def _build_list_tab(self):
        tab = TabbedPanelItem(text="Pick list")
        layout = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        add_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.list_input = TextInput(hint_text="Add item…", multiline=False)
        add_btn = Button(text="Add", size_hint_x=None, width=dp(70))
        add_btn.bind(on_release=self._add_item)
        import_btn = Button(text="Import .txt", size_hint_x=None, width=dp(100))
        import_btn.bind(on_release=self._import_list)
        clear_btn = Button(text="Clear", size_hint_x=None, width=dp(70))
        clear_btn.bind(on_release=lambda *a: self._clear_items())
        add_row.add_widget(self.list_input)
        add_row.add_widget(add_btn)
        add_row.add_widget(import_btn)
        add_row.add_widget(clear_btn)
        layout.add_widget(add_row)

        self.list_grid = GridLayout(cols=1, spacing=dp(3), size_hint_y=None)
        self.list_grid.bind(minimum_height=self.list_grid.setter("height"))
        pick_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        pick_row.add_widget(Label(text="Pick:", size_hint_x=None, width=dp(42)))
        self.pick_count = TextInput(text="1", multiline=False, input_filter="int",
                                    size_hint_x=None, width=dp(50))
        pick_row.add_widget(self.pick_count)
        pick_btn = Button(text="Pick Random!")
        pick_btn.bind(on_release=self._pick_random)
        pick_row.add_widget(pick_btn)
        layout.add_widget(pick_row)

        self.list_result = Label(text="—", font_size=sp(16),
                                 size_hint_y=None, height=dp(40))
        layout.add_widget(self.list_result)

        copy_btn = Button(text="Copy result", size_hint_y=None, height=dp(36))
        copy_btn.bind(on_release=lambda *a: self._copy_popup(self.list_result.text))
        layout.add_widget(copy_btn)
        layout.add_widget(self.list_grid)          # the items, under the buttons

        _page(tab, layout)
        return tab

    def _add_item(self, *a):
        name = self.list_input.text.strip()
        if name and name not in self._items:
            self._items.append(name)
            self.list_input.text = ""
            self._refresh_list_ui()

    def _clear_items(self):
        self._items = []
        self._refresh_list_ui()

    def _import_list(self, *a):
        chooser = FileChooserIconView(path=_home(), filters=["*.txt"],
                                      multiselect=False)
        btn = Button(text="Import", size_hint_y=None, height=dp(44))
        layout = BoxLayout(orientation="vertical")
        layout.add_widget(chooser)
        layout.add_widget(btn)
        popup = Popup(title="Import list from .txt", content=layout,
                      size_hint=(0.9, 0.9))

        def _do(inst):
            if chooser.selection:
                try:
                    with open(chooser.selection[0], encoding="utf-8") as f:
                        for line in f:
                            ln = line.strip()
                            if ln and ln not in self._items:
                                self._items.append(ln)
                    self._refresh_list_ui()
                except Exception as e:
                    self._popup("Error", str(e))
            popup.dismiss()

        btn.bind(on_release=_do)
        popup.open()

    def _refresh_list_ui(self):
        self.list_grid.clear_widgets()
        for i, name in enumerate(self._items):
            row = BoxLayout(size_hint_y=None, height=dp(30))
            row.add_widget(Label(text=name, halign="left", font_size=sp(13)))
            d = Button(text="x", size_hint_x=None, width=dp(34), font_size=sp(12))
            d.bind(on_release=lambda inst, idx=i: (
                self._items.pop(idx), self._refresh_list_ui()
            ))
            row.add_widget(d)
            self.list_grid.add_widget(row)

    def _pick_random(self, *a):
        if not self._items:
            self._popup("Empty", "Add items first.")
            return
        try:
            count = max(1, int(self.pick_count.text))
        except ValueError:
            count = 1
        count = min(count, len(self._items))
        picked = random.sample(self._items, count)
        result = ", ".join(picked)
        self.list_result.text = result
        self._record("List Pick", result)

    # ── Dice / Coin tab ───────────────────────────────────────────────────────
    def _build_dice_tab(self):
        tab = TabbedPanelItem(text=" Dice")
        layout = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        layout.add_widget(Label(text="[b]Dice Roller[/b]", markup=True,
                                size_hint_y=None, height=dp(30), font_size=sp(16)))

        dice_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        dice_row.add_widget(Label(text="Rolls:", size_hint_x=None, width=dp(52)))
        self.dice_count = TextInput(text="1", multiline=False, input_filter="int",
                                    size_hint_x=None, width=dp(50))
        dice_row.add_widget(self.dice_count)
        dice_row.add_widget(Label(text="d", size_hint_x=None, width=dp(18),
                                  font_size=sp(18)))
        self.dice_sides = TextInput(text="6", multiline=False, input_filter="int",
                                    size_hint_x=None, width=dp(60))
        dice_row.add_widget(self.dice_sides)
        dice_row.add_widget(Label(text="+", size_hint_x=None, width=dp(16), font_size=sp(16)))
        self.dice_mod = TextInput(text="0", multiline=False, input_filter="int",
                                  size_hint_x=None, width=dp(50))
        dice_row.add_widget(self.dice_mod)
        layout.add_widget(dice_row)

        # quick dice buttons
        quick = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(5))
        for sides in (4, 6, 8, 10, 12, 20, 100):
            b = Button(text=f"d{sides}", font_size=sp(12))
            b.bind(on_release=lambda inst, s=sides: self._quick_roll(s))
            quick.add_widget(b)
        layout.add_widget(quick)

        wait_row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        wait_row.add_widget(Label(text="Show the result after (seconds):", font_size=sp(13)))
        self.reveal_after = TextInput(text="0", multiline=False, input_filter="float",
                                      size_hint_x=None, width=dp(60))
        wait_row.add_widget(self.reveal_after)
        layout.add_widget(wait_row)

        roll_btn = Button(text=" Roll!", size_hint_y=None, height=dp(46),
                          font_size=sp(16))
        roll_btn.bind(on_release=self._roll_dice)
        layout.add_widget(roll_btn)

        self.dice_result = Label(text="—", font_size=sp(24),
                                 size_hint_y=None, height=dp(50))
        layout.add_widget(self.dice_result)

        # coin flip
        layout.add_widget(Label(text="[b]Coin Flip[/b]", markup=True,
                                size_hint_y=None, height=dp(28), font_size=sp(15)))
        coin_btn = Button(text=" Flip!", size_hint_y=None, height=dp(44),
                          font_size=sp(15))
        coin_btn.bind(on_release=self._coin_flip)
        layout.add_widget(coin_btn)
        self.coin_result = Label(text="—", font_size=sp(20),
                                 size_hint_y=None, height=dp(40))
        layout.add_widget(self.coin_result)

        _page(tab, layout)
        return tab

    def _roll_dice(self, *a):
        try:
            count = max(1, int(self.dice_count.text))
            sides = max(2, int(self.dice_sides.text))
            mod   = int(self.dice_mod.text)
        except ValueError:
            self._popup("Error", "Enter valid numbers.")
            return
        rolls = [random.randint(1, sides) for _ in range(count)]
        total = sum(rolls) + mod
        detail = " + ".join(str(r) for r in rolls)
        if mod != 0:
            detail += f" + {mod}"
        result = f"{total}  ({detail})"
        self._reveal(self.dice_result, "Dice", result)

    def _reveal(self, label, category, result):
        """Show the answer now, or count down to it."""
        waiting = getattr(self, "_waiting", None)
        if waiting:
            waiting.cancel()
        try:
            left = max(0.0, min(600.0, float(self.reveal_after.text or 0)))
        except ValueError:
            left = 0.0

        def show(dt=0):
            self._waiting = None
            label.text = result
            self._record(category, result)
        if not left:
            return show()
        until = time.monotonic() + left

        def tick(dt):
            remaining = until - time.monotonic()
            if remaining <= 0:
                show()
                return False
            label.text = f"... {int(remaining) + 1}"
        label.text = f"... {int(left + 0.999)}"
        self._waiting = Clock.schedule_interval(tick, 0.1)

    def _quick_roll(self, sides):
        self.dice_sides.text = str(sides)
        self.dice_count.text = "1"
        self.dice_mod.text   = "0"
        self._roll_dice()

    def _coin_flip(self, *a):
        result = random.choice(["Heads ", "Tails "])
        self._reveal(self.coin_result, "Coin", result)

    # ── History tab ───────────────────────────────────────────────────────────
    def _build_history_tab(self):
        tab = TabbedPanelItem(text=" History")
        layout = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        top = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        top.add_widget(Label(text="Recent results:", font_size=sp(14)))
        clr = Button(text="Clear", size_hint_x=None, width=dp(80))
        clr.bind(on_release=lambda *a: self._clear_history())
        top.add_widget(clr)
        layout.add_widget(top)

        out = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        for text, table in (("Save as text", False), ("Save timetable (.csv)", True)):
            b = Button(text=text, font_size=sp(13))
            b.bind(on_release=lambda w, t=table: self.save_file(
                "history.csv" if t else "history.txt", self.history_text(t) or "—"))
            out.add_widget(b)
        layout.add_widget(out)

        sv = ScrollView()
        self.history_grid = GridLayout(cols=1, spacing=dp(3), size_hint_y=None,
                                       padding=dp(4))
        self.history_grid.bind(minimum_height=self.history_grid.setter("height"))
        sv.add_widget(self.history_grid)
        layout.add_widget(sv)

        tab.add_widget(layout)
        return tab

    def history_text(self, table=False):
        """Oldest first, each with its time; a table that spreadsheets open, or plain lines."""
        rows = [(when, *entry[1:].split("]  ", 1)) for when, entry in
                zip(reversed(self._times), reversed(self._history))]
        if not rows:
            return ""
        if not table:
            return "\n".join(f"{when}  {kind}: {value}" for when, kind, value in rows) + "\n"
        import csv
        import io
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("time", "kind", "result"))
        writer.writerows(rows)
        return out.getvalue()

    def _refresh_history(self):
        if not hasattr(self, "history_grid"):
            return
        self.history_grid.clear_widgets()
        for entry in self._history:
            row = BoxLayout(size_hint_y=None, height=dp(28))
            lbl = Label(text=entry, font_size=sp(12), halign="left")
            lbl.bind(size=lbl.setter("text_size"))
            copy_btn = Button(text="Copy", size_hint_x=None, width=dp(34),
                              font_size=sp(12))
            val = entry.split("]  ", 1)[-1]
            copy_btn.bind(on_release=lambda inst, v=val: self._copy_popup(v))
            row.add_widget(lbl)
            row.add_widget(copy_btn)
            self.history_grid.add_widget(row)

    def _clear_history(self):
        self._history.clear()
        self._times.clear()
        self._refresh_history()
