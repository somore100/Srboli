# screens/learn_screen.py - Learn: import an AI-written course (JSON) and
# study it Duolingo-style. Engine lives in core/learn_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import re

import threading
from urllib.parse import urlparse
from core.tickbox import TickBox
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.layout import Layout
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.screenmanager import Screen
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup as esc

from core import demo_course
from core import demo_map
from core import learn_core as L
from core import speech_core
from core import voice_prefs
from app_data import get_data_dir
from core.keyboard_inset import KeyboardLift, PopupLift
from screens.learn_map import KnowledgeMap
from screens.learn_path import Connectors, PathRow

BG_BTN = (0.17, 0.18, 0.21, 1)
GOOD = (0.25, 0.65, 0.35, 1)
BAD = (0.80, 0.30, 0.30, 1)
ACCENT = (0.25, 0.45, 0.80, 1)
PICKED = (0.30, 0.40, 0.65, 1)
GOLD = (0.85, 0.65, 0.15, 1)
LOCKED = (0.20, 0.21, 0.24, 1)


def _wrap_label(text, font_size=15, **kw):
    """Label that wraps to its width and grows tall enough for its text.
    font_size is in sp (callers used to pass plain numbers, which came out tiny on phones)."""
    lb = Label(text=text, font_size=sp(font_size), halign="left", valign="top",
               size_hint_y=None, markup=kw.pop("markup", False), **kw)
    lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    lb.bind(texture_size=lambda w, ts: setattr(w, "height", ts[1] + dp(6)))
    return lb


# a colour per kind of question (the small chip above it)
TYPE_CHIP = {"choice": ("One answer", (0.30, 0.50, 0.85, 1)),
             "multi": ("Pick all that apply", (0.55, 0.40, 0.80, 1)),
             "tf": ("True or false", (0.20, 0.60, 0.60, 1)),
             "type": ("Type it", (0.75, 0.50, 0.20, 1)),
             "order": ("Build it", (0.35, 0.60, 0.30, 1)),
             "match": ("Match the pairs", (0.75, 0.35, 0.50, 1))}


def _tinted(widget, rgba_fn, radius=8):
    """Paint a rounded panel behind `widget`; rgba_fn() gives its colour (alpha 0 = none)."""
    from kivy.graphics import Color, RoundedRectangle
    with widget.canvas.before:
        c = Color(0, 0, 0, 0)
        r = RoundedRectangle(radius=[dp(radius)])

    def upd(*a):
        c.rgba = rgba_fn()
        r.pos, r.size = widget.pos, widget.size
    widget.bind(pos=upd, size=upd)
    return upd


def _feedback_label():
    """The answer feedback: its text colour also tints a soft panel behind it
    (green when right, red when wrong, amber for hints)."""
    lb = _wrap_label("", 15, padding=(dp(10), dp(8)))
    upd = _tinted(lb, lambda: (lb.color[0], lb.color[1], lb.color[2], 0.14 if lb.text else 0))
    lb.bind(text=upd, color=upd)
    return lb


class ProgressStrip(Widget):
    """A thin rounded progress bar: done part in green, the rest dark."""

    def __init__(self, value=0, max=1, **kw):
        super().__init__(**kw)
        from kivy.graphics import Color, RoundedRectangle
        self.value, self.max = value, max
        with self.canvas:
            Color(0.22, 0.23, 0.27, 1)
            self._bg = RoundedRectangle(radius=[dp(5)])
            Color(*GOOD)
            self._fg = RoundedRectangle(radius=[dp(5)])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        h = dp(10)
        y = self.center_y - h / 2
        self._bg.pos, self._bg.size = (self.x, y), (self.width, h)
        frac = 0 if not self.max else min(1.0, self.value / float(self.max))
        self._fg.pos, self._fg.size = (self.x, y), (max(h if frac else 0, self.width * frac), h)


class FlowLayout(Layout):
    """Children laid out left to right and wrapped onto new rows, like words in a paragraph.
    Its height grows to fit the rows (children keep their own size)."""

    def __init__(self, spacing=None, min_rows=1, **kw):
        super().__init__(size_hint_y=None, **kw)
        self.gap = dp(8) if spacing is None else spacing
        self.min_rows = min_rows
        for p in ("pos", "size", "children"):
            self.bind(**{p: self._trigger})

    def _trigger(self, *a):
        self.do_layout()

    def add_widget(self, w, *a, **kw):
        super().add_widget(w, *a, **kw)
        w.bind(size=self._trigger)

    def remove_widget(self, w):
        w.unbind(size=self._trigger)
        super().remove_widget(w)

    def do_layout(self, *a):
        kids = list(reversed(self.children))                  # in the order they were added
        rows, x, row_h, total_h, row = [], 0, 0, 0, []
        width = max(self.width, 1)
        for c in kids:
            if row and x + c.width > width:
                rows.append((row, row_h))
                row, x, row_h = [], 0, 0
            row.append((c, x))
            x += c.width + self.gap
            row_h = max(row_h, c.height)
        if row:
            rows.append((row, row_h))
        unit = max([h for _r, h in rows] or [dp(44)])
        total_h = sum(h for _r, h in rows) + self.gap * max(len(rows) - 1, 0)
        total_h = max(total_h, self.min_rows * unit + self.gap * (self.min_rows - 1))
        if abs(self.height - total_h) > 0.5:
            self.height = total_h                             # re-lays out once, with the new height
            return
        y = self.top
        for items, h in rows:
            y -= h
            for c, cx in items:
                c.pos = (self.x + cx, y)
            y -= self.gap


def _word_btn(text, cb):
    b = Button(text=text, size_hint=(None, None), height=dp(44), font_size=sp(16),
               background_normal="", background_color=BG_BTN)
    b.bind(texture_size=lambda w, ts: setattr(w, "width", max(ts[0] + dp(28), dp(48))))
    b.bind(on_release=lambda *a: cb())
    return b


def _collapsible_text(text, font_size=13, limit=90, **kw):
    """A label that shows only the start of a long text; tap it to read all, tap again to fold.
    It keeps the top of a screen short on a phone."""
    full = text.strip()
    short = full if len(full) <= limit else full[:limit].rsplit(" ", 1)[0] + " ...  (tap for more)"
    lb = _wrap_label(short, font_size, **kw)
    if short != full:
        state = {"open": False}

        def flip(w, touch):
            if w.collide_point(*touch.pos):
                state["open"] = not state["open"]
                w.text = full if state["open"] else short
                return True
            return False
        lb.bind(on_touch_down=flip)
    return lb


def _choice_btn(text, cb, min_h=48, color=None):
    """An answer button whose text wraps and whose height fits it (long options were cut off)."""
    b = Button(text=text, size_hint_y=None, height=dp(min_h), font_size=sp(15),
               halign="center", valign="middle")
    if color:
        b.background_normal = ""
        b.background_color = color
    pad = dp(24)
    b.bind(width=lambda w, v: setattr(w, "text_size", (max(v - pad, 10), None)))
    b.bind(texture_size=lambda w, ts: setattr(w, "height", max(dp(min_h), ts[1] + pad)))
    b.bind(on_release=lambda *a: cb())
    return b


PATH_W = dp(560)        # the winding path is never wider than this


def _mode_spinner(*inputs, labels=None, first="course"):
    """The course-mode picker. Pass the popup's TextInputs: with the keyboard up, the
    tap that opens the dropdown also closes it (window resize), so the choice could not
    be picked - take focus off the inputs first (same fix as Script Mode)."""
    labels = labels or L.MODE_LABELS
    sp_ = Spinner(text=labels[first], values=list(labels.values()),
                  size_hint_y=None, height=dp(40))

    def defocus(w, touch):
        if w.collide_point(*touch.pos):
            for ti in inputs:
                ti.focus = False
        return False

    sp_.bind(on_touch_down=defocus)
    return sp_


def _mode_of(sp_):
    return next((k for k, v in L.MODE_LABELS.items() if v == sp_.text), "course")


def _depth_spinner(*inputs):
    return _mode_spinner(*inputs, labels=L.DEPTH_LABELS, first="normal")


def _depth_of(sp_):
    return next((k for k, v in L.DEPTH_LABELS.items() if v == sp_.text), "normal")


def _btn(text, cb, h=44, color=None, **kw):
    b = Button(text=text, size_hint_y=None, height=dp(h), **kw)
    if color:
        b.background_normal = ""
        b.background_color = color
    if b.size_hint_x is not None:          # long course names: wrap, and grow to fit
        pad = dp(20)
        b.halign, b.valign = "center", "middle"
        b.bind(width=lambda w, v: setattr(w, "text_size", (max(v - pad, 10), None)))
        b.bind(texture_size=lambda w, ts: setattr(w, "height", max(dp(h), ts[1] + pad)))
    b.bind(on_release=lambda *a: cb())
    return b


