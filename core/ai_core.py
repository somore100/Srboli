# core/ai_core.py - the one door from Srboli to an AI model. No UI, no Kivy.
#
# Off by default. Nothing here ever runs by itself: a screen calls chat() only
# when the user presses one of its AI buttons, and a screen only shows such a
# button when enabled(tool) is true (master switch on, that tool ticked, and a
# provider filled in).
#
# Three kinds of provider, all spoken to with plain HTTP (standard library):
#   ollama     a model running on this PC (or another PC on the network)
#   openai     any "OpenAI compatible" service: OpenAI, OpenRouter, LM Studio...
#   anthropic  Anthropic's API
# The API key lives in <data>/config/ai.json on this device only.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import json
import os
import re
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlparse

import app_data
from core.jsonio import read_json, write_json_atomic

PROVIDERS = ["srboliai", "ollama", "openai", "anthropic"]
PROVIDER_LABELS = {"srboliai": "SrboliAI (on this computer)",
                   "ollama": "Ollama (local model)",
                   "openai": "OpenAI-compatible API",
                   "anthropic": "Anthropic API"}
DEFAULT_URLS = {"srboliai": "http://127.0.0.1",
                "ollama": "http://localhost:11434",
                "openai": "https://api.openai.com/v1",
                "anthropic": "https://api.anthropic.com"}

# A phone runs no Ollama or LM Studio of its own: there they are on a computer in the
# same Wi-Fi, and a new AI starts as an online service.
ON_PHONE = "ANDROID_ARGUMENT" in os.environ
FIRST_PROVIDER = "openai" if ON_PHONE else "ollama"
EXAMPLE_PC = "192.168.1.10"
if ON_PHONE:
    PROVIDER_LABELS["ollama"] = "Ollama (on your computer)"

# the screens that have AI buttons: key -> what the button does
TOOLS = {
    "file_sorter": "File Rules - write a sorting rule from a plain-words description",
    "text_editor": "Text Editor - fix, shorten or rewrite text",
    "learn": "Learn - write a whole course from a topic",
    "script_builder": "Script Builder - draft the steps from plain words",
    "search": "Search - find a tool from a plain sentence on the Dashboard",
}

DEFAULTS = {
    "enabled": False,
    "provider": FIRST_PROVIDER,
    "urls": dict(DEFAULT_URLS),
    "models": {p: "" for p in PROVIDERS},
    "api_key": "",
    "tools": {k: False for k in TOOLS},
    "timeout": 120,
    # Several AIs: each profile is one provider + address + model + key. The flat
    # fields above (provider, urls, models, api_key) always mirror the DEFAULT
    # profile ("active"), so everything that reads them keeps working.
    "profiles": [],
    "active": "",
    "tool_profiles": {},          # tool -> profile id ("" = the default profile)
}
MAX_TEXT = 12000          # characters sent in one request


class AIError(Exception):
    """A problem with a request, worded for the user."""


def _path():
    return os.path.join(app_data.subdir("config"), "ai.json")


# per AI: how it answers. 0 / "" = leave it to the usual value
OPTIONS = ("temperature", "context", "max_tokens")
# services that can be added with their address filled in: (name, provider, address)
PRESETS = [
    ("OpenAI", "openai", "https://api.openai.com/v1"),
    ("Anthropic", "anthropic", "https://api.anthropic.com"),
    ("Google Gemini", "openai", "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("OpenRouter", "openai", "https://openrouter.ai/api/v1"),
    ("Groq", "openai", "https://api.groq.com/openai/v1"),
    ("Mistral", "openai", "https://api.mistral.ai/v1"),
    ("DeepSeek", "openai", "https://api.deepseek.com/v1"),
    ("Together", "openai", "https://api.together.xyz/v1"),
    ("Other OpenAI-compatible", "openai", "https://"),
]


def local_presets(phone):
    where, host = ("on your computer", EXAMPLE_PC) if phone else ("this computer", "localhost")
    return [(f"LM Studio ({where})", "openai", f"http://{host}:1234/v1"),
            (f"Ollama ({where})", "ollama", f"http://{host}:11434")]


PRESETS[-1:-1] = local_presets(ON_PHONE)


def number(value, low, high, default=0):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, v)) if v == v else default


def options(raw):
    """The clean answering options of a profile."""
    t = str(raw.get("temperature", "")).strip().replace(",", ".")
    return {"temperature": "" if number(t, 0, 2, None) is None else number(t, 0, 2),
            "context": int(number(raw.get("context"), 0, 1_000_000)),
            "max_tokens": int(number(raw.get("max_tokens"), 0, 100_000))}


