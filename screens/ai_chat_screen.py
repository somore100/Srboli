# screens/ai_chat_screen.py - AI Chat: talk to one of your AIs (Settings > AI).
# A switcher at the top picks the AI; you can change it in the middle of a chat and
# the conversation goes to the new one. Chats stay in memory unless "Keep" is on.
# Logic: core/ai_chat_core.py. Needs the AI master switch (Settings) to be on.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import threading

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from core import ai_chat_core as C
from core import ai_core, theme
from core.keyboard_inset import KeyboardLift
from screens.scaffold import ToolScreen

ON = (0.25, 0.45, 0.80, 1)
OFF = (0.25, 0.25, 0.25, 1)
COLORS = {"user": (0.22, 0.30, 0.45, 1), "assistant": (0.17, 0.18, 0.21, 1),
          "error": (0.45, 0.20, 0.20, 1)}
WHO = {"user": "You", "assistant": "AI", "error": "Problem"}


def _bubble(role, text):
    box = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(8),
                    spacing=dp(2))
    from kivy.graphics import Color, RoundedRectangle
    with box.canvas.before:
        Color(*COLORS[role])
        rect = RoundedRectangle(radius=[dp(8)])
    box.bind(pos=lambda w, v: setattr(rect, "pos", v),
             size=lambda w, v: setattr(rect, "size", v))
    who = Label(text=WHO[role], font_size=sp(10), color=(0.75, 0.75, 0.8, 1),
                halign="left", size_hint_y=None, height=dp(14))
    who.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    body = Label(text=text, font_size=sp(14), halign="left", valign="top",
                 size_hint_y=None)
    body.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    body.bind(texture_size=lambda w, ts: setattr(w, "height", ts[1] + dp(4)))
    body.bind(height=lambda w, h: setattr(box, "height", h + dp(14) + dp(18) + dp(4)))
    box.add_widget(who)
    box.add_widget(body)
    box.body = body
    return box


class ChatInput(TextInput):
    """Enter sends, Shift+Enter starts a new line, Ctrl+Enter queues the message
    while the AI is still answering. On a phone Enter stays a new line (its
    keyboard has the Send button for the rest)."""
    on_send = None
    on_queue = None

    def keyboard_on_key_down(self, window, keycode, text, modifiers):
        enter = keycode[0] in (13, 271) or keycode[1] in ("enter", "numpadenter")
        if enter and platform != "android" and self.on_send:
            mods = set(modifiers or [])
            if "shift" in mods:
                return super().keyboard_on_key_down(window, keycode, text, modifiers)
            (self.on_queue if "ctrl" in mods and self.on_queue else self.on_send)()
            return True
        return super().keyboard_on_key_down(window, keycode, text, modifiers)


