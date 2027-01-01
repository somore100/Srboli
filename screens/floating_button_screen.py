# screens/floating_button_screen.py - the on/off switch for the floating button
# over other apps (Android). It is off every time Srboli starts: nothing is
# drawn over other apps until the user switches it on here.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from core import overlay_android as real
from core import theme
from screens.permission_pictures import show_steps
from screens.scaffold import ToolScreen

ABOUT = ("A small SRB button that stays on top of other apps. Tap it for a ring of "
         "buttons you choose below, hold it to change its size, shape and look, drag it "
         "onto the X to close it. It cannot tap anything; it sees the screen only while you "
         "record it or have replay on.")
ALLOW_STEPS = (
    "Android needs one switch from you; no app may turn it on itself.\n\n"
    "1. Press Open in Settings and allow Srboli to display over other apps.\n\n"
    "If Android says the setting is restricted (apps installed from a file): "
    "press App info, tap the three dots at the top right (they appear only after "
    "that blocked attempt), choose Allow restricted settings, then do step 1 again.")


class FloatingButtonScreen(ToolScreen):
    title = "Floating Button"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._poll = None
        self._error = ""
        self.body.add_widget(self._text(ABOUT, dp(72)))
        self.switch = Button(size_hint_y=None, height=dp(64), font_size=sp(16))
        self.switch.bind(on_release=lambda *a: self._do(self.toggle))
        self.body.add_widget(self.switch)
        self.status = self._text("", dp(170))
        self.body.add_widget(self.status)
        looks = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.size_btn = Button(font_size=sp(13))
        self.size_btn.bind(on_release=lambda *a: self._do(self.next_size))
        self.logo_btn = Button(font_size=sp(13))
        self.logo_btn.bind(on_release=lambda *a: self._do(self.swap_logo))
        looks.add_widget(self.size_btn)
        looks.add_widget(self.logo_btn)
        self.body.add_widget(looks)
        record = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.record_btn = Button(font_size=sp(14))
        self.record_btn.bind(on_release=lambda *a: self._do(real.toggle_recording))
        self.sound_btn = Button(font_size=sp(13))
        self.sound_btn.bind(on_release=lambda *a: self._do(
            lambda: real.set_record_sound(not real.record_sound())))
        record.add_widget(self.record_btn)
        record.add_widget(self.sound_btn)
        self.body.add_widget(record)
        replay = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.replay_btn = Button(font_size=sp(14))
        self.replay_btn.bind(on_release=lambda *a: self._do(real.toggle_replay))
        self.keep_btn = Button(font_size=sp(13))
        self.keep_btn.bind(on_release=lambda *a: self._do(real.next_replay_seconds))
        replay.add_widget(self.replay_btn)
        replay.add_widget(self.keep_btn)
        self.body.add_widget(replay)
        clips = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.short_btn = Button(text="Save the last 30 s", font_size=sp(13))
        self.short_btn.bind(on_release=lambda *a: self._do(lambda: real.save_replay(30)))
        self.long_btn = Button(font_size=sp(13))
        self.long_btn.bind(on_release=lambda *a: self._do(
            lambda: real.save_replay(real.replay_seconds())))
        clips.add_widget(self.short_btn)
        clips.add_widget(self.long_btn)
        self.body.add_widget(clips)
        self.hide_btn = Button(size_hint_y=None, height=dp(44), font_size=sp(13))
        self.hide_btn.bind(on_release=lambda *a: self._do(
            lambda: real.set_hidden_in_recording(not real.hidden_in_recording())))
        self.body.add_widget(self.hide_btn)
        self.saved = self._text("", dp(36))
        self.body.add_widget(self.saved)
        pictures = Button(text="How to allow it (pictures)", size_hint_y=None, height=dp(46),
                          font_size=sp(13))
        pictures.bind(on_release=lambda *a: show_steps())
        self.body.add_widget(pictures)
        self.helpers = []
        for text, fn in (("Open in Settings", real.open_overlay_settings),
                         ("App info (for \"restricted\")", real.open_app_info)):
            b = Button(text=text, size_hint_y=None, height=dp(46), font_size=sp(13))
            b.bind(on_release=lambda w, fn=fn: self._do(fn))
            self.helpers.append(b)
            self.body.add_widget(b)
        self.body.add_widget(self._text("Buttons: in the ring (tap SRB) or each with a bubble of its own:", dp(40)))
        self.rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        self.rows.bind(minimum_height=self.rows.setter("height"))
        self.body.add_widget(self.rows)
        self.add_app = Button(text="+ Add an app", size_hint_y=None, height=dp(44),
                              font_size=sp(13))
        self.add_app.bind(on_release=lambda *a: self._do(self.pick_app))
        self.body.add_widget(self.add_app)
        practice = Button(text="Practice screen (inside Srboli only)", size_hint_y=None,
                          height=dp(44), font_size=sp(13))
        practice.bind(on_release=lambda *a: self.open_practice())
        self.body.add_widget(practice)
        self.refresh()

    def next_size(self):
        size, logo = real.look()
        real.set_look((size + 1) % len(real.SIZE_NAMES), logo)

    def swap_logo(self):
        size, logo = real.look()
        real.set_look(size, not logo)

    def open_practice(self):
        sm = self.manager
        if not sm:
            return
        if not sm.has_screen("overlay_sandbox"):
            from screens.overlay_sandbox_screen import OverlaySandboxScreen
            sm.add_widget(OverlaySandboxScreen(name="overlay_sandbox"))
        sm.get_screen("overlay_sandbox").back_to = self.name
        sm.current = "overlay_sandbox"

    def _text(self, text, height):
        lb = Label(text=text, font_size=sp(13), size_hint_y=None, height=height,
                   halign="left", valign="top")
        lb.bind(size=lambda w, v: setattr(w, "text_size", v))
        return lb

    def _do(self, fn):
        self._error = ""
        try:
            fn()
        except Exception as e:
            self._error = f"That didn't work: {e}"
        self.refresh()

    # ── the ring's buttons ──
    def draw_rows(self):
        items = real.items()
        if items == getattr(self, "_drawn", None):       # not while a finger may be on them
            return
        self._drawn = items
        self.rows.clear_widgets()
        for it in items:
            row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
            name = Label(text=it[2] if it[0] != "app" else f"App: {it[2]}", font_size=sp(13),
                         halign="left", valign="middle")
            name.bind(size=lambda w, v: setattr(w, "text_size", v))
            row.add_widget(name)
            where = Button(text="Own bubble" if it[3] else "In the ring", size_hint_x=None,
                           width=dp(104), font_size=sp(12))
            where.bind(on_release=lambda w, it=it: self._do(lambda: self.move(it)))
            row.add_widget(where)
            rm = Button(text="Remove", size_hint_x=None, width=dp(84), font_size=sp(12))
            rm.bind(on_release=lambda w, it=it: self._do(lambda: self.remove(it)))
            row.add_widget(rm)
            self.rows.add_widget(row)
        left = [(k, n) for k, n in real.BUILT_IN.items() if k not in [i[0] for i in items]]
        for kind, label in left:
            b = Button(text=f"+ {label}", size_hint_y=None, height=dp(38), font_size=sp(13))
            b.bind(on_release=lambda w, kind=kind, label=label: self._do(
                lambda: real.set_items(items + [(kind, "", label, False)])))
            self.rows.add_widget(b)
        self.add_app.disabled = not real.supported() or len(items) >= real.MAX_ITEMS

    def move(self, it):
        """Between the ring and a bubble of its own."""
        real.set_items([(i[0], i[1], i[2], not i[3]) if i == it else i for i in real.items()])

    def remove(self, it):
        real.set_items([i for i in real.items() if i != it])

    def pick_app(self):
        apps = real.installed_apps()
        box = BoxLayout(orientation="vertical", spacing=dp(3))
        scroll = ScrollView()
        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        col.bind(minimum_height=col.setter("height"))
        pop = Popup(title="Pick an app", content=box, size_hint=(0.94, 0.9))

        def chosen(pkg, label):
            pop.dismiss()
            self._do(lambda: real.set_items(real.items() + [("app", pkg, label, False)]))

        for pkg, label in apps:
            b = Button(text=label, size_hint_y=None, height=dp(42), font_size=sp(13))
            b.bind(on_release=lambda w, pkg=pkg, label=label: chosen(pkg, label))
            col.add_widget(b)
        if not apps:
            col.add_widget(self._text("No apps found. Android may be hiding them from Srboli.", dp(60)))
        scroll.add_widget(col)
        box.add_widget(scroll)
        close = Button(text="Cancel", size_hint_y=None, height=dp(44))
        close.bind(on_release=pop.dismiss)
        box.add_widget(close)
        pop.open()

    def toggle(self):
        if real.is_shown():
            real.hide()
        elif real.is_on():
            real.show()
        else:
            real.open_overlay_settings()

    def refresh(self, *a):
        phone = real.supported()
        shown = phone and real.is_shown()
        allowed = phone and real.is_on()
        self.switch.disabled = not phone
        self.switch.text = ("On - press to turn off" if shown
                            else "Off - press to turn on")
        self.switch.background_color = theme.ACCENT if shown else theme.button_colour()
        for b in self.helpers:
            b.disabled = not phone
        size, logo = real.look()
        self.size_btn.text = f"Size: {real.SIZE_NAMES[size]}"
        self.logo_btn.text = "Shows: app logo" if logo else "Shows: SRB"
        self.size_btn.disabled = self.logo_btn.disabled = not phone
        self.draw_rows()
        recording = phone and real.is_recording()
        self.record_btn.text = "Stop recording" if recording else "Record the screen"
        self.record_btn.background_color = (theme.ACCENT if recording else theme.button_colour())
        self.sound_btn.text = "Microphone: on" if phone and real.record_sound() else "Microphone: off"
        self.record_btn.disabled = self.sound_btn.disabled = not phone
        replaying = phone and real.is_replaying()
        kept = real.length_text(real.replay_seconds())
        self.replay_btn.text = "Stop replay" if replaying else "Start replay"
        self.replay_btn.background_color = (theme.ACCENT if replaying else theme.button_colour())
        self.keep_btn.text = f"Replay keeps: {kept}"
        self.long_btn.text = f"Save the last {kept}"
        self.replay_btn.disabled = not phone or recording
        self.keep_btn.disabled = not phone or replaying     # the running one has its length
        self.short_btn.disabled = self.long_btn.disabled = not replaying
        hidden = phone and real.hidden_in_recording()
        self.hide_btn.text = ("Floating button in recordings: "
                              + ("hidden" if hidden else "shown"))
        self.hide_btn.disabled = not phone
        last = real.last_recording()
        self.saved.text = f"Last recording: {last}" if last and not recording else ""
        if self._error:
            self.status.text = self._error
        elif not phone:
            self.status.text = "This works on Android phones only."
        elif shown:
            self.status.text = "The SRB button is showing. Open any app to try it."
        elif allowed:
            self.status.text = "It is allowed, and off."
        else:
            self.status.text = ALLOW_STEPS

    # the answer can change outside this screen: Android's settings page, or
    # "Close floating button" on the button itself
    def on_pre_enter(self, *a):
        self.refresh()
        self._poll = self._poll or Clock.schedule_interval(self.refresh, 0.5)

    def on_leave(self, *a):
        if self._poll:
            self._poll.cancel()
            self._poll = None
