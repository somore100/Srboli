# core/dictation_core.py - speech to text.
#
# Desktop: Vosk (offline, Apache 2.0) with a small English model the user
# downloads once from inside the Speech screen. The microphone is read with the
# system's own recorder on Linux, with sounddevice on Windows and macOS.
# Android: the phone's own "speak now" dialog (RecognizerIntent), which needs
# no microphone permission from Srboli.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import shutil
import subprocess
import threading
import wave
import zipfile
from array import array

from core.fetch import FetchError, fetch

MODEL_NAME = "vosk-model-small-en-us-0.15"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
MODEL_SHA256 = "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"
MODEL_MB = 40
RATE = 16000
BLOCK = 4000                # frames per read, a quarter of a second


class DictationError(Exception):
    pass


def is_android():
    return "ANDROID_ARGUMENT" in os.environ


def model_path(data_dir):
    return os.path.join(data_dir, "speech", MODEL_NAME)


def has_model(data_dir):
    return os.path.isfile(os.path.join(model_path(data_dir), "am", "final.mdl"))


def engine_problem():
    """None when this build can recognise speech, else what is missing."""
    try:
        import vosk             # noqa: F401
    except Exception as e:      # not installed, or its library will not load
        return f"Speech recognition (Vosk) is not available here: {e}"
    return None


def download_model(data_dir, progress=None, cancelled=lambda: False,
                   url=MODEL_URL, sha256=MODEL_SHA256):
    """Fetch and unpack the model. progress(done_bytes, total_bytes)."""
    folder = os.path.dirname(model_path(data_dir))
    os.makedirs(folder, exist_ok=True)
    zip_path = os.path.join(folder, "model.zip.part")
    unpack = os.path.join(folder, "model.unpack")
    try:
        fetch(url, zip_path, sha256, progress, cancelled)
        shutil.rmtree(unpack, ignore_errors=True)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(unpack)        # zipfile drops "..": nothing gets outside
        ready = os.path.join(unpack, MODEL_NAME)
        if not os.path.isfile(os.path.join(ready, "am", "final.mdl")):
            raise DictationError("The download does not contain the voice model.")
        shutil.rmtree(model_path(data_dir), ignore_errors=True)
        os.replace(ready, model_path(data_dir))
    except FetchError as e:
        raise DictationError(str(e))
    except (OSError, zipfile.BadZipFile) as e:
        raise DictationError(f"Could not download the model: {e}")
    finally:
        shutil.rmtree(unpack, ignore_errors=True)
        if os.path.exists(zip_path):
            os.remove(zip_path)


def recorder_command(which=shutil.which):
    """A program that writes the microphone to stdout as 16 kHz mono PCM."""
    if which("parec"):
        return ["parec", "--rate=16000", "--channels=1", "--format=s16le",
                "--latency-msec=100", "--client-name=Srboli"]
    if which("arecord"):
        return ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1"]
    return None


class CommandMic:
    def __init__(self, argv):
        self._proc = subprocess.Popen(argv, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)

    def read(self):
        return self._proc.stdout.read(BLOCK * 2)

    def close(self):
        """Also unblocks a read() in another thread."""
        if self._proc.poll() is None:
            self._proc.kill()
        self._proc.wait()


class DeviceMic:
    """Windows and macOS have no recorder program."""

    def __init__(self):
        import sounddevice
        self._stream = sounddevice.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK)
        self._stream.start()

    def read(self):
        return bytes(self._stream.read(BLOCK)[0])

    def close(self):
        pass                    # closed by the reading thread, see finish()

    def finish(self):
        self._stream.close()


def open_mic(which=shutil.which):
    argv = recorder_command(which)
    try:
        return CommandMic(argv) if argv else DeviceMic()
    except Exception as e:
        raise DictationError(f"Could not open the microphone: {e}")


_models = {}                    # loading one takes a second or two


def _recognizer(data_dir, rate):
    problem = engine_problem()
    if problem:
        raise DictationError(problem)
    if not has_model(data_dir):
        raise DictationError("The speech model is not downloaded yet.")
    import vosk
    vosk.SetLogLevel(-1)
    path = model_path(data_dir)
    if path not in _models:
        _models[path] = vosk.Model(path)
    return vosk.KaldiRecognizer(_models[path], rate)


def _text(result_json, key="text"):
    return json.loads(result_json).get(key, "").strip()


