# core/srboliai_core.py - SrboliAI: a small model that runs on this computer.
# The engine is llama.cpp's llama-server; Srboli downloads it and one model
# only when asked, checks both against their published SHA-256, and runs the
# server itself, on this computer only. Kivy-free.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import atexit
import os
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile

import app_data
from core.fetch import FetchError, fetch

NAME = "SrboliAI"

ENGINE_BUILD = "b13368"
_ENGINE_URL = "https://github.com/ggml-org/llama.cpp/releases/download/%s/llama-%s-bin-%s"
# (system, machine) -> (file suffix, sha256, MB)
ENGINES = {
    ('Linux', 'x86_64'): ('ubuntu-x64.tar.gz',
        '20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83', 25),
    ('Linux', 'aarch64'): ('ubuntu-arm64.tar.gz',
        'd8d87879ea308f4f3e6bfcd2ed2b913e39da20d1da890958607be6aa51494580', 20),
    ('Windows', 'AMD64'): ('win-cpu-x64.zip',
        '6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f', 27),
    ('Windows', 'ARM64'): ('win-cpu-arm64.zip',
        '657c75770f99e64ad1be8714244af0889e68fa77cb12fc080867e497286c7598', 15),
    ('Darwin', 'arm64'): ('macos-arm64.tar.gz',
        '615d610946ca893197d29d6fe4fced29db4a65aafc06c6883617902cdf8b066c', 18),
}

MODELS = {      # smallest first
    "small": {"label": "Qwen3.5 0.8B", "repo": "unsloth/Qwen3.5-0.8B-GGUF",
        "revision": "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0",
        "file": "Qwen3.5-0.8B-Q4_K_M.gguf",
        "sha256": "bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517",
        "mb": 533, "min_ram": 0, "licence": "Apache 2.0"},
    "medium": {"label": "Gemma 4 E2B", "repo": "ggml-org/gemma-4-E2B-it-GGUF",
        "revision": "2a8538c2e2d4687953a86c422c7c623cfd022880",
        "file": "gemma-4-E2B-it-Q4_0.gguf",
        "sha256": "8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52",
        "mb": 2841, "min_ram": 7, "licence": "Apache 2.0"},
    "large": {"label": "Gemma 4 E4B", "repo": "ggml-org/gemma-4-E4B-it-GGUF",
        "revision": "8903cb408c7df39cde2ed15fac397e6d7be92951",
        "file": "gemma-4-E4B-it-Q4_0.gguf",
        "sha256": "a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2",
        "mb": 4591, "min_ram": 14, "licence": "Apache 2.0"},
}

IDLE_STOP = 600         # seconds without a question, then the memory is freed


class SrboliAIError(Exception):
    """Worded for the user."""


def folder():
    return os.path.join(app_data.get_data_dir(), "srboliai")


def engine_for(system=None, machine=None):
    """(suffix, sha256, MB) of the engine for this computer, or None."""
    if "ANDROID_ARGUMENT" in os.environ:
        return None
    return ENGINES.get((system or platform.system(), machine or platform.machine()))


def engine_url(suffix):
    return _ENGINE_URL % (ENGINE_BUILD, ENGINE_BUILD, suffix)


def model_url(model_id):
    m = MODELS[model_id]
    return "https://huggingface.co/%s/resolve/%s/%s" % (m["repo"], m["revision"], m["file"])


def hardware():
    """(memory in GB, processor cores)."""
    try:
        try:
            import psutil
        except ImportError:
            from core import psutil_lite as psutil
        ram = psutil.virtual_memory().total / 1024 ** 3
    except Exception:
        ram = 4.0
    return ram, os.cpu_count() or 2


def suggest(ram_gb, cores):
    """An everyday model: one that answers without taking over the computer, not the
    biggest that fits. The large one stays a choice. (A "16 GB" machine reports a bit
    less than 16, hence the margin.)"""
    if ram_gb >= 12 and cores >= 4:
        return "medium"
    return "small"


def _engine_dir():
    return os.path.join(folder(), "engine", ENGINE_BUILD)


def server_path():
    name = "llama-server.exe" if os.name == "nt" else "llama-server"
    for root, _dirs, files in os.walk(_engine_dir()):
        if name in files:
            return os.path.join(root, name)
    return ""


def is_file_model(model_id):
    """A .gguf file another app downloaded, named by its full path."""
    return bool(model_id) and model_id.lower().endswith(".gguf") and os.path.isabs(model_id)


def model_path(model_id):
    if is_file_model(model_id):
        return model_id
    return os.path.join(folder(), "models", MODELS[model_id]["file"])


def installed():
    """Model ids that are downloaded."""
    return [k for k in MODELS if os.path.isfile(model_path(k))]


def ready(model_id=None):
    if is_file_model(model_id):
        return bool(server_path()) and os.path.isfile(model_id)
    have = installed()
    return bool(server_path()) and (model_id in have if model_id else bool(have))


def download_size(model_id):
    """MB still to be fetched for this model."""
    total = 0
    if not server_path() and engine_for():
        total += engine_for()[2]
    if model_id and model_id not in installed():        # None: the engine alone
        total += MODELS[model_id]["mb"]
    return total