def spoken(parts):
    """Lesson text as a voice should get it: no markup or bullet signs, and a
    pause after every part."""
    out = []
    for part in parts:
        text = re.sub(r"\[/?(b|i|u|color)[^\]]*\]", "", part or "")
        for line in text.replace("&bl;", "[").replace("&br;", "]").replace("&amp;", "&").split("\n"):
            line = re.sub(r"^\s*[-*•]\s+", "", line.replace("**", "").replace("`", "")).strip()
            if line:
                out.append(line if line[-1] in ".!?:;" else line + ".")
    return " ".join(out)


class LearnScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._root = BoxLayout(orientation="vertical", padding=dp(10),
                               spacing=dp(8))
        self.add_widget(self._root)
        self._lift = KeyboardLift(self._root)      # keyboard must not cover answer boxes
        self._plan = None
        self._les = None
        self._locked = False
        self._picked = set()
        self._opt_btns = []
        self._input = None
        self._stash = None          # the lesson page, kept while looking back
        self._peek = None           # which earlier step is on screen
        self._step_shown = None     # the top bar of the lesson step
        self._reader = speech_core.Speaker()
        self._voice_name = None     # the voice the reader is set to
        self._read_btn = None       # "Stop" while something is being read

    def on_pre_enter(self, *a):
        self._show_home()

    # ---- helpers ---------------------------------------------------------
    def _clear(self):
        self._stop_reading()        # the page being read is going away
        self._root.clear_widgets()

    def on_leave(self, *a):
        self._stop_reading()

    # ---- read aloud --------------------------------------------------------
    def _reader_button(self, words, **kw):
        """A "Read" button for the text `words()` returns when it is pressed."""
        b = _btn("Read", lambda: self._read(b, words), **kw)
        return b

    def _read(self, button, words):
        if button is self._read_btn:
            return self._stop_reading()
        self._stop_reading()
        try:
            name = voice_prefs.saved(get_data_dir())
            if name != self._voice_name:
                self._reader.set_engine(voice_prefs.factory(get_data_dir(), name))
                self._voice_name = name

            def done(error):
                Clock.schedule_once(lambda dt: self._read_done(button, error))

            self._reader.speak(spoken(words()), on_done=done)
        except Exception as e:
            self._toast(str(e))
            return
        self._read_btn, button.text = button, "Stop"

    def _read_done(self, button, error):
        if button is self._read_btn:
            self._read_btn, button.text = None, "Read"
            if error:
                self._toast(error)

    def _stop_reading(self):
        if self._read_btn is not None:
            self._reader.stop()
            self._read_btn.text, self._read_btn = "Read", None

    def _step_words(self, item):
        """What the lesson step says: and, once answered, the verdict."""
        if item["type"] == "info":
            return [item["text"]]
        words = [item["q"]] + list(item.get("options", []))
        if getattr(self, "_locked", False):
            words.append(self._feedback.text)
        return words

    # ---- looking back ------------------------------------------------------
    # The page being worked on is set aside as it is (picked options, feedback,
    # typed text) and put back afterwards, so looking back can't re-answer it.
    def _set_aside(self):
        if self._stash is None:
            if self._input is not None:
                self._input.focus = False
            self._stash = (list(reversed(self._root.children)), getattr(self, "_sv", None))
        self._clear()

    def _put_back(self):
        if self._stash is None:
            return
        widgets, sv = self._stash
        self._stash, self._peek = None, None
        self._clear()
        for w in widgets:
            self._root.add_widget(w)
        self._sv = sv

    def _look_back(self, i):
        """Show an earlier step of this lesson, read only, with its answer."""
        s = self._les
        if not s or i < 0:
            return
        if i >= s["pos"]:
            return self._put_back()
        self._set_aside()
        self._peek = i
        item = s["steps"][i]
        self._root.add_widget(_wrap_label(
            f"[b]Looking back[/b]   {i + 1} / {len(s['steps'])}", 14, markup=True,
            color=(0.95, 0.80, 0.40, 1)))
        col = self._scroll()
        if item["type"] == "info":
            col.add_widget(_wrap_label(item["text"], 16, padding=(dp(12), dp(10))))
            self._add_diagram(col, item)
            self._add_interactive(col, item)
        else:
            col.add_widget(_wrap_label(item["q"], 17))
            self._add_diagram(col, item)
            col.add_widget(_wrap_label("Answer: " + L.answer_text(item), 15,
                                       color=(0.5, 0.95, 0.55, 1)))
            if item.get("explain"):
                col.add_widget(_wrap_label(item["explain"], 14))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        said = ([item["text"]] if item["type"] == "info" else
                [item["q"], "Answer: " + L.answer_text(item), item.get("explain", "")])
        earlier = _btn("< Earlier", lambda: self._look_back(i - 1))
        earlier.disabled = i == 0
        row.add_widget(earlier)
        row.add_widget(self._reader_button(lambda: said))
        row.add_widget(_btn("Later >", lambda: self._look_back(i + 1)))
        self._root.add_widget(row)
        self._root.add_widget(_btn("Back to where I was", self._put_back, h=50,
                                   color=ACCENT))

    def _in_lesson(self):
        """True while a lesson step (or a look back at one) is on screen."""
        s = self._les
        return bool(s and s["pos"] < len(s["steps"]) and self._step_shown is not None
                    and (self._stash is not None or self._step_shown.parent is self._root))

    def _swipe(self, dx, dy):
        """Finger right-to-left: the earlier step. Left-to-right: forward again."""
        if abs(dx) < dp(90) or abs(dy) > abs(dx) / 2 or not self._in_lesson():
            return
        at = self._les["pos"] if self._peek is None else self._peek
        if dx < 0 and at > 0:
            self._look_back(at - 1)
        elif dx > 0 and self._peek is not None:
            self._look_back(at + 1)

    def on_touch_down(self, touch):
        sv = getattr(self, "_sv", None)
        if (sv is not None and sv.parent is self._root and not getattr(touch, "is_mouse_scrolling", False)
                and sv.collide_point(*sv.parent.to_widget(*touch.pos))
                and not self._on_control(sv, touch.pos)):
            touch.ud["learn_swipe"] = touch.pos
        return super().on_touch_down(touch)

    def _on_control(self, root, pos):
        """Is `pos` on something that is itself dragged sideways?"""
        return any(isinstance(w, (Slider, TextInput)) and w.collide_point(*w.to_widget(*pos))
                   for w in root.walk(restrict=True))

    def on_touch_up(self, touch):
        start = touch.ud.pop("learn_swipe", None)
        handled = super().on_touch_up(touch)
        if start is not None:
            dx, dy = touch.x - start[0], touch.y - start[1]
            Clock.schedule_once(lambda dt: self._swipe(dx, dy), 0)
        return handled

    def _scroll(self):
        """Scrollable vertical column; returns the column to add into."""
        sv = ScrollView(do_scroll_x=False)
        col = BoxLayout(orientation="vertical", size_hint_y=None,
                        spacing=dp(8), padding=(0, 0, 0, dp(8)))
        col.bind(minimum_height=col.setter("height"))

        def top_if_short(*a):
            # content shorter than the view used to sit at the BOTTOM of the screen
            if col.height <= sv.height:
                sv.scroll_y = 1
        col.bind(height=top_if_short)
        sv.bind(height=top_if_short, scroll_y=top_if_short)
        sv.add_widget(col)
        self._root.add_widget(sv)
        self._sv = sv
        return col

    def _back_row(self, text, cb):
        self._root.add_widget(_btn(text, cb))

    def _toast(self, msg, title="Learn"):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(_wrap_label(msg, 14))
        ok = _btn("OK", lambda: p.dismiss())
        box.add_widget(ok)
        p = Popup(title=title, content=box, size_hint=(0.9, 0.5))
        p.open()

    # ---- home ------------------------------------------------------------
    def _show_home(self):
        self._clear()
        self._les = None
        st = L.load_progress()
        self._root.add_widget(Label(
            text="[b]Learn[/b]", markup=True, size_hint_y=None,
            height=dp(34), font_size=sp(20)))
        self._root.add_widget(Label(
            text=f"XP {st['xp']}    Streak {L.current_streak(st)} day(s)",
            size_hint_y=None, height=dp(22), font_size=sp(14),
            color=(0.8, 0.8, 0.6, 1)))
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        row.add_widget(_btn("Import course", self._import_popup,
                            color=ACCENT))
        row.add_widget(_btn("Get AI prompt", self._prompt_popup))
        self._root.add_widget(row)
        from screens import ai_ui
        if ai_ui.is_on("learn"):
            self._root.add_widget(_btn("Write a course with AI...", self._ai_course,
                                       color=ACCENT))

        plans = L.list_plans()
        last = L.latest_resume(st, plans)
        if last:
            plan_, run_ = last
            self._root.add_widget(_btn(
                f"Resume: {plan_['title']}\n{L.resume_label(run_)}",
                lambda: (setattr(self, "_plan", plan_), self._resume_run(run_)),
                h=56, color=GOOD, halign="center"))
        col = self._scroll()
        if not plans:
            col.add_widget(_wrap_label(
                "No courses yet.\n\n1. Tap [Get AI prompt], enter a topic, "
                "copy the prompt.\n2. Paste it into any AI chat.\n3. Copy "
                "the JSON it answers with, tap [Import course] and paste it.",
                14, color=(0.75, 0.75, 0.75, 1)))
        self._course_path(col, st, L.ordered_plans(st, plans))
        if not any(p["title"] == demo_course.TITLE for p in plans):
            col.add_widget(_btn("Add demo course (try every feature)", self._add_demo,
                                h=48, color=BG_BTN, halign="center"))
        if not any(p["title"] == demo_map.TITLE for p in plans):
            col.add_widget(_btn("Add demo knowledge map", lambda: self._add_demo(demo_map),
                                h=48, color=BG_BTN, halign="center"))
        self._back_row("< Back", self._leave)

    def _add_demo(self, demo=demo_course):
        plan, _warns = L.parse_plan(json.dumps(demo.COURSE))
        L.save_plan(plan)
        self._show_home()

    def _leave(self):
        self.manager.current = "dashboard"

    def _ai_course(self, notes=""):
        """Ask the AI in Settings for a course; it is imported like a pasted one.
        notes: text sent from another tool, to build the course from."""
        from screens import ai_ui
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        topic = TextInput(hint_text="What do you want to learn?", multiline=bool(notes),
                          size_hint_y=None, height=dp(90 if notes else 40),
                          text=f"A course from these notes:\n{notes}" if notes else "")
        level = TextInput(text="beginner", multiline=False, size_hint_y=None,
                          height=dp(40))
        box.add_widget(topic)
        box.add_widget(level)
        mode_sp = _mode_spinner(topic, level)
        box.add_widget(mode_sp)
        depth_sp = _depth_spinner(topic, level)
        box.add_widget(depth_sp)
        from core import ai_core
        used = ai_core.for_tool("learn")
        local = used["provider"] != "anthropic" and ai_core.is_home_address(
            urlparse(used["urls"].get(used["provider"], "")).hostname)
        staged = TickBox("Write lesson by lesson (more complete, shows progress)",
                         active=local, size_hint_x=1, size_hint_y=None, height=dp(40))
        box.add_widget(staged)
        box.add_widget(_wrap_label(
            "A whole course is a lot to write: a local model can take several "
            "minutes, and small ones often get it wrong. Your topic is sent to "
            "the AI you set up in Settings.", 12, color=(0.7, 0.7, 0.7, 1)))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        go = _btn("Write it", lambda: start(), color=ACCENT)
        row.add_widget(go)
        row.add_widget(_btn("Cancel", lambda: p.dismiss()))
        box.add_widget(row)
        p = Popup(title="Course from AI", content=box, size_hint=(0.92, 0.82 if notes else 0.7))
        PopupLift(p, topic, level)

        def start():
            t, lv = topic.text.strip(), level.text.strip() or "beginner"
            if not t:
                return
            p.dismiss()

            def done(res, err):
                if err:
                    return ai_ui.show_error(err)
                plan, warns = res
                L.save_plan(plan)
                self._show_home()
                if warns:
                    self._toast("Made, but some parts were skipped:\n"
                                + "\n".join(warns[:8]))

            md, dp_ = _mode_of(mode_sp), _depth_of(depth_sp)
            if staged.active and md != "lesson":
                return self._write_staged(t, lv, md, dp_, done)
            ai_ui.work(lambda: L.ai_course(t, lv, mode=md, depth=dp_), done,
                       title="Writing the course...")

        p.open()

    def _write_staged(self, topic, level, mode, depth, done):
        """A course, one lesson at a time, behind a popup that says how far it is."""
        stop = threading.Event()
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        said = _wrap_label("Planning the course...", 14)
        box.add_widget(said)
        box.add_widget(Widget())
        halt = _btn("Stop and keep what is written", lambda: halted())
        box.add_widget(halt)
        pop = Popup(title="Writing the course", content=box, size_hint=(0.85, 0.45),
                    auto_dismiss=False)

        def halted():
            stop.set()
            halt.disabled = True
            said.text = "Stopping after this lesson..."

        def progress(n, total, title):
            text = f"Lesson {n} of {total}: {title}" if total else title + "..."
            Clock.schedule_once(lambda dt: stop.is_set() or setattr(said, "text", text))

        def finish(res, err):
            pop.dismiss()
            done(res, err)

        def run():
            res = err = None
            try:
                res = L.ai_course_staged(topic, level, mode=mode, depth=depth,
                                         progress=progress, cancelled=stop.is_set)
            except Exception as e:
                err = str(e) or "That did not work."
            Clock.schedule_once(lambda dt: finish(res, err))

        pop.open()
        self.writer = threading.Thread(target=run, daemon=True)
        self.writer.start()
        return pop, halted

    # ---- import / prompt popups ------------------------------------------
    def _import_popup(self):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        box.add_widget(Label(
            text="Paste the course JSON the AI gave you:",
            size_hint_y=None, height=dp(24), font_size=sp(13)))
        ti = TextInput(hint_text="{ ... }", multiline=True)
        box.add_widget(ti)
        msg = _wrap_label("", 13, color=(1, 0.6, 0.5, 1))
        box.add_widget(msg)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        err = {"text": ""}

        def copy_error():
            try:
                Clipboard.copy(err["text"])
                msg.text = err["text"] + "\n(copied - paste it to the AI and ask it to fix the JSON)"
            except Exception:
                pass

        def paste():
            try:
                ti.text = Clipboard.paste() or ""
            except Exception:
                msg.text = "Could not read the clipboard - paste by hand."

        def do_import():
            try:
                plan, warns = L.parse_plan(ti.text)
            except ValueError as e:
                msg.color = (1, 0.6, 0.5, 1)
                err["text"] = "The course JSON has an error. " + str(e)
                msg.text = str(e)
                copy_btn.disabled = False
                return
            L.save_plan(plan)
            p.dismiss()
            self._show_home()
            if warns:
                self._toast("Imported, but some parts were skipped:\n"
                            + "\n".join(warns[:8]))

        row.add_widget(_btn("Paste", paste))
        copy_btn = _btn("Copy error", copy_error)
        copy_btn.disabled = True
        row.add_widget(copy_btn)
        row.add_widget(_btn("Import", do_import, color=ACCENT))
        row.add_widget(_btn("Cancel", lambda: p.dismiss()))
        box.add_widget(row)
        p = Popup(title="Import course", content=box, size_hint=(0.95, 0.85))
        PopupLift(p, ti)
        p.open()

    def _prompt_popup(self):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        topic = TextInput(hint_text="Topic, e.g. Python for beginners",
                          multiline=False, size_hint_y=None, height=dp(40))
        level = TextInput(text="beginner", multiline=False,
                          size_hint_y=None, height=dp(40))
        box.add_widget(topic)
        box.add_widget(level)
        mode_sp = _mode_spinner(topic, level)
        box.add_widget(mode_sp)
        depth_sp = _depth_spinner(topic, level)
        box.add_widget(depth_sp)
        # read-only TextInput: stays put, drag selects text, scrolls inside
        out = TextInput(text="", readonly=True, font_size=sp(12),
                        background_color=(0.12, 0.12, 0.14, 1),
                        foreground_color=(0.85, 0.85, 0.85, 1))
        box.add_widget(out)

        def refresh(*a):
            text = L.build_prompt(topic.text, level.text, _mode_of(mode_sp), _depth_of(depth_sp))
            if out.text != text:                # re-laying out the long box is the slow part
                out.text = text

        def refresh_soon(*a):
            # Rebuilding the prompt box on every keystroke made typing lag on phones;
            # wait until the typing pauses.
            Clock.unschedule(refresh)
            Clock.schedule_once(refresh, 0.5)

        topic.bind(text=refresh_soon)
        level.bind(text=refresh_soon)
        mode_sp.bind(text=refresh_soon)
        depth_sp.bind(text=refresh_soon)
        refresh()
        self._prompt_refresh = refresh

        def copy():
            try:
                Clock.unschedule(refresh)
                Clipboard.copy(L.build_prompt(topic.text, level.text, _mode_of(mode_sp),
                                              _depth_of(depth_sp)))
                msg.text = "Copied. Paste it into your AI chat."
            except Exception:
                msg.text = "Could not copy - select the text by hand."

        msg = Label(text="", size_hint_y=None, height=dp(20), font_size=sp(12),
                    color=(0.6, 0.9, 0.6, 1))
        box.add_widget(msg)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        row.add_widget(_btn("Copy prompt", copy, color=ACCENT))
        row.add_widget(_btn("Close", lambda: p.dismiss()))
        box.add_widget(row)
        p = Popup(title="Prompt for the AI", content=box,
                  size_hint=(0.95, 0.9))
        p.bind(on_dismiss=lambda *a: Clock.unschedule(refresh))
        self._prompt = (p, topic, level, out)
        p.open()

    # ---- course view -----------------------------------------------------
    def _course_path(self, col, st, plans):
        """The courses joined one to the next; "^" moves one earlier on the path."""
        lines = self._lines = Connectors(col)
        previous, before_done, next_shown = None, False, False
        for i, p in enumerate(plans):
            done, total = L.plan_counts(st, p)
            finished = bool(total) and done == total
            here = not finished and not next_shown          # the first one still open
            next_shown = next_shown or here
            open_it = lambda p=p: self._show_plan(p)
            row = BoxLayout(size_hint_y=None, height=dp(78), spacing=dp(8))
            holder = AnchorLayout(size_hint_x=None, width=dp(44))
            badge = _btn(str(i + 1), open_it, h=44, size_hint_x=None, width=dp(44),
                         color=GOOD if finished else ACCENT if here else LOCKED)
            holder.add_widget(badge)
            row.add_widget(holder)
            row.add_widget(_btn(
                f"{p['title']}\n{done}/{total} lessons"
                + (f"  -  {p['level'] if len(p['level']) <= 40 else p['level'][:37] + '...'}"
                   if p["level"] else ""),
                open_it, h=78, color=BG_BTN, halign="center"))
            if len(plans) > 1:
                up = _btn("^", lambda p=p: self._move_course(plans, p["id"]), h=78,
                          color=BG_BTN, size_hint_x=None, width=dp(36))
                up.disabled, up.opacity = i == 0, 1 if i else 0
                row.add_widget(up)
            col.add_widget(row)
            if previous is not None:
                lines.add(previous, badge, before_done)
            previous, before_done = badge, finished

    def _move_course(self, plans, pid):
        st = L.load_progress()
        L.move_course_up(st, plans, pid)
        L.save_progress(st)
        self._show_home()

    def _show_plan(self, plan):
        self._plan = plan
        self._clear()
        st = L.load_progress()
        done, total = L.plan_counts(st, plan)
        self._root.add_widget(_wrap_label(f"[b]{plan['title']}[/b]", 18,
                                          markup=True))
        if plan["description"]:
            self._root.add_widget(_collapsible_text(plan["description"], 13,
                                                    color=(0.75, 0.75, 0.75, 1)))
        general = plan.get("mode") == "general"
        graded = L.is_graded(st, plan["id"])
        self._root.add_widget(_wrap_label(
            L.MODE_LABELS.get(plan.get("mode"), "") + ("  -  points on" if graded else "  -  points off"),
            12, color=(0.65, 0.7, 0.8, 1)))
        bar = ProgressBar(max=max(total, 1), value=done, size_hint_y=None,
                          height=dp(10))
        self._root.add_widget(bar)
        nxt = L.next_lesson(st, plan)
        run = L.get_resume(st, plan["id"])
        if run:
            self._root.add_widget(_btn("Resume: " + L.resume_label(run),
                                       lambda: self._resume_run(run), h=50, color=ACCENT))
        if general:
            self._root.add_widget(_btn(
                "Mixed practice (10 random questions)", self._start_mixed, h=50, color=GOOD))
        elif nxt:
            self._root.add_widget(_btn(
                "Continue: " + plan["units"][nxt[0]]["lessons"][nxt[1]]["title"],
                lambda: self._start_lesson(*nxt), h=50, color=GOOD))
        else:
            self._root.add_widget(Label(
                text="Course complete!", size_hint_y=None, height=dp(30),
                color=(0.6, 1, 0.6, 1)))
        tools = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        if not general and plan.get("mode") != "lesson":
            tools.add_widget(_btn(
                "Open all lessons: " + ("on" if st.get("free_roam") else "off"),
                self._toggle_free_roam, h=34, color=ACCENT if st.get("free_roam") else BG_BTN))
        tools.add_widget(_btn("Points: " + ("on" if graded else "off"), self._toggle_graded,
                              h=34, color=ACCENT if graded else BG_BTN))
        self._root.add_widget(tools)
        miss = L.missed_items(st, plan)
        if miss:
            self._root.add_widget(_btn(f"Practice what I missed ({len(miss)})",
                                       lambda: self._start_practice(miss, "Missed questions"),
                                       h=40, color=BAD))
        if plan.get("mode") == "map":
            self._add_map(plan, st)
        col = None if plan.get("mode") == "map" else self._scroll()
        current_row = previous = None
        walked = False
        lines = self._lines = Connectors(col) if col is not None else None
        for n in L.path_nodes(st, plan) if col is not None else ():
            if n["kind"] == "unit":
                banner = _wrap_label(
                    f"[b]Unit {n['ui'] + 1}: {n['title']}[/b]   {n['done']}/{n['total']}", 15,
                    markup=True, color=(0.95, 0.9, 0.65, 1))
                banner.halign = "center"
                col.add_widget(banner)
                previous = None                     # a unit is its own stretch of path
                continue
            row = self._path_row(plan, n)
            col.bind(width=lambda w, v, r=row: setattr(r, "width", min(v, PATH_W)))
            row.width = min(col.width, PATH_W)
            col.add_widget(row)
            if previous is not None:
                lines.add(previous, row.node, walked)
            previous, walked = row.node, n["state"] == "done"
            if n["kind"] == "lesson" and n["state"] == "current":
                current_row = row
        if current_row is not None:
            Clock.schedule_once(lambda dt: self._sv.scroll_to(current_row, padding=dp(60),
                                                              animate=False), 0.1)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(_btn("< Courses", self._show_home))
        row.add_widget(_btn("Course settings", lambda: self._settings_popup(plan)))
        row.add_widget(_btn("Delete course", lambda: self._confirm_delete(plan),
                            color=(0.35, 0.18, 0.18, 1)))
        self._root.add_widget(row)

    # ---- course settings: expand, edit ----------------------------------
    def _settings_popup(self, plan):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        box.add_widget(_wrap_label(f"[b]{plan['title']}[/b]", 15, markup=True))
        box.add_widget(_btn("Expand course (add more units)",
                            lambda: (p.dismiss(), self._expand_popup(plan)), h=50, color=ACCENT))
        box.add_widget(_btn("Improve lessons (AI changes only what's needed)",
                            lambda: (p.dismiss(), self._improve_popup(plan)), h=50))
        box.add_widget(_btn("Edit course text (change questions, titles)",
                            lambda: (p.dismiss(), self._edit_popup(plan)), h=50))
        box.add_widget(Label())
        box.add_widget(_btn("Close", lambda: p.dismiss()))
        p = Popup(title="Course settings", content=box, size_hint=(0.92, 0.65))
        p.open()

    def _apply_changes(self, plan, result):
        new, n, lessons, warns = result
        st = L.load_progress()
        if L.forget_changed_resume(st, new["id"], lessons):
            L.save_progress(st)
        self._after_change(new, f"Changed {n} item(s) in {len(lessons)} lesson(s). "
                                "Your progress is kept.", warns)

    def _improve_popup(self, plan):
        from screens import ai_ui
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        box.add_widget(_wrap_label("What should change?", 13))
        wish = TextInput(text=L.DEFAULT_WISH, multiline=False, size_hint_y=None, height=dp(42),
                         font_size=sp(13))
        box.add_widget(wish)
        box.add_widget(_wrap_label("Copy the prompt into any AI chat, then paste its reply. The AI "
                                   "sends only the changes, so the rest of the course and your "
                                   "progress stay as they are.", 12, color=(0.7, 0.7, 0.7, 1)))
        ti = TextInput(hint_text="Paste the AI's reply: { \"changes\": [ ... ] }", multiline=True)
        box.add_widget(ti)
        msg = _wrap_label("", 13, color=(1, 0.6, 0.5, 1))
        box.add_widget(msg)

        def copy():
            try:
                Clipboard.copy(L.build_improve_prompt(plan, wish.text))
                msg.color = (0.6, 0.9, 0.6, 1)
                msg.text = "Prompt copied. Paste it into your AI chat."
            except Exception:
                msg.text = "Could not copy."

        def paste():
            try:
                ti.text = Clipboard.paste() or ""
            except Exception:
                msg.text = "Could not read the clipboard - paste by hand."

        def apply():
            try:
                result = L.apply_changes(plan, ti.text)
            except ValueError as e:
                msg.color = (1, 0.6, 0.5, 1)
                msg.text = str(e)
                return
            p.dismiss()
            self._apply_changes(plan, result)

        def ask_ai():
            text = wish.text
            p.dismiss()

            def done(res, err):
                if err:
                    return ai_ui.show_error(err)
                self._apply_changes(plan, res)
            ai_ui.work(lambda: L.ai_improve(plan, text), done, title="Improving lessons...")

        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        row.add_widget(_btn("Copy prompt", copy))
        row.add_widget(_btn("Paste", paste))
        row.add_widget(_btn("Apply", apply, color=ACCENT))
        box.add_widget(row)
        row2 = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        if ai_ui.is_on("learn"):
            row2.add_widget(_btn("Ask my AI", ask_ai))
        row2.add_widget(_btn("Cancel", lambda: p.dismiss()))
        box.add_widget(row2)
        p = Popup(title="Improve lessons", content=box, size_hint=(0.95, 0.9))
        PopupLift(p, ti, wish)
        p.open()

    def _after_change(self, plan, note, warns):
        L.save_plan(plan)
        self._show_plan(plan)
        self._toast(note + ("\nSome parts were skipped:\n" + "\n".join(warns[:6]) if warns else ""))

    def _expand_popup(self, plan):
        from screens import ai_ui
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        top = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        top.add_widget(Label(text="Categories:" if L.grows_as_map(plan) else "New units:", font_size=sp(13), size_hint_x=None, width=dp(90)))
        units = TextInput(text="1", multiline=False, input_filter="int", font_size=sp(14),
                          size_hint_x=None, width=dp(50))
        top.add_widget(units)
        top.add_widget(Label(text="Lessons each:", font_size=sp(13), size_hint_x=None, width=dp(110)))
        lessons = TextInput(text="3", multiline=False, input_filter="int", font_size=sp(14),
                            size_hint_x=None, width=dp(50))
        top.add_widget(lessons)
        box.add_widget(top)
        box.add_widget(_wrap_label("Copy the prompt into any AI chat, then paste its JSON reply here. "
                                   "Your progress stays.", 12, color=(0.7, 0.7, 0.7, 1)))
        ti = TextInput(hint_text="Paste the AI's reply: { \"units\": [ ... ] }", multiline=True)
        box.add_widget(ti)
        msg = _wrap_label("", 13, color=(1, 0.6, 0.5, 1))
        box.add_widget(msg)

        def counts():
            def num(t, d):
                try:
                    return int(t.text)
                except ValueError:
                    return d
            return num(units, 1), num(lessons, 3)

        def copy():
            try:
                Clipboard.copy(L.build_expand_prompt(plan, *counts()))
                msg.color = (0.6, 0.9, 0.6, 1)
                msg.text = "Prompt copied. Paste it into your AI chat."
            except Exception:
                msg.text = "Could not copy."

        def paste():
            try:
                ti.text = Clipboard.paste() or ""
            except Exception:
                msg.text = "Could not read the clipboard - paste by hand."

        def add():
            try:
                new, n, warns = L.merge_units(plan, ti.text)
            except ValueError as e:
                msg.color = (1, 0.6, 0.5, 1)
                msg.text = str(e)
                return
            p.dismiss()
            self._after_change(new, f"Added {n} unit(s).", warns)

        def ask_ai():
            p.dismiss()
            u, l = counts()

            def done(res, err):
                if err:
                    return ai_ui.show_error(err)
                new, n, warns = res
                self._after_change(new, f"Added {n} unit(s).", warns)
            ai_ui.work(lambda: L.ai_expand(plan, u, l), done, title="Writing more units...")

        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        row.add_widget(_btn("Copy prompt", copy))
        row.add_widget(_btn("Paste", paste))
        row.add_widget(_btn("Add", add, color=ACCENT))
        box.add_widget(row)
        row2 = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        if ai_ui.is_on("learn"):
            row2.add_widget(_btn("Ask my AI", ask_ai))
        row2.add_widget(_btn("Cancel", lambda: p.dismiss()))
        box.add_widget(row2)
        p = Popup(title="Expand course", content=box, size_hint=(0.95, 0.9))
        PopupLift(p, ti, units, lessons)
        p.open()

    def _edit_popup(self, plan):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        box.add_widget(_wrap_label("Change titles, text, questions or answers. Keep the lesson order "
                                   "if you want your progress to stay matched.", 12,
                                   color=(0.7, 0.7, 0.7, 1)))
        ti = TextInput(text=L.plan_to_text(plan), multiline=True, font_size=sp(12))
        box.add_widget(ti)
        msg = _wrap_label("", 13, color=(1, 0.6, 0.5, 1))
        box.add_widget(msg)

        def save():
            try:
                new, warns = L.replace_plan(plan, ti.text)
            except ValueError as e:
                msg.text = "The course text has an error. " + str(e)
                return
            p.dismiss()
            self._after_change(new, "Course saved.", warns)

        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        row.add_widget(_btn("Save", save, color=ACCENT))
        row.add_widget(_btn("Cancel", lambda: p.dismiss()))
        box.add_widget(row)
        p = Popup(title="Edit course", content=box, size_hint=(0.95, 0.9))
        PopupLift(p, ti)
        p.open()

    def _toggle_free_roam(self):
        st = L.load_progress()
        st["free_roam"] = not st.get("free_roam")
        L.save_progress(st)
        self._show_plan(self._plan)

    def _toggle_graded(self):
        st = L.load_progress()
        L.set_graded(st, self._plan["id"], not L.is_graded(st, self._plan["id"]))
        L.save_progress(st)
        self._show_plan(self._plan)

    def _start_mixed(self):
        items = L.mixed_items(self._plan, 10)
        if items:
            self._start_practice(items, "Mixed practice")

    def _add_map(self, plan, st):
        def tapped(ui, li):
            missing = L.missing_for(st, plan, plan["units"][ui]["lessons"][li])
            if L.lesson_state(st, plan, ui, li) == "locked":
                self._toast("Finish these first:\n\n" + "\n".join(missing))
            else:
                self._start_lesson(ui, li)

        self._map = KnowledgeMap(plan, st, tapped)
        sv = ScrollView(bar_width=dp(4), scroll_type=["bars", "content"])
        sv.add_widget(self._map)
        sv.bind(width=lambda w, v: self._map.fit(v), height=lambda w, v: self._map.fit(w.width))
        self._root.add_widget(sv)
        self._sv = sv

    def _path_row(self, plan, n):
        """One step of the winding path: a node in one of five sideways places."""
        if n["kind"] == "milestone":
            done = n["state"] == "done"
            btn = _btn("UNIT\nDONE" if done else "UNIT", lambda: self._milestone_info(plan, n),
                       h=64, color=GOLD if done else LOCKED, size_hint_x=None, width=dp(64))
            title = "+%d XP" % L.XP_UNIT_BONUS if not done else "Milestone reached"
        else:
            state = n["state"]
            if state == "done":
                text, color = "*" * max(1, n["stars"]), GOOD
            elif state == "current":
                text, color = "START", ACCENT
            elif state == "open":
                text, color = str(n["li"] + 1), BG_BTN
            else:
                text, color = "locked", LOCKED
            big = state == "current"
            btn = _btn(text, lambda: self._node_tapped(n), h=76 if big else 64, color=color,
                       size_hint_x=None, width=dp(76 if big else 64),
                       font_size=sp(18 if state == "done" else 13))
            if state == "done":
                btn.color = (1, 0.88, 0.3, 1)
            elif state == "locked":
                btn.color = (0.55, 0.57, 0.62, 1)
            title = n["title"]
        lbl = Label(text=title, font_size=sp(12), size_hint=(None, None), shorten=True,
                    shorten_from="right", max_lines=3, valign="middle",
                    color=(0.75, 0.77, 0.84, 1))
        return PathRow(btn, lbl, n["col"])

    def _node_tapped(self, n):
        if n["state"] == "locked":
            self._toast("Finish the earlier lessons first.\n\nYou can also turn on "
                        "\"Open all lessons\" above to try any lesson.")
            return
        self._start_lesson(n["ui"], n["li"])

    def _milestone_info(self, plan, n):
        if n["state"] == "done":
            self._toast("You finished every lesson in this unit.")
        else:
            self._toast("Finish every lesson in this unit to reach this milestone "
                        f"(+{L.XP_UNIT_BONUS} XP).")

    def _confirm_delete(self, plan):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(_wrap_label(
            f"Delete '{plan['title']}' and its progress?", 14))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))

        def yes():
            L.delete_plan(plan["id"])
            p.dismiss()
            self._show_home()

        row.add_widget(_btn("Delete", yes, color=BAD))
        row.add_widget(_btn("Cancel", lambda: p.dismiss()))
        box.add_widget(row)
        p = Popup(title="Delete course", content=box, size_hint=(0.9, 0.35))
        p.open()

    # ---- lesson runner ---------------------------------------------------
    def _start_lesson(self, ui, li):
        plan = self._plan
        les = plan["units"][ui]["lessons"][li]
        steps = []
        for piece in L.chunk_text(les["intro"]):       # no wall of text before the questions
            steps.append({"type": "info", "text": piece})
        steps += [dict(i, _first=True) for i in les["items"]]
        self._les = {"ui": ui, "li": li, "steps": steps, "pos": 0, "records": [],
                     "kind": "lesson", "title": les["title"],
                     "correct": 0, "total": sum(
                         1 for i in steps if i["type"] != "info")}
        self._show_step()

    def _start_practice(self, items, title):
        steps = [dict(L.clean_item(i), _first=True) for i in items]
        self._les = {"ui": None, "li": None, "steps": steps, "pos": 0, "records": [],
                     "kind": "practice", "title": title, "correct": 0,
                     "total": len(steps)}
        self._show_step()

    def _show_step(self):
        s = self._les
        if s["pos"] >= len(s["steps"]):
            return self._finish_lesson()
        item = s["steps"][s["pos"]]
        self._stash, self._peek = None, None
        self._clear()
        # compact top bar: X, progress, "3 / 12", and the lesson name in one slim block
        top = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(8))
        top.add_widget(_btn("X", self._quit_lesson, h=30, size_hint_x=None,
                            width=dp(36)))
        back = _btn("<", lambda: self._look_back(s["pos"] - 1), h=30, size_hint_x=None,
                    width=dp(36))
        back.disabled = s["pos"] == 0
        top.add_widget(back)
        self._step_shown = top
        self._progress = ProgressStrip(max=len(s["steps"]), value=s["pos"])
        top.add_widget(self._progress)
        top.add_widget(Label(text=f"{s['pos'] + 1} / {len(s['steps'])}", font_size=sp(12),
                             color=(0.7, 0.7, 0.8, 1), size_hint_x=None, width=dp(54)))
        top.add_widget(self._reader_button(lambda: self._step_words(item), h=30,
                                           size_hint_x=None, width=dp(56)))
        self._root.add_widget(top)
        title = Label(text=s["title"], font_size=sp(12), color=(0.6, 0.62, 0.72, 1),
                      size_hint_y=None, height=dp(16), halign="left", valign="middle",
                      shorten=True, shorten_from="right")
        title.bind(size=lambda w, v: setattr(w, "text_size", v))
        self._root.add_widget(title)
        col = self._scroll()
        if item["type"] == "info":
            if item.get("_branch"):
                col.add_widget(_wrap_label("[b]Extra help[/b]  -  another way to see it", 12,
                                           markup=True, color=(0.95, 0.80, 0.40, 1)))
            card = _wrap_label(item["text"], 16, padding=(dp(12), dp(10)))
            tint = (0.80, 0.60, 0.15, 0.14) if item.get("_branch") else (0.25, 0.45, 0.80, 0.12)
            _tinted(card, lambda: tint)()
            col.add_widget(card)
            self._add_diagram(col, item)
            self._add_interactive(col, item)
            self._root.add_widget(_btn("Continue", self._next_step, h=50,
                                       color=ACCENT))
            return
        chip_text, chip_col = TYPE_CHIP.get(item["type"], ("Question", ACCENT))
        if item.get("_branch"):
            chip_text, chip_col = "Extra help  -  " + chip_text, (0.80, 0.60, 0.15, 1)
        elif not item.get("_first"):
            chip_text += "  -  again"
        chip_row = BoxLayout(size_hint_y=None, height=dp(24))
        chip = Label(text=chip_text, font_size=sp(11), bold=True, size_hint_x=None,
                     color=(1, 1, 1, 1))
        chip.bind(texture_size=lambda w, ts: setattr(w, "width", ts[0] + dp(18)))
        _tinted(chip, lambda c=chip_col: c, radius=10)
        chip_row.add_widget(chip)
        chip_row.add_widget(Widget())
        col.add_widget(chip_row)
        col.add_widget(_wrap_label(item["q"], 17))
        self._add_diagram(col, item)
        self._picked = set()
        self._opt_btns = []
        self._input = None
        if item["type"] in ("choice", "multi"):
            for i, o in enumerate(item["options"]):
                b = _choice_btn(o, lambda i=i: self._pick(item, i), color=BG_BTN)
                self._opt_btns.append(b)
                col.add_widget(b)
        elif item["type"] == "tf":
            for val, text in ((True, "True"), (False, "False")):
                b = _btn(text, lambda v=val: self._pick(item, v), h=48,
                         color=BG_BTN)
                self._opt_btns.append(b)
                col.add_widget(b)
        elif item["type"] == "order":
            self._build_order(col, item)
        elif item["type"] == "match":
            self._build_match(col, item)
        else:
            self._input = TextInput(hint_text="Your answer", multiline=False,
                                    size_hint_y=None, height=dp(44))
            self._lift.watch(self._input)    # the keyboard must not cover this box
            self._input.bind(on_text_validate=lambda *a: self._check(item))
            col.add_widget(self._input)
        self._feedback = _feedback_label()
        col.add_widget(self._feedback)
        self._hints = 0
        self._crossed = set()
        col.add_widget(_wrap_label(L.how_to_answer(item), 12,
                                   color=(0.7, 0.7, 0.8, 1)))
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(_btn("Hint", lambda: self._hint(item), h=40))
        row.add_widget(_btn("I don't know", lambda: self._skip(item), h=40))
        self._help_row = row
        self._root.add_widget(row)
        self._action = _btn("Check", lambda: self._check(item), h=50,
                            color=ACCENT)
        self._root.add_widget(self._action)

    def _hint(self, item):
        if getattr(self, "_locked", False):
            return
        self._hints += 1
        t = item["type"]
        if t in ("choice", "multi") and self._hints == 2:
            i = L.wrong_option(item, self._crossed)
            if i is not None and i < len(self._opt_btns):
                self._crossed.add(i)
                self._opt_btns[i].disabled = True
                self._opt_btns[i].opacity = 0.35
                self._picked.discard(i)
                self._feedback.color = (0.95, 0.85, 0.5, 1)
                self._feedback.text = "Hint: one wrong option is crossed out."
                return
        self._feedback.color = (0.95, 0.85, 0.5, 1)
        self._feedback.text = "Hint: " + L.hint_text(item, self._hints)

    def _skip(self, item):
        """'I don't know': show the answer and why, and ask it again at the end."""
        if getattr(self, "_locked", False):
            return
        s = self._les
        s["records"].append(L.make_record(item, "", False, bool(item.get("_first"))))
        if item.get("_first"):
            s["steps"].append(dict(item, _first=False))
            self._insert_branch(item)
        self._locked = True
        expl = ("\n" + item["explain"]) if item.get("explain") else ""
        self._feedback.color = (1, 0.75, 0.4, 1)
        self._feedback.text = "No problem. Answer: " + L.answer_text(item) + expl
        self._root.remove_widget(self._action)
        self._root.remove_widget(self._help_row)
        self._why_btn = None
        from screens import ai_ui
        if ai_ui.is_on("learn"):
            self._why_btn = _btn("Ask AI: explain this",
                                 lambda: self._ai_why(item, ""), h=44)
            self._root.add_widget(self._why_btn)
        self._action = _btn("Continue", self._next_step, h=50, color=BAD)
        self._root.add_widget(self._action)

    # ---- word bank ('order' items): tap the words in the right order -------------
    def _build_order(self, col, item):
        """Duolingo-style: the bank holds shuffled words; tapped words move to the answer
        line (tap one there to put it back)."""
        self._bank = L.word_bank(item)
        self._order_idx = []                  # indexes into the bank, in tapped order
        self._bank_btns = []
        col.add_widget(_wrap_label("Tap the words in order", 12, color=(0.7, 0.7, 0.7, 1)))
        self._answer_flow = FlowLayout(min_rows=2)
        col.add_widget(self._answer_flow)
        self._bank_flow = FlowLayout()
        for i, w in enumerate(self._bank):
            b = _word_btn(w, lambda i=i: self._tap_bank(i))
            self._bank_btns.append(b)
            self._bank_flow.add_widget(b)
        col.add_widget(self._bank_flow)

    # ---- matching pairs ('match' items): tap a left item, then its partner --------
    PAIR_COLORS = [(0.30, 0.45, 0.75, 1), (0.55, 0.35, 0.70, 1), (0.20, 0.55, 0.55, 1),
                   (0.70, 0.50, 0.20, 1), (0.60, 0.30, 0.45, 1), (0.35, 0.55, 0.30, 1),
                   (0.45, 0.45, 0.60, 1), (0.65, 0.40, 0.35, 1)]

    def _build_match(self, col, item):
        self._m_left = [a for a, _b in item["pairs"]]
        self._m_right = L.match_rights(item)
        self._m_pairs = {}             # left index -> right index
        self._m_sel = None             # ("L" | "R", index) waiting for a partner
        self._m_lbtn, self._m_rbtn = [], []
        grid = BoxLayout(size_hint_y=None, spacing=dp(10))
        lcol = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        rcol = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        for side, words, btns, box in (("L", self._m_left, self._m_lbtn, lcol),
                                       ("R", self._m_right, self._m_rbtn, rcol)):
            for i, w in enumerate(words):
                b = _choice_btn(w, lambda s=side, i=i: self._m_tap(s, i), color=BG_BTN)
                btns.append(b)
                box.add_widget(b)
        for box in (lcol, rcol):
            box.bind(minimum_height=box.setter("height"))
            grid.add_widget(box)
        lcol.bind(height=lambda *a: setattr(grid, "height", max(lcol.height, rcol.height)))
        rcol.bind(height=lambda *a: setattr(grid, "height", max(lcol.height, rcol.height)))
        col.add_widget(grid)

    def _m_paint(self):
        for btns in (self._m_lbtn, self._m_rbtn):
            for b in btns:
                b.background_color = BG_BTN
        for n, (li, ri) in enumerate(sorted(self._m_pairs.items())):
            c = self.PAIR_COLORS[n % len(self.PAIR_COLORS)]
            self._m_lbtn[li].background_color = c
            self._m_rbtn[ri].background_color = c
        if self._m_sel:
            side, i = self._m_sel
            (self._m_lbtn if side == "L" else self._m_rbtn)[i].background_color = GOLD

    def _m_tap(self, side, i):
        if getattr(self, "_locked", False):
            return
        # tapping a paired item undoes its pair
        if side == "L" and i in self._m_pairs:
            del self._m_pairs[i]
            self._m_sel = None
        elif side == "R" and i in self._m_pairs.values():
            del self._m_pairs[next(k for k, v in self._m_pairs.items() if v == i)]
            self._m_sel = None
        elif self._m_sel is None or self._m_sel[0] == side:
            self._m_sel = (side, i)          # (re)pick on this side
        else:
            li, ri = (i, self._m_sel[1]) if side == "L" else (self._m_sel[1], i)
            self._m_pairs[li] = ri
            self._m_sel = None
        self._m_paint()

    def _match_given(self):
        """The right-hand text paired with each left item (None if not paired yet)."""
        return [self._m_right[self._m_pairs[i]] if i in self._m_pairs else None
                for i in range(len(self._m_left))]

    def _order_words(self):
        return [self._bank[i] for i in self._order_idx]

    def _tap_bank(self, i):
        if getattr(self, "_locked", False) or i in self._order_idx:
            return
        self._order_idx.append(i)
        self._bank_btns[i].disabled, self._bank_btns[i].opacity = True, 0.25
        chosen = _word_btn(self._bank[i], lambda: self._untap(i, chosen))
        chosen.background_color = PICKED
        self._answer_flow.add_widget(chosen)

    def _untap(self, i, chosen):
        if getattr(self, "_locked", False) or i not in self._order_idx:
            return
        self._order_idx.remove(i)
        self._answer_flow.remove_widget(chosen)
        self._bank_btns[i].disabled, self._bank_btns[i].opacity = False, 1

    def _pick(self, item, val):
        if getattr(self, "_locked", False):
            return
        if item["type"] == "multi":
            self._picked ^= {val}
        else:
            self._picked = {val}
        keys = ([True, False] if item["type"] == "tf"
                else range(len(item["options"])))
        for k, b in zip(keys, self._opt_btns):
            b.background_color = PICKED if k in self._picked else BG_BTN

    def _check(self, item):
        if getattr(self, "_locked", False):
            return
        t = item["type"]
        if t == "type":
            given = self._input.text
            if not given.strip():
                return
        elif t == "order":
            given = self._order_words()
            if not given:
                return
        elif t == "match":
            given = self._match_given()
            if any(g is None for g in given):
                self._feedback.color = (0.95, 0.85, 0.5, 1)
                self._feedback.text = "Match every item first."
                return
        elif not self._picked:
            return
        elif t == "multi":
            given = sorted(self._picked)
        else:
            given = next(iter(self._picked))
        ok = L.check_answer(item, given)
        hint = "" if ok else L.close_hint(item, given)
        if hint and getattr(self, "_near_item", None) is not item:
            # nearly right: yellow, what was typed stays, one more go
            self._near_item = item
            self._feedback.color = (1, 0.82, 0.3, 1)
            self._feedback.text = "Close! " + hint + " Fix it and check again."
            return
        if t == "match":                 # show which pairs were right
            for li, ri in self._m_pairs.items():
                good = L._norm_text(self._m_right[ri]) == L._norm_text(item["pairs"][li][1])
                for btn in (self._m_lbtn[li], self._m_rbtn[ri]):
                    btn.background_color = GOOD if good else BAD
        s = self._les
        s["records"].append(L.make_record(item, given, ok, bool(item.get("_first"))))
        if ok and item.get("_first"):
            s["correct"] += 1
        if not ok and item.get("_first"):
            # wrong first time: ask it again at the end of the lesson, and take the
            # extra-help path (if the course has one) right now
            s["steps"].append(dict(item, _first=False))
            self._insert_branch(item)
        self._locked = True
        expl = ("\n" + item["explain"]) if item.get("explain") else ""
        if ok:
            self._feedback.color = (0.5, 0.95, 0.55, 1)
            self._feedback.text = "Correct!" + expl
        else:
            self._feedback.color = (1, 0.55, 0.5, 1)
            self._feedback.text = ("Not quite. Answer: "
                                   + L.answer_text(item) + expl)
        self._root.remove_widget(self._action)
        if getattr(self, "_help_row", None) is not None and self._help_row.parent:
            self._root.remove_widget(self._help_row)
        self._grade_btn = None
        self._why_btn = None
        if not ok:
            from screens import ai_ui
            if ai_ui.is_on("learn"):
                if t == "type":
                    self._grade_btn = _btn("Ask AI: is my answer right too?",
                                           lambda: self._ai_grade(item, given), h=44)
                    self._root.add_widget(self._grade_btn)
                self._why_btn = _btn("Ask AI: why is this wrong?",
                                     lambda: self._ai_why(item, given), h=44)
                self._root.add_widget(self._why_btn)
        self._action = _btn("Continue", self._next_step, h=50,
                            color=GOOD if ok else BAD)
        self._root.add_widget(self._action)

    def _add_interactive(self, col, item):
        for key, name in (("reveal", "RevealCards"), ("slider", "SliderGraph")):
            if item.get(key):
                from screens import learn_widgets
                try:
                    col.add_widget(getattr(learn_widgets, name)(item[key]))
                except Exception as e:      # an extra must never break the lesson
                    print(f"Learn {key} skipped: {e}")

    def _add_diagram(self, col, item):
        if item.get("diagram"):
            from screens.learn_diagram import DiagramView
            from screens.learn_widgets import SteppedDiagram
            try:
                kind = SteppedDiagram if item["diagram"].get("animate") else DiagramView
                col.add_widget(kind(item["diagram"]))
            except Exception as e:          # a diagram must never break the lesson
                print(f"Learn diagram skipped: {e}")

    def _insert_branch(self, item):
        """Branching: the question's 'if_wrong' steps come next, before the lesson goes on."""
        extra = L.branch_steps(item)
        if extra:
            s = self._les
            s["steps"][s["pos"] + 1:s["pos"] + 1] = extra

    def _ai_why(self, item, given):
        """The AI explains the mistake; the text is added under the answer."""
        from screens import ai_ui

        def done(text, err):
            if err:
                return ai_ui.show_error(err)
            if self._why_btn is not None and self._why_btn.parent:
                self._root.remove_widget(self._why_btn)
            self._why_btn = None
            self._feedback.text += "\n\n" + text

        ai_ui.work(lambda: L.ai_why(item, given), done, title="Thinking...")

    def _ai_grade(self, item, given):
        """The typed answer did not match; let the AI judge it. If it says the answer
        is fine the question counts as right and is not asked again."""
        from screens import ai_ui
        s = self._les

        def done(res, err):
            if err:
                return ai_ui.show_error(err)
            ok, why = res
            if self._grade_btn is not None and self._grade_btn.parent:
                self._root.remove_widget(self._grade_btn)
            self._grade_btn = None
            if ok:
                if s["records"]:
                    s["records"][-1]["ok"] = True
                    s["records"][-1]["ai_graded"] = True
                if item.get("_first"):
                    s["correct"] += 1
                    # drop the repeat that the wrong answer queued
                    for i in range(len(s["steps"]) - 1, s["pos"], -1):
                        st = s["steps"][i]
                        if st.get("q") == item.get("q") and not st.get("_first"):
                            del s["steps"][i]
                            break
                self._feedback.color = (0.5, 0.95, 0.55, 1)
                self._feedback.text = "The AI accepts your answer." + (" " + why if why else "")
                self._action.background_color = GOOD
            else:
                self._feedback.text += "\nThe AI agrees it is not right." + (" " + why if why else "")

        ai_ui.work(lambda: L.ai_grade(item, given), done, title="Grading...")

    def _next_step(self):
        self._locked = False
        self._les["pos"] += 1
        self._save_resume()
        self._show_step()

    def _save_resume(self, answered=False):
        """Keep the unfinished run so it can be picked up later. `answered` means the
        current question was already answered, so resume starts at the next one."""
        s = self._les
        if not s or not self._plan:
            return
        pos = s["pos"] + (1 if answered else 0)
        if pos <= 0:
            return                      # a fresh start must not wipe a saved run
        if pos >= len(s["steps"]):
            st = L.load_progress()
            L.clear_resume(st, self._plan["id"])
            L.save_progress(st)
            return
        st = L.load_progress()
        L.save_resume(st, self._plan["id"], dict(s, pos=pos))
        L.save_progress(st)

    def _resume_run(self, run):
        self._les = {"ui": run.get("ui"), "li": run.get("li"), "steps": run["steps"],
                     "pos": run["pos"], "records": run.get("records") or [],
                     "kind": run.get("kind") or "lesson", "title": run.get("title") or "Lesson",
                     "correct": int(run.get("correct") or 0),
                     "total": int(run.get("total") or 0)}
        self._show_step()

    def _quit_lesson(self):
        answered = self._locked
        self._locked = False
        self._save_resume(answered)
        self._show_plan(self._plan)

    def _finish_lesson(self):
        s = self._les
        st = L.load_progress()
        pid = self._plan["id"]
        graded = L.is_graded(st, pid)
        notes = []
        if s["kind"] == "lesson":
            first = not L.lesson_done(st, pid, s["ui"], s["li"])
            gained = L.record_lesson(st, pid, s["ui"], s["li"], s["correct"], s["total"])
            bonus, notes = L.award_milestones(st, self._plan, s["ui"])
            gained += bonus
            if first and self._plan.get("mode") == "map":
                opened = L.unlocked_by(st, self._plan, s["ui"], s["li"])
                if opened:
                    notes.append("Unlocked: " + esc(", ".join(opened)))
        else:
            gained = L.record_practice(st, pid, s["correct"])
        L.note_results(st, pid, s["records"])
        L.clear_resume(st, pid)
        L.save_progress(st)
        summ = L.review_summary(s["records"])
        self._summary = summ
        self._clear()
        pct = summ["pct"]
        head = "Lesson complete!" if s["kind"] == "lesson" else "Practice complete!"
        lines = [f"[b]{head}[/b]", "",
                 f"{len(summ['right'])}/{summ['total']} right first try"
                 + (f" ({pct}%)" if graded else "")]
        if graded:
            lines.append(f"+{gained} XP    Streak {L.current_streak(st)} day(s)")
        else:
            lines.append(f"Streak {L.current_streak(st)} day(s)    (points are off)")
        text = "\n".join(lines) + "".join(
            f"\n\n[color=ffd24d][b]{m}[/b][/color]" for m in notes)
        self._root.add_widget(Label(text=text, markup=True, halign="center", font_size=sp(18)))
        wrong = summ["wrong"]
        self._root.add_widget(_btn(
            f"Review my answers ({len(summ['right'])} right, {len(wrong)} wrong)",
            lambda: self._show_review(summ), h=46, color=ACCENT))
        if wrong:
            items = [r["item"] for r in wrong]
            self._root.add_widget(_btn("Retry the ones I got wrong",
                                       lambda: self._start_practice(items, "Retry"), h=44,
                                       color=BAD))
            from screens import ai_ui
            if ai_ui.is_on("learn"):
                self._root.add_widget(_btn("AI: new questions on my weak spots",
                                           lambda: self._ai_followups(wrong), h=44, color=ACCENT))
        if s["kind"] == "lesson":
            self._root.add_widget(_btn(
                "Recap this lesson", lambda: self._show_recap(s["ui"], s["li"]), h=44))
        nxt = L.next_lesson(st, self._plan)
        if nxt and s["kind"] == "lesson" and self._plan.get("mode") != "general":
            self._root.add_widget(_btn(
                "Next lesson", lambda: self._start_lesson(*nxt), h=50,
                color=GOOD))
        self._root.add_widget(_btn("Back to course",
                                   lambda: self._show_plan(self._plan)))

    def _show_recap(self, ui, li):
        """The lesson's points and answers on one page, with another go at its questions."""
        les = self._plan["units"][ui]["lessons"][li]
        self._set_aside()
        self._root.add_widget(_wrap_label(f"[b]Recap[/b]   {esc(les['title'])}", 17, markup=True))
        col = self._scroll()
        points = [les["intro"]] + [i["text"] for i in les["items"] if i["type"] == "info"]
        for text in filter(None, points):
            col.add_widget(_wrap_label(text, 14))
        questions = [i for i in les["items"] if i["type"] != "info"]
        if questions:
            col.add_widget(_wrap_label("[b]Questions and answers[/b]", 15, markup=True))
        for q in questions:
            col.add_widget(_wrap_label(
                f"{esc(q['q'])}\n[color=80ee90]{esc(L.answer_text(q))}[/color]", 14, markup=True))
        said = [les["title"]] + points + [
            t for q in questions for t in (q["q"], "Answer: " + L.answer_text(q))]
        self._root.add_widget(self._reader_button(lambda: said, h=44))
        if questions:
            self._root.add_widget(_btn(
                "Quiz me on these again",
                lambda: self._start_practice(questions, "Recap: " + les["title"]),
                h=50, color=ACCENT))
        self._root.add_widget(_btn("Back", self._put_back))

    def _ai_followups(self, wrong):
        from screens import ai_ui

        def done(res, err):
            if err:
                return ai_ui.show_error(err)
            self._start_practice(res, "AI follow-up")

        ai_ui.work(lambda: L.ai_followups(self._plan, wrong), done,
                   title="Writing new questions...")

    def _show_review(self, summ):
        self._clear()
        self._root.add_widget(_wrap_label(
            f"[b]Review[/b]   {len(summ['right'])} right, {len(summ['wrong'])} wrong",
            18, markup=True))
        col = self._scroll()
        if not (summ["right"] or summ["wrong"]):
            col.add_widget(_wrap_label("No questions were answered.", 14))
        for r in summ["wrong"] + summ["right"]:
            mark = "[color=ff8c80][b]Wrong[/b][/color]" if not r["ok"] else \
                "[color=80ee90][b]Right[/b][/color]"
            body = f"{mark}  {esc(r['q'])}\nYou answered: {esc(r['given'])}"
            if not r["ok"]:
                body += f"\nCorrect answer: {esc(r['answer'])}"
            if r["explain"]:
                body += f"\n[i]{esc(r['explain'])}[/i]"
            col.add_widget(_wrap_label(body, 14, markup=True))
        self._root.add_widget(_btn("Back", lambda: self._show_plan(self._plan)))
