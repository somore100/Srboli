# screens/device_share_screen.py - send files and text to another device on the
# same network (core/share_core.py does the work).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup

from core import share_core as core
from core.export_core import export_dir
from screens.scaffold import ToolScreen

SHOWN = 6                       # file names listed before "and N more"


def _button(text, fn, height=44, **kw):
    b = Button(text=text, size_hint_y=None, height=dp(height), font_size=sp(14), **kw)
    b.bind(on_release=lambda *a: fn())
    return b


def _words(text="", size=13):
    lbl = Label(text=text, font_size=sp(size), size_hint_y=None, halign="left", valign="middle")
    lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
             texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
    return lbl


def amount(size):
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def listed(names):
    more = len(names) - SHOWN
    return "\n".join(names[:SHOWN]) + (f"\nand {more} more" if more > 0 else "")


def spaced(code):
    return f"{code[:3]} {code[3:]}"


class _Hearing:
    """Android drops broadcasts while the screen is idle unless this is held."""

    def __init__(self):
        self.lock = None
        if "ANDROID_ARGUMENT" in os.environ:
            try:
                from jnius import autoclass
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                self.lock = activity.getSystemService("wifi").createMulticastLock("srboli-share")
                self.lock.acquire()
            except Exception as e:
                print(f"multicast lock: {e}")

    def release(self):
        if self.lock is not None:
            try:
                self.lock.release()
            except Exception as e:
                print(f"multicast lock: {e}")
            self.lock = None