def _unpack(archive, into):
    shutil.rmtree(into, ignore_errors=True)
    os.makedirs(into)
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(into)          # zipfile drops "..", leading slashes
    else:
        with tarfile.open(archive) as t:
            if hasattr(tarfile, "data_filter"):
                t.extractall(into, filter="data")
            else:
                raise SrboliAIError("This Python is too old to unpack the engine safely.")


def install(model_id, progress=None, cancelled=lambda: False):
    """Download what is missing. progress(step, done_bytes, total_bytes)."""
    engine = engine_for()
    if not engine:
        raise SrboliAIError("SrboliAI isn't available on this device yet.")
    os.makedirs(os.path.join(folder(), "models"), exist_ok=True)
    need = download_size(model_id) * 1.1 * 1000 * 1000
    if shutil.disk_usage(folder()).free < need:
        raise SrboliAIError("Not enough free disk space for this model.")
    part = None
    try:
        if not server_path():
            suffix, digest, _mb = engine
            part = os.path.join(folder(), "engine-" + suffix)
            fetch(engine_url(suffix), part, digest,
                  progress and (lambda d, t: progress("Engine", d, t)), cancelled)
            _unpack(part, _engine_dir())
            os.remove(part)
            if not server_path():
                raise SrboliAIError("The engine download has no llama-server in it.")
            os.chmod(server_path(), 0o755)
        if model_id and model_id not in installed():
            target = model_path(model_id)
            part = target + ".part"
            fetch(model_url(model_id), part, MODELS[model_id]["sha256"],
                  progress and (lambda d, t: progress("Model", d, t)), cancelled)
            os.replace(part, target)
    except (OSError, FetchError, tarfile.TarError, zipfile.BadZipFile) as e:
        raise SrboliAIError(str(e) if isinstance(e, FetchError)
                            else f"Couldn't download SrboliAI: {e}")
    finally:
        if part and os.path.exists(part):
            os.remove(part)


def remove(model_id=None):
    """Delete one model, or everything SrboliAI downloaded."""
    stop()
    if model_id is None:
        shutil.rmtree(folder(), ignore_errors=True)
    elif os.path.exists(model_path(model_id)):
        os.remove(model_path(model_id))


# ── the running server ───────────────────────────────────────────────────────
_lock = threading.RLock()
_server = {}            # proc, model, url, key, timer


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def command(model_id, port, context=8192):
    return [server_path(), "-m", model_path(model_id), "--host", "127.0.0.1",
            "--port", str(port), "-c", str(context),
            "--reasoning-budget", "0"]          # short answers, no long "thinking"


def _healthy(url):
    try:
        with urllib.request.urlopen(url + "/health", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def _idle_timer():
    if _server.get("timer"):
        _server["timer"].cancel()
    t = threading.Timer(IDLE_STOP, stop)
    t.daemon = True
    _server["timer"] = t
    t.start()


def ensure_running(model_id=None, wait=180, context=8192):
    """Start the server if needed; returns (base url for /v1, key)."""
    with _lock:
        have = installed()
        if not (is_file_model(model_id) and os.path.isfile(model_id)):
            model_id = model_id if model_id in have else (have[-1] if have else None)
        if not model_id or not server_path():
            raise SrboliAIError("Set SrboliAI up first (Settings > AI).")
        proc = _server.get("proc")
        if proc and proc.poll() is None and _server["model"] == model_id \
                and _server.get("context") == context:
            _idle_timer()
            return _server["url"] + "/v1", _server["key"]
        stop()
        port, key = _free_port(), secrets.token_hex(16)
        env = dict(os.environ, LLAMA_API_KEY=key)     # not visible in the process list
        lib = os.path.dirname(server_path())
        if os.name != "nt":
            env["LD_LIBRARY_PATH"] = lib
        log = open(os.path.join(folder(), "server.log"), "wb")
        flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
        try:
            proc = subprocess.Popen(command(model_id, port, context), env=env, cwd=lib,
                                    stdout=log, stderr=subprocess.STDOUT, **flags)
        except OSError as e:
            raise SrboliAIError(f"SrboliAI couldn't start: {e}")
        finally:
            log.close()
        url = "http://127.0.0.1:%d" % port
        _server.update(proc=proc, model=model_id, url=url, key=key, context=context)
        end = time.monotonic() + wait
        while not _healthy(url):
            if proc.poll() is not None or time.monotonic() > end:
                stop()
                raise SrboliAIError("SrboliAI didn't start. A smaller model may work; "
                                    "details are in srboliai/server.log.")
            time.sleep(0.3)
        _idle_timer()
        return url + "/v1", key


def stop():
    with _lock:
        if _server.get("timer"):
            _server["timer"].cancel()
        proc = _server.get("proc")
        _server.clear()
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()


atexit.register(stop)


def label(model_id):
    if is_file_model(model_id):
        return f"{NAME}, running {os.path.basename(model_id)}"
    return f"{NAME}, powered by {MODELS[model_id]['label']}"
