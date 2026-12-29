# core/local_ai.py - AI apps and models that are already on this computer, so nothing
# has to be downloaded twice. Looks only at this machine; sends nothing anywhere else.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from core import ai_core

# name, provider, address: the usual ports of the usual apps
SERVERS = [
    ("LM Studio", "openai", "http://localhost:1234/v1"),
    ("Ollama", "ollama", "http://localhost:11434"),
    ("Jan", "openai", "http://localhost:1337/v1"),
    ("llama.cpp server", "openai", "http://localhost:8080/v1"),
    ("GPT4All", "openai", "http://localhost:4891/v1"),
    ("KoboldCpp", "openai", "http://localhost:5001/v1"),
]
# where those apps keep their model files (below the home folder)
MODEL_DIRS = [".lmstudio/models", ".cache/lm-studio/models", ".cache/llama.cpp",
              "jan/models", ".local/share/Jan/data/llamacpp/models",
              ".local/share/nomic.ai/GPT4All", "AppData/Local/nomic.ai/GPT4All", "models"]


def _ask(provider, url):
    """The models a server on this computer offers, or None when nothing answers."""
    try:
        out = ai_core._http(ai_core._join(url, "/api/tags" if provider == "ollama" else "/models"),
                            timeout=2)
        rows = out.get("models" if provider == "ollama" else "data", [])
        key = "name" if provider == "ollama" else "id"
        return [m[key] for m in rows if isinstance(m, dict) and m.get(key)]
    except (ai_core.AIError, AttributeError, TypeError):
        return None


def find_servers(ask=_ask):
    """[(app name, provider, address, [models])] for the apps that are running."""
    out = []
    for name, provider, url in SERVERS:
        models = ask(provider, url)
        if models:
            out.append((name, provider, url, [m for m in models if "embed" not in m.lower()]))
    return out


def find_files(home=None, limit=60):
    """[(path, size in bytes)] of .gguf chat models other apps downloaded."""
    home = home or os.path.expanduser("~")
    found = {}
    for rel in MODEL_DIRS:
        top = os.path.join(home, *rel.split("/"))
        for base, dirs, files in os.walk(top):
            if base[len(top):].count(os.sep) >= 4:
                dirs[:] = []
            for f in files:
                low = f.lower()
                # projectors and embedding models are not something to chat with
                if low.endswith(".gguf") and "mmproj" not in low and "embed" not in low:
                    path = os.path.join(base, f)
                    try:
                        found[os.path.realpath(path)] = os.path.getsize(path)
                    except OSError:
                        pass
                    if len(found) >= limit:
                        return sorted(found.items())
    return sorted(found.items())
