# core/speech_core.py - read text aloud with the voice the system already has.
#
# Nothing is bundled: Linux uses speech-dispatcher (spd-say) or espeak-ng,
# macOS `say`, Windows its built-in synthesizer, Android TextToSpeech. They run
# as separate programs / system services. A downloadable voice (Kokoro) would
# be one more engine with the same say() / stop() pair.
import os
import platform
import re
import shutil
import subprocess
import threading
import time

MAX_CHARS = 50_000          # more than this makes the text box crawl
CHUNK = 400                 # said one piece at a time (Android's limit is 4000)
MIN_RATE, MAX_RATE = 0.5, 2.0


class SpeechError(Exception):
    pass


def chunks(text, size=CHUNK):
    """`text` as pieces of at most `size` characters, cut after a sentence
    where possible, else between words."""
    out, cur = [], ""
    for sentence in re.split(r"(?<=[.!?;:])\s+|\n+", text or ""):
        sentence = " ".join(sentence.split())
        while len(sentence) > size:
            cut = sentence.rfind(" ", 0, size + 1)
            cut = cut if cut > 0 else size
            if cur:
                out.append(cur)
                cur = ""
            out.append(sentence[:cut])
            sentence = sentence[cut:].strip()
        if not sentence:
            continue
        if cur and len(cur) + 1 + len(sentence) > size:
            out.append(cur)
            cur = sentence
        else:
            cur = f"{cur} {sentence}".strip()
    if cur:
        out.append(cur)
    return out


def clamp_rate(rate):
    return max(MIN_RATE, min(MAX_RATE, float(rate)))


def command(kind, text, rate):
    """(argv, stdin text or None) that says `text` and exits when done."""
    rate = clamp_rate(rate)
    if kind == "spd-say":
        return ["spd-say", "-w", "-r", str(round((rate - 1) * 100)), "--", text], None
    if kind in ("espeak-ng", "espeak"):
        return [kind, "-s", str(round(175 * rate)), "--stdin"], text
    if kind == "say":
        return ["say", "-r", str(round(175 * rate)), "-f", "-"], text
    if kind == "sapi":      # the text goes in on stdin: nothing to escape
        script = (
            "[Console]::InputEncoding = [Text.Encoding]::UTF8; "
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Rate = {max(-10, min(10, round((rate - 1) * 10)))}; "
            "$s.Speak([Console]::In.ReadToEnd())")
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", script], text
    raise SpeechError(f"Unknown voice engine: {kind}")


def desktop_kind(system=None, which=shutil.which):
    system = system or platform.system()
    if system == "Windows":
        return "sapi" if which("powershell") else None
    names = ["say"] if system == "Darwin" else ["spd-say", "espeak-ng", "espeak"]
    return next((n for n in names if which(n)), None)


class CommandEngine:
    """A system program per piece of text."""

    def __init__(self, kind, popen=subprocess.Popen, run=subprocess.run):
        self.kind, self._popen, self._run = kind, popen, run
        self._proc = None
        self._lock = threading.Lock()

    def say(self, text, rate, cancelled):
        argv, data = command(self.kind, text, rate)
        with self._lock:
            if cancelled():
                return
            self._proc = proc = self._popen(
                argv, stdin=subprocess.PIPE if data else subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        proc.communicate(data.encode("utf-8") if data else None)
        if proc.returncode and not cancelled():
            raise SpeechError(f"{argv[0]} failed (exit {proc.returncode}).")

    def stop(self):
        with self._lock:
            proc, self._proc = self._proc, None
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.kill()
            if self.kind == "spd-say":   # the speaking is done by its server
                self._run(["spd-say", "-C"], timeout=5)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"Srboli speech: could not stop: {e}")


class AndroidEngine:
    """Android's TextToSpeech. Create it on the main thread."""

    def __init__(self):
        from jnius import PythonJavaClass, autoclass, java_method

        ready, status = threading.Event(), []

        class OnInit(PythonJavaClass):
            __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
            __javacontext__ = "app"

            @java_method("(I)V")
            def onInit(self, code):
                status.append(code)
                ready.set()

        self._ready, self._status = ready, status
        self._listener = OnInit()       # kept, or Java calls a freed object
        TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        self._tts = TextToSpeech(activity, self._listener)

    def say(self, text, rate, cancelled):
        if not self._ready.wait(10) or self._status[0] != 0:
            raise SpeechError("Android's voice engine did not start. Check "
                              "Settings > Text-to-speech output.")
        if cancelled():
            return
        self._tts.setSpeechRate(clamp_rate(rate))
        # the (String, int, HashMap) form: pyjnius cannot match the newer one,
        # whose text is a CharSequence
        if self._tts.speak(text, 0, None) != 0:
            raise SpeechError("Android could not speak this text.")
        deadline = time.monotonic() + 5     # it starts a moment later
        while not self._tts.isSpeaking() and time.monotonic() < deadline:
            if cancelled():
                return
            time.sleep(0.05)
        quiet = 0
        while quiet < 3 and not cancelled():
            quiet = 0 if self._tts.isSpeaking() else quiet + 1
            time.sleep(0.1)

    def stop(self):
        self._tts.stop()

    def thread_done(self):
        from jnius import detach
        detach()


def default_engine():
    """The system voice, or SpeechError saying what is missing."""
    if "ANDROID_ARGUMENT" in os.environ:
        return AndroidEngine()
    kind = desktop_kind()
    if kind is None:
        raise SpeechError("No system voice found. On Linux, install "
                          "speech-dispatcher or espeak-ng.")
    return CommandEngine(kind)


class Speaker:
    """Says a long text in the background; stop() cuts it off."""

    def __init__(self, engine_factory=default_engine):
        self._factory = engine_factory
        self._engine = None
        self._run_id = 0
        self.thread = None

    def speak(self, text, rate=1.0, on_piece=None, on_done=None):
        """on_piece(number, total) and on_done(error or None) are called from
        the worker thread. A stopped run calls neither again."""
        if not chunks(text):
            raise SpeechError("There is no text to read.")
        self.stop()
        if self._engine is None:
            self._engine = self._factory()
        engine, run_id = self._engine, self._run_id
        parts = chunks(text, getattr(engine, "chunk", CHUNK))

        def cancelled():
            return run_id != self._run_id

        def work():
            error = None
            try:
                for n, part in enumerate(parts, 1):
                    if cancelled():
                        return
                    if on_piece:
                        on_piece(n, len(parts))
                    if n < len(parts) and hasattr(engine, "prefetch"):
                        engine.prefetch(part, parts[n], rate, cancelled)
                    engine.say(part, rate, cancelled)
            except Exception as e:          # a voice must not take the app down
                error = str(e)
            finally:
                getattr(engine, "thread_done", lambda: None)()
            if on_done and not cancelled():
                on_done(error)

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def set_engine(self, factory):
        """Use another voice from now on."""
        self.stop()
        self._factory, self._engine = factory, None

    def stop(self):
        self._run_id += 1
        if self._engine is not None:
            self._engine.stop()