class AIChatScreen(ToolScreen):
    title = "AI Chat"

    def __init__(self, **kw):
        super().__init__(**kw)
        st = C.load_state()
        self.chat = C.Chat(st["messages"], st.get("summary", ""), st.get("summarized", 0))
        self.keep = st["keep"]
        self._profile = st["profile"]
        self._busy = False

        bar = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self.picker = Spinner(text="", font_size=sp(12))
        self.picker.bind(text=self._on_pick)
        self.new_btn = Button(text="New chat", size_hint_x=None, width=dp(86),
                              font_size=sp(12))
        self.new_btn.bind(on_release=lambda *a: self.new_chat())
        self.keep_btn = Button(text="Keep", size_hint_x=None, width=dp(64),
                               font_size=sp(12))
        self.keep_btn.bind(on_release=lambda *a: self.set_keep(not self.keep))
        self.copy_btn = Button(text="Copy", size_hint_x=None, width=dp(64),
                               font_size=sp(12))
        self.copy_btn.bind(on_release=lambda *a: self.copy_chat())
        for w in (self.picker, self.new_btn, self.keep_btn, self.copy_btn):
            bar.add_widget(w)
        self.body.add_widget(bar)

        self.sv = ScrollView(do_scroll_x=False)
        self.grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.sv.add_widget(self.grid)
        self.body.add_widget(self.sv)

        self.status = Label(text="", font_size=sp(11), size_hint_y=None,
                            height=dp(20), color=theme.SUCCESS, halign="left")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)

        self.attached = []          # [(name, text)] going with the next message
        self._last_files = []
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.row = row
        self.attach_btn = Button(text="+", size_hint=(None, None), size=(dp(44), dp(44)),
                                 font_size=sp(20), pos_hint={"y": 0})
        self.attach_btn.bind(on_release=lambda *a: self.choose_file())
        self.input = ChatInput(hint_text="Message", multiline=True, font_size=sp(14),
                               padding=[dp(14), dp(13), dp(14), dp(8)])
        self.input.on_send = lambda: self.send()
        self.input.on_queue = lambda: self.queue_message()
        self._queued = []
        self.input.bind(minimum_height=self._fit_input)
        self.send_btn = Button(text="Send", size_hint=(None, None), size=(dp(64), dp(44)),
                               font_size=sp(13), background_color=ON)
        self.send_btn.bind(on_release=lambda *a: self.send())
        row.add_widget(self.attach_btn)
        row.add_widget(self.input)
        row.add_widget(self.send_btn)
        self.body.add_widget(row)
        self._lift = KeyboardLift(self.children[0])
        self._lift.watch(self.input)
        self._sync_keep()
        self.refresh_profiles()
        self.render()

    def _fit_input(self, *a):
        """One line to start with, growing as you type (up to about five lines)."""
        self.row.height = max(dp(48), min(dp(130), self.input.minimum_height + dp(4)))

    # ----- attaching a file -----
    def choose_file(self):
        if self.attached:                       # the button is an "x" now
            self.attached = []
            self._show_attached()
            self.status.text = "Attachment removed."
            return
        if self.input.disabled:
            return
        try:
            from core.android_storage import shared_storage_root
            start = shared_storage_root()
        except Exception:
            start = "."
        chooser = FileChooserIconView(path=start)
        use = Button(text="Attach this file", size_hint_y=None, height=dp(44))
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        lay.add_widget(use)
        pop = Popup(title="Choose a text file", content=lay, size_hint=(0.94, 0.92))

        def chosen(*a):
            if not chooser.selection:
                return
            pop.dismiss()
            self.attach(chooser.selection[0])
        use.bind(on_release=chosen)
        pop.open()

    def attach(self, path):
        try:
            name, text = C.read_attachment(path, max(2000, C.ATTACH_ROOM // 2))
        except ValueError as e:
            self.status.color = (1, 0.6, 0.5, 1)
            self.status.text = str(e)
            return
        self.attached = [(name, text)]       # one at a time keeps the request small
        self._show_attached()

    def _show_attached(self):
        if self.attached:
            self.status.color = theme.SUCCESS
            self.status.text = "Attached: " + ", ".join(n for n, _ in self.attached)
            self.attach_btn.text = "x"
        else:
            self.attach_btn.text = "+"

    # ----- the AI picker -----
    def _cfg(self):
        return ai_core.load()

    def refresh_profiles(self):
        cfg = self._cfg()
        self._labels = [(ai_core.profile_label(p), p["id"]) for p in cfg["profiles"]
                        if not ai_core.problem(ai_core.view(cfg, p["id"]))]
        ids = [i for _, i in self._labels]
        if self._profile not in ids:
            self._profile = cfg["active"] if cfg["active"] in ids else (ids[0] if ids else "")
        self._loading = True
        self.picker.values = [t for t, _ in self._labels]
        self.picker.text = next((t for t, i in self._labels if i == self._profile),
                                "No AI set up")
        self._loading = False
        ready = bool(cfg["enabled"] and self._labels)
        self.send_btn.disabled = not ready
        self.input.disabled = not ready
        self.attach_btn.disabled = not ready
        if not cfg["enabled"]:
            self.status.color = (1, 0.8, 0.5, 1)
            self.status.text = "AI is off. Turn it on in Settings > AI."
        elif not self._labels:
            self.status.color = (1, 0.8, 0.5, 1)
            self.status.text = "No AI is filled in yet. Add one in Settings > AI."
        elif self.status.text.startswith(("AI is off", "No AI")):
            self.status.text = ""

    def _on_pick(self, *a):
        if getattr(self, "_loading", True):
            return
        pid = next((i for t, i in self._labels if t == self.picker.text), None)
        if pid:
            self._profile = pid
            self._persist()

    def on_pre_enter(self, *a):
        self.refresh_profiles()

    # ----- chat -----
    def render(self):
        self.grid.clear_widgets()
        if not self.chat.messages:
            hint = Label(text="Ask anything. Switch AI at the top whenever you like.",
                         font_size=sp(12), color=(0.6, 0.6, 0.6, 1), size_hint_y=None,
                         height=dp(40))
            self.grid.add_widget(hint)
        for i, m in enumerate(self.chat.messages):
            if i == self.chat.summarized and self.chat.summary:
                note = Label(text="Everything above is now sent to the AI as a short summary.",
                             font_size=sp(11), color=theme.MUTED, size_hint_y=None, height=dp(24))
                self.grid.add_widget(note)
            self.grid.add_widget(_bubble(m["role"], C.shown(m)))
        Clock.schedule_once(self._scroll_end, 0.05)

    def queue_message(self):
        """Ctrl+Enter: while the AI is answering, keep this message and send it
        as soon as the answer is in. When it is idle, it is just Send."""
        if not self._busy:
            return self.send()
        text = self.input.text.strip()
        if text:
            self._queued.append(text)
            self.input.text = ""
            self.status.text = f"Queued ({len(self._queued)}): it goes out after this answer."

    def _scroll_end(self, *a):
        """Newest at the bottom once the chat fills the page; a short chat stays at the top."""
        self.sv.scroll_y = 0 if self.grid.height > self.sv.height else 1

    def send(self, text=None):
        if self._busy:
            return
        text = (self.input.text if text is None else text).strip()
        if not text and not self.attached:
            return
        if self.input.disabled:
            return
        self._busy = True
        self.input.text = ""
        self.send_btn.disabled = True
        self.status.color = theme.SUCCESS
        self.status.text = "Waiting for the AI..."
        profile = self._profile
        # show the question right away
        files, self._last_files = self.attached, self.attached
        self.attached = []
        self._show_attached()
        self.status.text = "Waiting for the AI..."
        self.grid.add_widget(_bubble("user", C.shown(
            {"content": text, "text": text, "files": [n for n, _ in files]})))
        Clock.schedule_once(self._scroll_end, 0.05)

        def run():
            err = None
            try:
                self.chat.ask(text, profile=profile, files=files)
            except ai_core.AIError as e:
                err = str(e)
            except Exception as e:                       # never crash the app
                err = f"Something went wrong: {e}"
                self.chat.messages.append({"role": "error", "content": err})
            Clock.schedule_once(lambda dt: self._done(err))

        threading.Thread(target=run, daemon=True).start()

    def _done(self, err):
        self._busy = False
        self.send_btn.disabled = False
        self.status.text = ""
        self.render()
        self._persist()
        if not err and self._queued:
            nxt = self._queued.pop(0)
            Clock.schedule_once(lambda dt: self.send(nxt), 0.1)
            return
        if err:
            self.status.color = (1, 0.6, 0.5, 1)
            self.status.text = "Failed. Press Send to ask again, or switch AI."
            self.input.text = self.chat.retry_text()
            self.attached = self._last_files
            self._show_attached()
            self.render()

    def new_chat(self):
        if self._busy:
            return
        self.chat.clear()
        self.render()
        self._persist()
        self.status.text = ""

    def copy_chat(self):
        Clipboard.copy(self.chat.as_text())
        self.status.color = theme.SUCCESS
        self.status.text = "Chat copied."

    # ----- keeping -----
    def set_keep(self, on):
        self.keep = bool(on)
        self._sync_keep()
        self._persist()
        self.status.color = theme.SUCCESS
        self.status.text = ("Chat is saved on this device." if on
                            else "Chat is kept in memory only. The saved copy was removed.")

    def _sync_keep(self):
        self.keep_btn.background_color = ON if self.keep else OFF

    def _persist(self):
        C.save_state(self.keep, self.chat.messages, self._profile,
                     self.chat.summary, self.chat.summarized)
