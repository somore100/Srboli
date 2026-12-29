# core/addons_core.py - screens for other people's command-line programs.
#
# Give a GitHub link (or a folder, or a program the computer already has). Srboli installs
# it into its own folder, reads its --help and keeps what it found, so a screen with fields
# and tick boxes can be drawn. Every version lives in its OWN folder with its own libraries:
# an update never writes over the one that works, and going back is just pointing at it.
#
# This runs someone else's code. plan() only reads; install() needs the user's yes first.
# Nothing is ever passed through a shell.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

from core import addons_help
from core import sandbox_core as box
from core.fetch import fetch, FetchError

API = "https://api.github.com/repos/"
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|.\x08")
_GITHUB = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/.*)?$")
_SHORT = re.compile(r"^([\w.-]+)/([\w.-]+)$")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class AddonError(Exception):
    pass


def supported():
    return "ANDROID_ARGUMENT" not in os.environ


def root():
    import app_data
    return os.path.join(app_data.get_data_dir(), "addons")


def _slug(text):
    return re.sub(r"[^\w.-]+", "-", str(text)).strip("-.")[:60] or "addon"


# ---- what is saved -----------------------------------------------------------
def folder_of(addon_id):
    return os.path.join(root(), _slug(addon_id))


def version_dir(addon, version):
    return os.path.join(folder_of(addon["id"]), "versions", _slug(version))


def save(addon):
    os.makedirs(folder_of(addon["id"]), exist_ok=True)
    path = os.path.join(folder_of(addon["id"]), "addon.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(addon, f, indent=1)
    os.replace(path + ".tmp", path)


def load(addon_id):
    try:
        with open(os.path.join(folder_of(addon_id), "addon.json"), encoding="utf-8") as f:
            addon = json.load(f)
        return addon if isinstance(addon, dict) and addon.get("versions") else None
    except (OSError, ValueError):
        return None


def all_addons():
    try:
        names = sorted(os.listdir(root()))
    except OSError:
        return []
    return [a for a in map(load, names) if a]


def current(addon):
    return next((v for v in addon["versions"] if v["id"] == addon["current"]), addon["versions"][-1])


def remove(addon_id):
    shutil.rmtree(folder_of(addon_id), ignore_errors=True)


# ---- looking, without running anything ---------------------------------------
def _json(url, opener):
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "Srboli"})
    with opener(request, timeout=30) as reply:
        return json.loads(reply.read())


def pick_asset(assets, system=None, machine=None):
    """The ready-made program for this computer among a release's files, or None."""
    system, machine = system or platform.system(), (machine or platform.machine()).lower()
    want_os = {"Windows": r"(windows|win64|win32|win)", "Linux": r"(linux)",
               "Darwin": r"(darwin|macos|apple|osx)"}.get(system)
    want_cpu = r"(aarch64|arm64)" if machine in ("aarch64", "arm64") else r"(x86_64|amd64|x64)"
    if not want_os:
        return None
    found = []
    for a in assets or []:
        name = a.get("name", "").lower()
        if (re.search(rf"(?<![a-z]){want_os}(?![a-z])", name)
                and re.search(rf"(?<![a-z0-9]){want_cpu}(?![a-z0-9])", name)
                and (name.endswith((".zip", ".tar.gz", ".tgz", ".tar.xz", ".exe")) or "." not in name)):
            found.append(a)
    found.sort(key=lambda a: ("musl" in a["name"], len(a["name"])))
    return found[0] if found else None


def _project_kind(names):
    if "pyproject.toml" in names or "setup.py" in names:
        return "python"
    if "package.json" in names:
        return "node"
    return ""


def plan(source, opener=urllib.request.urlopen, which=shutil.which):
    """What installing `source` would do. Reads only."""
    if not supported():
        raise AddonError("Add-ons run on computers only.")
    source = source.strip().strip('"')
    if not source:
        raise AddonError("Give a GitHub link, a folder or the name of a program.")
    github = _GITHUB.match(source) or (None if os.path.exists(source) else _SHORT.match(source))
    if github:
        return _plan_github(github.group(1), github.group(2), source, opener)
    if os.path.isdir(source):
        kind = _project_kind(os.listdir(source))
        if not kind:
            raise AddonError("That folder has no pyproject.toml, setup.py or package.json.")
        name = os.path.basename(os.path.normpath(source))
        return {"kind": kind, "name": name, "source": os.path.abspath(source), "folder": os.path.abspath(source),
                "version": time.strftime("copy-%Y%m%d-%H%M%S"),
                "say": f"Copy the {kind} project in {source} and install it."}
    found = which(source)
    if found:
        return {"kind": "command", "name": os.path.splitext(os.path.basename(found))[0],
                "source": source, "version": "installed", "program": os.path.abspath(found),
                "say": f"Make a screen for {found}, which is already on this computer. "
                       "Srboli asks it for its --help."}
    raise AddonError("That is not a GitHub link, a folder or a program on this computer.")


