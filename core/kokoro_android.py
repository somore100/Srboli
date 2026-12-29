# core/kokoro_android.py - the Kokoro voice on a phone.
#
# A phone cannot run a downloaded program, so the sherpa-onnx *libraries* are
# downloaded (like the program on a PC, never built into Srboli: they contain
# GPL code from espeak-ng) into the app's private folder and called through
# their C interface. The structs below mirror c-api.h of the version pinned in
# core/kokoro_core.py; tests/test_kokoro_android.py checks them with a C compiler.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import ctypes as C
import os
import struct
import threading

from core.kokoro_core import KokoroEngine, installed, model_dir
from core.speech_core import SpeechError, clamp_rate

_S, _F, _I = C.c_char_p, C.c_float, C.c_int32


def _struct(name, *fields):
    return type(name, (C.Structure,), {"_fields_": list(fields)})


def _strings(*names):
    return [(n, _S) for n in names]


Vits = _struct("Vits", *_strings("model", "lexicon", "tokens", "data_dir"),
               ("noise_scale", _F), ("noise_scale_w", _F), ("length_scale", _F), ("dict_dir", _S))
Matcha = _struct("Matcha", *_strings("acoustic_model", "vocoder", "lexicon", "tokens", "data_dir"),
                 ("noise_scale", _F), ("length_scale", _F), ("dict_dir", _S))
Kokoro = _struct("Kokoro", *_strings("model", "voices", "tokens", "data_dir"),
                 ("length_scale", _F), *_strings("dict_dir", "lexicon", "lang"))
Kitten = _struct("Kitten", *_strings("model", "voices", "tokens", "data_dir"), ("length_scale", _F))
Zipvoice = _struct("Zipvoice", *_strings("tokens", "encoder", "decoder", "vocoder", "data_dir", "lexicon"),
                   ("feat_scale", _F), ("t_shift", _F), ("target_rms", _F), ("guidance_scale", _F))
Pocket = _struct("Pocket", *_strings("lm_flow", "lm_main", "encoder", "decoder", "text_conditioner",
                                     "vocab_json", "token_scores_json"),
                 ("voice_embedding_cache_capacity", _I))
Supertonic = _struct("Supertonic", *_strings("duration_predictor", "text_encoder", "vector_estimator",
                                             "vocoder", "tts_json", "unicode_indexer", "voice_style"))
Model = _struct("Model", ("vits", Vits), ("num_threads", _I), ("debug", _I), ("provider", _S),
                ("matcha", Matcha), ("kokoro", Kokoro), ("kitten", Kitten), ("zipvoice", Zipvoice),
                ("pocket", Pocket), ("supertonic", Supertonic))
Config = _struct("Config", ("model", Model), ("rule_fsts", _S), ("max_num_sentences", _I),
                 ("rule_fars", _S), ("silence_scale", _F))
Audio = _struct("Audio", ("samples", C.POINTER(_F)), ("n", _I), ("sample_rate", _I))

LIBRARIES = ("libonnxruntime.so", "libsherpa-onnx-c-api.so")    # in load order


def abi():
    return "arm64-v8a" if struct.calcsize("P") == 8 else "armeabi-v7a"


def library_dir(environ=os.environ):
    """App-private storage: Android will not load a library from shared storage."""
    return os.path.join(environ.get("ANDROID_PRIVATE") or os.path.expanduser("~"), "srboli_voice", abi())


def make_config(model):
    path = lambda name: os.path.join(model, name).encode()
    config = Config()                       # all zero: the library's own defaults
    config.model.kokoro.model = path("model.int8.onnx")
    config.model.kokoro.voices = path("voices.bin")
    config.model.kokoro.tokens = path("tokens.txt")
    config.model.kokoro.data_dir = path("espeak-ng-data")
    config.model.kokoro.length_scale = 1.0
    config.model.num_threads = max(2, min(4, (os.cpu_count() or 4) // 2))
    config.model.provider = b"cpu"
    config.max_num_sentences = 1
    config.silence_scale = 0.2
    return config


_loaded = {}                 # model folder -> (library, voice); loading takes seconds
_lock = threading.Lock()


def load_library(folder):
    for name in LIBRARIES:
        lib = C.CDLL(os.path.join(folder, name), mode=C.RTLD_GLOBAL)
    lib.SherpaOnnxCreateOfflineTts.restype = C.c_void_p
    lib.SherpaOnnxCreateOfflineTts.argtypes = [C.POINTER(Config)]
    lib.SherpaOnnxOfflineTtsGenerate.restype = C.POINTER(Audio)
    lib.SherpaOnnxOfflineTtsGenerate.argtypes = [C.c_void_p, _S, _I, _F]
    lib.SherpaOnnxWriteWave.argtypes = [C.POINTER(_F), _I, _I, _S]
    lib.SherpaOnnxDestroyOfflineTtsGeneratedAudio.argtypes = [C.POINTER(Audio)]
    return lib


def synthesize(model, text, voice, rate, out_path, folder=None):
    """Write `text` as speech to the WAV file `out_path`."""
    with _lock:
        if model not in _loaded:
            try:
                lib = load_library(folder or library_dir())
            except (OSError, AttributeError) as e:
                raise SpeechError(f"This phone could not load the voice: {e}")
            tts = lib.SherpaOnnxCreateOfflineTts(C.byref(make_config(model)))
            if not tts:
                raise SpeechError("The voice did not start. Remove and download it again.")
            _loaded[model] = (lib, tts)
        lib, tts = _loaded[model]
        audio = lib.SherpaOnnxOfflineTtsGenerate(tts, text.encode("utf-8"), int(voice), clamp_rate(rate))
        if not audio:
            raise SpeechError("The voice made no sound for this text.")
        try:
            a = audio.contents
            if not lib.SherpaOnnxWriteWave(a.samples, a.n, a.sample_rate, out_path.encode()):
                raise SpeechError("Could not write the sound file.")
        finally:
            lib.SherpaOnnxDestroyOfflineTtsGeneratedAudio(audio)


class AndroidPlayer:
    """One sound file at a time through the phone's MediaPlayer."""

    def __init__(self):
        self._player, self._stopped = None, False

    def play(self, path, cancelled=lambda: False):
        import time
        from jnius import autoclass
        player = autoclass("android.media.MediaPlayer")()
        try:
            player.setDataSource(path)
            player.prepare()
            self._player, self._stopped = player, False
            player.start()
            while not self._stopped and not cancelled() and player.isPlaying():
                time.sleep(0.05)
        except Exception as e:
            raise SpeechError(f"Could not play the sound: {e}")
        finally:
            self._player = None
            player.release()

    def stop(self):
        self._stopped = True            # play() notices and releases the player


class AndroidKokoroEngine(KokoroEngine):
    def __init__(self, data_dir, voice=0):
        super().__init__(data_dir, voice)
        self._player = AndroidPlayer()

    def _synth(self, text, rate, path):
        synthesize(model_dir(self.data_dir), text, self.voice, rate, path)

    def _make(self, text, rate, cancelled):
        if cancelled():
            return None
        with self._lock:
            self._n += 1
            path = os.path.join(self._tmp.name, f"{self._n}.wav")
        self._synth(text, rate, path)
        return None if cancelled() else path

    def render(self, text, rate, path, cancelled):
        if not cancelled():
            self._synth(text, rate, path)

    def playback(self, path, cancelled):
        self._player.play(path, cancelled)

    def stop(self):
        self._player.stop()
        self._ahead = self._upcoming = None

    def thread_done(self):
        from jnius import detach
        detach()
