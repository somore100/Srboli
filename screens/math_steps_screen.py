# screens/math_steps_screen.py - Math Steps: type an equation (or an
# expression), then solve it one line at a time. Every line is checked by
# core/math_steps_core.py: the first wrong line is flagged and explained, hints
# come in three levels, and "Show solution" is there when you want it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import math_steps_core as ms
from core import theme
from core.keyboard_inset import KeyboardLift
from screens.scaffold import ToolScreen

GOOD, BAD, NOTE = "7fdc94", "ff8a80", "9fb0c8"
KEYS = ("x", "^", "/", "(", ")", "=", "+", "-", "\u00b1", "sqrt", "i", "or")


class MathStepsScreen(ToolScreen):
    title = "Math Steps"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.session = None
        self._hint_level = 0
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
        self.level = Spinner(text="Complexity 3",
                             values=[f"Complexity {n}" for n in ms.COMPLEXITY_LEVELS],
                             font_size=sp(12), size_hint_x=0.4)
        new_ex = Button(text="Give me an example to solve", font_size=sp(12))
        new_ex.bind(on_release=lambda *a: self.practice())
        self.complex_btn = Button(text="Real only", font_size=sp(11), size_hint_x=0.32)
        self.complex_btn.bind(on_release=lambda *a: self.set_complex(not self.complex))
        self.complex = False                   # answers like x = -1 ± 2i
        prac.add_widget(self.level)
        prac.add_widget(new_ex)
        prac.add_widget(self.complex_btn)
        root.add_widget(prac)
        self._prac = prac

        # one row where they fit, two on a phone: a key narrower than its own corners
        # is drawn with bumps
        keys = GridLayout(cols=len(KEYS), size_hint_y=None, height=dp(40), spacing=dp(4))

        def fit(w, width):
            narrow = width < dp(44) * len(KEYS)
            w.cols = len(KEYS) // 2 if narrow else len(KEYS)
            w.height = dp(84 if narrow else 40)
        keys.bind(width=fit)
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

        self._side = self._build_side()
        root.add_widget(self._side)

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
        self.solve_btn = Button(text="Solution", font_size=sp(12))
        self.solve_btn.bind(on_release=lambda *a: self.show_solution())
        self.side_btn = Button(text="Side work", font_size=sp(12))
        self.side_btn.bind(on_release=lambda *a: self.side_work())
        self.auto_btn = Button(text="Auto-calc", font_size=sp(12))
        self.auto_btn.bind(on_release=lambda *a: self.auto_calc())
        for b in (self.hint_btn, self.side_btn, self.auto_btn, self.solve_btn):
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
        for w in (self.step_in, self.hint_btn, self.auto_btn, self.solve_btn):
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
    def _build_side(self):
        """The notes panel sits inside the screen (not over it), so your steps stay visible.
        The symbol keys above type into it while it has focus."""
        panel = BoxLayout(orientation="vertical", size_hint_y=None, height=0, opacity=0,
                          disabled=True, spacing=dp(4))
        self.side_notes = self._input("Side equations, e.g.  3x = 12  ->  x = 4")
        self.side_notes.multiline = True
        panel.add_widget(self.side_notes)
        row = BoxLayout(size_hint_y=None, height=dp(36), spacing=theme.PAD["s"])
        for text, cb in (("Use as step", self.use_side_line),
                         ("Calculate", self.calculate_line),
                         ("Clear", lambda *a: setattr(self.side_notes, "text", "")),
                         ("Close", lambda *a: self.side_work(False))):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=cb)
            row.add_widget(b)
        panel.add_widget(row)
        self._lift.watch(self.side_notes)
        return panel

    def side_work(self, show=None):
        """Show or hide the notes panel (it keeps its text while hidden)."""
        panel = self._side
        on = (panel.height == 0) if not isinstance(show, bool) else show
        if on:
            panel.height, panel.opacity, panel.disabled = dp(150), 1, False
            Clock.schedule_once(lambda dt: setattr(self.side_notes, "focus", True), 0.1)
        else:
            self.side_notes.focus = False
            panel.height, panel.opacity, panel.disabled = 0, 0, True
            self._active = self.step_in if not self.step_in.disabled else self.problem_in

    @staticmethod
    def current_line(ti):
        """The notes line the cursor is on (the last non-empty line if the cursor is on a blank one)."""
        lines = ti.text.split("\n")
        row = min(ti.cursor_row, len(lines) - 1)
        line = lines[row].strip()
        if not line:
            line = next((l.strip() for l in reversed(lines) if l.strip()), "")
        return line

    def calculate_line(self, *a):
        """The calculator: work out the number-only line the cursor is on in the notes and
        write the answer under it. Counted, and shown in the summary."""
        line = self.current_line(self.side_notes).rstrip(" =")
        if not line:
            self._say("Type a calculation in the notes first, e.g.  12*7+3", NOTE)
            return
        try:
            answer = ms.calc(line)
        except ms.MathError as e:
            self._say(f"Calculator: {e}", BAD)
            return
        text = self.side_notes.text.rstrip("\n")
        self.side_notes.text = f"{text}\n= {answer}"
        if self.session:
            self.session.calc_uses += 1
        self._say(f"{line} = {answer}", NOTE)

    def auto_calc(self, *a):
        """Auto-calculate: work out the number-only parts of the step you typed."""
        if not self.session:
            return
        text = self.step_in.text.strip()
        if not text:
            self._say("Type your step first, then Auto-calc works out the numbers in it.", NOTE)
            return
        try:
            new = ms.fold_numbers(text)
        except ms.MathError as e:
            self._say(f"Auto-calc: {e}", BAD)
            return
        if new is None:
            self._say("There is nothing to calculate in that step.", NOTE)
            return
        self.step_in.text = new
        self.session.auto_uses += 1
        self._say(f"Calculated: {new}  (press Check)", NOTE)

    def use_side_line(self, *a):
        line = self.current_line(self.side_notes)
        if not line:
            return
        self.step_in.text = line
        self.side_work(False)
        if not self.step_in.disabled:
            Clock.schedule_once(lambda dt: setattr(self.step_in, "focus", True), 0.1)

    # ── actions ───────────────────────────────────────────────────────────
    def set_complex(self, on):
        """Complex answers: hints and the solution give x = a ± bi where real-only
        says 'no real solutions'. Both answers are always accepted when you write them."""
        self.complex = bool(on)
        self.complex_btn.text = "Complex (i)" if on else "Real only"
        self.complex_btn.background_color = theme.ACCENT if on else theme.SURFACE2
        if self.session:
            self.session.complex = self.complex
        self._say("Complex numbers: answers may use i (the square root of -1), e.g. x = -1 ± 2i."
                  if on else "Real numbers (the ordinary ones): if an equation would need the square "
                  "root of a negative number, the answer is 'no real solutions'.", NOTE)

    def practice(self, *a):
        """A made-up problem at the chosen level: you solve it line by line."""
        self.problem_in.text = ms.generate(self.level.text)
        self.start()

    def start(self, *a):
        text = self.problem_in.text.strip()
        try:
            self.session = ms.Session(text, complex_answers=self.complex)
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
        if self.session.score is None or not n:
            how = "I'll check your steps, but can't solve this kind yet"
        else:
            how = ", ".join(self.session.reasons)
        score = f"complexity {self.session.score}/10" if self.session.score else "complexity unknown"
        self.info.text = (f"[color={NOTE}]{kind.capitalize()} - {score} ({how}). "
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
        kinds = ms.describe_solutions(self.session.current)
        if kinds:
            self._add_line(f"[color={NOTE}]{kinds}[/color]")
        self.step_in.disabled = True
        self.hint_btn.disabled = True
        self.auto_btn.disabled = True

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
        self.auto_btn.disabled = True