def _plan_github(owner, repo, source, opener):
    base = f"{API}{owner}/{repo}"
    try:
        info = _json(base, opener)
        try:
            release = _json(base + "/releases/latest", opener)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            release = {}
        made = {"name": info.get("name") or repo, "source": source,
                "about": info.get("description") or ""}
        asset = pick_asset(release.get("assets"))
        if asset:
            kind, _, digest = str(asset.get("digest") or "").partition(":")
            if kind == "sha256" and digest:
                made.update(kind="release", version=release["tag_name"], url=asset["browser_download_url"],
                            sha256=digest, file=asset["name"])
                made["say"] = (f"Download {asset['name']} ({asset.get('size', 0) // 1_000_000 or 1} MB) "
                               f"from {owner}/{repo}, release {release['tag_name']}.")
                return made
        ref = release.get("tag_name") or info.get("default_branch") or "main"
        sha = _json(f"{base}/commits/{ref}", opener)["sha"]
        names = [e.get("name") for e in _json(f"{base}/contents?ref={sha}", opener)]
    except urllib.error.HTTPError as e:
        raise AddonError("GitHub does not have that project." if e.code == 404 else
                         "GitHub is busy (too many questions from this address). Try in an hour."
                         if e.code in (403, 429) else f"GitHub answered with error {e.code}.")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise AddonError(f"Couldn't ask GitHub: {e}")
    kind = _project_kind(names)
    if not kind:
        raise AddonError("Srboli can't tell how to install this (no ready program for this computer, "
                         "no Python or Node project). Install it yourself, then add it by its name.")
    version = release.get("tag_name") or sha[:10]
    made.update(kind=kind, version=version, url=f"https://codeload.github.com/{owner}/{repo}/zip/{sha}",
                sha256="", say=f"Download the source of {owner}/{repo} ({version}) and install it "
                               f"with its libraries ({'pip' if kind == 'python' else 'npm'}). "
                               "This can take minutes.")
    return made


# ---- installing --------------------------------------------------------------
def unpack(archive, folder):
    """A zip or tar, with nothing allowed to land outside `folder`."""
    from core.kokoro_core import _downward
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)                    # zipfile drops ".." and leading slashes
        return
    with tarfile.open(archive) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(folder, filter="data")
            return
        for m in tar.getmembers():
            names = [m.name] + ([m.linkname] if m.issym() or m.islnk() else [])
            if not (m.isfile() or m.isdir() or m.issym() or m.islnk()) or not all(map(_downward, names)):
                raise AddonError("The download has an unsafe path in it.")
        tar.extractall(folder)


def _run(argv, cwd, log, cancelled, timeout=900):
    """One installer command; its output goes to log(line)."""
    log("$ " + " ".join(os.path.basename(argv[0]) if i == 0 else a for i, a in enumerate(argv)))
    try:
        proc = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, text=True, errors="replace",
                                creationflags=NO_WINDOW)
    except OSError as e:
        raise AddonError(f"Couldn't start {os.path.basename(argv[0])}: {e}")
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    tail = []
    try:
        for line in proc.stdout:
            line = _ANSI.sub("", line.rstrip())
            tail = (tail + [line])[-6:]
            log(line)
            if cancelled():
                proc.kill()
        proc.wait()
    finally:
        timer.cancel()
    if cancelled():
        raise AddonError("Cancelled.")
    if proc.returncode:
        raise AddonError(f"{os.path.basename(argv[0])} failed:\n" + "\n".join(tail))


def _boxed_run(folder, run):
    """The installer may write only into the add-on's folder; it needs the internet."""
    def go(argv, cwd, log, cancelled):
        run(box.wrap(argv, cwd, read=[a for a in argv[1:] if os.path.isabs(a)],
                     write=[folder], network=True, building=True), cwd, log, cancelled)
    return go


