# screens/srboliai_popup.py - set up SrboliAI: what this computer can run, what
# it costs in disk space, download with progress and Cancel, use it, remove it.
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


class SrboliAIPopup(Popup):
    def __init__(self, on_use=None, **kw):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        super().__init__(title="SrboliAI", content=box, size_hint=(0.94, 0.88), **kw)
        self.on_use = on_use
        self._cancel = threading.Event()
        self.busy = False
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
        self.close_btn = button("Close", self.close_or_cancel)
        self.bind(on_dismiss=lambda *a: self._cancel.set())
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
        self.close_btn.text = "Cancel download" if self.busy else "Close"

    def download(self):
        if self.busy:
            return
        mid = self.model_id()
        self.busy = True
        self._cancel = cancel = threading.Event()
        self.bar.value = 0
        self.status.text = "Starting..."
        self.refresh()
        shown = [""]

        def progress(step, done, total):
            text = "%s: %s of %s" % (step, _size(done / 1e6), _size(total / 1e6))
            if text != shown[0]:
                shown[0] = text
                Clock.schedule_once(lambda dt: self._progress(text, done, total))

        def work():
            try:
                core.install(mid, progress, cancel.is_set)
                error = None
            except core.SrboliAIError as e:
                error = str(e)
            Clock.schedule_once(lambda dt: self._finished(error))
        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def _progress(self, text, done, total):
        self.status.text = text
        self.bar.value = done * 100 / total if total else 0

    def _finished(self, error):
        self.busy = False
        self.bar.value = 0 if error else 100
        self.status.text = error or "Ready. Press Use this model."
        self.refresh()

    def use(self):
        if self.on_use:
            self.on_use(self.model_id())
        self.dismiss()

    def remove(self):
        core.remove(self.model_id())
        self.status.text = "Removed."
        self.refresh()

    def close_or_cancel(self):
        if self.busy:
            self._cancel.set()
            self.status.text = "Cancelling..."
        else:
            self.dismiss()
