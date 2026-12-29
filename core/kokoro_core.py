# core/kokoro_core.py - the optional, natural-sounding Kokoro voice (English).
#
# Srboli bundles none of it. On request it downloads the official sherpa-onnx
# program and the Kokoro model from that project's releases, and runs the
# program like any other system tool. (The program contains GPL code from
# espeak-ng, which is why it is never built into Srboli itself.) On Android the
# project's libraries are downloaded instead: core/kokoro_android.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
import threading

from core.fetch import FetchError, fetch
from core.speech_core import SpeechError, clamp_rate

_BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
# 1.x on purpose: 2.0 can no longer pronounce English with this model
_VERSION = "v1.13.8"
# (system, machine) -> (archive name without .tar.bz2, sha256)
PROGRAMS = {
    ("Linux", "x86_64"): (
        f"sherpa-onnx-{_VERSION}-linux-x64-shared",
        "c0bdb7907d3a74bba1d55d22bf4d9fa75586cf1530614ebe88a27b9118e015c4"),
    ("Windows", "AMD64"): (
        f"sherpa-onnx-{_VERSION}-win-x64-shared-MT-Release",
        "6dffdc715a4465b989446a6105265d2cb345e7101591a17d35534b6758f6e8df"),
}
for _machine in ("arm64", "x86_64"):
    PROGRAMS[("Darwin", _machine)] = (
        f"sherpa-onnx-{_VERSION}-osx-universal2-shared",
        "2249f97f10df7d828af1b0d10e3d1eeaa2198b60b9a999a7ed853c150181ccfd")
# one archive with the libraries for every phone chip; only this phone's are kept
ANDROID_LIBS = (f"sherpa-onnx-{_VERSION}-android",
                "2ff63469a71cb6009aa2e3ed5f4a670f8abdcbe4bb9ffd23776afc792a6b4f44")
MODEL = ("kokoro-int8-en-v0_19",
         "c9f0dd393615805b0bab050c340834d5e684e732aec91c0e860cd30e982c08bd")
DOWNLOAD_MB = 130
# the model's speakers, in its own order
VOICES = ["US female", "Bella (US)", "Nicole (US)", "Sarah (US)", "Sky (US)",
          "Adam (US)", "Michael (US)", "Emma (UK)", "Isabella (UK)",
          "George (UK)", "Lewis (UK)"]


def program_for(system=None, machine=None):
    """The download for this computer or phone, or None (unusual chips)."""
    if "ANDROID_ARGUMENT" in os.environ:
        return ANDROID_LIBS
    return PROGRAMS.get((system or platform.system(), machine or platform.machine()))


def _root(data_dir):
    return os.path.join(data_dir, "speech", "kokoro")


def on_android():
    return "ANDROID_ARGUMENT" in os.environ


def program_path(data_dir):
    entry = program_for()
    if not entry:
        return None
    if on_android():
        from core import kokoro_android
        return os.path.join(kokoro_android.library_dir(), kokoro_android.LIBRARIES[-1])
    exe = "sherpa-onnx-offline-tts" + (".exe" if os.name == "nt" else "")
    return os.path.join(_root(data_dir), entry[0], "bin", exe)


def model_dir(data_dir):
    return os.path.join(_root(data_dir), MODEL[0])


def installed(data_dir):
    program = program_path(data_dir)
    return bool(program and os.path.isfile(program)
                and os.path.isfile(os.path.join(model_dir(data_dir), "voices.bin")))


def _downward(name):
    """A relative path that only goes down: not from the root, no drive, no ".."."""
    parts = name.replace("\\", "/").split("/")
    return parts[0] != "" and ":" not in parts[0] and ".." not in parts


def unpack(archive, folder):
    """Extract a .tar.bz2 without letting anything land outside `folder`."""
    with tarfile.open(archive, "r:bz2") as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(folder, filter="data")
            return
        # Python without that filter (3.10.11, in the Windows build). Every name and link
        # target must go downwards only: a symlink is read from its own folder and a hard
        # link from the top, so with no ".." and nothing absolute neither can point outside.
        for m in tar.getmembers():
            names = [m.name] + ([m.linkname] if m.issym() or m.islnk() else [])
            if not (m.isfile() or m.isdir() or m.issym() or m.islnk()) \
                    or not all(_downward(n) for n in names):
                raise FetchError("The download has an unsafe path in it.")
        tar.extractall(folder)


def unpack_libraries(archive, folder, abi, names):
    """Only jniLibs/<abi>/<name> from the Android archive, into `folder`."""
    os.makedirs(folder, exist_ok=True)
    wanted = {f"jniLibs/{abi}/{n}": n for n in names}
    found = set()
    with tarfile.open(archive, "r:bz2") as tar:
        for m in tar:
            name = wanted.get(m.name[2:] if m.name.startswith("./") else m.name)
            if name and m.isfile():
                with tar.extractfile(m) as src, open(os.path.join(folder, name + ".part"), "wb") as out:
                    shutil.copyfileobj(src, out)
                os.replace(os.path.join(folder, name + ".part"), os.path.join(folder, name))
                found.add(name)
    if found != set(names):
        raise FetchError("The download does not have the voice for this phone's chip.")


def _install_libraries(root, progress, cancelled):
    from core import kokoro_android
    folder = kokoro_android.library_dir()
    if all(os.path.isfile(os.path.join(folder, n)) for n in kokoro_android.LIBRARIES):
        return
    name, sha256 = ANDROID_LIBS
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        archive = os.path.join(tmp, name + ".tar.bz2")
        fetch(f"{_BASE}{_VERSION}/{name}.tar.bz2", archive, sha256,
              progress and (lambda d, t: progress("voice program", d, t)), cancelled)
        unpack_libraries(archive, folder, kokoro_android.abi(), kokoro_android.LIBRARIES)