class DeviceShareScreen(ToolScreen):
    title = "Device Share"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.paths = []
        self.received = []
        self.received_text = ""
        self.mode = "send"
        self.receiver = self.sender = self.popup = self.hearing = None
        self.folder = os.path.join(export_dir(), "Srboli received")
        self.input = TextInput(hint_text="Or type text to send")
        self.address = TextInput(hint_text="Address, if it is not found", multiline=False,
                                 size_hint_y=None, height=dp(40))
        self.draw()

    # ── layout ──
    def draw(self):
        self.body.clear_widgets()
        tabs = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        for mode, text in (("send", "Send"), ("receive", "Receive")):
            tabs.add_widget(_button(f"[b]{text}[/b]" if mode == self.mode else text,
                                    lambda m=mode: self.show(m), markup=True))
        self.body.add_widget(tabs)
        self.status = _words()
        self.bar = ProgressBar(max=1, size_hint_y=None, height=dp(12), opacity=0)
        self.bar.bind(value=lambda w, v: setattr(w, "opacity", 1 if v else 0))
        missing = core.available()
        if missing:
            self.body.add_widget(_words(missing))
            return
        for w in self._send_page() if self.mode == "send" else self._receive_page():
            self.body.add_widget(w)
        self.body.add_widget(self.status)
        self.body.add_widget(self.bar)
        if self.mode == "receive":
            self.body.add_widget(Widget())      # everything starts at the top (Send: the
                                                # text box takes the spare room)

    def _send_page(self):
        self.chosen = _words()
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        row.add_widget(_button("Choose files", self.choose))
        row.add_widget(_button("Clear", self.clear, size_hint_x=0.4))
        self._show_chosen()
        for w in (self.input, self.address):
            if w.parent:
                w.parent.remove_widget(w)
        self.found = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.found.bind(minimum_height=self.found.setter("height"))
        typed = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        typed.add_widget(self.address)
        typed.add_widget(_button("Send there", self.send_typed, 40, size_hint_x=0.4))
        return [self.chosen, row, self.input,
                _words("On the other device: Device Share > Receive. Then:"),
                _button("Find devices", self.find), self.found, typed]

    def _receive_page(self):
        if self.receiver is None:
            return [_words("Both devices must be on the same network. Nothing is accepted "
                           "until you say yes, and files go to:\n" + self.folder),
                    _button("Start receiving", self.start_receiving)]
        ip = core.local_ip()
        where = f"{ip}:{self.receiver.port}" if ip else "no network found"
        return [_words(f"Waiting as \"{self.receiver.name}\"\nAddress: {where}", 15),
                _words("Files go to:\n" + self.folder),
                _button("Stop receiving", self.stop_receiving)]

    def show(self, mode):
        self.mode = mode
        self.draw()

    def on_leave(self, *a):
        if self.receiver is not None:       # never left listening unseen
            self.stop_receiving()

    # ── what to send ──
    def choose(self):
        from screens.vault_screen import pick_files
        pick_files("Files to send", "Add these", self.add)

    def add(self, paths):
        self.paths = list(dict.fromkeys(self.paths + [p for p in paths if os.path.isfile(p)]))
        self.mode = "send"
        self.draw()

    def clear(self):
        self.paths = []
        self._show_chosen()

    def _show_chosen(self):
        if not self.paths:
            self.chosen.text = "No files chosen."
            return
        total = sum(os.path.getsize(p) for p in self.paths if os.path.isfile(p))
        self.chosen.text = (f"{len(self.paths)} file(s), {amount(total)}:\n"
                            + listed([os.path.basename(p) for p in self.paths]))

    # ── sending ──
    def find(self):
        import threading
        self.found.clear_widgets()
        self.status.text = "Looking..."
        found, status = self.found, self.status

        def look():
            try:
                devices = core.find()
            except OSError:
                devices = []
            Clock.schedule_once(lambda dt: self._found(devices, found, status))
        threading.Thread(target=look, daemon=True).start()

    def _found(self, devices, found, status):
        found.clear_widgets()
        for d in devices:
            found.add_widget(_button(f"Send to {d['name']}  ({d['host']})",
                                     lambda d=d: self.send(d["host"], d["port"])))
        status.text = "" if devices else ("Nothing found. Is the other one on Receive? You can "
                                          "also type the address it shows.")

    def send_typed(self):
        host, _, port = self.address.text.strip().partition(":")
        if not host or (port and not port.isdigit()):
            self.status.text = "Type the address the other device shows."
            return
        self.send(host, int(port or core.PORT))

    def send(self, host, port):
        if self.sender is not None:
            self.status.text = "Already sending."
            return
        core.vault_crypto.prepare()
        sender = core.Sender(host, port, self.paths, self.input.text)
        sender.tell = lambda event, value: Clock.schedule_once(
            lambda dt: self._sending(sender, event, value))
        self.sender = sender
        self.bar.value = 0
        self.status.text = "Connecting..."
        sender.start()

    def _sending(self, sender, event, value):
        if sender is not self.sender:
            return
        if event == "code":
            self._ask(f"The other device should show\n\n[b][size={int(sp(30))}]{spaced(value)}"
                      "[/size][/b]\n\nSend only if it is the same.",
                      "Same - send", "Cancel", sender.answer)
        elif event == "waiting":
            self.status.text = "Waiting for the other device to accept..."
        elif event == "progress":
            self.bar.value = value
            self.status.text = f"Sending... {value:.0%}"
        else:
            self._close_popup()
            self.sender = None
            self.status.text = "Sent." if event == "done" else value

    # ── receiving ──
    def start_receiving(self):
        core.vault_crypto.prepare()
        try:
            self.receiver = core.Receiver(
                self.folder, lambda event, value, incoming: Clock.schedule_once(
                    lambda dt: self._receiving(event, value, incoming)))
        except (core.ShareError, OSError) as e:
            self.status.text = str(e)
            return
        self.hearing = _Hearing()
        self.draw()

    def stop_receiving(self):
        self.receiver.stop()
        self.receiver = None
        if self.hearing is not None:
            self.hearing.release()
        self.draw()

    def _receiving(self, event, value, incoming):
        if event == "hello":
            self.status.text = f"{value['name']} is connecting. Code: {spaced(value['code'])}"
        elif event == "offer":
            what = []
            if value["files"]:
                total = sum(size for _n, size in value["files"])
                what.append(f"{len(value['files'])} file(s), {amount(total)}:\n"
                            + listed([escape_markup(n) for n, _s in value["files"]]))
            if value["text"]:
                what.append(f"Text, {value['text']} characters")
            self._ask(f"{escape_markup(value['name'])} wants to send:\n" + "\n".join(what)
                      + f"\n\nCode: [b][size={int(sp(30))}]{spaced(value['code'])}[/size][/b]",
                      "Accept", "Refuse", incoming.answer)
        elif event == "progress":
            self.bar.value = value
            self.status.text = f"Receiving... {value:.0%}"
        elif event == "done":
            self.received, self.received_text = value["files"], value["text"]
            self.status.text = (f"Saved {len(value['files'])} file(s) in {self.folder}"
                                if value["files"] else "Text received.")
            if value["text"]:
                self._show_text(value["text"])
        else:
            self._close_popup()
            self.status.text = value

    def send_out(self):
        return {"files": self.received, "text": self.received_text or self.input.text}

    # ── popups ──
    def _close_popup(self):
        if self.popup is not None:
            self.popup.dismiss()
            self.popup = None

    def _ask(self, message, yes, no, answer):
        """One question that has to be answered; names in it are already escaped."""
        self._close_popup()
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        lbl = Label(text=message, markup=True, halign="center", valign="middle",
                    size_hint_y=None)
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                 texture_size=lambda w, v: setattr(w, "height", v[1]))
        page = ScrollView(do_scroll_x=False)
        page.add_widget(lbl)
        box.add_widget(page)
        pop = Popup(title="Device Share", content=box, size_hint=(0.9, 0.7),
                    auto_dismiss=False)

        def reply(said):
            self._close_popup()
            answer(said)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        row.add_widget(_button(yes, lambda: reply(True), 48))
        row.add_widget(_button(no, lambda: reply(False), 48))
        box.add_widget(row)
        pop.reply = reply
        self.popup = pop
        pop.open()

    def _show_text(self, text):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        box.add_widget(TextInput(text=text, readonly=True))
        pop = Popup(title="Received text", content=box, size_hint=(0.92, 0.7))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(_button("Copy", lambda: Clipboard.copy(text)))
        row.add_widget(_button("Close", pop.dismiss))
        box.add_widget(row)
        pop.open()
