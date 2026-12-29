# On Android, sys.stdout/stderr are python-for-android's log stream, whose `buffer` is a
# plain string. yt-dlp writes to `.buffer` when there is one, so every download failed
# with "'str' object has no attribute 'write'".
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import http.server, io, os, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import video_dl_core as v

if not v.module_version():
    print("phone output: skipped (no yt_dlp module)")
    sys.exit(0)


class LogFile(io.IOBase):                  # as in python-for-android's start.c
    def __init__(self):
        self.buffer = ""

    def write(self, s):
        self.buffer = (self.buffer + s).split("\n")[-1]
        return len(s)

    def flush(self):
        return None


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


web, out = tempfile.mkdtemp(), tempfile.mkdtemp()
with open(os.path.join(web, "Lost%20in%20New%20York.mp4"), "wb") as f:
    f.write(os.urandom(300_000))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: Quiet(*a, directory=web))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_address[1]}/Lost%2520in%2520New%2520York.mp4"

v.in_process = lambda: True                 # the phone runs yt-dlp inside Srboli
v.has_ffmpeg = lambda: False


def fetch(link):
    """(path, error) of a download made with the phone's kind of stream."""
    real = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = LogFile()
    try:
        return v.download(link, out, "Up to 1080p"), None
    except Exception as e:
        return "", f"{type(e).__name__}: {e}"
    finally:
        sys.stdout, sys.stderr = real


path, error = fetch(url)
assert error is None, error
assert os.path.getsize(path) == 300_000, path
# a link that fails: yt-dlp prints its error, and the real reason must come through
_path, error = fetch(url.replace("Lost", "Gone"))
server.shutdown()
assert error and "404" in error and "attribute" not in error, error
print("phone output OK")
