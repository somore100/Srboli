# screens/srboliai_popup.py - set up SrboliAI: what this computer can run, what
# it costs in disk space, download with progress and Cancel, use it, remove it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.spinner import Spinner

from core import srboliai_core as core
from core import theme


def _size(mb):
    return "%.1f GB" % (mb / 1000.0) if mb >= 1000 else "%d MB" % mb


def _text(text="", size=12, height=44, color=(0.9, 0.9, 0.9, 1)):
    lab = Label(text=text, font_size=sp(size), color=color, halign="left",
                valign="middle", size_hint_y=None, height=dp(height))
    lab.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    return lab


# The download belongs to the app, not to this window: closing it leaves the download
# running, and opening it again shows how far it is.
_job = {"thread": None, "cancel": None, "model": None, "text": "", "done": 0, "total": 0,
        "error": None, "finished": False}


def downloading():
    return _job["thread"] is not None and _job["thread"].is_alive()


class SrboliAIPopup(Popup):
    def __init__(self, on_use=None, **kw):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        super().__init__(title="SrboliAI", content=box, size_hint=(0.94, 0.88), **kw)
        self.on_use = on_use
        self.busy = False
        self._poll = None
        ram, cores = core.hardware()
        self.suggested = core.suggest(ram, cores)
        box.add_widget(_text("A small AI that runs on this computer. It can be wrong, "
                             "so check what it writes. Nothing you type is sent anywhere."))
        box.add_widget(_text("This computer has about %.0f GB of memory and %d processor "
                             "cores. Suggested: %s." % (ram, cores, core.MODELS[self.suggested]["label"])))
        self._names = {self._name(k): k for k in core.MODELS}
        self.pick = Spinner(text=self._name(self.suggested), values=list(self._names),
                            size_hint_y=None, height=dp(42), font_size=sp(13))
        self.pick.bind(text=lambda *a: self.refresh())
        box.add_widget(self.pick)
        self.info = _text(height=60, color=theme.MUTED)
        box.add_widget(self.info)
        self.bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(14))
        box.add_widget(self.bar)
        self.status = _text(height=60)
        box.add_widget(self.status)
        box.add_widget(BoxLayout())

        def button(text, fn, **more):
            b = Button(text=text, size_hint_y=None, height=dp(44), font_size=sp(13), **more)
            b.bind(on_release=lambda *a: fn())
            box.add_widget(b)
            return b
        self.get_btn = button("Download", self.download, background_color=theme.ACCENT)
        self.use_btn = button("Use this model", self.use)
        self.remove_btn = button("Remove this model", self.remove)
        self.cancel_btn = button("Cancel download", self.cancel)
        self.close_btn = button("Close", self.dismiss)
        self.bind(on_dismiss=lambda *a: self._stop_watching())
        if downloading():                        # opened again while one is running
            self.busy = True
            self.pick.text = self._name(_job["model"])
            self._watch()
        self.refresh()

    def _name(self, model_id):
        return core.MODELS[model_id]["label"]

    def model_id(self):
        return self._names[self.pick.text]

    def refresh(self):
        mid = self.model_id()
        have = core.ready(mid)
        m = core.MODELS[mid]
        self.info.text = ("Downloaded." if have else
                          "To download: %s." % _size(core.download_size(mid))) + \
            " Model licence: %s. It wants %s." % (
                m["licence"], "%d GB of memory or more" % m["min_ram"] if m["min_ram"]
                else "little memory")
        self.get_btn.disabled = self.busy or have
        self.use_btn.disabled = self.busy or not have
        self.remove_btn.disabled = self.busy or mid not in core.installed()
        self.pick.disabled = self.busy
        self.cancel_btn.disabled = not self.busy
        self.close_btn.text = "Close (the download goes on)" if self.busy else "Close"

    def download(self):
        if self.busy or downloading():
            return
        mid = self.model_id()
        cancel = threading.Event()
        _job.update(cancel=cancel, model=mid, text="Starting...", done=0, total=0, error=None,
                    finished=False)

        def progress(step, done, total):
            _job.update(text="%s: %s of %s" % (step, _size(done / 1e6), _size(total / 1e6)),
                        done=done, total=total)

        def work():
            try:
                core.install(mid, progress, cancel.is_set)
            except core.SrboliAIError as e:
                _job["error"] = str(e)
            _job["finished"] = True
        _job["thread"] = self.thread = threading.Thread(target=work, daemon=True)
        self.busy = True
        self.bar.value = 0
        self.status.text = _job["text"]
        self.thread.start()
        self.refresh()
        self._watch()

    def _watch(self):
        self.thread = _job["thread"]
        self._stop_watching()
        self._poll = Clock.schedule_interval(self._check, 0.25)
        self._check(0)

    def _stop_watching(self):
        if self._poll:
            self._poll.cancel()
            self._poll = None

    def _check(self, dt):
        if _job["finished"]:
            self._stop_watching()
            self._finished(_job["error"])
            return False
        self._progress(_job["text"], _job["done"], _job["total"])

    def _progress(self, text, done, total):
        self.status.text = text
        self.bar.value = done * 100 / total if total else 0

    def _finished(self, error):
        self.busy = False
        self.bar.value = 0 if error else 100
        self.status.text = error or "Ready. Press Use this model."
        self.refresh()

    def cancel(self):
        if self.busy and _job["cancel"] is not None:
            _job["cancel"].set()
            self.status.text = "Cancelling..."

    def use(self):
        if self.on_use:
            self.on_use(self.model_id())
        self.dismiss()

    def remove(self):
        core.remove(self.model_id())
        self.status.text = "Removed."
        self.refresh()
