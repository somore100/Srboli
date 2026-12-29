# core/ocr_core.py - the text in a picture. Kivy-free.
# A phone uses Google's on-device recogniser (java/org/somore100/srboli/TextReader.java,
# built into the APK, works offline). A computer uses the `tesseract` program if it is
# installed; nothing is bundled or downloaded there.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import time

TYPES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")
_CAMERA_REQUEST = 7312


class OcrError(Exception):
    pass


def on_android():
    return "ANDROID_ARGUMENT" in os.environ


def install_hint():
    return ("Reading text from pictures needs the free program Tesseract.\n"
            "Fedora: sudo dnf install tesseract\n"
            "Ubuntu: sudo apt install tesseract-ocr\n"
            "Windows and macOS: tesseract-ocr.github.io")


def tidy(text):
    """Trailing spaces and runs of blank lines removed."""
    out = []
    for line in (text or "").replace("\f", "").splitlines():
        line = line.rstrip()
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip("\n")


def languages(which=shutil.which, run=subprocess.run):
    """The languages tesseract has, without its helper entries."""
    program = which("tesseract")
    if not program:
        return []
    done = run([program, "--list-langs"], capture_output=True, text=True, timeout=30)
    return [l.strip() for l in done.stdout.splitlines()[1:] if l.strip() not in ("", "osd")]


def read_file(path, language="", which=shutil.which, run=subprocess.run):
    """The text in the picture at `path`, with tesseract."""
    if not os.path.isfile(path):
        raise OcrError("That file does not exist.")
    if not path.lower().endswith(TYPES):
        raise OcrError("That is not a picture (png, jpg, webp, bmp, gif or tif).")
    program = which("tesseract")
    if not program:
        raise OcrError(install_hint())
    argv = [program, os.path.abspath(path), "stdout"] + (["-l", language] if language else [])
    try:
        done = run(argv, capture_output=True, timeout=180)
    except (OSError, subprocess.SubprocessError) as e:
        raise OcrError(f"Could not read the picture: {e}")
    if done.returncode:
        raise OcrError("Tesseract could not read that picture.")
    return tidy(done.stdout.decode("utf-8", "replace"))


# -- Android -----------------------------------------------------------------
def android_reader():
    """The Java helper. Call on the main thread: other threads cannot find app classes."""
    from jnius import autoclass
    return (autoclass("org.somore100.srboli.TextReader"),
            autoclass("org.kivy.android.PythonActivity").mActivity)


def android_read(reader, source):
    """Text in a picture given as a path or a content:// address. Blocks: use a thread."""
    helper, activity = reader
    try:
        return tidy(str(helper.read(activity, source)))
    except Exception as e:
        raise OcrError(f"Could not read the picture: {e}")


def android_take_photo(on_photo, on_error):
    """The phone's own camera app. on_photo(content address) once a picture is taken;
    it is kept in the gallery. Nothing is called if the user backs out."""
    try:
        from android import activity
        from jnius import autoclass, cast
        Intent = autoclass("android.content.Intent")
        Values = autoclass("android.content.ContentValues")
        Media = autoclass("android.provider.MediaStore$Images$Media")
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        resolver = act.getContentResolver()
        values = Values()
        values.put("_display_name", time.strftime("Srboli %Y-%m-%d %H.%M.%S.jpg"))
        values.put("mime_type", "image/jpeg")
        uri = resolver.insert(Media.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            raise OcrError("the gallery did not accept a new picture")

        def result(request, code, data):
            if request != _CAMERA_REQUEST:
                return
            activity.unbind(on_activity_result=result)
            if code == -1:                                  # RESULT_OK
                on_photo(str(uri.toString()))
            else:
                resolver.delete(uri, None, None)            # no empty entry left behind

        intent = Intent("android.media.action.IMAGE_CAPTURE")
        intent.putExtra("output", cast("android.os.Parcelable", uri))
        intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION)
        activity.bind(on_activity_result=result)
        try:
            act.startActivityForResult(intent, _CAMERA_REQUEST)
        except Exception:
            activity.unbind(on_activity_result=result)
            resolver.delete(uri, None, None)
            raise
    except Exception as e:
        print(f"Srboli picture to text: camera: {e}")
        on_error(f"Could not open the camera: {e}")
