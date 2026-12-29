# screens/refresher_panel.py - the "Srboli memory" tab of Cleanup: give back the memory Srboli itself is holding.
# Unloads tools you opened earlier and aren't using, drops image/text caches, clears Srboli's own
# cache files. It cannot close or clean OTHER apps (no program can do that on Android).
# Logic: core/refresher_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from core import refresher_core as core
from core import theme
from core.file_inspect_core import human_size
from screens.registry import LABELS, SCREENS

ACCENT = (0.2, 0.45, 0.75, 1)
NOTE = ("Android (and a normal PC account) won't let any app close other apps or clear "
        "their memory, so this only frees Srboli's own. To get a faster phone, close "
        "apps from the recent-apps screen, restart now and then, and keep some storage free.")


def _wrapped(text="", size=13, color=None, markup=False):
    lbl = Label(text=text, font_size=sp(size), halign="left", valign="top",
                size_hint_y=None, markup=markup, color=color or theme.TEXT)
    lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    lbl.bind(texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
    return lbl


class RefresherPanel(BoxLayout):
    """The unload-tools / clear-caches panel. `manager_fn` returns the ScreenManager
    (the panel lives inside Cleanup, which knows it only once it is on screen)."""

    def __init__(self, manager_fn, **kw):
        super().__init__(orientation="vertical", spacing=dp(6), **kw)
        self._manager_fn = manager_fn
        root = self
        self.info = _wrapped(size=14, markup=True)
        root.add_widget(self.info)

        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.go_btn = Button(text="Refresh now", font_size=sp(14), background_color=ACCENT)
        self.go_btn.bind(on_release=lambda *a: self.refresh(False))
        row.add_widget(self.go_btn)
        cache_btn = Button(text="Clear caches", font_size=sp(14))
        cache_btn.bind(on_release=lambda *a: self.clear_caches())
        row.add_widget(cache_btn)
        root.add_widget(row)
        every = Button(text="Free everything (unsaved work in tools is lost)",
                       size_hint_y=None, height=dp(40), font_size=sp(12))
        every.bind(on_release=lambda *a: self._confirm_everything())
        root.add_widget(every)

        sv = ScrollView()
        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        col.bind(minimum_height=col.setter("height"))
        self.result = _wrapped(size=13)
        col.add_widget(self.result)
        col.add_widget(_wrapped(NOTE, size=11, color=theme.MUTED))
        sv.add_widget(col)
        root.add_widget(sv)

    # ---- helpers ----
    @property
    def manager(self):
        return self._manager_fn()

    def _routes(self):
        return [r for r, _m, _c in SCREENS]

    def _label(self, route):
        return LABELS.get(route, route)

    def on_show(self):
        self.show_numbers()

    def show_numbers(self):
        dev = core.device_memory()
        mine = core.own_memory()
        sm = self.manager
        loaded = [r for r in self._routes() if sm and sm.has_screen(r)]
        lines = []
        if dev:
            total, avail = dev
            used = 100.0 * (total - avail) / total if total else 0
            lines.append(f"[b]Device memory[/b]  {human_size(total - avail)} used of "
                         f"{human_size(total)} ({used:.0f}%), {human_size(avail)} free")
        lines.append("[b]Srboli[/b]  " + (human_size(mine) if mine else "unknown")
                     + f" in use, {len(loaded)} of {len(SCREENS)} tools loaded")
        self.info.text = "\n".join(lines)

    def _report(self, rep):
        self.result.text = core.describe(rep, label=self._label, size=human_size)
        self.show_numbers()

    # ---- actions ----
    def refresh(self, everything):
        if not self.manager:
            return
        rep = core.refresh(self.manager, self._routes(), everything=everything)
        self._report(rep)

    def clear_caches(self):
        core.clear_kivy_caches()
        freed = core.clear_app_cache()
        core.collect_garbage()
        self.result.text = (f"Cleared {human_size(freed)} of cache files and the image/text "
                            "caches." if freed else
                            "Cleared the image/text caches. No cache files were stored.")
        self.show_numbers()

    def _confirm_everything(self):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(_wrapped("Every tool that isn't open now is unloaded, including editors "
                                "and canvases. Anything you haven't saved in them is lost. "
                                "Background tools (music, timers, transfers) are still kept.",
                                size=13))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        pop = Popup(title="Free everything?", content=box, size_hint=(0.9, 0.5))
        yes = Button(text="Free everything", background_color=ACCENT)
        no = Button(text="Cancel")

        def _yes(*a):
            pop.dismiss()
            self.refresh(True)
        yes.bind(on_release=_yes)
        no.bind(on_release=lambda *a: pop.dismiss())
        row.add_widget(yes)
        row.add_widget(no)
        box.add_widget(row)
        pop.open()
