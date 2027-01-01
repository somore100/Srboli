# screens/video_dl_screen.py - Video Downloader: paste a link, pick a quality and a
# folder, download with yt-dlp (core/video_dl_core.py). yt-dlp isn't bundled; the
# screen explains how to get it. Downloads run in a thread and can be cancelled.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading
import time

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

import app_data
from core import android_keepalive
from core import android_media
from core import android_storage
from core import fonts
from core import page_save
from core import theme
from core import video_dl_core as core
from core.jsonio import read_json, write_json_atomic
from screens.scaffold import ToolScreen
from screens.send_to import SendButton

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ


STALL_SECONDS = 90          # silent this long: go on to the next link
TIDY_SECONDS = 1800         # joining or converting says nothing while it works
STALLED = "No answer for too long - skipped."
_TIDY = ("[Merger", "[ExtractAudio", "[Fixup", "[VideoConvertor", "Download finished")


def _settings_path():
    return os.path.join(app_data.get_data_dir(), "video_dl", "settings.json")


def _downloads():
    try:
        from core.export_core import export_dir
        return export_dir()
    except Exception:
        return os.path.expanduser("~")


def _default_folder(kind="Videos"):
    return os.path.join(_downloads(), "Srboli", kind)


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
        saved = st.get("folder")
        # a default that was only written down is not a choice: it must still follow the format
        if saved in (_default_folder(), _default_folder("Music")) or (saved == _downloads() and not st.get("chosen")):
            saved = None
        self._chosen = bool(saved)
        fmt = st.get("format") if st.get("format") in core.FORMATS else core.DEFAULT_FORMAT
        self.folder = saved or self._kind_folder(fmt)
        self._paused = False
        self._done_urls, self._failed, self._retried = set(), {}, set()
        self._paths, self._current = [], ""
        self._lists_ok, self._asking = set(), None      # lists you agreed to
        root = self.body

        root.add_widget(_wrap("[b]Note:[/b] " + core.TERMS_NOTE, 11,
                              (0.95, 0.80, 0.40, 1), markup=True))

        urow = BoxLayout(spacing=theme.PAD["s"])     # takes all the spare height
        self.url_in = TextInput(hint_text="Paste video links, one per line (https://...)",
                                font_size=sp(14))
        side = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(72),
                         spacing=theme.PAD["s"])
        paste = Button(text="Paste", size_hint_y=None, height=dp(44), font_size=sp(12))
        paste.bind(on_release=lambda *a: self.paste())
        clear = Button(text="Clear", size_hint_y=None, height=dp(44), font_size=sp(12))
        clear.bind(on_release=lambda *a: setattr(self.url_in, "text", ""))
        side.add_widget(paste)
        side.add_widget(clear)
        side.add_widget(BoxLayout())
        urow.add_widget(self.url_in)
        urow.add_widget(side)
        root.add_widget(urow)

        orow = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        self.fmt = Spinner(text=fmt, values=core.choices(core.has_ffmpeg()), font_size=sp(12))
        if fmt not in self.fmt.values:
            self.fmt.text = core.DEFAULT_FORMAT
        self.fmt.bind(text=lambda *a: self._format_changed())
        orow.add_widget(self.fmt)
        pick = Button(text="Folder...", size_hint_x=None, width=dp(96), font_size=sp(12))
        pick.bind(on_release=lambda *a: self.choose_folder())
        orow.add_widget(pick)
        root.add_widget(orow)
        self.folder_lbl = _wrap("", 11, (0.62, 0.66, 0.75, 1))
        root.add_widget(self.folder_lbl)

        rrow = BoxLayout(size_hint_y=None, height=dp(30), spacing=theme.PAD["s"])
        self.remove_box = CheckBox(active=st.get("remove_done", True), size_hint_x=None, width=dp(36))
        self.remove_box.bind(active=lambda *a: self._save())
        tick = Label(text="Remove each link from the box once it is saved", font_size=sp(12),
                     halign="left", valign="middle")
        tick.bind(size=lambda w, v: setattr(w, "text_size", v))
        rrow.add_widget(self.remove_box)
        rrow.add_widget(tick)
        root.add_widget(rrow)

        brow = BoxLayout(size_hint_y=None, height=dp(46), spacing=theme.PAD["s"])
        self.go_btn = Button(text="Download", font_size=sp(14), background_color=theme.ACCENT)
        self.go_btn.bind(on_release=lambda *a: self.start())
        self.pause_btn = Button(text="Pause", font_size=sp(13), size_hint_x=0.3, disabled=True)
        self.pause_btn.bind(on_release=lambda *a: self.resume() if self._paused else self.pause())
        self.skip_btn = Button(text="Skip", font_size=sp(13), size_hint_x=0.3, disabled=True)
        self.skip_btn.bind(on_release=lambda *a: self.skip())
        self.cancel_btn = Button(text="Cancel", font_size=sp(13), size_hint_x=0.3,
                                 disabled=True)
        self.cancel_btn.bind(on_release=lambda *a: self.cancel())
        brow.add_widget(self.go_btn)
        brow.add_widget(self.pause_btn)
        brow.add_widget(self.skip_btn)
        brow.add_widget(self.cancel_btn)
        root.add_widget(brow)

        pages = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        for label, whole in (("Save the page itself (HTML)", False),
                             ("Page + styles and pictures", True)):
            page = Button(text=label, font_size=sp(13))     # the theme fits long text itself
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
        self.send_btn = SendButton(self, "video_dl")
        root.add_widget(self.send_btn)
        self.last_file = ""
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
            elif kind == "program":
                # the computer's own may be unable to pose as a browser
                text = "Download Srboli's yt-dlp (try this if a site refuses)"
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
        if kind == "module" and not ON_ANDROID and core.missing_solver():
            extra += ('\nYouTube may refuse downloads until its solver is added: '
                      'pip install -U "yt-dlp[default]" (needs Node.js or Deno).')
        self._say(f"Ready - using {how}.{extra}", (0.62, 0.66, 0.75, 1))

    def _say(self, text, color=(0.85, 0.87, 0.92, 1)):
        text = fonts.drawable(text)                 # titles carry emoji and Japanese
        text, self.status.markup = fonts.markup(text)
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

    def _kind_folder(self, label):
        sound = core.FORMATS.get(label, ("", ""))[1] in ("audio", "mp3")
        return _default_folder("Music" if sound else "Videos")

    def _format_changed(self):
        if not self._chosen:            # sound goes to Music, videos to Videos
            self.folder = self._kind_folder(self.fmt.text)
            self._show_folder()
        self._save()

    def _save(self):
        try:
            write_json_atomic(_settings_path(), {"folder": self.folder, "format": self.fmt.text,
                                                 "chosen": self._chosen,
                                                 "remove_done": self.remove_box.active})
        except OSError:
            pass

    def save_page(self, whole=False):
        url = core.clean_url(self.url_in.text)
        if not url:
            self._say("Paste a page link first.", (1, 0.6, 0.55, 1))
            return
        # web pages are not videos: without a folder of your choice, they get their own
        folder = self.folder if self._chosen else _default_folder("Pages")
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
        start = self.folder                 # the default one is made on first use
        while not os.path.isdir(start) and os.path.dirname(start) != start:
            start = os.path.dirname(start)
        pick_folder("Save downloads to", start, self.set_folder)

    def set_folder(self, folder):
        if folder and os.path.isdir(folder):
            self.folder, self._chosen = folder, True
            self._show_folder()
            self._save()

    # ── downloading
    # One link at a time, chosen from the box when the one before it ends, so links
    # pasted or deleted during a run count.
    def start(self, *a):
        if self._busy or not self.available:
            return
        if not core.all_urls(self.url_in.text):
            self._say("Paste a link that starts with https:// first.", (1, 0.6, 0.55, 1))
            return
        self._busy, self._paused = True, False
        self._done_urls, self._failed, self._retried, self._paths = set(), {}, set(), []
        self._lists_ok = set()
        self.go_btn.disabled = True
        self.pause_btn.disabled = self.skip_btn.disabled = self.cancel_btn.disabled = False
        self.pause_btn.text = "Pause"
        self._offer_open(False)
        self.send_btn.set_files([])
        self._ticker = Clock.schedule_interval(self._tick, 1)
        self._ticked = time.monotonic()
        android_keepalive.downloading(True)      # phones: carries on behind other apps
        self._next_link()

    def _waiting(self):
        return [u for u in core.all_urls(self.url_in.text)
                if u not in self._done_urls and u not in self._failed]

    def _next_link(self):
        queue = self._waiting()
        if not queue:                           # the ones that may work now: once more
            again = [u for u, why in self._failed.items()
                     if u not in self._retried and u in core.all_urls(self.url_in.text)
                     and (why == STALLED or "403" in why or "timed out" in why)]
            for url in again:
                self._retried.add(url)
                del self._failed[url]
            queue = self._waiting()
        if not queue:
            self._finish_run()
            return
        self._current = queue[0]
        self._cancel = cancel = threading.Event()       # one per link: an old one keeps its own
        cancel.keep_partial = False
        self._run = token = getattr(self, "_run", 0) + 1
        self._started = self._heard = time.monotonic()
        self._progress_seen = self._tidying = False
        self.bar.value = 0
        self._say(self._prefix() + "Starting... (looking up the video)")
        self.job_thread = threading.Thread(
            target=self._worker, args=(self._current, self.folder, self.fmt.text, token, cancel),
            daemon=True)
        self.job_thread.start()

    def _worker(self, url, folder, label, token, cancel):
        def post(fn, *args):
            Clock.schedule_once(lambda dt: token == self._run and fn(*args), 0)
        try:
            if url not in self._lists_ok:
                found = core.list_info(url, cancel)
                if cancel.is_set():
                    raise core.Cancelled()
                if found:
                    post(self._ask_list, url, *found)
                    return
                post(self._looked)      # the look does not count as silence
            path = core.download(url, folder, label, cancel=cancel,
                                 on_progress=lambda p: post(self._on_progress, p),
                                 on_line=lambda t: post(self._on_line, t))
            post(self._link_saved, url, path)
        except core.Cancelled:
            post(self._stopped)
        except Exception as e:
            post(self._link_failed, url, str(e) or type(e).__name__)

    def _looked(self):
        self._heard = time.monotonic()

    def _ask_list(self, url, count, title):
        """The link is a channel, playlist or search page: nothing until you say so."""
        many = f"more than {core.LIST_LIMIT}" if count > core.LIST_LIMIT else str(count)
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        text = f"This link is a list of {many} videos, not one video."
        if title:
            text += f"\n\n{title[:90]}"
        box.add_widget(_wrap(text, 14))
        box.add_widget(BoxLayout())
        yes = Button(text="Download all of them", size_hint_y=None, height=dp(46),
                     background_color=theme.ACCENT)
        no = Button(text="Skip this link", size_hint_y=None, height=dp(46))
        box.add_widget(yes)
        box.add_widget(no)
        popup = Popup(title="Download a whole list?", content=box, size_hint=(0.9, None),
                      height=dp(290), auto_dismiss=False)

        def answer(all_of_it):
            popup.dismiss()
            self._asking = None
            self._heard = self._started = time.monotonic()
            if all_of_it:
                self._lists_ok.add(url)
                self._next_link()
            else:
                self._link_failed(url, "It is a list, and you chose not to download it.")
        yes.bind(on_release=lambda *a: answer(True))
        no.bind(on_release=lambda *a: answer(False))
        self._asking = popup
        popup.yes, popup.no = yes, no
        self._say(self._prefix() + "Waiting for your answer...")
        popup.open()

    def _link_saved(self, url, path):
        self._done_urls.add(url)
        self._paths.append(path)
        if self.remove_box.active:              # what stays is what is left to do
            self._take_out(url)
        if ON_ANDROID and path:
            android_media.scan_file(path)
        self._next_link()

    def _take_out(self, url):
        self.url_in.text = "\n".join(u for u in core.all_urls(self.url_in.text) if u != url)

    def _link_failed(self, url, why):
        self._failed[url] = why
        self._next_link()

    def _drop_current(self):
        """Stop the thread on this link and ignore whatever it says later: a lookup
        stuck inside yt-dlp cannot be interrupted."""
        self._cancel.set()
        self._run += 1

    def skip(self, why="Skipped."):
        if not self._busy or self._paused:
            return
        self._drop_current()
        self._link_failed(self._current, why)

    def pause(self):
        if not self._busy or self._paused:
            return
        self._paused = True
        android_keepalive.downloading(False)
        self._cancel.keep_partial = True
        self._drop_current()
        self.pause_btn.text = "Continue"
        self.skip_btn.disabled = True
        self._say(self._prefix() + "Paused. The half-done file is kept. Press Continue.")

    def resume(self):
        if not self._paused:
            return
        self._paused = False
        android_keepalive.downloading(True)
        self.pause_btn.text = "Pause"
        self.skip_btn.disabled = False
        self._next_link()

    def cancel(self):
        if self._busy:
            self._drop_current()
            self._stopped()

    def _stopped(self):
        saved = f" {len(self._done_urls)} saved before that." if self._done_urls else ""
        self._finish()
        self.send_btn.set_files(self._paths)
        self._say("Cancelled." + saved, (1, 0.6, 0.55, 1))

    def _tick(self, dt):
        """Someone watching a silent screen cannot tell waiting from hanging."""
        if not self._busy or self._paused or self._asking:
            return
        now = time.monotonic()
        if now - self._ticked > 5:      # the app was asleep: that was not the site's silence
            self._heard = now
        self._ticked = now
        if now - self._heard > (TIDY_SECONDS if self._tidying else STALL_SECONDS):
            self.skip(STALLED)
            return
        if self._progress_seen:
            return
        seconds = int(now - self._started)
        text = f"{self._prefix()}Looking up the video... {seconds} s. Press Skip or Cancel."
        if seconds >= 45:
            text += (f"\nThe site is slow or is not answering. After {STALL_SECONDS} s of "
                     "silence Srboli skips it and tries once more at the end.")
        self._say(text)

    def _prefix(self):
        done = len(self._done_urls) + len(self._failed)
        count = done + len(self._waiting())
        return f"{done + 1} of {count}: " if count > 1 else ""

    def _finish(self):
        ticker = getattr(self, "_ticker", None)
        if ticker:
            ticker.cancel()
        self._busy = self._paused = False
        android_keepalive.downloading(False)
        self.pause_btn.text = "Pause"
        self.pause_btn.disabled = self.skip_btn.disabled = self.cancel_btn.disabled = True
        self.go_btn.disabled = not self.available

    def _finish_run(self):
        self._finish()
        saved, failed = len(self._done_urls), self._failed
        count = saved + len(failed)
        where = android_storage.friendly(self.folder)
        self.last_file = self._paths[-1] if self._paths else ""
        self.bar.value = 100 if saved else 0
        self._offer_open(ON_ANDROID and bool(self.last_file))
        self.send_btn.set_files(self._paths)
        if count == 1 and failed:
            self._say(next(iter(failed.values())), (1, 0.6, 0.55, 1))
            return
        if count == 1:
            name = os.path.basename(self.last_file) if self.last_file else "the video"
            text = f"Saved {name}\nin {where}"
        else:
            text = f"Saved {saved} of {count} in {where}"
        if failed:
            text += "\nNot saved (the links are still in the box):"
            text += "".join(f"\n{url[:60]}: {why[:120]}" for url, why in list(failed.items())[:8])
            if len(failed) > 8:
                text += f"\n...and {len(failed) - 8} more."
        if ON_ANDROID and saved:
            text += "\nIt is also in Gallery and My Files."
        self._say(text, (1, 0.6, 0.55, 1) if failed else (0.5, 0.86, 0.58, 1))

    def _on_line(self, text):
        self._heard = time.monotonic()
        self._tidying = text.startswith(_TIDY)
        for tag, words in (("[ExtractAudio] Destination:", "Converting the sound: "),
                           ("[Merger] Merging formats into", "Joining video and sound: ")):
            if text.startswith(tag):
                text = words + os.path.basename(text[len(tag):].strip().strip('"'))
        if text.startswith("[download] Destination:"):
            self._progress_seen = True          # no longer "looking up"
            text = "Downloading..."
        self._say(self._prefix() + text)

    def _on_progress(self, p):
        self._heard = time.monotonic()
        self._progress_seen, self._tidying = True, False
        self.bar.value = p.get("percent", 0)
        self._say(self._prefix() + "Downloading  " + core.progress_text(p))
