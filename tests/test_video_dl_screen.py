# tests/test_video_dl_screen.py - Video Downloader screen with a fake download.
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
print("video dl screen OK")