def system_python():
    if not getattr(sys, "frozen", False):
        return sys.executable
    for name in ("python3", "python", "py"):
        found = shutil.which(name)
        if not found:
            continue
        try:        # Windows has a fake "python" that only opens the store
            done = subprocess.run([found, "-c", "import venv; print(3)"], capture_output=True,
                                  text=True, timeout=20, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        if done.stdout.strip() == "3":
            return found
    raise AddonError("This add-on needs Python. Install it from python.org, then try again.")


def _scripts(project):
    """Names of the commands a Python project says it installs."""
    names = []
    for file, header in (("pyproject.toml", r"\[(?:project\.scripts|tool\.poetry\.scripts)\]"),
                         ("setup.cfg", r"console_scripts\s*="), ("setup.py", r"console_scripts[\"']?\s*:\s*\[")):
        try:
            with open(os.path.join(project, file), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        m = re.search(header, text)
        if not m:
            continue
        rest = text[m.end():]
        rest = rest.split("\n[", 1)[0] if file != "setup.py" else rest.split("]", 1)[0]
        names += re.findall(r"^\s*[\"']?([\w.-]+)[\"']?\s*=", rest, re.M) if file != "setup.py" \
            else re.findall(r"[\"']([\w.-]+)\s*=", rest)
    return names


def _closest(names, repo):
    plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    return sorted(names, key=lambda n: (plain(n) != plain(repo), plain(repo) not in plain(n), len(n)))[0]


def _find_program(folder, name):
    files = []
    for base, _dirs, names in os.walk(folder):
        for n in names:
            stem, ext = os.path.splitext(n)
            if (os.name == "nt" and ext.lower() == ".exe") or (os.name != "nt" and (
                    not ext or os.access(os.path.join(base, n), os.X_OK))):
                if stem.lower() not in ("license", "readme", "copying", "changelog", "notice"):
                    files.append(os.path.join(base, n))
    if not files:
        raise AddonError("No program was found in the download.")
    best = _closest([os.path.splitext(os.path.basename(p))[0] for p in files], name)
    return next(p for p in files if os.path.splitext(os.path.basename(p))[0] == best)


def _source_tree(made, folder, log, cancelled, fetcher):
    """The project's files in folder/src."""
    src = os.path.join(folder, "src")
    if made.get("folder"):
        shutil.copytree(made["folder"], src, ignore=shutil.ignore_patterns(
            ".git", "node_modules", ".venv", "venv", "__pycache__", "target"))
        return src
    archive = os.path.join(folder, "download")
    log("Downloading...")
    fetcher(made["url"], archive, made.get("sha256", ""), None, cancelled)
    unpack(archive, src)
    os.remove(archive)
    inside = os.listdir(src)
    return os.path.join(src, inside[0]) if len(inside) == 1 and os.path.isdir(os.path.join(src, inside[0])) else src


def _build(made, folder, log, cancelled, run, fetcher):
    """Install into `folder`; returns the command, with {dir} standing for that folder."""
    kind = made["kind"]
    if kind == "command":
        return [made["program"]]
    if kind == "release":
        archive = os.path.join(folder, made["file"])
        log(f"Downloading {made['file']}...")
        fetcher(made["url"], archive, made["sha256"], None, cancelled)
        if zipfile.is_zipfile(archive) or tarfile.is_tarfile(archive):
            unpack(archive, os.path.join(folder, "bin"))
            os.remove(archive)
        else:
            os.makedirs(os.path.join(folder, "bin"))
            os.replace(archive, os.path.join(folder, "bin", made["name"] + (".exe" if os.name == "nt" else "")))
        program = _find_program(os.path.join(folder, "bin"), made["name"])
        os.chmod(program, 0o755)
        return ["{dir}/" + os.path.relpath(program, folder).replace(os.sep, "/")]
    src = _source_tree(made, folder, log, cancelled, fetcher)
    if kind == "python":
        python = system_python()
        run([python, "-m", "venv", os.path.join(folder, "venv")], folder, log, cancelled)
        bin_dir = "venv/Scripts" if os.name == "nt" else "venv/bin"
        inner = os.path.join(folder, bin_dir, "python.exe" if os.name == "nt" else "python")
        run([inner, "-m", "pip", "install", "--disable-pip-version-check", src], folder, log, cancelled)
        names = _scripts(src)
        if names:
            name = _closest(names, made["name"])
            return ["{dir}/" + bin_dir + "/" + name + (".exe" if os.name == "nt" else "")]
        module = re.sub(r"\W", "_", made["name"].lower())
        for base in (src, os.path.join(src, "src")):
            if os.path.isfile(os.path.join(base, module, "__main__.py")):
                return ["{dir}/" + bin_dir + "/python" + (".exe" if os.name == "nt" else ""), "-m", module]
        raise AddonError("It installed, but it names no command Srboli could run.")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise AddonError("This add-on needs Node.js. Install it from nodejs.org, then try again.")
    with open(os.path.join(src, "package.json"), encoding="utf-8") as f:
        package = json.load(f)
    bins = package.get("bin") or package.get("main")
    if isinstance(bins, dict) and bins:
        bins = bins[_closest(list(bins), made["name"])]
    if not isinstance(bins, str):
        raise AddonError("Its package.json names no command.")
    run([npm, "install", "--no-audit", "--no-fund"], src, log, cancelled)
    script = os.path.normpath(os.path.join(src, bins))
    if not script.startswith(os.path.normpath(src) + os.sep):
        raise AddonError("Its package.json points outside the project.")
    return ["node", "{dir}/" + os.path.relpath(script, folder).replace(os.sep, "/")]


def command_of(addon, version=None):
    v = version or current(addon)
    folder = version_dir(addon, v["id"])
    argv = [a.replace("{dir}", folder) for a in v["command"]]
    if argv[0] == "node":
        argv[0] = shutil.which("node") or "node"
    return argv


def ask_help(argv, cwd):
    """What the program prints for these arguments ("" when it prints nothing)."""
    env = dict(os.environ, COLUMNS="100", NO_COLOR="1", TERM="dumb", PYTHONIOENCODING="utf-8")
    if not box.available():
        argv = box.wrap(argv, cwd, read=[cwd] if cwd else [], env=env)
    try:
        done = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=30, env=env,
                              stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise AddonError(f"The program did not start: {e}")
    text = done.stdout or done.stderr
    return _ANSI.sub("", text.decode("utf-8", errors="replace"))


def read_screen(argv, cwd, ask=ask_help):
    """The spec of a program's screen, from its help."""
    text = ask(argv + ["--help"], cwd)
    spec = addons_help.parse(text)
    spec["help"] = text[:20000]
    # only programs built with a known library are asked about each command: a hand-made
    # one may ignore --help and simply RUN the command
    if spec["commands"] and addons_help.safe_to_ask_subcommands(text):
        for command in spec["commands"][:30]:
            try:
                sub = addons_help.parse(ask(argv + [command["name"], "--help"], cwd))
            except AddonError:
                continue
            if sub["fields"]:
                command["fields"] = sub["fields"]
    return spec


def install(made, addon=None, log=lambda line: None, cancelled=lambda: False,
            run=_run, fetcher=fetch, ask=ask_help):
    """Carry out a plan(). With `addon`, a new version beside the ones it has."""
    fresh = addon is None
    if fresh:
        addon_id, n = _slug(made["name"]).lower(), 2
        while load(addon_id):
            addon_id, n = f"{_slug(made['name']).lower()}-{n}", n + 1
        addon = {"id": addon_id, "name": made["name"], "source": made["source"],
                 "about": made.get("about", ""), "current": "", "versions": [], "layout": {}}
    elif any(v["id"] == made["version"] for v in addon["versions"]) and made["kind"] != "command":
        raise AddonError(f"Version {made['version']} is already installed.")
    folder = version_dir(addon, made["version"])
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    try:
        if run is _run and addon.get("sandbox", True) and not box.available():
            run = _boxed_run(folder, run)
        command = _build(made, folder, log, cancelled, run, fetcher)
        version = {"id": made["version"], "kind": made["kind"], "command": command, "works": False,
                   "added": time.strftime("%Y-%m-%d %H:%M")}
        log("Reading its --help...")
        version["screen"] = read_screen([a.replace("{dir}", folder) for a in command]
                                        if command[0] != "node" else
                                        [shutil.which("node"), command[1].replace("{dir}", folder)],
                                        folder, ask)
    except (OSError, ValueError, FetchError, AddonError, tarfile.TarError, zipfile.BadZipFile) as e:
        shutil.rmtree(folder, ignore_errors=True)
        if fresh:
            shutil.rmtree(folder_of(addon["id"]), ignore_errors=True)
        raise e if isinstance(e, AddonError) else AddonError(str(e))
    before = addon["current"]
    addon["versions"] = [v for v in addon["versions"] if v["id"] != version["id"]] + [version]
    addon["current"] = version["id"]
    _prune(addon, before)
    save(addon)
    return addon


def _prune(addon, previous):
    """Keep the new one, the one before it and the newest that is known to work."""
    keep = {addon["current"], previous}
    keep.add(next((v["id"] for v in reversed(addon["versions"])
                   if v["works"] and v["id"] != addon["current"]), previous))
    for v in addon["versions"]:
        if v["id"] not in keep:
            shutil.rmtree(version_dir(addon, v["id"]), ignore_errors=True)
    addon["versions"] = [v for v in addon["versions"] if v["id"] in keep]


def use_version(addon, version_id):
    if not any(v["id"] == version_id for v in addon["versions"]):
        raise AddonError("That version is not installed.")
    addon["current"] = version_id
    save(addon)


def mark_works(addon, works=True):
    current(addon)["works"] = works
    save(addon)


# ---- the screen's fields, as the user arranged them --------------------------
def fields(addon, command="", everything=False):
    """The current version's fields for a command, in the user's order with their names."""
    spec = current(addon)["screen"]
    found = list(spec["fields"])
    if command:
        found = next((c["fields"] for c in spec["commands"] if c["name"] == command), []) + found
    seen, unique = set(), []
    for f in found:
        if f["name"] not in seen:
            seen.add(f["name"])
            unique.append(f)
    layout = addon.get("layout", {}).get(command, {})
    order = layout.get("order", [])
    unique.sort(key=lambda f: order.index(f["name"]) if f["name"] in order else len(order))
    out = []
    for f in unique:
        f = dict(f, label=layout.get("labels", {}).get(f["name"], f["name"]),
                 hidden=f["name"] in layout.get("hidden", []))
        if everything or not f["hidden"]:
            out.append(f)
    return out


def arrange(addon, command, name, move=0, hidden=None, label=None):
    layout = addon.setdefault("layout", {}).setdefault(command, {})
    if move:
        order = [f["name"] for f in fields(addon, command, everything=True)]
        i = order.index(name)
        j = max(0, min(len(order) - 1, i + move))
        order.insert(j, order.pop(i))
        layout["order"] = order
    if hidden is not None:
        others = [n for n in layout.get("hidden", []) if n != name]
        layout["hidden"] = others + [name] if hidden else others
    if label is not None:
        labels = layout.setdefault("labels", {})
        labels.pop(name, None)
        if label.strip() and label.strip() != name:
            labels[name] = label.strip()
    save(addon)


def reset_layout(addon, command):
    addon.get("layout", {}).pop(command, None)
    save(addon)


# ---- running -----------------------------------------------------------------
def split(text):
    """Words of a typed line; quotes group, and Windows backslashes stay."""
    try:
        if os.name != "nt":
            return shlex.split(text)
        return [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w
                for w in shlex.split(text, posix=False)]
    except ValueError:
        raise AddonError("A quote is not closed.")


def build_argv(addon, command="", values=None, extra=""):
    argv = command_of(addon) + ([command] if command else [])
    tail = []
    for f in fields(addon, command, everything=True):
        value = (values or {}).get(f["name"])
        if not value:
            continue
        if f["positional"]:
            tail += split(value) if f.get("many") else [value]
        elif f["kind"] == "flag":
            argv.append(f["name"])
        else:
            argv += [f["name"], value]
    return argv + tail + split(extra or "")


def sandboxed(addon):
    """Run it in the sandbox? On unless turned off for this add-on."""
    return addon.get("sandbox", True) and not box.available()


def boxed(addon, argv, cwd):
    """argv as it is to be started: in the sandbox, when this add-on has one."""
    if not sandboxed(addon):
        return argv
    import app_data
    private = [app_data.get_data_dir()]
    if box.too_wide(cwd, private):
        raise AddonError("The sandbox cannot give it your whole home folder or Srboli's own "
                         "data. Choose a folder inside, or turn the sandbox off.")
    env = dict(os.environ, NO_COLOR="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return box.wrap(argv, cwd, read=[version_dir(addon, addon["current"])]
                    + box.arguments(argv, cwd, private), write=[cwd],
                    network=addon.get("network", False), env=env)


class Running:
    """One run: lines as they come, typed answers go in, stop() ends it."""

    def __init__(self, argv, cwd, on_line, on_exit):
        env = dict(os.environ, NO_COLOR="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        try:
            self.proc = subprocess.Popen(argv, cwd=cwd or None, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, stdin=subprocess.PIPE, env=env,
                                         text=True, encoding="utf-8", errors="replace",
                                         creationflags=NO_WINDOW)
        except OSError as e:
            raise AddonError(f"Couldn't start it: {e}")

        def read():
            for line in self.proc.stdout:
                on_line(_ANSI.sub("", line.rstrip("\n")))
            on_exit(self.proc.wait())

        self.thread = threading.Thread(target=read, daemon=True)
        self.thread.start()

    def send(self, text):
        try:
            self.proc.stdin.write(text + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
