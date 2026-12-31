# tests/test_video_dl_screen.py - Video Downloader screen with a fake download.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock
from core import video_dl_core as core
from screens import video_dl_screen as vs


def wait(cond, secs=5):
    end = time.time() + secs
    while time.time() < end:
        Clock.tick()
        if cond():
            return True
        time.sleep(0.02)
    return False


core.backend = lambda: ("", "")
s = vs.VideoDlScreen(name="video_dl")
assert s.go_btn.disabled and "pip install yt-dlp" in s.status.text      # no yt-dlp: explains

core.backend = lambda: ("module", "2099.1.1")
out = tempfile.mkdtemp()
s.refresh_backend(); assert not s.go_btn.disabled and "2099.1.1" in s.status.text
s.set_folder(out); assert s.folder == out
s.fmt.text = "Sound only"
s2 = vs.VideoDlScreen(name="v2"); assert s2.folder == out and s2.fmt.text == "Sound only"   # remembered

found = {}
core.list_info = lambda url, cancel=None: found.get(url)     # no network in tests
calls = []
def fake(url, folder, label, on_progress=None, cancel=None, on_line=None):
    calls.append((url, folder, label))
    for pct in (10, 60, 100):
        on_progress({"percent": pct, "size": "1MiB", "speed": "", "eta": ""})
        if cancel.is_set():
            raise core.Cancelled()
        time.sleep(0.02)
    return os.path.join(folder, "Song [x].m4a")
core.download = fake
s.url_in.text = "nope"; s.start(); assert "https://" in s.status.text and not calls
s.url_in.text = "see https://site.test/v/1"; s.start()
assert wait(lambda: not s._busy), "download never finished"
assert calls == [("https://site.test/v/1", out, "Sound only")], calls
assert "Song [x].m4a" in s.status.text and s.bar.value == 100 and s.url_in.text == ""

def slow(url, folder, label, on_progress=None, cancel=None, on_line=None):
    while not cancel.is_set():
        time.sleep(0.01)
    raise core.Cancelled()
core.download = slow
s.url_in.text = "https://site.test/v/2"; s.start()
assert s._busy and not s.cancel_btn.disabled
s.cancel()
assert wait(lambda: not s._busy) and "Cancelled" in s.status.text

def broken(*a, **k):
    raise RuntimeError("That site isn't supported by yt-dlp.")
core.download = broken
s.url_in.text = "https://site.test/v/3"; s.start()
assert wait(lambda: not s._busy) and "isn't supported" in s.status.text and not s.go_btn.disabled
# several links at once: one that fails does not stop the others, and only it stays
done = []
def some(url, folder, label, on_progress=None, cancel=None, on_line=None):
    if url.endswith("bad"):
        raise RuntimeError("That site isn't supported by yt-dlp.")
    done.append(url)
    return os.path.join(folder, "a.mp4")
core.download = some
s.url_in.text = "https://site.test/a\nhttps://site.test/bad  https://site.test/b\nhttps://site.test/a"
s.start()
assert wait(lambda: not s._busy), "batch never finished"
assert done == ["https://site.test/a", "https://site.test/b"], done
assert "Saved 2 of 3" in s.status.text and s.url_in.text == "https://site.test/bad", (s.status.text, s.url_in.text)
from kivy.core.clipboard import Clipboard
Clipboard.paste = lambda: "https://site.test/c"
s.paste()
assert s.url_in.text == "https://site.test/bad\nhttps://site.test/c"

def idle():
    return wait(lambda: not s._busy)

# a link pasted during a run is picked up; with the box unticked links stay
order = []
def adds(url, folder, label, on_progress=None, cancel=None, on_line=None):
    order.append(url)
    if len(order) == 1:
        time.sleep(0.2)
    return os.path.join(folder, "a.mp4")
core.download = adds
s.remove_box.active = False
s.url_in.text = "https://site.test/1"; s.start()
s.url_in.text += "\nhttps://site.test/2"
assert idle() and order == ["https://site.test/1", "https://site.test/2"], order
assert s.url_in.text.count("https") == 2 and "Saved 2 of 2" in s.status.text, s.status.text
s.remove_box.active = True

