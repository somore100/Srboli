# screens/math_steps_screen.py - Math Steps: type an equation (or an
# expression), then solve it one line at a time. Every line is checked by
# core/math_steps_core.py: the first wrong line is flagged and explained, hints
# come in three levels, and "Show solution" is there when you want it.
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import math_steps_core as ms
from core import theme
from core.keyboard_inset import KeyboardLift
from screens.scaffold import ToolScreen

GOOD, BAD, NOTE = "7fdc94", "ff8a80", "9fb0c8"
KEYS = ("x", "^", "/", "(", ")", "=", "+", "-", "\u00b1", "sqrt", "or")


class MathStepsScreen(ToolScreen):
    title = "Math Steps"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.session = None
        self._hint_level = 0
        self._side_text = ""                   # the side-work notes, kept while the screen lives
        self._active = None                    # the input the keypad types into
        root = self.body
        self._lift = KeyboardLift(root)        # the keyboard must not cover the step box

        prow = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
        self.problem_in = self._input("Problem, e.g.  3(x+2)=15  or  2x+3x")
        self.problem_in.bind(on_text_validate=lambda *a: self.start())
        start = Button(text="Start", size_hint_x=None, width=dp(84),
                       font_size=sp(13), background_color=theme.ACCENT)
        start.bind(on_release=lambda *a: self.start())
        prow.add_widget(self.problem_in)
        prow.add_widget(start)
        root.add_widget(prow)

        prac = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.level = Spinner(text="Easy", values=list(ms.LEVELS), font_size=sp(12),
                             size_hint_x=0.3)
        new_ex = Button(text="Give me an example to solve", font_size=sp(12))
        new_ex.bind(on_release=lambda *a: self.practice())
        prac.add_widget(self.level)
        prac.add_widget(new_ex)
        root.add_widget(prac)
        self._prac = prac

        keys = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        for k in KEYS:
            b = Button(text=k, font_size=sp(15 if len(k) == 1 else 12))
            b.bind(on_release=lambda inst, k=k: self._type(
                {"sqrt": "sqrt(", "or": " or "}.get(k, k)))
            keys.add_widget(b)
        root.add_widget(keys)

        self.info = self._label("Type a problem and press Start, or press \"Give me an "
                                "example\". Then write each step of your solution "
                                "on its own line.",
                                NOTE, dp(40))
        root.add_widget(self.info)

        sv = ScrollView(do_scroll_x=False)
        self.log = GridLayout(cols=1, size_hint_y=None, spacing=dp(2),
                              padding=(dp(2), dp(2)))      # fills from the top
        self._sv = sv
        # at least as tall as the view, so a short log starts at the top
        self.log.bind(minimum_height=self._fit_log)
        sv.bind(height=lambda *a: self._fit_log())
        sv.add_widget(self.log)
        root.add_widget(sv)

        self.feedback = self._label("", NOTE, dp(52))
        root.add_widget(self.feedback)

        srow = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
        self.step_in = self._input("Your next step")
        self._lift.watch(self.step_in, self.problem_in)
        # while you type a step, the practice row and the intro text make room for your steps
        # (decided from the real focus state one frame later: focus events can arrive nested)
        self.step_in.bind(focus=lambda w, f: Clock.schedule_once(
            lambda dt: self._compact(self.step_in.focus), 0))
        self.step_in.bind(on_text_validate=lambda *a: self.check())
        check = Button(text="Check", size_hint_x=None, width=dp(84),
                       font_size=sp(13), background_color=theme.ACCENT)
        check.bind(on_release=lambda *a: self.check())
        srow.add_widget(self.step_in)
        srow.add_widget(check)
        root.add_widget(srow)

        brow = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.hint_btn = Button(text="Hint", font_size=sp(13))
        self.hint_btn.bind(on_release=lambda *a: self.hint())
        self.solve_btn = Button(text="Show solution", font_size=sp(13))
        self.solve_btn.bind(on_release=lambda *a: self.show_solution())
        self.side_btn = Button(text="Side work", font_size=sp(13))
        self.side_btn.bind(on_release=lambda *a: self.side_work())
        for b in (self.hint_btn, self.side_btn, self.solve_btn):
            brow.add_widget(b)
        root.add_widget(brow)
        self._enable(False)

    # ── small widget helpers ──────────────────────────────────────────────
    def _input(self, hint):
        ti = TextInput(hint_text=hint, multiline=False, font_size=sp(15),
                       write_tab=False)
        ti.bind(focus=lambda w, f: f and setattr(self, "_active", w))
        return ti

    def _label(self, text, color, height):
        lbl = Label(text=text, markup=True, font_size=sp(13), halign="left",
                    valign="middle", size_hint_y=None, height=height,
                    color=theme.TEXT)
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        lbl.bind(texture_size=lambda w, v: setattr(w, "height", max(v[1], height)))
        return lbl

    def _compact(self, on):
        """Collapse (on) or restore the rows above the steps, so the keyboard leaves
        more room for the list of steps you have written."""
        for w in (self._prac, self.info):
            if on:
                if getattr(w, "_full_h", None) is None:
                    w._full_h = w.height
                w.height, w.opacity, w.disabled = 0, 0, True
            elif getattr(w, "_full_h", None) is not None:
                w.height, w.opacity, w.disabled = w._full_h, 1, False
                w._full_h = None

    def _enable(self, on):
        for w in (self.step_in, self.hint_btn, self.solve_btn):
            w.disabled = not on

    def _type(self, text):
        ti = self._active or self.step_in
        if ti.disabled:
            ti = self.problem_in
        ti.insert_text(text)
        Clock.schedule_once(lambda dt: setattr(ti, "focus", True), 0)

    def _add_line(self, text, color=theme.TEXT):
        lbl = self._label(text, color, dp(24))
        self.log.add_widget(lbl)
        Clock.schedule_once(self._scroll_end, 0.05)

    def _fit_log(self, *a):
        self.log.height = max(self.log.minimum_height, self._sv.height)

    def _scroll_end(self, dt):
        # keep the newest line in view; a short log stays at the top
        self._sv.scroll_y = 0 if self.log.minimum_height > self._sv.height else 1

    def _say(self, text, color):
        self.feedback.text = f"[color={color}]{text}[/color]"

    # ── side work: a scratch panel for the little sums on the way ────────
    def side_work(self, *a):
        """Panel at the top of the screen (the keyboard stays clear of it) with a notes box,
        the same symbol keys, and 'Use line as step' to move the current line into the step box."""
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        notes = TextInput(text=self._side_text, hint_text="Side equations, e.g.  3x = 12  ->  x = 4",
                          font_size=sp(15), write_tab=False)
        box.add_widget(notes)
        keys = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(3))
        for k in KEYS:
            b = Button(text=k, font_size=sp(14 if len(k) == 1 else 11))
            b.bind(on_release=lambda inst, k=k: (
                notes.insert_text({"sqrt": "sqrt(", "or": " or "}.get(k, k)),
                setattr(notes, "focus", True)))
            keys.add_widget(b)
        box.add_widget(keys)
        row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        use = Button(text="Use line as step", font_size=sp(13), background_color=theme.ACCENT)
        clear = Button(text="Clear", font_size=sp(13))
        close = Button(text="Close", font_size=sp(13))
        for b in (use, clear, close):
            row.add_widget(b)
        box.add_widget(row)
        pop = Popup(title="Side work", content=box, size_hint=(0.97, 0.52),
                    pos_hint={"top": 0.99}, auto_dismiss=False)

        def save(*_):
            self._side_text = notes.text
        notes.bind(text=save)

        def use_line(*_):
            self.step_in.text = self.current_line(notes)
            pop.dismiss()
            if not self.step_in.disabled:
                Clock.schedule_once(lambda dt: setattr(self.step_in, "focus", True), 0.1)
        use.bind(on_release=use_line)
        clear.bind(on_release=lambda *_: setattr(notes, "text", ""))
        close.bind(on_release=lambda *_: pop.dismiss())
        pop.open()
        Clock.schedule_once(lambda dt: setattr(notes, "focus", True), 0.2)
        self._side_pop = pop

    @staticmethod
    def current_line(ti):
        """The notes line the cursor is on (the last non-empty line if the cursor is on a blank one)."""
        lines = ti.text.split("\n")
        row = min(ti.cursor_row, len(lines) - 1)
        line = lines[row].strip()
        if not line:
            line = next((l.strip() for l in reversed(lines) if l.strip()), "")
        return line

    # ── actions ───────────────────────────────────────────────────────────
    def practice(self, *a):
        """A made-up problem at the chosen level: you solve it line by line."""
        self.problem_in.text = ms.generate(self.level.text)
        self.start()

    def start(self, *a):
        text = self.problem_in.text.strip()
        try:
            self.session = ms.Session(text)
        except ms.NotSupported as e:
            self._say(str(e), BAD)
            return
        except ms.MathError as e:
            self._say(f"I can't read that as an equation or expression: {e} "
                      "(You don't need * for multiplication: 2x and 3(x+1) are fine.)", BAD)
            return
        self._hint_level = 0
        self.log.clear_widgets()
        self.step_in.text = ""
        kind = "equation" if self.session.first.kind == "equation" else "expression"
        self._add_line(f"[b]{self.session.first.text}[/b]")
        n = self.session.n_steps
        extra = (f"about {n} step" + ("" if n == 1 else "s")) if n else \
            "I'll check your steps, but can't solve this kind yet"
        self.info.text = (f"[color={NOTE}]{kind.capitalize()} - "
                          f"{self.session.level.lower()} ({extra}). "
                          f"Write your first step below.[/color]")
        self._say("", NOTE)
        self._enable(True)
        self._active = self.step_in
        Clock.schedule_once(lambda dt: setattr(self.step_in, "focus", True), 0.1)

    def check(self, *a):
        if not self.session:
            return
        text = self.step_in.text.strip()
        if not text:
            return
        r = self.session.submit(text)
        if r.kind == "ok":
            self._hint_level = 0
            self._add_line(f"[color={GOOD}]OK[/color]   {r.text}   "
                           f"[color={NOTE}]{r.rule}[/color]")
            self.step_in.text = ""
            if r.done:
                self._finish()
            else:
                self._say("Good. Keep going.", GOOD)
        elif r.kind == "wrong":
            self._add_line(f"[color={BAD}]X[/color]    {text}", BAD)
            self._say(r.message + "  Try again from the last good line.", BAD)
        else:
            self._say(r.message, NOTE)
        Clock.schedule_once(lambda dt: setattr(self.step_in, "focus", True), 0.05)

    def _finish(self):
        out = self.session.status()
        self._say(f"Done - {out}. {self.session.summary()}", GOOD)
        self.step_in.disabled = True
        self.hint_btn.disabled = True

    def hint(self, *a):
        if not self.session:
            return
        self._hint_level = min(self._hint_level + 1, 3)
        h = self.session.hint(self._hint_level)
        label = ("Hint", "Hint", "Next action", "Next line")[self._hint_level]
        self._say(f"{label}: {h}" + ("" if self._hint_level == 3
                                      else "  (press Hint again for more)"), NOTE)

    def show_solution(self, *a):
        if not self.session:
            return
        steps = self.session.solution_from_here()
        if not steps:
            self._say("I can't solve this kind of problem yet, but "
                      "I'll still check every line you write.", NOTE)
            return
        for text, why in steps:
            self._add_line(f"[color={NOTE}]>[/color]   {text}   "
                           f"[color={NOTE}]{why}[/color]")
        self._say("That was the solution. " + self.session.summary(), NOTE)
        self.step_in.disabled = True
        self.hint_btn.disabled = True
