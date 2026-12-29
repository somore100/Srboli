# tests/test_kokoro.py - no download and no sound: stand-ins for the program.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import io
import os
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import kokoro_core as k
from core import speech_core as s

assert k.program_for("Linux", "x86_64") and k.program_for("Windows", "AMD64")
assert k.program_for("Linux", "riscv64") is None
nasty = "--output-filename=/etc/x"
argv = k.synth_command("d", nasty, 1, 2.0, "o.wav")
assert argv[-2:] == ["--", nasty] and "--kokoro-length-scale=0.50" in argv
assert k.play_command("a'b.wav", system="Windows")[-1].count("''") == 1


def archive(path, name, files):
    with tarfile.open(path, "w:bz2") as tar:
        for f in files:
            info = tarfile.TarInfo(f"{name}/{f}" if not f.startswith("..") else f)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    bad = os.path.join(tmp, "bad.tar.bz2")
    archive(bad, "p", ["../../outside"])
    try:
        k.unpack(bad, os.path.join(tmp, "in"))
        raise AssertionError("unsafe path unpacked")
    except (tarfile.TarError, k.FetchError):
        pass
    assert not os.path.exists(os.path.join(tmp, "outside"))

    # without tarfile.data_filter (Python 3.10.11 on Windows): no link may climb out
    had = getattr(tarfile, "data_filter", None)
    if had:
        del tarfile.data_filter
    try:
        victim = Path(tmp, "victim")
        victim.write_text("safe")
        for kind, link in ((tarfile.LNKTYPE, "../victim"), (tarfile.SYMTYPE, "../../../victim"),
                           (tarfile.SYMTYPE, str(victim))):
            evil = os.path.join(tmp, "link.tar.bz2")
            with tarfile.open(evil, "w:bz2") as tar:
                info = tarfile.TarInfo("a/b/link")
                info.type, info.linkname = kind, link
                tar.addfile(info)
                over = tarfile.TarInfo("a/b/link")
                over.size = 4
                tar.addfile(over, io.BytesIO(b"evil"))
            try:
                k.unpack(evil, os.path.join(tmp, "in2"))
                raise AssertionError(f"unsafe link unpacked: {link}")
            except k.FetchError:
                pass
            assert victim.read_text() == "safe"
    finally:
        if had:
            tarfile.data_filter = had

    # a whole install from local files
    server = os.path.join(tmp, "server")
    os.makedirs(os.path.join(server, k._VERSION))
    os.makedirs(os.path.join(server, "tts-models"))
    exe = "sherpa-onnx-offline-tts" + (".exe" if os.name == "nt" else "")
    real = k.program_for, k.MODEL, k._BASE
    prog = ("prog", archive(f"{server}/{k._VERSION}/prog.tar.bz2", "prog", [f"bin/{exe}"]))
    k.MODEL = ("model", archive(f"{server}/tts-models/model.tar.bz2", "model", ["voices.bin"]))
    k.program_for, k._BASE = (lambda: prog), Path(server).as_uri() + "/"
    data = os.path.join(tmp, "data")
    assert not k.installed(data)
    k.install(data)
    assert k.installed(data)
    assert sorted(os.listdir(k._root(data))) == ["model", "prog"]

    ran = []

    class Proc:
        def __init__(self, argv, **kw):
            ran.append(argv[0])
            self.done = None
            for a in argv:
                if a.startswith("--output-filename="):
                    Path(a.split("=", 1)[1]).write_bytes(b"wav")

        def wait(self):
            self.done = 0
            return 0

        def poll(self):
            return self.done

        def kill(self):
            pass

    engine = k.KokoroEngine(data, 2, popen=Proc, play=lambda p: ["play", p])
    speaker, done = s.Speaker(lambda: engine), []
    speaker.speak("This is one sentence of the text. " * 20, on_done=done.append)
    speaker.thread.join(10)
    pieces = len(s.chunks("This is one sentence of the text. " * 20, engine.chunk))
    assert done == [None] and ran.count("play") == pieces > 2
    assert len(ran) == 2 * pieces, "each piece is made once"
    assert os.listdir(engine._tmp.name) == []
    k.program_for, k.MODEL, k._BASE = real

print("kokoro: OK")
