# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback

CHECKS = {}             # route -> (function, needs the throw-away home)


class Skip(Exception):
    pass


class Context:
    def __init__(self, folder):
        self.folder = folder

    def path(self, *parts):
        return os.path.join(self.folder, *parts)

    def write(self, name, text="hello\n"):
        p = self.path(name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def read(self, *parts):
        try:
            with open(self.path(*parts), encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            # say what IS there: a bare "no such file" explains nothing
            found = [os.path.relpath(os.path.join(r, n), self.folder)
                     for r, _d, names in os.walk(self.folder) for n in names]
            raise FileNotFoundError(f"{e} - the folder holds: {sorted(found)[:12]}") from None

    def on_main(self, fn, timeout=60):
        """Run fn on the app's own thread and hand back its result. Widgets can only
        be built there, and on a phone the checks run beside it."""
        if threading.current_thread() is threading.main_thread():
            return fn()
        from kivy.clock import Clock
        done, got = threading.Event(), {}

        def call(dt):
            try:
                got["value"] = fn()
            except BaseException as e:
                got["error"] = e
            done.set()

        Clock.schedule_once(call)
        if not done.wait(timeout):
            raise TimeoutError("the app's thread did not answer")
        if "error" in got:
            raise got["error"]
        return got.get("value")

    def skip(self, why):
        raise Skip(why)


def check(route, home=False):
    """home=True: it uses the app's data or the user's home folder, so it only
    runs where those are redirected to a throw-away place."""
    def add(fn):
        CHECKS[route] = (fn, home)
        return fn
    return add


_POWER = ("shutdown", "poweroff", "reboot", "suspend", "hibernate", "halt",
          "setsuspendstate", "sleepnow", "shut down", "lock-session")


def forbidden(argv):
    """True for a command a test run must never start."""
    text = argv if isinstance(argv, str) else " ".join(map(str, argv))
    words = text.lower()
    program = os.path.basename(words.split()[0]) if words.split() else ""
    if program in ("shutdown", "poweroff", "reboot", "halt", "notify-send", "loginctl"):
        return True
    return program in ("systemctl", "osascript", "pmset", "rundll32.exe", "powershell") \
        and any(w in words for w in _POWER)


def guard():
    """In the test process only: refuse power commands whatever asks."""
    real = subprocess.Popen.__init__

    def init(self, args, *a, **kw):
        if forbidden(args):
            raise PermissionError(f"a test run may not start: {args}")
        real(self, args, *a, **kw)

    subprocess.Popen.__init__ = init
    os.system = lambda command: 1


def run(root, screens=None, sandboxed=True, open_screens=True, log=None):
    """[(route, "PASS" | "FAIL" | "SKIP", detail)]"""
    from core.checks import tools  # noqa: F401  (registers the checks)
    if screens is None:
        from screens.registry import SCREENS as screens
    from screens.registry import not_here
    results = []
    for route, module, cls in screens:
        why = not_here(route)
        if why:                              # a tool this device cannot run is not a failure
            results.append((route, "SKIP", f"not on this device ({why})"))
            if log:
                log(f"SKIP  {route}: not on this device ({why})")
            continue
        ctx = Context(os.path.join(root, "test", route))
        os.makedirs(ctx.folder, exist_ok=True)
        done = []
        try:
            mod = importlib.import_module(module)
            screen = getattr(mod, cls)
            if open_screens:
                screen(name=route)
                done.append("opens")
            fn, home = CHECKS.get(route, (getattr(mod, "self_check", None), False))
            if fn and home and not sandboxed:
                done.append("features not run here")
            elif fn:
                fn(ctx)
                done.append("features work")
            status, detail = ("PASS" if done else "SKIP"), ", ".join(done)
        except Skip as e:
            status, detail = "SKIP", ", ".join(done + [str(e)])
        except Exception as e:
            where = traceback.extract_tb(e.__traceback__)[-1]
            status = "FAIL"
            detail = (f"{type(e).__name__}: {e} "
                      f"({os.path.basename(where.filename)}:{where.lineno})")
        results.append((route, status, detail))
        if log:
            log(f"{status}  {route}: {detail}")
    return results


def report(results):
    count = {s: sum(r[1] == s for r in results) for s in ("PASS", "FAIL", "SKIP")}
    from core.version import full_version
    lines = [f"Srboli {full_version()} on {'Android' if 'ANDROID_ARGUMENT' in os.environ else sys.platform}"]
    lines += [f"{s}  {route}: {detail}" for route, s, detail in results]
    lines.append(f"{count['PASS']} passed, {count['FAIL']} failed, "
                 f"{count['SKIP']} skipped")
    lines.append("FUNCTEST OK" if not count["FAIL"] else "FUNCTEST FAILED")
    return "\n".join(lines) + "\n"


def _sandbox_env(root):
    """Settings, data and home folder all inside `root`."""
    home = os.path.join(root, "home")
    os.makedirs(home, exist_ok=True)
    env = dict(os.environ)
    env.update(SRBOLI_CONFIG_FILE=os.path.join(root, "config.json"), HOME=home,
               USERPROFILE=home, APPDATA=os.path.join(home, "appdata"),
               XDG_DATA_HOME=os.path.join(home, ".local", "share"),
               XDG_CONFIG_HOME=os.path.join(home, ".config"),
               KIVY_HOME=os.path.join(home, ".kivy"), KIVY_NO_ARGS="1",
               KCFG_GRAPHICS_WINDOW_STATE="hidden", SRBOLI_CHECKS_ROOT=root)
    return env


def _command(extra):
    if getattr(sys, "frozen", False):
        return [sys.executable] + extra
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return [sys.executable, os.path.join(here, "main.py")] + extra


def speed():
    """How long each tool takes to load and build, on this device."""
    import importlib
    import time
    from kivy.base import EventLoop
    from screens.registry import LABELS, SCREENS
    EventLoop.ensure_window()

    def timed(module, cls, name):
        start = time.perf_counter()
        getattr(importlib.import_module(module), cls)(name=name)
        return (time.perf_counter() - start) * 1000

    took, broken = [], []
    from screens.registry import not_here
    for route, module, cls in SCREENS:
        if not_here(route):
            continue
        try:
            took.append((timed(module, cls, route), route))
        except Exception as e:
            broken.append(f"{LABELS.get(route, route)} did not build: {e}")
    return speed_report(took, broken)


FAST_TOTAL_MS = 1500        # building every tool once takes less than this: a quick device


def recommend_startup(total_ms):
    """'open' or 'quiet'. 'all' is never best: it makes every start slow, and 'quiet' gives
    the same instant opening. 'quiet' builds in idle moments, so only a quick device gets it."""
    return "quiet" if total_ms < FAST_TOTAL_MS else "open"


def speed_report(took, broken=(), setting=""):
    """took: [(milliseconds, route)]."""
    from screens.registry import LABELS
    took = sorted(took, reverse=True)
    total = sum(ms for ms, _r in took)
    lines = ["Start-up speed on this device"] + ([f"Your setting: {setting}"] if setting else []) + [
             f"Tools on demand: each opens when you first tap it ({total / max(len(took), 1):.0f} ms on average).",
             f"All at start-up: the start takes about {total / 1000:.1f} s longer.",
             "", "Slowest to open:"]
    lines += [f"  {ms:6.0f} ms  {LABELS.get(route, route)}" for ms, route in took[:8]]
    from screens.settings_screen import STARTUP
    lines += ["", "Best start-up setting for this device: " + STARTUP[recommend_startup(total)]]
    return "\n".join(lines + list(broken)) + "\n"


def layout_report(size):
    """What sticks out or overlaps at this window size."""
    from core.checks import layout
    return layout_text(layout.scan(sizes=[size]), size)


def layout_text(found, size):
    lines = [f"Cramped-screen (layout) check at {size[0]}x{size[1]}"]
    for (route, _size), issues in sorted(found.items()):
        lines += [f"{route}: {what}" for _kind, what in issues]
    lines.append(f"{len(found)} screens looked at, {len(lines) - 1} things to look at.")
    return "\n".join(lines) + "\n"


def run_app(timeout=600, only=None, kind="tools", size=""):
    """For the Tests page: the report as text. kind: tools, speed or layout."""
    if "ANDROID_ARGUMENT" in os.environ:     # no second copy of the app there
        if kind != "tools":
            return "This one runs on computers only: a phone cannot start a second copy of the app."
        from screens.registry import SCREENS
        screens = [s for s in SCREENS if not only or s[0] == only]
        with tempfile.TemporaryDirectory(prefix="srboli-test-") as root:
            return report(run(root, screens=screens, sandboxed=False, open_screens=False))
    extra = ([f"--only={only}"] if only else []) + ([f"--speed"] if kind == "speed" else []) \
        + ([f"--layout={size}"] if kind == "layout" else [])
    with tempfile.TemporaryDirectory(prefix="srboli-test-") as root:
        out = os.path.join(root, "report.txt")
        try:
            subprocess.run(_command(["--functest", out] + extra), timeout=timeout,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(out, encoding="utf-8") as f:
                return f.read()
        except (OSError, subprocess.SubprocessError) as e:
            return f"The test run did not finish: {e}\nFUNCTEST FAILED\n"


def main(argv):
    """`--functest [report file] [--only=route | --speed | --layout=WxH]`. Starts itself
    again inside a throw-away home, so nothing of the user's is read or written."""
    options = [a for a in argv if a.startswith("--")]
    argv = [a for a in argv if not a.startswith("--")]
    outfile = os.path.abspath(argv[0]) if argv else None
    root = os.environ.get("SRBOLI_CHECKS_ROOT")
    if not root:
        with tempfile.TemporaryDirectory(prefix="srboli-test-") as root:
            code = subprocess.run(
                _command(["--functest"] + ([outfile] if outfile else []) + options),
                env=_sandbox_env(root)).returncode
        return code
    guard()
    windowless = sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    if windowless:
        from core.selftest import _no_window
        _no_window()
    wanted = dict(o.partition("=")[::2] for o in options)
    if "--speed" in wanted or "--layout" in wanted:
        if windowless:
            text = "This one needs a display.\n"
        elif "--speed" in wanted:
            text = speed()
        else:
            width, _, height = wanted["--layout"].partition("x")
            text = layout_report((int(width), int(height)))
        print(text, flush=True)
        if outfile:
            with open(outfile, "w", encoding="utf-8") as f:
                f.write(text)
        os._exit(0)
    screens = None
    if wanted.get("--only"):
        from screens.registry import SCREENS
        screens = [s for s in SCREENS if s[0] == wanted["--only"]]
    results = run(root, screens=screens, open_screens=not windowless,
                  log=lambda line: print(line, flush=True))
    text = report(results)
    print(text.splitlines()[-2], "\n" + text.splitlines()[-1], flush=True)
    if outfile:
        with open(outfile, "w", encoding="utf-8") as f:
            f.write(text)
    if sys.stdout:                       # a windowed .exe has none
        sys.stdout.flush()
    os._exit(1 if any(r[1] == "FAIL" for r in results) else 0)   # screens leave threads
