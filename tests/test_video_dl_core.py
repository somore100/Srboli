# tests/test_video_dl_core.py - Video Downloader engine, with a fake yt-dlp module
# and a fake yt-dlp program (no network, no real yt-dlp needed).
import os, sys, stat, tempfile, threading, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import video_dl_core as v

assert v.clean_url("watch this: <https://example.com/a?b=1> now") == "https://example.com/a?b=1"
assert v.clean_url("example.com/video") == "" and v.clean_url("") == ""
p = v.parse_progress("[download]  42.3% of ~ 10.50MiB at  1.20MiB/s ETA 00:07")
assert p == {"percent": 42.3, "size": "10.50MiB", "speed": "1.20MiB/s", "eta": "00:07"}, p
assert v.parse_progress("[download] 100% of 3.00MiB")["percent"] == 100.0
assert v.parse_progress("[youtube] abc: Downloading webpage") is None
assert v.format_for("Up to 720p", ffmpeg=False) == ("b[height<=720]/b", "")
assert v.format_for("Sound only", ffmpeg=False)[1] == "audio"
assert v.format_for("nonsense")[0] == v.FORMATS[v.DEFAULT_FORMAT][0]
h = v.hook_progress({"downloaded_bytes": 512, "total_bytes": 2048, "speed": 1024, "eta": 75})
assert h["percent"] == 25.0 and h["eta"] == "01:15" and h["speed"] == "1.0KiB/s", h
assert "25%" in v.progress_text(h)
a = v.program_args("yt-dlp", "https://x.test/v", "/out", "Sound only", ffmpeg=True)
assert "-x" in a and a[-2:] == ["--", "https://x.test/v"] and "--no-playlist" in a
assert "pip install yt-dlp" in v.install_hint() and "phone" in v.install_hint(android=True)
assert "terms" in v.TERMS_NOTE
assert "403" in v._short_error("ERROR: HTTP Error 403: Forbidden")
assert v._short_error("\x1b[0;31mERROR:\x1b[0m Unsupported URL: x") == "That site isn't supported by yt-dlp."

out = tempfile.mkdtemp()
try:
    v.download("not a link", out)
    raise SystemExit("bad link accepted")
except ValueError:
    pass

# ---- module backend (fake yt_dlp)
fake = types.ModuleType("yt_dlp"); ver = types.ModuleType("yt_dlp.version"); ver.__version__ = "2099.1.1"
fake.version = ver
class YDL:
    def __init__(self, opts): self.o = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def prepare_filename(self, info): return os.path.join(out, "x.mp4")
    def extract_info(self, url, download=True):
        if "bad" in url: raise Exception("ERROR: Unsupported URL: " + url)
        for i in range(1, 5):
            for hk in self.o["progress_hooks"]:
                hk({"status": "downloading", "downloaded_bytes": i * 25, "total_bytes": 100})
        path = os.path.join(out, "Clip [id1].mp4"); open(path, "w").close()
        for hk in self.o["progress_hooks"]:
            hk({"status": "finished", "filename": path})
        return {"requested_downloads": [{"filepath": path}]}
fake.YoutubeDL = YDL
sys.modules["yt_dlp"] = fake; sys.modules["yt_dlp.version"] = ver
assert v.backend() == ("module", "2099.1.1")
seen = []
got = v.download("https://site.test/v/1", out, "Up to 720p", on_progress=seen.append)
assert got.endswith("Clip [id1].mp4") and os.path.exists(got)
assert [s["percent"] for s in seen] == [25.0, 50.0, 75.0, 100.0], seen
try:
    v.download("https://site.test/bad", out); raise SystemExit("error not raised")
except RuntimeError as e:
    assert "isn't supported" in str(e), e
stop = threading.Event(); stop.set()
try:
    v.download("https://site.test/v/2", out, cancel=stop); raise SystemExit("not cancelled")
except v.Cancelled:
    pass
del sys.modules["yt_dlp"], sys.modules["yt_dlp.version"]

# ---- program backend (fake yt-dlp script on PATH)
if os.name != "nt":
    bindir = tempfile.mkdtemp()
    prog = os.path.join(bindir, "yt-dlp")
    with open(prog, "w") as f:
        f.write("#!/bin/sh\necho '[info] looking'\necho '[download]  50.0% of 2.00MiB at 1.00MiB/s ETA 00:01'\n"
                "echo '[download] 100% of 2.00MiB'\necho \"SRBOLI_FILE $PWD/done.mp4\"\n"
                "case \"$*\" in *fail*) echo 'ERROR: Private video'; exit 1;; esac\n")
    os.chmod(prog, os.stat(prog).st_mode | stat.S_IEXEC)
    real_import = v.module_version
    v.module_version = lambda: ""
    os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
    assert v.backend() == ("program", prog)
    seen, lines = [], []
    got = v.download("https://site.test/v/3", out, on_progress=seen.append, on_line=lines.append)
    assert got.endswith("done.mp4") and [s["percent"] for s in seen] == [50.0, 100.0], (got, seen)
    assert lines == ["[info] looking"], lines
    try:
        v.download("https://site.test/fail", out); raise SystemExit("error not raised")
    except RuntimeError as e:
        assert "login or is private" in str(e), e
    v.module_version = real_import
print("video dl core OK")