def new_profile(provider="ollama", name="", url=None, model="", api_key="", pid=None):
    import uuid
    provider = provider if provider in PROVIDERS else "ollama"
    return {"id": pid or uuid.uuid4().hex[:8],
            "name": name or PROVIDER_LABELS[provider],
            "provider": provider,
            "url": DEFAULT_URLS[provider] if url is None else url,
            "model": model, "api_key": api_key,
            "temperature": "", "context": 0, "max_tokens": 0}


def _clean_profile(raw):
    if not isinstance(raw, dict) or raw.get("provider") not in PROVIDERS:
        return None
    g = lambda k: raw[k].strip() if isinstance(raw.get(k), str) else ""
    pr = new_profile(raw["provider"], g("name"), g("url"), g("model"),
                     g("api_key"), g("id") or None)
    pr.update(options(raw))
    return pr


def get_profile(cfg, pid):
    for pr in cfg["profiles"]:
        if pr["id"] == pid:
            return pr
    return None


def active_profile(cfg):
    return get_profile(cfg, cfg["active"]) or cfg["profiles"][0]


def set_view(cfg):
    """Copy the default profile into the flat provider/urls/models/api_key fields."""
    pr = active_profile(cfg)
    p = pr["provider"]
    cfg["provider"] = p
    cfg["urls"][p] = pr["url"]
    cfg["models"][p] = pr["model"]
    cfg["api_key"] = pr["api_key"]
    return cfg


def sync_active(cfg):
    """The reverse: the flat fields were edited (older code), so they win."""
    pr = active_profile(cfg)
    pr["provider"] = cfg["provider"]
    pr["url"] = cfg["urls"].get(cfg["provider"], "")
    pr["model"] = cfg["models"].get(cfg["provider"], "")
    pr["api_key"] = cfg["api_key"]
    return cfg


def view(cfg, pid):
    """A copy of cfg that behaves as if profile `pid` were the default one."""
    out = json.loads(json.dumps(cfg))
    if get_profile(out, pid):
        out["active"] = pid
        set_view(out)
    return out


def for_tool(tool, cfg=None):
    """The config a tool should use: its own profile when one is chosen."""
    cfg = cfg or load()
    pid = (cfg.get("tool_profiles") or {}).get(tool) if tool else ""
    return view(cfg, pid) if pid and get_profile(cfg, pid) else cfg


def profile_label(pr):
    return f"{pr['name']} ({pr['model'] or 'no model'})"


def off_the_phone(pr):
    """An Ollama entry nobody filled in, pointing at the phone itself, can never work."""
    if (pr["provider"] == "ollama" and not pr["model"].strip()
            and pr["url"].rstrip("/") == DEFAULT_URLS["ollama"]):
        name = "" if pr["name"] in ("Ollama (local model)", "Ollama (on your computer)") else pr["name"]
        return dict(new_profile("openai", name, pid=pr["id"]))
    return pr


def load():
    raw = read_json(_path(), {})
    raw = raw if isinstance(raw, dict) else {}
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg["enabled"] = bool(raw.get("enabled", False))
    if raw.get("provider") in PROVIDERS:
        cfg["provider"] = raw["provider"]
    for key in ("urls", "models"):
        if isinstance(raw.get(key), dict):
            for p in PROVIDERS:
                if isinstance(raw[key].get(p), str):
                    cfg[key][p] = raw[key][p].strip()
    if isinstance(raw.get("api_key"), str):
        cfg["api_key"] = raw["api_key"].strip()
    if isinstance(raw.get("tools"), dict):
        for t in TOOLS:
            cfg["tools"][t] = bool(raw["tools"].get(t, False))
    try:
        cfg["timeout"] = max(10, min(600, int(raw.get("timeout", 120))))
    except (TypeError, ValueError):
        pass
    profiles = []
    for pr in raw.get("profiles") if isinstance(raw.get("profiles"), list) else []:
        pr = _clean_profile(pr)
        if pr and all(pr["id"] != q["id"] for q in profiles):
            profiles.append(pr)
    if not profiles:
        # an older config: the provider in use becomes the first profile, and any
        # other provider that had a model filled in keeps its settings as well
        p0 = cfg["provider"]
        profiles.append(new_profile(p0, "", cfg["urls"][p0], cfg["models"][p0],
                                    cfg["api_key"] if p0 != "ollama" else "", "main"))
        for p in PROVIDERS:
            if p != p0 and cfg["models"][p]:
                profiles.append(new_profile(p, "", cfg["urls"][p], cfg["models"][p],
                                            cfg["api_key"] if p != "ollama" else "",
                                            "from-" + p))
    if ON_PHONE:
        profiles = [off_the_phone(pr) for pr in profiles]
    cfg["profiles"] = profiles
    cfg["active"] = raw.get("active") if isinstance(raw.get("active"), str) \
        and any(raw["active"] == q["id"] for q in profiles) else profiles[0]["id"]
    tp = raw.get("tool_profiles") if isinstance(raw.get("tool_profiles"), dict) else {}
    cfg["tool_profiles"] = {t: tp[t] for t in TOOLS
                            if isinstance(tp.get(t), str)
                            and any(tp[t] == q["id"] for q in profiles)}
    return set_view(cfg)


