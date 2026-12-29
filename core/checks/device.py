# core/checks/device.py - "will Srboli work on THIS device?" (the other checks ask
# whether each tool still works). Reads the device, writes nothing of the user's.
# The only network use is one certificate-checked connection to github.com, which
# is where updates and downloads come from; nothing is sent.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import platform
import shutil
import socket
import ssl
import sys
import tempfile

OK, WARN, PROBLEM, INFO = "OK", "LOOK", "PROBLEM", "INFO"


def _memory():
    """(total, available) bytes, or None."""
    try:
        import psutil
        m = psutil.virtual_memory()
        return m.total, m.available
    except Exception:
        pass
    try:                                    # Android and other Linux without psutil
        values = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, rest = line.partition(":")
                values[k] = int(rest.split()[0]) * 1024
        return values["MemTotal"], values.get("MemAvailable", values["MemTotal"])
    except Exception:
        return None


def _gb(n):
    return f"{n / 1e9:.1f} GB"


def memory():
    got = _memory()
    if not got:
        return INFO, "Memory", "Could not read it."
    total, free = got
    detail = f"{_gb(total)} in total, {_gb(free)} free now."
    if total < 3e9:
        return WARN, "Memory", detail + " Heavy tools (video, AI) may be slow."
    if free < 5e8:
        return WARN, "Memory", detail + " Little is free: close other programs."
    return OK, "Memory", detail


def processor():
    n = os.cpu_count() or 1
    return (WARN if n <= 2 else OK), "Processor", f"{n} core(s), {platform.machine()}."


def disk(folder):
    try:
        free = shutil.disk_usage(folder).free
    except OSError as e:
        return WARN, "Storage", f"Could not read free space: {e}"
    detail = f"{_gb(free)} free where Srboli keeps its data."
    if free < 1e8:
        return PROBLEM, "Storage", detail + " Almost full."
    return (WARN if free < 5e8 else OK), "Storage", detail


def data_folder(folder):
    try:
        os.makedirs(folder, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder):
            pass
        return OK, "Data folder", f"Srboli can write to {folder}."
    except OSError as e:
        return PROBLEM, "Data folder", f"Cannot write to {folder}: {e}"


def screen():
    try:
        from kivy.core.window import Window
        from kivy.metrics import Metrics
    except Exception as e:
        return INFO, "Screen", f"Not available ({e})."
    w, h = Window.size
    detail = f"{w} x {h} pixels, {Metrics.dpi:.0f} dpi."
    return (WARN, "Screen", detail + " Very small: some tools will be cramped.") \
        if min(w, h) < 320 else (OK, "Screen", detail)


def graphics():
    try:
        from kivy.graphics.opengl import GL_RENDERER, GL_VERSION, glGetString
        renderer = glGetString(GL_RENDERER).decode("utf-8", "replace")
        version = glGetString(GL_VERSION).decode("utf-8", "replace")
    except Exception as e:
        return INFO, "Graphics", f"Not available ({e})."
    detail = f"{renderer} (OpenGL {version.split()[0]})."
    if any(s in renderer.lower() for s in ("llvmpipe", "software", "swrast")):
        return WARN, "Graphics", detail + " Software drawing: animations will be slow."
    return OK, "Graphics", detail


def sound_out():
    from core import speech_core
    if "ANDROID_ARGUMENT" in os.environ:
        return OK, "Reading aloud", "Uses the phone's own voice engine."
    kind = speech_core.desktop_kind()
    return (OK, "Reading aloud", f"System voice found ({kind}).") if kind else \
        (WARN, "Reading aloud", "No system voice. On Linux install speech-dispatcher "
                                "or espeak-ng; the Kokoro voice also works.")


def microphone():
    from core import dictation_core as d
    if d.is_android():
        from core import android_storage as a
        return (OK, "Microphone", "Allowed.") if a.has_microphone() else \
            (WARN, "Microphone", "Not allowed yet: Settings > Permissions.")
    if d.recorder_command():
        found = "recorder found"
    else:
        try:
            import sounddevice  # noqa: F401
            found = "sounddevice found"
        except Exception:
            return WARN, "Microphone", "No way to record sound (install pulseaudio-utils or alsa-utils)."
    problem = d.engine_problem()
    return (WARN, "Dictation", f"Microphone ok ({found}), but: {problem}") if problem else \
        (OK, "Dictation", f"Microphone and recogniser are ready ({found}).")


def helpers():
    from core import video_dl_core
    kind, where = video_dl_core.backend()
    out = [(OK if shutil.which("ffmpeg") else INFO, "ffmpeg",
            "Found." if shutil.which("ffmpeg") else
            "Not found: HD video joining and mp3 saving are limited without it.")]
    if "ANDROID_ARGUMENT" not in os.environ:
        out.append((OK if kind else INFO, "yt-dlp",
                    f"Found ({kind})." if kind else "Not installed: press Download yt-dlp in the Video Downloader."))
    return out


def network(host="github.com", timeout=6):
    """DNS, a TLS handshake, and the certificates: what every download needs."""
    try:
        socket.getaddrinfo(host, 443)
    except OSError as e:
        return WARN, "Network", f"Cannot find {host} ({e}). Offline? Tools that download will not work."
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=host):
                pass
        return OK, "Network", f"Connected to {host} with valid certificates."
    except ssl.SSLCertVerificationError as e:
        source = ", from the app's bundle" if os.environ.get("SSL_CERT_FILE") else ""
        read = f" ({ctx.cert_store_stats()['x509_ca']} certificates read{source})"
        return PROBLEM, "Certificates", f"{host} was refused: {e.verify_message}{read}. Downloads will fail."
    except OSError as e:
        return WARN, "Network", f"Found {host} but could not connect: {e}."


def permissions():
    if "ANDROID_ARGUMENT" not in os.environ:
        return []
    from core import android_storage as a
    from core import permissions as p
    try:
        from core import overlay_android
        floating = overlay_android.is_on()
    except Exception:
        floating = False
    return [(OK if granted else INFO, title, "Allowed." if granted else "Not allowed (Settings > Permissions).")
            for _k, title, granted, _u in p.rows(a.has_full_storage_access(),
                                                  a.has_notification_permission(),
                                                  a.has_microphone(), floating)]


def run(data_dir, online=True):
    """[(status, name, detail)]"""
    from core.version import VERSION
    results = [(INFO, "Srboli", f"Version {VERSION}, {platform.system()} {platform.release()}, "
                                f"Python {sys.version.split()[0]}.")]
    steps = [memory, processor, lambda: disk(data_dir), lambda: data_folder(data_dir),
             screen, graphics, sound_out, microphone, helpers, permissions]
    if online:
        steps.append(network)
    for step in steps:
        try:
            got = step()
        except Exception as e:                  # one broken probe must not hide the rest
            got = (INFO, getattr(step, "__name__", "check"), f"Could not check: {e}")
        results += got if isinstance(got, list) else [got]
    return results


def report(results):
    bad = [r for r in results if r[0] in (WARN, PROBLEM)]
    lines = [f"{s:7} {name}: {detail}" for s, name, detail in results]
    lines.append("")
    lines.append("Everything needed is in place." if not bad else
                 f"{len(bad)} thing(s) to look at: " + ", ".join(r[1] for r in bad) + ".")
    return "\n".join(lines) + "\n"