def install(data_dir, progress=None, cancelled=lambda: False):
    """progress(what, done_bytes, total_bytes)"""
    entry = program_for()
    if not entry:
        raise SpeechError("The Kokoro voice is not available for this device.")
    root = _root(data_dir)
    os.makedirs(root, exist_ok=True)
    jobs = [("voice program", entry, f"{_BASE}{_VERSION}/"),
            ("voice model", MODEL, f"{_BASE}tts-models/")]
    try:
        if on_android():
            _install_libraries(root, progress, cancelled)
            jobs = jobs[1:]
        for what, (name, sha256), base in jobs:
            final = os.path.join(root, name)
            if os.path.isfile(os.path.join(final, ".complete")):
                continue
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                archive = os.path.join(tmp, name + ".tar.bz2")
                fetch(f"{base}{name}.tar.bz2", archive, sha256,
                      progress and (lambda d, t, w=what: progress(w, d, t)), cancelled)
                unpack(archive, tmp)
                shutil.rmtree(final, ignore_errors=True)
                os.replace(os.path.join(tmp, name), final)
                open(os.path.join(final, ".complete"), "w").close()
    except (OSError, tarfile.TarError, FetchError) as e:
        raise SpeechError(f"Could not install the voice: {e}")


def synth_command(data_dir, text, voice, rate, out_path):
    model = model_dir(data_dir)
    return [program_path(data_dir),
            f"--kokoro-model={os.path.join(model, 'model.int8.onnx')}",
            f"--kokoro-voices={os.path.join(model, 'voices.bin')}",
            f"--kokoro-tokens={os.path.join(model, 'tokens.txt')}",
            f"--kokoro-data-dir={os.path.join(model, 'espeak-ng-data')}",
            f"--kokoro-length-scale={1 / clamp_rate(rate):.2f}",
            f"--num-threads={max(2, min(6, (os.cpu_count() or 4) // 2))}",
            f"--sid={int(voice)}",
            f"--output-filename={out_path}",
            "--", text]     # after "--" the text is never read as an option


def play_command(path, which=shutil.which, system=None):
    system = system or platform.system()
    if system == "Windows":
        quoted = path.replace("'", "''")
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                f"(New-Object Media.SoundPlayer '{quoted}').PlaySync()"]
    names = ["afplay"] if system == "Darwin" else ["paplay", "pw-play", "aplay"]
    player = next((n for n in names if which(n)), None)
    if not player:
        raise SpeechError("No program to play sound was found (paplay or aplay).")
    return [player, path]


class KokoroEngine:
    """Makes a sound file for each piece of text, then plays it. The next
    piece is made while the current one plays."""

    chunk = 160     # about a sentence: making it takes as long as saying it

    def __init__(self, data_dir, voice=0, popen=subprocess.Popen, play=play_command):
        if not installed(data_dir):
            raise SpeechError("The Kokoro voice is not downloaded yet.")
        self.data_dir, self.voice = data_dir, voice
        self._popen, self._play = popen, play
        self._procs, self._lock = set(), threading.Lock()
        self._ahead = None          # the next piece, already being made
        self._upcoming = None
        self._tmp = tempfile.TemporaryDirectory(prefix="srboli-voice-")
        self._n = 0

    def _run(self, argv, cancelled):
        with self._lock:
            if cancelled():
                return False
            proc = self._popen(argv, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._procs.add(proc)
        code = proc.wait()
        with self._lock:
            self._procs.discard(proc)
        if code and not cancelled():
            raise SpeechError(f"The voice program failed (exit {code}).")
        return not cancelled()

    def _make(self, text, rate, cancelled):
        with self._lock:
            self._n += 1
            path = os.path.join(self._tmp.name, f"{self._n}.wav")
        argv = synth_command(self.data_dir, text, self.voice, rate, path)
        return path if self._run(argv, cancelled) else None

    def render(self, text, rate, path, cancelled):
        """Speech to a WAV file."""
        self._run(synth_command(self.data_dir, text, self.voice, rate, path), cancelled)
        if not os.path.isfile(path) and not cancelled():
            raise SpeechError("The voice program made no sound file.")

    def prefetch(self, current, upcoming, rate, cancelled):
        """Note what comes next; say() starts making it before it plays."""
        self._upcoming = (upcoming, rate, cancelled)

    def _start(self, text, rate, cancelled):
        result = []

        def work():
            try:
                result.append(self._make(text, rate, cancelled))
            except Exception as e:
                result.append(e)

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        return (text, rate), thread, result

    def say(self, text, rate, cancelled):
        ahead, self._ahead = self._ahead, None
        if not ahead or ahead[0] != (text, rate):
            ahead = self._start(text, rate, cancelled)
        ahead[1].join()
        path = ahead[2][0]
        if isinstance(path, Exception):
            raise path
        upcoming, self._upcoming = self._upcoming, None
        if upcoming and not cancelled():
            self._ahead = self._start(*upcoming)
        if path:
            self.playback(path, cancelled)
            if os.path.exists(path):
                os.remove(path)

    def playback(self, path, cancelled):
        self._run(self._play(path), cancelled)

    def stop(self):
        with self._lock:
            procs = list(self._procs)
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
        self._ahead = self._upcoming = None
