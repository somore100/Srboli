# screens/ai_settings.py - the "AI" block of the Settings screen.
# Master switch (off by default); under it the provider, address, model, key,
# which tools may use the AI, a Test button. While the switch is off the rest
# is greyed out and the tools show no AI buttons at all.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from core import ai_core

KEY_ROW_H = dp(36)


def _label(text, size=11, color=(0.7, 0.7, 0.7, 1), height=None):
    lbl = Label(text=text, font_size=sp(size), halign="left", valign="middle",
                color=color, size_hint_y=None, height=height or dp(24))
    lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    return lbl


class AISettings(BoxLayout):
    def __init__(self, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(6),
                         **kw)
        self.bind(minimum_height=self.setter("height"))
        self._cfg = ai_core.load()
        self._loading = True

        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        self.master = CheckBox(active=self._cfg["enabled"], size_hint=(None, None),
                               size=(dp(26), dp(26)))
        head.add_widget(self.master)
        head.add_widget(_label("Turn on AI features. Off = no AI buttons "
                               "anywhere, nothing is ever sent.", 12,
                               (1, 1, 1, 1), dp(44)))
        self.add_widget(head)

        from core import srboliai_core
        if srboliai_core.engine_for():
            own = Button(text="SrboliAI: set up the model that runs on this computer...",
                         font_size=sp(12), size_hint_y=None, height=dp(42))
            own.bind(on_release=lambda *a: self._srboliai())
            self.add_widget(own)

        self.body = BoxLayout(orientation="vertical", size_hint_y=None,
                              spacing=dp(6))
        self.body.bind(minimum_height=self.body.setter("height"))
        self.add_widget(self.body)
        b = self.body

        b.add_widget(_label("Your AIs (each one is a service or model you can use):",
                            12, (1, 1, 1, 1)))
        self._pid = self._cfg["active"]
        self.profile = Spinner(text="", font_size=sp(12), size_hint_y=None,
                               height=dp(38))
        b.add_widget(self.profile)
        prow = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        self.new_btn = Button(text="New AI", font_size=sp(12))
        self.default_btn = Button(text="Make default", font_size=sp(12))
        self.del_btn = Button(text="Delete", font_size=sp(12))
        for w in (self.new_btn, self.default_btn, self.del_btn):
            prow.add_widget(w)
        b.add_widget(prow)
        self.preset = Spinner(text="Add from a list (OpenAI, Gemini, LM Studio...)",
                              values=[n for n, _p, _u in ai_core.PRESETS], font_size=sp(12),
                              size_hint_y=None, height=dp(38))
        b.add_widget(self.preset)
        if platform != "android":
            found = Button(text="Find AI apps and models on this computer...", font_size=sp(12),
                           size_hint_y=None, height=dp(38))
            found.bind(on_release=lambda *a: self.find_local())
            b.add_widget(found)
        b.add_widget(_label("Name:", 11))
        self.name = TextInput(multiline=False, font_size=sp(12),
                              size_hint_y=None, height=dp(36))
        b.add_widget(self.name)

        row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
        row.add_widget(_label("Provider:", 12, (1, 1, 1, 1), dp(38)))
        self.provider = Spinner(
            text=ai_core.PROVIDER_LABELS[ai_core.active_profile(self._cfg)["provider"]],
            values=[ai_core.PROVIDER_LABELS[p] for p in ai_core.PROVIDERS
                    if not (p == "srboliai" and platform == "android")],
            font_size=sp(12), size_hint_x=0.7)
        row.add_widget(self.provider)
        b.add_widget(row)

        b.add_widget(_label("Address:", 11))
        self.url = TextInput(multiline=False, font_size=sp(12),
                             size_hint_y=None, height=dp(36))
        b.add_widget(self.url)
        b.add_widget(_label("Model name (e.g. llama3.2, gpt-4o-mini, "
                            "claude-haiku-4-5):", 11))
        self.model = TextInput(multiline=False, font_size=sp(12),
                               size_hint_y=None, height=dp(36))
        b.add_widget(self.model)
        self.list_btn = Button(text="Choose from the models it offers...", font_size=sp(12),
                               size_hint_y=None, height=dp(36))
        self.list_btn.bind(on_release=lambda *a: self.choose_model())
        b.add_widget(self.list_btn)

        self.key_box = BoxLayout(orientation="vertical", size_hint_y=None,
                                 spacing=dp(6))
        self.key_box.bind(minimum_height=self.key_box.setter("height"))
        self.key_box.add_widget(_label("API key (kept on this device only):", 11))
        self.key = TextInput(multiline=False, password=True, font_size=sp(12),
                             size_hint_y=None, height=dp(36))
        self.key_box.add_widget(self.key)
        b.add_widget(self.key_box)

        b.add_widget(_label("How it answers (empty = the usual):", 12, (1, 1, 1, 1)))
        self.opts = {}
        for key, text, hint in (
                ("temperature", "Temperature (0 = careful, 1+ = creative)", "0.2"),
                ("context", "Context size in tokens (longer chats before summarizing)", "8192"),
                ("max_tokens", "Longest chat answer in tokens", "2048")):
            r = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
            r.add_widget(_label(text, 11, height=dp(36)))
            box = TextInput(multiline=False, hint_text=hint, font_size=sp(12),
                            size_hint_x=None, width=dp(92))
            self.opts[key] = box
            r.add_widget(box)
            b.add_widget(r)

        b.add_widget(_label("Which tools may use the AI:", 12, (1, 1, 1, 1)))
        self.tool_boxes = {}
        self.tool_profile = {}
        for key, text in ai_core.TOOLS.items():
            r = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(8))
            cb = CheckBox(active=self._cfg["tools"].get(key, False),
                          size_hint=(None, None), size=(dp(24), dp(24)))
            self.tool_boxes[key] = cb
            r.add_widget(cb)
            r.add_widget(_label(text, 11, (0.9, 0.9, 0.9, 1), dp(34)))
            sp_ = Spinner(text="Default AI", font_size=sp(10), size_hint_x=0.42)
            self.tool_profile[key] = sp_
            sp_.bind(text=lambda w, v, k=key: self._on_tool_profile(k, v))
            r.add_widget(sp_)
            b.add_widget(r)

        self.privacy = _label("", 10, (1, 0.8, 0.5, 1), dp(60))
        b.add_widget(self.privacy)

        btns = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.test_btn = Button(text="Test connection", font_size=sp(12))
        self.save_btn = Button(text="Save", font_size=sp(12),
                               background_color=(0.2, 0.55, 0.2, 1))
        btns.add_widget(self.test_btn)
        btns.add_widget(self.save_btn)
        b.add_widget(btns)
        guide = Button(text=("Use Ollama from your computer..." if platform == "android"
                             else "Help me set up Ollama..."), font_size=sp(12),
                       size_hint_y=None, height=dp(38))
        guide.bind(on_release=lambda *a: self._guide())
        b.add_widget(guide)
        self.status = _label("", 11, (0.8, 0.8, 0.8, 1), dp(40))
        b.add_widget(self.status)

        self.master.bind(active=self._on_master)
        self.provider.bind(text=self._on_provider)
        self.profile.bind(text=self._on_profile)
        self.preset.bind(text=self._on_preset)
        self.new_btn.bind(on_release=lambda *a: self._new())
        self.default_btn.bind(on_release=lambda *a: self._make_default())
        self.del_btn.bind(on_release=lambda *a: self._delete())
        self.test_btn.bind(on_release=self._test)
        self.save_btn.bind(on_release=lambda *a: self._save(True))
        self._refresh_profiles()
        self._fill()
        self._loading = False
        self._apply_master()

    # ── form <-> config ──────────────────────────────────────────────────
    def _prof(self):
        return ai_core.get_profile(self._cfg, self._pid) or ai_core.active_profile(self._cfg)

    def _labels(self):
        """[(spinner text, profile id)] - the default one is marked."""
        out = []
        for pr in self._cfg["profiles"]:
            t = ai_core.profile_label(pr)
            if pr["id"] == self._cfg["active"]:
                t += " - default"
            out.append((t, pr["id"]))
        return out

    def _refresh_profiles(self):
        was = self._loading
        self._loading = True
        labels = self._labels()
        self.profile.values = [t for t, _ in labels]
        self.profile.text = next((t for t, i in labels if i == self._pid), "")
        for tool, spn in self.tool_profile.items():
            spn.values = ["Default AI"] + [t for t, _ in labels]
            pid = self._cfg["tool_profiles"].get(tool, "")
            spn.text = next((t for t, i in labels if i == pid), "Default AI")
        self._loading = was

    def _current_provider(self):
        for p, label in ai_core.PROVIDER_LABELS.items():
            if label == self.provider.text:
                return p
        return "ollama"

    def _fill(self):
        pr = self._prof()
        was = self._loading
        self._loading = True
        self.name.text = pr["name"]
        self.provider.text = ai_core.PROVIDER_LABELS[pr["provider"]]
        self.url.text = pr["url"]
        self.model.text = pr["model"]
        self.key.text = pr["api_key"] if pr["provider"] not in ("ollama", "srboliai") else ""
        for key, box in self.opts.items():
            box.text = str(pr.get(key) or "") if pr.get(key) != 0 else ""
        own = pr["provider"] == "srboliai"
        self.url.disabled = self.model.disabled = own
        self._loading = was
        local = pr["provider"] in ("ollama", "srboliai")
        self.key_box.opacity = 0 if local else 1
        self.key_box.disabled = local
        self.key_box.height = 0 if local else dp(24 + 36 + 6)
        self.privacy.text = (
            "Your text never leaves this computer." if own else
            "Your text stays on the computer that runs Ollama. If that is "
            "another PC, anything sent to it crosses your network as plain "
            "http." if local else
            "Text you send is uploaded to this service and handled under its "
            "terms. It may cost money. Never put a key you can't revoke here.")

    def _store(self):
        """The form goes into the profile being edited."""
        pr = self._prof()
        p = self._current_provider()
        pr["provider"] = p
        pr["name"] = self.name.text.strip() or ai_core.PROVIDER_LABELS[p]
        pr["url"] = self.url.text.strip()
        pr["model"] = self.model.text.strip()
        pr["api_key"] = self.key.text.strip() if p not in ("ollama", "srboliai") else ""
        pr.update(ai_core.options({k: box.text for k, box in self.opts.items()}))

    # -- adding and choosing ------------------------------------------------
    def add_ai(self, name, provider, url, model=""):
        """A new profile with its address filled in; it becomes the one shown."""
        self._store()
        pr = ai_core.new_profile(provider, name, url, model)
        self._cfg["profiles"].append(pr)
        self._pid = pr["id"]
        self._refresh_profiles()
        self._fill()
        return pr

    def _on_preset(self, spinner, text):
        row = next((r for r in ai_core.PRESETS if r[0] == text), None)
        if row is None:
            return
        spinner.text = "Add from a list (OpenAI, Gemini, LM Studio...)"
        self.add_ai(*row)
        self.status.text = f"{row[0]} added. Fill in the key if it needs one, pick a model, Save."
        if ai_core.EXAMPLE_PC in row[2]:
            self.status.text = (f"{row[0]} added. Put your computer's address in place of "
                                f"{ai_core.EXAMPLE_PC}, pick a model, Save.")

    def _choices(self, title, rows):
        """A scrolling list of buttons; rows are (text, function)."""
        from kivy.uix.popup import Popup
        from kivy.uix.scrollview import ScrollView
        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        col.bind(minimum_height=col.setter("height"))
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(col)
        outer = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        outer.add_widget(sv)
        close = Button(text="Close", size_hint_y=None, height=dp(42))
        outer.add_widget(close)
        pop = Popup(title=title, content=outer, size_hint=(0.94, 0.88))
        close.bind(on_release=lambda *a: pop.dismiss())
        for text, fn in rows:
            if fn is None:
                col.add_widget(_label(text, 12, (1, 1, 1, 1), dp(32)))
                continue
            btn = Button(text=text, font_size=sp(12), size_hint_y=None, height=dp(42),
                         shorten=True, shorten_from="center")
            btn.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(12), None)))
            btn.bind(on_release=lambda w, f=fn: (pop.dismiss(), f()))
            col.add_widget(btn)
        pop.open()
        return pop

    def _later(self, work, done):
        def run():
            try:
                result, error = work(), None
            except Exception as e:
                result, error = None, str(e)
            Clock.schedule_once(lambda dt: done(result, error))
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def choose_model(self):
        cfg = self._collect()
        cfg = ai_core.view(dict(cfg, active=cfg["active"]), self._pid)
        self.status.text = "Asking for the list of models..."

        def done(names, error):
            if error or not names:
                self.status.text = error or "It lists no models."
                return
            self.status.text = f"{len(names)} models."
            self._choices("Choose a model", [(n, lambda m=n: setattr(self.model, "text", m))
                                             for n in names[:300]])
        self._later(lambda: ai_core.list_models(cfg), done)

    def find_local(self):
        from core import local_ai, srboliai_core
        self.status.text = "Looking..."

        def done(found, error):
            if error:
                self.status.text = error
                return
            servers, files = found
            rows = []
            for app, provider, url, models in servers:
                rows.append((f"{app} is running:", None))
                rows += [(m, lambda a=app, p=provider, u=url, m=m: self.use_local(a, p, u, m))
                         for m in models[:40]]
            if files and srboliai_core.engine_for():
                extra = "" if srboliai_core.server_path() else \
                    f" (first use downloads SrboliAI's {srboliai_core.engine_for()[2]} MB engine)"
                rows.append((f"Model files on the disk{extra}:", None))
                rows += [(f"{path.rsplit('/', 1)[-1]}  ({size / 1e9:.1f} GB)",
                          lambda p=path: self.use_file(p)) for path, size in files]
            if not rows:
                self.status.text = ("Nothing found. Start LM Studio's server (or Ollama), "
                                    "then look again.")
                return
            self.status.text = "Tap one to use it."
            self._choices("On this computer", rows)
        self._later(lambda: (local_ai.find_servers(), local_ai.find_files()), done)

    def use_local(self, app, provider, url, model):
        self.add_ai(f"{app}: {model}"[:60], provider, url, model)
        self.status.text = "Added. Press Save (and Make default to use it everywhere)."

    def use_file(self, path):
        """Run a model another app downloaded with SrboliAI's own engine."""
        from core import srboliai_core

        def add():
            self.add_ai("SrboliAI: " + path.rsplit("/", 1)[-1][:40], "srboliai",
                        ai_core.DEFAULT_URLS["srboliai"], path)
            self.status.text = "Added. Press Save (and Make default to use it everywhere)."
        if srboliai_core.server_path():
            return add()
        self.status.text = "Downloading the engine..."
        self._later(lambda: srboliai_core.install(None),
                    lambda r, error: setattr(self.status, "text", error) if error else add())

    def _on_tool_profile(self, tool, text):
        if self._loading:
            return
        pid = next((i for t, i in self._labels() if t == text), "")
        if pid:
            self._cfg["tool_profiles"][tool] = pid
        else:
            self._cfg["tool_profiles"].pop(tool, None)

    def _collect(self):
        """The form as a config dict (not saved)."""
        import json
        self._store()
        cfg = json.loads(json.dumps(self._cfg))
        cfg["enabled"] = self.master.active
        cfg["tools"] = {k: cb.active for k, cb in self.tool_boxes.items()}
        return ai_core.set_view(cfg)

    def _on_provider(self, *a):
        if self._loading:
            return
        pr = self._prof()
        new = self._current_provider()
        if new == pr["provider"]:
            return
        pr["provider"] = new
        if not self.url.text.strip() or self.url.text.strip() in ai_core.DEFAULT_URLS.values():
            self.url.text = ai_core.DEFAULT_URLS[new]
        pr["url"] = self.url.text.strip()
        pr["model"] = self.model.text.strip()
        pr["api_key"] = self.key.text.strip() if new != "ollama" else ""
        self._fill()

    def _on_profile(self, *a):
        if self._loading:
            return
        pick = next((i for t, i in self._labels() if t == self.profile.text), None)
        if pick is None or pick == self._pid:
            return
        self._store()
        self._pid = pick
        self._refresh_profiles()
        self._fill()

    def _new(self):
        self._store()
        pr = ai_core.new_profile(ai_core.FIRST_PROVIDER, "New AI")
        self._cfg["profiles"].append(pr)
        self._pid = pr["id"]
        self._refresh_profiles()
        self._fill()
        self.status.text = "New AI added. Fill it in, then Save."

    def _make_default(self):
        self._store()
        self._cfg["active"] = self._pid
        self._refresh_profiles()
        self.status.text = "This is now the default AI. Press Save."

    def _delete(self):
        if len(self._cfg["profiles"]) <= 1:
            self.status.text = "Keep at least one AI."
            return
        gone = self._pid
        self._cfg["profiles"] = [p for p in self._cfg["profiles"] if p["id"] != gone]
        if self._cfg["active"] == gone:
            self._cfg["active"] = self._cfg["profiles"][0]["id"]
        self._cfg["tool_profiles"] = {t: i for t, i in self._cfg["tool_profiles"].items()
                                      if i != gone}
        self._pid = self._cfg["active"]
        self._refresh_profiles()
        self._fill()
        self.status.text = "Deleted. Press Save to keep that."

    def _on_master(self, *a):
        self._apply_master()
        if not self._loading:
            self._save(False)

    def _apply_master(self):
        on = self.master.active
        self.body.disabled = not on
        self.body.opacity = 1 if on else 0.35

    def _save(self, say=True):
        cfg = self._collect()
        ok = ai_core.save(cfg)
        if ok:
            self._cfg = cfg
            self._refresh_profiles()
        if say or not ok:
            why = ai_core.problem(cfg)
            self.status.text = (
                "Couldn't save the settings." if not ok else
                "Saved." + (f" Not usable yet: {why}" if why else
                            " The AI buttons appear in the ticked tools."))
        return ok

    def _test(self, *a):
        cfg = self._collect()
        self.status.text = "Testing..."
        self.test_btn.disabled = True

        def run():
            ok, msg = ai_core.test_connection(cfg)

            def show(dt):
                self.test_btn.disabled = False
                self.status.text = ("OK: " if ok else "Failed: ") + msg
            Clock.schedule_once(show)

        threading.Thread(target=run, daemon=True).start()

    # ── SrboliAI ─────────────────────────────────────────────────────────
    def _srboliai(self):
        from screens.srboliai_popup import SrboliAIPopup
        pop = SrboliAIPopup(on_use=self.use_srboliai)
        pop.open()
        return pop

    def use_srboliai(self, model_id):
        """Make SrboliAI the default AI, on, for every tool."""
        import json
        cfg = self._collect()
        pr = next((p for p in cfg["profiles"] if p["provider"] == "srboliai"), None)
        if pr is None:
            pr = ai_core.new_profile("srboliai")
            cfg["profiles"].append(pr)
        pr.update(name=ai_core.PROVIDER_LABELS["srboliai"], model=model_id,
                  url=ai_core.DEFAULT_URLS["srboliai"], api_key="")
        cfg["active"] = pr["id"]
        cfg["enabled"] = True
        cfg["tools"] = {t: True for t in ai_core.TOOLS}
        cfg["tool_profiles"] = {}
        ai_core.set_view(cfg)
        if not ai_core.save(cfg):
            self.status.text = "Couldn't save the settings."
            return
        self._cfg = json.loads(json.dumps(cfg))
        self._pid = pr["id"]
        self._loading = True
        self.master.active = True
        for tool, box in self.tool_boxes.items():
            box.active = True
        self._refresh_profiles()
        self._fill()
        self._loading = False
        self._apply_master()
        self.status.text = "SrboliAI is now your AI."

    # ── Ollama set-up guide ──────────────────────────────────────────────
    def _guide(self):
        """Shows what this computer can run and the exact steps. Nothing is
        installed for you."""
        import sys
        from kivy.core.clipboard import Clipboard
        from kivy.uix.popup import Popup
        from kivy.uix.scrollview import ScrollView
        from kivy.utils import platform

        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6),
                        padding=dp(6))
        col.bind(minimum_height=col.setter("height"))
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(col)
        outer = BoxLayout(orientation="vertical", spacing=dp(6))
        outer.add_widget(sv)

        def line(text, size=12, color=(0.9, 0.9, 0.9, 1), h=None):
            lbl = _label(text, size, color, h or dp(24))
            lbl.height = h or dp(24)
            lbl.bind(texture_size=lambda w, ts: setattr(w, "height", max(dp(24), ts[1] + dp(6))))
            col.add_widget(lbl)
            return lbl

        if platform == "android":
            line("A phone is too small to run a useful model well. Run Ollama "
                 "on your PC instead (open this guide on the PC for the steps), "
                 "start it so it accepts the network "
                 "(set OLLAMA_HOST=0.0.0.0), and put the PC's address here, "
                 "e.g. http://192.168.1.20:11434 (same Wi-Fi). Or use an API key.")
            model = "llama3.2:3b"
        else:
            try:
                try:
                    import psutil
                    total = psutil.virtual_memory().total
                except ImportError:
                    from core import psutil_lite
                    total = psutil_lite.virtual_memory().total
                ram = total / 1024 ** 3 or 8
            except Exception:
                ram = 8
            model, why = ai_core.suggest_model(ram)
            line(f"This computer has about {ram:.0f} GB of memory. Suggested "
                 f"model: {model} ({why}).")
            state = line("Checking for Ollama...", 12, (0.7, 0.7, 0.7, 1))
            for text, cmd in ai_core.install_steps(sys.platform, model):
                line(text)
                if cmd:
                    box = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
                    ti = TextInput(text=cmd, readonly=True, multiline=False,
                                   font_size=sp(12))
                    cp = Button(text="Copy", size_hint_x=None, width=dp(70),
                                font_size=sp(12))
                    cp.bind(on_release=lambda i, c=cmd: Clipboard.copy(c))
                    box.add_widget(ti)
                    box.add_widget(cp)
                    col.add_widget(box)

            def check():
                found, up, models = ai_core.ollama_state(self.url.text.strip() or None)
                msg = ("Ollama is installed" if found else "Ollama was not found on this computer")
                msg += (f"; the server is running, models: {', '.join(models) or 'none yet'}."
                        if up else "; the server is not answering (start it with: ollama serve).")
                Clock.schedule_once(lambda dt: setattr(state, "text", msg))
            threading.Thread(target=check, daemon=True).start()

        use = Button(text=f"Use {model} here", size_hint_y=None, height=dp(42),
                     background_color=(0.2, 0.55, 0.2, 1))
        close = Button(text="Close", size_hint_y=None, height=dp(42))
        outer.add_widget(use)
        outer.add_widget(close)
        pop = Popup(title="Set up Ollama", content=outer, size_hint=(0.94, 0.88))

        def apply(*_):
            self.provider.text = ai_core.PROVIDER_LABELS["ollama"]
            if platform != "android":
                self.url.text = ai_core.DEFAULT_URLS["ollama"]
            self.model.text = model
            self.status.text = "Filled in. Press Test connection once Ollama has the model."
            pop.dismiss()

        use.bind(on_release=apply)
        close.bind(on_release=lambda *a: pop.dismiss())
        pop.open()
