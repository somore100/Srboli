# core/audio_length.py - how long a sound is, read from its header. Decoding the whole
# file to find out took 1.3 GB of memory for an hour of MP3. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import wave

# layer III bit rates (kbit/s): MPEG-1, then MPEG-2 and 2.5
_KBPS = ((0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
         (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160))
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def length(path):
    """Seconds, or 0.0 when it can't be told without decoding."""
    probe = shutil.which("ffprobe")
    if probe:
        try:
            done = subprocess.run(
                [probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                 path], capture_output=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return float(done.stdout.decode().strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return from_header(path)


def from_header(path):
    """The same without ffprobe: WAV, FLAC, MP3, Ogg and Opus."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".wav":
            with wave.open(path, "rb") as w:
                return w.getnframes() / w.getframerate()
        if ext == ".flac":
            with open(path, "rb") as f:
                head = f.read(26)
            if head[:4] == b"fLaC":             # rate 20 bits, ..., samples 36 bits
                bits = int.from_bytes(head[18:26], "big")
                return (bits & (1 << 36) - 1) / (bits >> 44)
        if ext == ".mp3":
            return _mp3(path)
        if ext in (".ogg", ".oga", ".opus"):
            return _ogg(path)
    except (OSError, EOFError, ZeroDivisionError, IndexError, wave.Error):
        pass
    return 0.0


def _mp3(path):
    with open(path, "rb") as f:
        head = f.read(10)
        skip = 0
        if head[:3] == b"ID3":                  # tags (and cover picture) come first
            skip = 10 + (head[6] << 21 | head[7] << 14 | head[8] << 7 | head[9])
        f.seek(skip)
        block = f.read(65536)
    for i in range(len(block) - 4):
        second, third = block[i + 1], block[i + 2]
        version, layer = second >> 3 & 3, second >> 1 & 3
        bit_rate, rate = third >> 4, third >> 2 & 3
        if (block[i] != 0xFF or second & 0xE0 != 0xE0 or version == 1 or layer != 1
                or bit_rate in (0, 15) or rate == 3):
            continue
        samples = 1152 if version == 3 else 576
        mono = block[i + 3] >> 6 == 3
        side = (17 if mono else 32) if version == 3 else (9 if mono else 17)
        tag = block[i + 4 + side:i + 16 + side]
        if tag[:4] in (b"Xing", b"Info") and tag[7] & 1:          # says how many frames
            return int.from_bytes(tag[8:12], "big") * samples / _RATES[version][rate]
        kbps = _KBPS[0 if version == 3 else 1][bit_rate]
        return (os.path.getsize(path) - skip - i) * 8 / (kbps * 1000)
    return 0.0


def _ogg(path):
    with open(path, "rb") as f:
        first = f.read(200)
        f.seek(max(0, os.path.getsize(path) - 65536))
        last = f.read()
    page = last.rfind(b"OggS")
    if page < 0:
        return 0.0
    position = int.from_bytes(last[page + 6:page + 14], "little")      # in samples
    vorbis = first.find(b"\x01vorbis")
    if vorbis >= 0:
        return position / int.from_bytes(first[vorbis + 12:vorbis + 16], "little")
    return position / 48000 if b"OpusHead" in first else 0.0
