# screens/video_dl_screen.py - Video Downloader: paste a link, pick a quality and a
# folder, download with yt-dlp (core/video_dl_core.py). yt-dlp isn't bundled; the
# screen explains how to get it. Downloads run in a thread and can be cancelled.
import os
import threading
import time

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

import app_data
from core import android_media
from core import android_storage
from core import page_save
from core import theme
from core import video_dl_core as core
from core.jsonio import read_json, write_json_atomic
from screens.scaffold import ToolScreen

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ


def _settings_path():
    return os.path.join(app_data.get_data_dir(), "video_dl", "settings.json")


def _default_folder():
    try:
        from core.export_core import export_dir
        return export_dir()
    except Exception:
        return os.path.expanduser("~")


def _wrap(text, size=12, color=(0.85, 0.87, 0.92, 1), markup=False):
    lab = Label(text=text, font_size=sp(size), color=color, markup=markup,
                halign="left", valign="top", size_hint_y=None)
    lab.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
             texture_size=lambda w, v: setattr(w, "height", v[1] + dp(4)))
    return lab


class VideoDlScreen(ToolScreen):
    title = "Video Downloader"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._cancel = threading.Event()
        self._busy = False
        st = read_json(_settings_path(), {}) or {}
        self.folder = st.get("folder") or _default_folder()
        fmt = st.get("format") if st.get("format") in core.FORMATS else core.DEFAULT_FORMAT
        root = self.body

        root.add_widget(_wrap("[b]Note:[/b] " + core.TERMS_NOTE, 11,
                              (0.95, 0.80, 0.40, 1), markup=True))

        urow = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
        self.url_in = TextInput(hint_text="Paste video links, one per line (https://...)",
                                font_size=sp(14))
        paste = Button(text="Paste", size_hint_x=None, width=dp(72), font_size=sp(12))
        paste.bind(on_release=lambda *a: self.paste())
        urow.add_widget(self.url_in)
        urow.add_widget(paste)

        def grow(box, needed):                  # one line, up to about four
            urow.height = min(max(needed, dp(44)), dp(110))
        self.url_in.bind(minimum_height=grow)
        root.add_widget(urow)

        orow = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        self.fmt = Spinner(text=fmt, values=list(core.FORMATS), font_size=sp(12))
        self.fmt.bind(text=lambda *a: self._save())
        orow.add_widget(self.fmt)
        pick = Button(text="Folder...", size_hint_x=None, width=dp(96), font_size=sp(12))
        pick.bind(on_release=lambda *a: self.choose_folder())
        orow.add_widget(pick)
        root.add_widget(orow)
        self.folder_lbl = _wrap("", 11, (0.62, 0.66, 0.75, 1))
        root.add_widget(self.folder_lbl)

        brow = BoxLayout(size_hint_y=None, height=dp(46), spacing=theme.PAD["s"])
        self.go_btn = Button(text="Download", font_size=sp(14), background_color=theme.ACCENT)
        self.go_btn.bind(on_release=lambda *a: self.start())
        self.cancel_btn = Button(text="Cancel", font_size=sp(13), size_hint_x=0.4,
                                 disabled=True)
        self.cancel_btn.bind(on_release=lambda *a: self.cancel())
        brow.add_widget(self.go_btn)
        brow.add_widget(self.cancel_btn)
        root.add_widget(brow)

        pages = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        for label, whole in (("Save the page itself (HTML)", False),
                             ("Page + styles and pictures", True)):
            page = Button(text=label, font_size=sp(13), halign="center", valign="middle")
            page.bind(size=lambda w, v: setattr(w, "text_size", v))
            page.bind(on_release=lambda w, full=whole: self.save_page(full))
            pages.add_widget(page)
        root.add_widget(pages)

        self.get_btn = Button(size_hint_y=None, height=0, font_size=sp(13),
                              opacity=0, disabled=True)
        self.get_btn.bind(on_release=lambda *a: self.get_program())
        root.add_widget(self.get_btn)

        self.bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(14))
        root.add_widget(self.bar)
        self.status = _wrap("", 12)
        root.add_widget(self.status)
        self.open_btn = Button(text="Open the video", size_hint_y=None, height=0, font_size=sp(13),
                               opacity=0, disabled=True)
        self.open_btn.bind(on_release=lambda *a: self.open_last())
        root.add_widget(self.open_btn)
        self.last_file = ""
        root.add_widget(BoxLayout())              # spare room at the bottom
        self._show_folder()
        self.refresh_backend()

    # ── state
    def _offer_program(self, kind, where):
        """A button to get yt-dlp, or to update the copy Srboli downloaded."""
        text = ""
        if core.asset_for():
            if not kind:
                text = "Download yt-dlp"
            elif where == core.own_program():
                text = "Update yt-dlp (try this if a site stops working)"
        self.get_btn.text = text
        self.get_btn.height = dp(40) if text else 0
        self.get_btn.opacity = 1 if text else 0
        self.get_btn.disabled = not text

    def get_program(self):
        if self._busy:
            return
        self._busy, self.get_btn.disabled = True, True
        self._cancel.clear()
        self.cancel_btn.disabled = False
        self._say("Downloading yt-dlp...")

        def progress(done, total):
            if total:
                Clock.schedule_once(lambda dt: setattr(self.bar, "value", done * 100 / total))

        def work():
            try:
                core.install_program(progress, self._cancel.is_set)
                error = None
            except Exception as e:
                error = str(e)
            Clock.schedule_once(lambda dt: self._got_program(error))

        self.program_thread = threading.Thread(target=work, daemon=True)
        self.program_thread.start()

    def _got_program(self, error):
        self._busy, self.cancel_btn.disabled, self.bar.value = False, True, 0
        self.refresh_backend()
        if error:
            self._say(error, (1, 0.6, 0.55, 1))

    def refresh_backend(self):
        kind, where = core.backend()
        self._offer_program(kind, where)
        self.available = bool(kind)
        if not kind:
            self.go_btn.disabled = True
            self._say(core.install_hint(ON_ANDROID), (1, 0.6, 0.55, 1))
            return
        self.go_btn.disabled = self._busy
        how = f"yt-dlp {where}" if kind == "module" else f"yt-dlp program ({where})"
        if core.has_ffmpeg():
            extra = ""
        elif ON_ANDROID:            # nothing to install there
            extra = "  On a phone videos come as one ready file (often up to 720p)."
        else:
            extra = "  No ffmpeg: get it in Settings > Helper programs for HD."
        self._say(f"Ready - using {how}.{extra}", (0.62, 0.66, 0.75, 1))

    def _say(self, text, color=(0.85, 0.87, 0.92, 1)):
        self.status.text = text
        self.status.color = color

    def _show_folder(self):
        self.folder_lbl.text = "Saves to: " + android_storage.friendly(self.folder)

    def _offer_open(self, show):
        self.open_btn.height = dp(42) if show else 0
        self.open_btn.opacity = 1 if show else 0
        self.open_btn.disabled = not show

    def open_last(self):
        if not android_media.view_file(self.last_file):
            self._say("No app on this phone could open it.", (1, 0.6, 0.55, 1))

    def _save(self):
        try:
            write_json_atomic(_settings_path(), {"folder": self.folder, "format": self.fmt.text})
        except OSError:
            pass

    def save_page(self, whole=False):
        url = core.clean_url(self.url_in.text)
        if not url:
            self._say("Paste a page link first.", (1, 0.6, 0.55, 1))
            return
        folder = self.folder
        self._say("Saving the page...")

        def work():
            try:
                os.makedirs(folder, exist_ok=True)
                more = ""
                if whole:
                    saved, got, missed = page_save.save_whole_page(
                        url, folder, progress=lambda n: Clock.schedule_once(
                            lambda dt: self._say(f"Saving the page... {n} files")))
                    more = f" with {got} files beside it" + (f" ({missed} could not be had)" if missed else "")
                else:
                    saved = page_save.save_page(url, folder)
                if ON_ANDROID:
                    android_media.scan_file(saved)
                message, color = f"Saved {android_storage.friendly(saved)}{more}", (0.6, 0.9, 0.6, 1)
            except (page_save.PageError, OSError) as e:
                message, color = str(e), (1, 0.6, 0.55, 1)
            Clock.schedule_once(lambda dt: self._say(message, color))

        self.page_thread = threading.Thread(target=work, daemon=True)
        self.page_thread.start()

    def paste(self):
        urls = core.all_urls(Clipboard.paste() or "")
        if urls:                                # added to the list, not over it
            have = core.all_urls(self.url_in.text)
            self.url_in.text = "\n".join(have + [u for u in urls if u not in have])
        else:
            self._say("The clipboard has no link in it.", (1, 0.6, 0.55, 1))

    def choose_folder(self):
        from screens.backup_screen import pick_folder
        pick_folder("Save videos to", self.folder, self.set_folder)

    def set_folder(self, folder):
        if folder and os.path.isdir(folder):
            self.folder = folder
            self._show_folder()
            self._save()

    # ── downloading
    def start(self, *a):
        if self._busy or not self.available:
            return
        urls = core.all_urls(self.url_in.text)
        if not urls:
            self._say("Paste a link that starts with https:// first.", (1, 0.6, 0.55, 1))
            return
        self._busy = True
        self._at, self._count, self._saved = 1, len(urls), 0
        self._cancel = cancel = threading.Event()       # one per run: an old run keeps its own
        self._run = token = getattr(self, "_run", 0) + 1
        self._started, self._progress_seen = time.monotonic(), False
        self.go_btn.disabled = True
        self.cancel_btn.disabled = False
        self.bar.value = 0
        self._offer_open(False)
        self._say("Starting... (looking up the video)")
        self._ticker = Clock.schedule_interval(self._tick, 1)
        self.job_thread = threading.Thread(
            target=self._worker, args=(urls, self.folder, self.fmt.text, token, cancel),
            daemon=True)
        self.job_thread.start()

    def _tick(self, dt):
        """Someone watching a silent screen cannot tell waiting from hanging."""
        if not self._busy or self._progress_seen:
            return
        seconds = int(time.monotonic() - self._started)
        text = f"{self._prefix()}Looking up the video... {seconds} s. Press Cancel to stop."
        if seconds >= 45:
            text += ("\nThe site is slow or is not answering. Some sites need yt-dlp "
                     "updated (Update yt-dlp).")
        self._say(text)

    def cancel(self):
        """Stops at once. A lookup that is stuck cannot be interrupted inside yt-dlp,
        so the screen lets go of it and ignores whatever it says later."""
        if self._busy:
            self._cancel.set()
            self._run += 1
            before = f" {self._saved} saved before that." if self._saved else ""
            self._done("", "Cancelled." + before)

    def _worker(self, urls, folder, label, token, cancel):
        """One link after another; one that fails does not stop the rest."""
        def current():
            return token == self._run

        def post(fn, *args):
            Clock.schedule_once(lambda dt: current() and fn(*args), 0)
        paths, failed = [], []
        for at, url in enumerate(urls, 1):
            if cancel.is_set():
                break
            post(self._next, at)
            try:
                path = core.download(url, folder, label, cancel=cancel,
                                     on_progress=lambda p: post(self._on_progress, p),
                                     on_line=lambda t: post(self._on_line, t))
                paths.append(path)
                if len(urls) > 1:
                    post(self._got_one, url, path)
            except core.Cancelled:
                post(self._done, "", "Cancelled.")
                return
            except Exception as e:
                failed.append((url, str(e) or type(e).__name__))
        if len(urls) > 1:
            post(self._batch_done, len(urls), paths, failed)
        elif failed:
            post(self._done, "", failed[0][1])
        elif paths:
            post(self._done, paths[0], None)

    def _next(self, at):
        self._at, self.bar.value = at, 0
        self._started, self._progress_seen = time.monotonic(), False

    def _got_one(self, url, path):
        """Out of the box as soon as it is saved: what stays is what is left to do."""
        self._saved += 1
        self.url_in.text = "\n".join(u for u in core.all_urls(self.url_in.text) if u != url)
        if ON_ANDROID and path:
            android_media.scan_file(path)

    def _prefix(self):
        return f"{self._at} of {self._count}: " if self._count > 1 else ""

    def _finish(self):
        ticker = getattr(self, "_ticker", None)
        if ticker:
            ticker.cancel()
        self._busy = False
        self.cancel_btn.disabled = True
        self.go_btn.disabled = not self.available

    def _batch_done(self, count, paths, failed):
        self._finish()
        text = f"Saved {len(paths)} of {count} in {android_storage.friendly(self.folder)}"
        if failed:
            text += "\nNot saved (the links are still in the box):"
            text += "".join(f"\n{url[:60]}: {why[:120]}" for url, why in failed[:5])
        self.bar.value = 100 if paths else 0
        self.last_file = paths[-1] if paths else ""
        self._offer_open(ON_ANDROID and bool(self.last_file))
        self._say(text, (1, 0.6, 0.55, 1) if failed else (0.5, 0.86, 0.58, 1))

    def _on_line(self, text):
        if text.startswith("[download] Destination:"):
            self._progress_seen = True          # no longer "looking up"
            text = "Downloading..."
        self._say(self._prefix() + text)

    def _on_progress(self, p):
        self._progress_seen = True
        self.bar.value = p.get("percent", 0)
        self._say(self._prefix() + "Downloading  " + core.progress_text(p))

    def _done(self, path, error):
        self._finish()
        if error:
            self._say(error, (1, 0.6, 0.55, 1))
            return
        self.bar.value = 100
        self.last_file = path
        name = os.path.basename(path) if path else "the video"
        name = "".join(c for c in name if ord(c) <= 0xFFFF)     # emoji draw as boxes
        where = android_storage.friendly(os.path.dirname(path) or self.folder)
        if ON_ANDROID and path:
            android_media.scan_file(path)
            where += "\nIt is also in Gallery and My Files."
            self._offer_open(True)
        self._say(f"Saved {name}\nin {where}", (0.5, 0.86, 0.58, 1))
        self.url_in.text = ""