class Dictation:
    """Listens to the microphone until stop(). on_text(sentence) for each
    finished sentence, on_partial(words so far), then on_done(error or None),
    all from the worker thread."""

    def __init__(self, data_dir, on_text, on_partial, on_done, mic_factory=open_mic):
        self._args = data_dir, on_text, on_partial, on_done
        self._mic_factory = mic_factory
        self._stop = threading.Event()
        self._mic = None
        self._lock = threading.Lock()
        self.thread = threading.Thread(target=self._work, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        """What was said up to now is still delivered."""
        self._stop.set()
        with self._lock:
            if self._mic:
                self._mic.close()

    def _work(self):
        data_dir, on_text, on_partial, on_done = self._args
        error = None
        try:
            rec = _recognizer(data_dir, RATE)
            heard = False
            with self._lock:
                if not self._stop.is_set():
                    self._mic = self._mic_factory()
            while not self._stop.is_set():
                data = self._mic.read()
                if not data:
                    if not self._stop.is_set() and not heard:
                        error = "The microphone gave no sound. Is one connected?"
                    break
                heard = True
                if rec.AcceptWaveform(data):
                    said = _text(rec.Result())
                    if said:
                        on_text(said)
                else:
                    on_partial(_text(rec.PartialResult(), "partial"))
            said = _text(rec.FinalResult())
            if said:
                on_text(said)
        except Exception as e:
            error = str(e)
        finally:
            with self._lock:
                if self._mic:
                    self._mic.close()
                    getattr(self._mic, "finish", lambda: None)()
                    self._mic = None
        on_done(error)


def _wav_blocks(path):
    """(rate, mono 16-bit blocks) of a WAV file, or None if it is another kind."""
    try:
        w = wave.open(path, "rb")
    except (wave.Error, EOFError):
        return None
    if w.getsampwidth() != 2 or w.getcomptype() != "NONE":
        w.close()
        return None

    def blocks():
        channels = w.getnchannels()
        with w:
            while True:
                data = w.readframes(BLOCK)
                if not data:
                    return
                if channels > 1:        # the first channel is enough
                    data = array("h", data)[::channels].tobytes()
                yield data

    return w.getframerate(), blocks()


def _ffmpeg_blocks(path):
    if not shutil.which("ffmpeg"):
        raise DictationError("Only 16-bit WAV files work without ffmpeg. "
                             "Install ffmpeg to use this file.")
    proc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", os.path.abspath(path),
         "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def blocks():
        try:
            empty = True
            while True:
                data = proc.stdout.read(BLOCK * 2)
                if not data:
                    break
                empty = False
                yield data
            if proc.wait() or empty:
                raise DictationError("No sound could be read from that file.")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    return RATE, blocks()


def transcribe_file(data_dir, path, progress=None, cancelled=lambda: False):
    """The words in an audio (or video) file, one sentence per line."""
    if not os.path.isfile(path):
        raise DictationError("That file does not exist.")
    rate, blocks = _wav_blocks(path) or _ffmpeg_blocks(path)
    rec = _recognizer(data_dir, rate)
    lines, frames = [], 0
    try:
        for data in blocks:
            if cancelled():
                break
            if rec.AcceptWaveform(data):
                lines.append(_text(rec.Result()))
            frames += len(data) // 2
            if progress:
                progress(frames / rate)
    finally:
        blocks.close()
    lines.append(_text(rec.FinalResult()))
    return "\n".join(line for line in lines if line)


# -- Android -----------------------------------------------------------------
_REQUEST = 7311


def android_listen(on_text, on_error):
    """Show the phone's speech dialog; on_text(words) comes back on the
    Android thread. Nothing is called if the user closes the dialog."""
    try:
        from android import activity
        from jnius import autoclass
        Intent = autoclass("android.content.Intent")
        Recognizer = autoclass("android.speech.RecognizerIntent")
        act = autoclass("org.kivy.android.PythonActivity").mActivity

        def result(request, code, data):
            if request != _REQUEST:
                return
            activity.unbind(on_activity_result=result)
            if code != -1 or data is None:          # -1 is RESULT_OK
                return
            found = data.getStringArrayListExtra(Recognizer.EXTRA_RESULTS)
            if found and found.size():
                on_text(str(found.get(0)))

        intent = Intent(Recognizer.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(Recognizer.EXTRA_LANGUAGE_MODEL,
                        Recognizer.LANGUAGE_MODEL_FREE_FORM)
        activity.bind(on_activity_result=result)
        try:
            act.startActivityForResult(intent, _REQUEST)
        except Exception:
            activity.unbind(on_activity_result=result)
            raise
    except Exception as e:
        print(f"Srboli dictation (android): {e}")
        on_error("This phone has no speech recognition app. The Google app "
                 "provides one.")


# Android's speech popup stops at the first pause. This listens without the
# popup and starts again after every pause, until stop().
class KeepListening:
    """The restarting. `recognizer` has start() and close(); the Java side calls
    results() / error() on it."""

    QUIET = (6, 7)          # nothing said, or nothing understood: just go on
    DENIED = 9
    MAX_TROUBLE = 3

    def __init__(self, make_recognizer, on_text, on_partial, on_done):
        self.on_text, self.on_partial, self.on_done = on_text, on_partial, on_done
        self._trouble, self.stopped = 0, False
        self.recognizer = make_recognizer(self)

    def start(self):
        self.recognizer.start()

    def stop(self):
        if not self.stopped:
            self.stopped = True
            self.recognizer.close()

    def results(self, words):
        if self.stopped:
            return
        if words:
            self._trouble = 0
            self.on_text(words)
        self.recognizer.start()

    def error(self, code):
        if self.stopped:
            return
        if code not in self.QUIET:
            self._trouble += 1
        if code == self.DENIED or self._trouble >= self.MAX_TROUBLE:
            self.stop()
            self.on_done("Listening stopped: the phone's speech service gave "
                         f"error {code}.")
        else:
            self.recognizer.start()


class _AndroidRecognizer:
    """android.speech.SpeechRecognizer; it must be used on the UI thread."""

    def __init__(self, owner):
        from android.runnable import run_on_ui_thread
        from jnius import PythonJavaClass, autoclass, java_method

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        Speech = autoclass("android.speech.SpeechRecognizer")
        Recognizer = autoclass("android.speech.RecognizerIntent")
        Intent = autoclass("android.content.Intent")
        if not Speech.isRecognitionAvailable(activity):
            raise DictationError("This phone has no speech recognition service.")

        def first(bundle):
            found = bundle.getStringArrayList(Speech.RESULTS_RECOGNITION)
            return str(found.get(0)) if found and found.size() else ""

        class Listener(PythonJavaClass):
            __javainterfaces__ = ["android/speech/RecognitionListener"]
            __javacontext__ = "app"

            @java_method("(Landroid/os/Bundle;)V")
            def onReadyForSpeech(self, params):
                pass

            @java_method("()V")
            def onBeginningOfSpeech(self):
                pass

            @java_method("(F)V")
            def onRmsChanged(self, level):
                pass

            @java_method("([B)V")
            def onBufferReceived(self, data):
                pass

            @java_method("()V")
            def onEndOfSpeech(self):
                pass

            @java_method("(I)V")
            def onError(self, code):
                owner.error(code)

            @java_method("(Landroid/os/Bundle;)V")
            def onResults(self, bundle):
                owner.results(first(bundle))

            @java_method("(Landroid/os/Bundle;)V")
            def onPartialResults(self, bundle):
                words = first(bundle)
                if words:
                    owner.on_partial(words)

            @java_method("(ILandroid/os/Bundle;)V")
            def onEvent(self, kind, params):
                pass

        intent = Intent(Recognizer.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(Recognizer.EXTRA_LANGUAGE_MODEL,
                        Recognizer.LANGUAGE_MODEL_FREE_FORM)
        intent.putExtra(Recognizer.EXTRA_PARTIAL_RESULTS, True)
        # Android 13+: the recogniser adds commas, full stops and capitals
        intent.putExtra("android.speech.extra.ENABLE_FORMATTING", "quality")
        intent.putExtra(Recognizer.EXTRA_CALLING_PACKAGE, activity.getPackageName())
        self._listener = Listener()         # kept, or Java calls a freed object
        self._speech = None

        @run_on_ui_thread
        def start():
            if owner.stopped:
                return
            if self._speech is None:
                self._speech = Speech.createSpeechRecognizer(activity)
                self._speech.setRecognitionListener(self._listener)
            self._speech.startListening(intent)

        @run_on_ui_thread
        def close():
            if self._speech is not None:
                self._speech.destroy()
                self._speech = None

        self.start, self.close = start, close


def android_dictate(on_text, on_partial, on_done, ready, unavailable):
    """Ask for the microphone, then ready(KeepListening) (already listening), or
    unavailable() to fall back to the popup."""
    try:
        from android.permissions import Permission, check_permission, request_permissions

        def go(permissions=None, granted=(True,)):
            if not all(granted):
                return unavailable()
            try:
                run = KeepListening(_AndroidRecognizer, on_text, on_partial, on_done)
                run.start()
            except Exception as e:
                print(f"Srboli dictation (android): {e}")
                return unavailable()
            ready(run)

        if check_permission(Permission.RECORD_AUDIO):
            go()
        else:
            request_permissions([Permission.RECORD_AUDIO], go)
    except Exception as e:
        print(f"Srboli dictation (android): {e}")
        unavailable()