def save(cfg):
    try:
        if cfg.get("profiles"):
            sync_active(cfg)
        write_json_atomic(_path(), cfg)
        try:
            os.chmod(_path(), 0o600)        # holds the key: owner only
        except OSError:
            pass
        return True
    except Exception:
        return False


def is_home_address(host):
    """This computer or the home network: no key needed, plain http is fine."""
    import ipaddress
    host = (host or "").lower()
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


def problem(cfg):
    """Why this setup can't be used yet, or None."""
    p = cfg["provider"]
    if p == "srboliai":                 # Srboli runs it: no address or key to fill in
        from core import srboliai_core
        return None if srboliai_core.ready(cfg["models"].get(p) or None) else "Set SrboliAI up first (Settings > AI)."
    url = (cfg["urls"].get(p) or "").strip()
    if not url:
        return "Fill in the address."
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return "The address must start with http:// or https://"
    if not (cfg["models"].get(p) or "").strip():
        return "Fill in the model name."
    if p != "ollama":
        local = is_home_address(parts.hostname)
        if not cfg["api_key"]:
            return None if local else "Paste your API key."
        if parts.scheme != "https" and not local:
            return "With an API key the address has to be https:// (the key would travel unprotected)."
    return None


def enabled(tool=None, cfg=None):
    """True when the AI may be offered: master switch on, the provider filled
    in, and (if a tool is named) that tool ticked."""
    cfg = cfg or load()
    if not cfg["enabled"]:
        return False
    if problem(for_tool(tool, cfg) if tool else cfg):
        return False
    return True if tool is None else bool(cfg["tools"].get(tool))


# ── HTTP ─────────────────────────────────────────────────────────────────────
def _context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _http(url, body=None, headers=None, timeout=60):
    """GET (body None) or POST JSON; returns the parsed JSON answer."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdr = {"Content-Type": "application/json", "User-Agent": "Srboli"}
    hdr.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=hdr,
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout,
                                    context=_context()) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        if e.code in (401, 403):
            raise AIError("The service refused the key (HTTP %d). Check the API key." % e.code)
        if e.code == 404:
            raise AIError("Not found (HTTP 404). Check the address and the model name. " + detail)
        if e.code == 429:
            raise AIError("Too many requests or no credit left (HTTP 429).")
        raise AIError(f"The service answered HTTP {e.code}. {detail}".strip())
    except urllib.error.URLError as e:
        raise AIError(f"Couldn't reach {urlparse(url).netloc}: {e.reason}")
    except (TimeoutError, OSError) as e:
        raise AIError(f"No answer in time ({e.__class__.__name__}). A big model "
                      f"can be slow: try a smaller one.")
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise AIError("The service sent something that isn't JSON. "
                      "Is the address right?")


def _join(base, tail):
    return base.rstrip("/") + "/" + tail.lstrip("/")


def chat(system, user, cfg=None, timeout=None, max_tokens=2048, tool=None, profile=None,
         schema=None):
    """Ask the configured model; returns its text. Raises AIError. `tool` uses
    that tool's chosen profile, `profile` names one explicitly."""
    if len(user) > MAX_TEXT:
        raise AIError(f"That is too much text for one request "
                      f"({len(user)} characters, the limit is {MAX_TEXT}). "
                      f"Select a smaller part.")
    return converse(system, [{"role": "user", "content": user}], cfg, timeout,
                    max_tokens, tool, profile, schema)


