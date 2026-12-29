# tests/test_kokoro_android.py - the phone voice: struct layout against a C compiler,
# calls through a stand-in library, and taking the libraries out of the archive.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import ctypes as C
import io, os, shutil, subprocess, sys, tarfile, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import kokoro_android as a
from core import kokoro_core as k
from core.fetch import FetchError

tmp = tempfile.mkdtemp()
lib_dir = os.path.join(tmp, "lib"); os.makedirs(lib_dir)
# the declarations below are those of sherpa-onnx v1.13.8 c-api.h, field for field
STUB = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef const char *S;
typedef struct { S model, lexicon, tokens, data_dir; float a, b, c; S dict_dir; } Vits;
typedef struct { S acoustic_model, vocoder, lexicon, tokens, data_dir; float a, b; S dict_dir; } Matcha;
typedef struct { S model, voices, tokens, data_dir; float length_scale; S dict_dir, lexicon, lang; } Kokoro;
typedef struct { S model, voices, tokens, data_dir; float length_scale; } Kitten;
typedef struct { S tokens, encoder, decoder, vocoder, data_dir, lexicon; float a, b, c, d; } Zipvoice;
typedef struct { S a, b, c, d, e, f, g; int32_t n; } Pocket;
typedef struct { S a, b, c, d, e, f, g; } Supertonic;
typedef struct { Vits vits; int32_t num_threads, debug; S provider; Matcha matcha; Kokoro kokoro;
  Kitten kitten; Zipvoice zipvoice; Pocket pocket; Supertonic supertonic; } Model;
typedef struct { Model model; S rule_fsts; int32_t max_num_sentences; S rule_fars; float silence_scale; } Config;
typedef struct { const float *samples; int32_t n, sample_rate; } Audio;
static float data[4]; static Audio audio = { data, 4, 24000 }; static char seen[2000];
const void *SherpaOnnxCreateOfflineTts(const Config *c) {
  snprintf(seen, sizeof seen, "%s|%s|%.1f|%d|%s|%d|%.1f|%zu", c->model.kokoro.model,
    c->model.kokoro.data_dir, c->model.kokoro.length_scale, c->model.num_threads, c->model.provider,
    c->max_num_sentences, c->silence_scale, sizeof(Config));
  return seen; }
const Audio *SherpaOnnxOfflineTtsGenerate(const void *t, const char *text, int32_t sid, float speed) {
  snprintf(seen + strlen(seen), 100, "|%s|%d|%.1f", text, sid, speed); return &audio; }
int32_t SherpaOnnxWriteWave(const float *s, int32_t n, int32_t rate, const char *path) {
  FILE *f = fopen(path, "w"); if (!f) return 0; fprintf(f, "%d %d %s", n, rate, seen); fclose(f); return 1; }
void SherpaOnnxDestroyOfflineTtsGeneratedAudio(const Audio *p) {}
'''
if shutil.which("gcc"):
    src = os.path.join(tmp, "stub.c")
    open(src, "w").write(STUB)
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", os.path.join(lib_dir, a.LIBRARIES[1]), src], check=True)
    subprocess.run(["gcc", "-shared", "-fPIC", "-x", "c", "-o", os.path.join(lib_dir, a.LIBRARIES[0]), "-"],
                   input="int ort_stub;", text=True, check=True)
    out = os.path.join(tmp, "out.wav")
    a.synthesize("/m", "Hello there", 3, 1.5, out, folder=lib_dir)
    n, rate, seen = open(out).read().split(" ", 2)
    got = seen.split("|")
    assert (n, rate) == ("4", "24000"), (n, rate)
    assert got[:3] == ["/m/model.int8.onnx", "/m/espeak-ng-data", "1.0"], got
    assert got[4:7] == ["cpu", "1", "0.2"] and int(got[7]) == C.sizeof(a.Config), got
    assert got[8:] == ["Hello there", "3", "1.5"], got
else:
    print("no gcc: layout not checked")


def archive(names):
    path = os.path.join(tmp, "x.tar.bz2")
    with tarfile.open(path, "w:bz2") as tar:
        for name in names:
            info = tarfile.TarInfo(name); info.size = 3
            tar.addfile(info, io.BytesIO(b"lib"))
    return path


folder = os.path.join(tmp, "got")
k.unpack_libraries(archive([f"./jniLibs/arm64-v8a/{n}" for n in a.LIBRARIES]
                           + ["./jniLibs/x86/libonnxruntime.so", "../evil"]), folder, "arm64-v8a", a.LIBRARIES)
assert sorted(os.listdir(folder)) == sorted(a.LIBRARIES)
try:
    k.unpack_libraries(archive(["./jniLibs/x86/libonnxruntime.so"]), folder + "2", "arm64-v8a", a.LIBRARIES)
    raise SystemExit("accepted an archive without this chip")
except FetchError:
    pass

os.environ["ANDROID_ARGUMENT"], os.environ["ANDROID_PRIVATE"] = "1", tmp
data = os.path.join(tmp, "data")
assert k.program_for() == k.ANDROID_LIBS
assert k.program_path(data).startswith(tmp) and k.program_path(data).endswith("libsherpa-onnx-c-api.so")
assert not k.installed(data)
print("kokoro android OK")
