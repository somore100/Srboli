# core/upscale_core.py - AI upscaling with Real-ESRGAN, run as a separate program.
#
# The program and its models (realesrgan-ncnn-vulkan, MIT; Real-ESRGAN models, BSD-3,
# both by Xintao Wang) are not part of Srboli: they are downloaded on request from the
# authors' own release, and installed only if they match the checksum written here.
# Computers only; it needs a graphics card that does Vulkan.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile

from core.fetch import fetch, FetchError
from core import image_tools_core as images

BASE = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
# system -> (file, SHA-256, size in MB). An empty checksum means: do not install.
# The authors publish none; these are of the files as downloaded on 2026-12-21.
BUILDS = {
    "Linux": ("realesrgan-ncnn-vulkan-20220424-ubuntu.zip",
        "e5aa6eb131234b87c0c51f82b89390f5e3e642b7b70f2b9bbe95b6a285a40c96", 47),
    "Windows": ("realesrgan-ncnn-vulkan-20220424-windows.zip",
        "abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d", 46),
    "Darwin": ("realesrgan-ncnn-vulkan-20220424-macos.zip",
        "e0ad05580abfeb25f8d8fb55aaf7bedf552c375b5b4d9bd3c8d59764d2cc333a", 52),
}
MODELS = {"Photos": "realesrgan-x4plus", "Drawings and anime": "realesrgan-x4plus-anime"}
FACTORS = (4, 2)
PROGRAM = "realesrgan-ncnn-vulkan"
CREDIT = "Uses Real-ESRGAN by Xintao Wang (MIT and BSD-3 licences)."


class UpscaleError(Exception):
    pass


class Cancelled(UpscaleError):
    pass


def build(system=None, machine=None):
    """(file, sha256, MB) for this computer, or None (phones, ARM Linux)."""
    if "ANDROID_ARGUMENT" in os.environ:
        return None
    system = system or platform.system()
    machine = machine or platform.machine()
    if system != "Darwin" and machine not in ("x86_64", "AMD64"):
        return None
    entry = BUILDS.get(system)
    return entry if entry and entry[1] else None


def folder():
    from core.helpers_core import tools_dir
    return os.path.join(tools_dir(), "realesrgan")


def program():
    """The installed program, or ''."""
    name = PROGRAM + (".exe" if os.name == "nt" else "")
    path = os.path.join(folder(), name)
    return path if os.path.isfile(path) else ""


def _wanted(name):
    """Where a zip entry goes, or '' for what is not needed (and anything odd)."""
    parts = name.replace("\\", "/").split("/")
    if ".." in parts or not parts[-1]:
        return ""
    if parts[-1] in (PROGRAM, PROGRAM + ".exe") or parts[-1].lower().endswith(".dll"):
        return parts[-1]
    if len(parts) >= 2 and parts[-2] == "models" and parts[-1].endswith((".bin", ".param")):
        return os.path.join("models", parts[-1])
    return ""


def install(progress=None, cancelled=lambda: False, base=BASE, entry=None):
    entry = entry or build()
    if not entry or not entry[1]:
        raise UpscaleError("There is no upscaler download for this device.")
    target = folder()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.path.dirname(target)) as tmp:
        archive, fresh = os.path.join(tmp, "a.zip"), os.path.join(tmp, "new")
        try:
            fetch(base + entry[0], archive, entry[1], progress, cancelled)
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    name = _wanted(info.filename)
                    if not name or info.is_dir():
                        continue
                    out = os.path.join(fresh, name)
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    with z.open(info) as source, open(out, "wb") as f:
                        shutil.copyfileobj(source, f)
            exe = os.path.join(fresh, PROGRAM + (".exe" if os.name == "nt" else ""))
            if not os.path.isfile(exe) or not os.path.isdir(os.path.join(fresh, "models")):
                raise UpscaleError("The download does not hold the program and its models.")
            os.chmod(exe, 0o755)
            shutil.rmtree(target, ignore_errors=True)
            os.replace(fresh, target)
        except (OSError, FetchError, zipfile.BadZipFile) as e:
            raise UpscaleError(f"Couldn't get the upscaler: {e}")


def remove():
    shutil.rmtree(folder(), ignore_errors=True)


def upscale(src, out_dir, model="realesrgan-x4plus", factor=4, fmt_choice="keep", quality=92,
            on_percent=None, cancel=None, exe=None):
    """A new, bigger copy of one picture; returns (path, (width, height))."""
    exe = exe or program()
    if not exe:
        raise UpscaleError("The upscaler is not installed yet (Image Tools > AI upscale).")
    if model not in MODELS.values() or factor not in FACTORS:
        raise UpscaleError("Unknown model or size.")
    cancel = cancel or threading.Event()
    img = images.load(src)                      # upright, and any format Pillow reads
    w, h = img.size
    if w * h * 16 > images.MAX_PIXELS or max(w, h) * 4 > images.MAX_SIDE_LIMIT:
        raise UpscaleError(f"{w} x {h} px is already too big to upscale "
                           f"(about {images.MAX_PIXELS // 16_000_000} megapixels is the most).")
    with tempfile.TemporaryDirectory(prefix="srboli-upscale-") as tmp:
        source, result = os.path.join(tmp, "in.png"), os.path.join(tmp, "out.png")
        img.save(source, "PNG")
        command = [exe, "-i", source, "-o", result, "-n", model, "-s", "4",
                   "-m", os.path.join(os.path.dirname(exe), "models"), "-f", "png"]
        flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
        proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                text=True, errors="replace", **flags)
        ended = threading.Event()

        def watch():
            while not ended.wait(0.2):
                if cancel.is_set():
                    proc.kill()
                    return

        threading.Thread(target=watch, daemon=True).start()
        last = ""
        try:
            for line in proc.stderr:
                m = re.match(r"\s*([\d.]+)%", line)
                if m and on_percent:
                    on_percent(min(100.0, float(m.group(1))))
                elif line.strip():
                    last = line.strip()
            code = proc.wait()
        finally:
            ended.set()
            if proc.poll() is None:
                proc.kill()
        if cancel.is_set():
            raise Cancelled("Cancelled.")
        if code != 0 or not os.path.isfile(result):
            raise UpscaleError("The upscaler stopped. It needs a graphics card with Vulkan."
                               + (f" It said: {last[:160]}" if last else ""))
        big = images.load(result)
        if factor == 2:
            big = big.resize((w * 2, h * 2), images.Image.LANCZOS)
        fmt = images._target_format(src, fmt_choice)
        stem = os.path.splitext(os.path.basename(src))[0]
        out = images.unique_path(out_dir, f"{stem}-{factor}x", images.EXT[fmt])
        images.save_image(big, out, fmt, quality)
        return out, big.size