_THINK = re.compile(r"<think>.*?</think>|<\|channel>thought.*?<channel\|>", re.S)


def strip_thinking(text):
    """A model's "thinking" block, if the engine left one in the answer."""
    if not isinstance(text, str):
        return text
    out = _THINK.sub("", text)
    out = re.sub(r"^.*?</think>", "", out, flags=re.S) if "</think>" in out else out
    return out.strip() or text.strip()


def converse(system, messages, cfg=None, timeout=None, max_tokens=2048, tool=None,
             profile=None, schema=None):
    """Like chat(), but with a whole conversation: messages is a list of
    {"role": "user" | "assistant", "content": text}, ending with the user's turn."""
    cfg = cfg or load()
    if profile:
        cfg = view(cfg, profile)
    elif tool:
        cfg = for_tool(tool, cfg)
    why = problem(cfg)
    if why:
        raise AIError(why)
    if not messages or messages[-1].get("role") != "user":
        raise AIError("Nothing to answer.")
    p = cfg["provider"]
    url, model = cfg["urls"][p].strip(), cfg["models"][p].strip()
    timeout = timeout or cfg["timeout"]
    opt = options(active_profile(cfg)) if cfg.get("profiles") else options({})
    temperature = 0.2 if opt["temperature"] == "" else opt["temperature"]
    sysmsg = [{"role": "system", "content": system}] if system else []
    if p == "ollama":
        out = _http(_join(url, "/api/chat"), {
            "model": model, "stream": False,
            "messages": sysmsg + messages,
            "options": {"temperature": temperature,
                        "num_ctx": opt["context"] or 8192}}, timeout=timeout)
        text = (out.get("message") or {}).get("content")
    elif p in ("openai", "srboliai"):
        key = cfg["api_key"]
        if p == "srboliai":
            from core import srboliai_core
            try:
                url, key = srboliai_core.ensure_running(model or None,
                                                        context=opt["context"] or 8192)
            except srboliai_core.SrboliAIError as e:
                raise AIError(str(e))
        body = {"model": model or "srboliai", "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": sysmsg + messages}
        if p == "srboliai":
            # models that can "think" first (Gemma 4, Qwen 3): answer directly
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if schema and p == "srboliai":
            # a small model keeps to the shape only when the engine holds it to it
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"schema": schema}}
        out = _http(_join(url, "/chat/completions"), body,
            {"Authorization": "Bearer " + key} if key else {}, timeout)
        try:
            text = strip_thinking(out["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError):
            text = None
    else:
        body = {"model": model, "max_tokens": max_tokens, "messages": messages}
        if system:
            body["system"] = system
        if opt["temperature"] != "":      # newer models refuse it: only when asked for
            body["temperature"] = min(1, opt["temperature"])
        out = _http(_join(url, "/v1/messages"), body,
                    {"x-api-key": cfg["api_key"],
                     "anthropic-version": "2023-06-01"}, timeout)
        try:
            text = "".join(b.get("text", "") for b in out["content"]
                           if b.get("type") == "text")
        except (KeyError, TypeError, AttributeError):
            text = None
    if not isinstance(text, str) or not text.strip():
        raise AIError("The model sent an empty answer.")
    return text.strip()


def list_models(cfg):
    """The model names the service offers. Raises AIError."""
    p = cfg["provider"]
    url, key = (cfg["urls"].get(p) or "").strip(), cfg["api_key"]
    host = urlparse(url)
    if host.scheme not in ("http", "https") or not host.netloc:
        raise AIError("Fill in the address first.")
    if key and host.scheme != "https" and not is_home_address(host.hostname):
        raise AIError("With an API key the address has to be https://.")
    if p == "ollama":
        out = _http(_join(url, "/api/tags"), timeout=15)
        names = [m.get("name", "") for m in out.get("models", [])]
    elif p == "anthropic":
        out = _http(_join(url, "/v1/models?limit=100"), None,
                    {"x-api-key": key, "anthropic-version": "2023-06-01"}, 15)
        names = [m.get("id", "") for m in out.get("data", [])]
    else:
        out = _http(_join(url, "/models"), None,
                    {"Authorization": "Bearer " + key} if key else {}, 15)
        names = [m.get("id", "") for m in out.get("data", [])]
    return sorted(n for n in names if n)


def history_budget(cfg):
    """How many characters of a chat go along with a question (about 3 to a token,
    with room left for the answer)."""
    opt = options(active_profile(cfg)) if cfg.get("profiles") else options({})
    if not opt["context"]:
        return MAX_TEXT
    reply = opt["max_tokens"] or 2048
    return max(3000, min(600_000, (opt["context"] - reply) * 3))


def test_connection(cfg=None):
    """(ok, message) - for the Settings 'Test' button."""
    cfg = cfg or load()
    why = problem(cfg)
    if why:
        return False, why
    try:
        if cfg["provider"] == "ollama":
            out = _http(_join(cfg["urls"]["ollama"], "/api/tags"),
                        timeout=min(cfg["timeout"], 15))
            names = [m.get("name", "") for m in out.get("models", [])]
            want = cfg["models"]["ollama"].strip()
            if not any(n == want or n.split(":")[0] == want for n in names):
                have = ", ".join(names[:6]) or "none installed"
                return False, (f"Ollama is running, but has no model '{want}'. "
                               f"Installed: {have}. (Get one with: ollama pull {want})")
            return True, f"Ollama is running and has '{want}'."
        reply = chat("Reply with the single word OK.", "Say OK.", cfg,
                     timeout=min(cfg["timeout"], 30), max_tokens=16)
        return True, "Connected. The model answered: " + reply[:40]
    except AIError as e:
        return False, str(e)


# ── helpers for the features ─────────────────────────────────────────────────
def extract_json(text):
    """The first JSON object in a model's answer (models like to wrap it in a
    code fence or add a sentence around it). None if there isn't one."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except ValueError:
                        pass
                    break
        start = text.find("{", start + 1)
    return None


TEXT_MODES = {
    "fix": ("Fix spelling and grammar. Change as little as possible. Keep the "
            "meaning, the tone, the language and every line break."),
    "shorter": "Make the text shorter while keeping every important point.",
    "rewrite": "Rewrite the text so it reads clearly and naturally. Keep the meaning and the language.",
}


def edit_text(mode, text, instruction="", cfg=None):
    """Return the text changed as asked (the caller shows it before using it)."""
    if not text.strip():
        raise AIError("There is no text to work on.")
    task = TEXT_MODES.get(mode) or instruction.strip()
    if not task:
        raise AIError("Say what to do with the text.")
    if mode == "custom" and instruction.strip():
        task = instruction.strip()
    system = ("You edit text for the user. " + task + " Reply with ONLY the "
              "resulting text: no introduction, no explanation, no quotes "
              "around it, no code fence. Keep any Markdown or HTML markup as it is.")
    out = chat(system, text, cfg, tool="text_editor")
    out = re.sub(r"^```[a-zA-Z]*\n|\n```$", "", out.strip())
    return out


# ── Ollama set-up help (nothing is installed for you: you get the steps) ────
# (minimum RAM in GB, model, what to expect)
MODEL_TIERS = [
    (0, "llama3.2:1b", "tiny and fast, fine for fixing text, weak at rules and courses"),
    (6, "llama3.2:3b", "small; good for fixing text, OK for rules"),
    (12, "qwen2.5:7b", "good all-rounder; rules and short courses work well"),
    (24, "qwen2.5:14b", "strong; needs a good PC, slower without a GPU"),
]


def suggest_model(ram_gb):
    """The biggest tier the machine can comfortably hold (a model wants
    roughly its file size in free RAM, and the rest of the system needs some)."""
    best = MODEL_TIERS[0]
    for tier in MODEL_TIERS:
        if ram_gb >= tier[0]:
            best = tier
    return best[1], best[2]


def install_steps(os_name, model):
    """[(text, command or None)] for putting Ollama on this computer."""
    if os_name.startswith("win"):
        first = ("Download and run the installer from https://ollama.com/download", None)
    elif os_name == "darwin":
        first = ("Install Ollama (or download it from https://ollama.com/download):",
                 "brew install ollama")
    else:
        first = ("Install Ollama (this runs the official install script):",
                 "curl -fsSL https://ollama.com/install.sh | sh")
    return [first,
            ("Download the model (a few GB, once):", f"ollama pull {model}"),
            ("Back here: fill in the address and model, then press Test connection.", None)]


def ollama_state(url=None):
    """(binary_found, server_answers, [installed model names])."""
    import shutil
    url = url or DEFAULT_URLS["ollama"]
    found = shutil.which("ollama") is not None
    try:
        out = _http(_join(url, "/api/tags"), timeout=3)
        return found, True, [m.get("name", "") for m in out.get("models", [])]
    except AIError:
        return found, False, []
