# tests/test_video_dl_core.py - Video Downloader engine, with a fake yt-dlp module
# and a fake yt-dlp program (no network, no real yt-dlp needed).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, stat, tempfile, threading, time, types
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
assert v.format_for("Sound only", ffmpeg=False)[0].startswith("ba[ext=m4a]/")  # not .webm
assert v.format_for("nonsense")[0] == v.FORMATS[v.DEFAULT_FORMAT][0]
h = v.hook_progress({"downloaded_bytes": 512, "total_bytes": 2048, "speed": 1024, "eta": 75})
assert h["percent"] == 25.0 and h["eta"] == "01:15" and h["speed"] == "1.0KiB/s", h
assert "25%" in v.progress_text(h)
a = v.program_args("yt-dlp", "https://x.test/v", "/out", "Sound only", ffmpeg=True)
assert "-x" in a and a[-2:] == ["--", "https://x.test/v"] and "--no-playlist" in a
m = v.program_args("yt-dlp", "https://x.test/v", "/out", "MP3 (sound only)", ffmpeg=True)
assert m[m.index("--audio-format") + 1] == "mp3" and "-x" in m
assert "MP3 (sound only)" in v.choices(True) and "MP3 (sound only)" not in v.choices(False)
from core import fonts
assert fonts.drawable("Lo-fi \U0001f30a Chill \u2b50") == "Lo-fi  Chill "
assert fonts.markup("plain [x]", "f.ttf") == ("plain [x]", False)
assert fonts.markup("a [\u6771\u4eac]", "f.ttf") == ("a &bl;[font=f.ttf]\u6771\u4eac[/font]&br;", True)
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
v.in_process = lambda: True      # the fake module only exists in this process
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
# a site that refuses is asked once more as a browser
net = types.ModuleType("yt_dlp.networking"); imp = types.ModuleType("yt_dlp.networking.impersonate")
imp.ImpersonateTarget = types.SimpleNamespace(from_str=lambda s: s)
sys.modules["yt_dlp.networking"] = net; sys.modules["yt_dlp.networking.impersonate"] = imp
tries = []
def refusing(self, url, download=True):
    tries.append(self.o.get("impersonate"))
    if "impersonate" not in self.o or "gone" in url:
        raise Exception("ERROR: Unable to download webpage: HTTP Error 410: Gone")
    return {"requested_downloads": [{"filepath": "ok.mp4"}]}
YDL.extract_info = refusing
real_can = v.can_impersonate
v.can_impersonate = lambda kind: True
assert v.download("https://site.test/v", out) == "ok.mp4" and tries == [None, "chrome"], tries
del tries[:]
try:
    v.download("https://site.test/gone", out); raise SystemExit("error not raised")
except RuntimeError as e:
    assert "410" in str(e) and len(tries) == 2, (e, tries)
del tries[:]
v.can_impersonate = lambda kind: False
try:
    v.download("https://site.test/v", out); raise SystemExit("error not raised")
except RuntimeError as e:
    assert "pip install curl_cffi" in str(e) and len(tries) == 1, (e, tries)
v.can_impersonate = real_can
del sys.modules["yt_dlp"], sys.modules["yt_dlp.version"]
del sys.modules["yt_dlp.networking"], sys.modules["yt_dlp.networking.impersonate"]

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
    assert {"--progress", "--no-quiet"} <= set(v.program_args(prog, "https://x.test/v", out, "Sound only"))

    # Cancel while yt-dlp is silent: it and its children die, half files go
    dest = os.path.join(out, "Slow [s1].mp4")
    with open(prog, "w") as f:
        f.write("#!/bin/sh\necho '[download] Destination: %s'\ntouch '%s.part' '%s.ytdl' '%s.part-Frag3.part'\n"
                "(sleep 2; touch '%s/child-lived') &\nsleep 30\n" % (dest, dest, dest, dest, out))
    open(os.path.join(out, "keep.mp4"), "w").close()
    stop, began = threading.Event(), time.monotonic()
    threading.Timer(0.7, stop.set).start()
    try:
        v.download("https://site.test/slow", out, cancel=stop); raise SystemExit("not cancelled")
    except v.Cancelled:
        pass
    assert time.monotonic() - began < 5
    time.sleep(2.5)
    left = [n for n in os.listdir(out) if n.startswith("Slow") or n == "child-lived"]
    assert not left and os.path.exists(os.path.join(out, "keep.mp4")), left
    # the program is simply tried as a browser; if it can't pose, the refusal is shown
    log = os.path.join(out, "calls")
    for extra, want in (("echo 'SRBOLI_FILE ok.mp4'; exit 0", None),
                        ("echo 'ERROR: Impersonate target \"chrome\" is not available'", "410")):
        with open(prog, "w") as f:
            f.write("#!/bin/sh\necho \"$*\" >> '%s'\ncase \"$*\" in *--impersonate*) %s;; "
                    "*) echo 'ERROR: HTTP Error 410: Gone';; esac\nexit 1\n" % (log, extra))
        try:
            got = v.download("https://site.test/v", out)
            assert want is None and got == "ok.mp4", got
        except RuntimeError as e:
            assert want and want in str(e), e
    assert open(log).read().count("--impersonate chrome") == 2
    v.module_version = real_import

# one video or a list: known from the link for YouTube videos, else from what yt-dlp finds
for one in ("https://youtu.be/abc", "https://www.youtube.com/watch?v=abc&list=PL1",
            "https://m.youtube.com/shorts/abc"):
    assert v.surely_one(one), one
for more in ("https://www.youtube.com/@name", "https://www.youtube.com/playlist?list=PL1",
             "https://www.youtube.com/results?search_query=relic", "https://youtu.be/",
             "https://site.test/v/1", "https://notyoutube.com/watch?v=abc"):
    assert not v.surely_one(more), more
assert v.list_of({"title": "T", "entries": [{}, {"entries": [{}, {}]}, None]}) == (3, "T")
assert v.list_of({"title": "one"}) is None and v.list_of({"entries": [{}]}) is None

print("video dl core OK")

# names phone storage and USB sticks accept, whatever the video is called
assert v.module_options("/out", "Sound only", None)["windowsfilenames"] is True
assert "--windows-filenames" in v.program_args("yt-dlp", "https://x.test/v", "/out", "Sound only")
try:
    import yt_dlp
except ImportError:
    pass
else:
    name = yt_dlp.YoutubeDL(v.module_options("/out", "Sound only", None)).prepare_filename(
        {"title": 'a: why "this"? <1*2|3>', "id": "7", "ext": "mp4"})
    assert not set(':?*"<>|') & set(os.path.basename(name)), name
    print("safe names OK")