# Skip leaves the stuck link and does the next; Pause keeps the half file, Continue redoes it
seen, flags = [], []
def stuck(url, folder, label, on_progress=None, cancel=None, on_line=None):
    seen.append(url)
    if url.endswith("hang"):
        cancel.wait(20); flags.append(cancel.keep_partial); raise core.Cancelled()
    return os.path.join(folder, "a.mp4")
core.download = stuck
s.url_in.text = "https://site.test/hang\nhttps://site.test/ok"; s.start()
assert wait(lambda: len(seen) == 1)
s.pause(); assert s._busy and s.pause_btn.text == "Continue" and s.skip_btn.disabled
assert wait(lambda: flags == [True])
s.resume(); assert wait(lambda: len(seen) == 2) and s.pause_btn.text == "Pause"
s.skip()
assert idle() and "Saved 1 of 2" in s.status.text and "Skipped" in s.status.text, s.status.text
assert s.url_in.text == "https://site.test/hang" and seen[-1].endswith("ok")

# a silent link is left after STALL_SECONDS and tried once more at the end
vs.STALL_SECONDS = 0.5
del seen[:]
s.url_in.text = "https://site.test/hang\nhttps://site.test/ok"; s.start()
assert wait(lambda: not s._busy, 12), "stalled link never left"
assert [u.rsplit("/", 1)[1] for u in seen] == ["hang", "ok", "hang"], seen
assert vs.STALLED in s.status.text
# videos get a folder of their own; a folder once picked by hand is left alone
from core.jsonio import write_json_atomic                     # noqa: E402

write_json_atomic(vs._settings_path(), {"folder": vs._downloads()})     # the old default
s3 = vs.VideoDlScreen(name="v3")
assert s3.folder == os.path.join(vs._downloads(), "Srboli", "Videos") and not s3._chosen
write_json_atomic(vs._settings_path(), {"folder": vs._downloads(), "chosen": True})
assert vs.VideoDlScreen(name="v4").folder == vs._downloads()
# sound goes to Music, unless a folder was picked by hand
videos, music = (os.path.join(vs._downloads(), "Srboli", k) for k in ("Videos", "Music"))
write_json_atomic(vs._settings_path(), {"folder": videos, "format": "MP3 (sound only)", "chosen": False})
s5 = vs.VideoDlScreen(name="v5")
assert s5.folder == music and not s5._chosen, s5.folder
s5.fmt.text = "Up to 720p"; assert s5.folder == videos
s5.fmt.text = "Sound only"; assert s5.folder == music
s6 = vs.VideoDlScreen(name="v6"); assert s6.folder == music and not s6._chosen   # not turned into a choice
s6.set_folder(out); s6.fmt.text = "Up to 720p"; assert s6.folder == out
print("video dl screen OK")

# a yt-dlp the computer has may lack what the downloaded one has: ours stays on offer
core.asset_for = lambda *a: "yt-dlp_linux"
s._offer_program("program", "/usr/bin/yt-dlp")
assert "Srboli's yt-dlp" in s.get_btn.text and not s.get_btn.disabled
s._offer_program("module", "2099.1.1")
assert s.get_btn.disabled

# a whole list is asked about first: no downloads it, yes does
got = []
core.download = lambda url, folder, label, **k: got.append(url) or os.path.join(folder, "a.mp4")
found["https://site.test/channel"] = (37, "Some channel")
s.url_in.text = "https://site.test/channel"; s.start()
assert wait(lambda: s._asking) and not got
s._asking.no.dispatch("on_release")
assert wait(lambda: not s._busy) and not got and "chose not" in s.status.text
assert s.url_in.text == "https://site.test/channel"
s.start()
assert wait(lambda: s._asking)
s._asking.yes.dispatch("on_release")
assert wait(lambda: not s._busy) and got == ["https://site.test/channel"]

print("own copy offered beside the computer's")
