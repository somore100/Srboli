# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Refresher: give back the memory Srboli itself is holding.  No Kivy imports at module level.

What it can do, honestly: unload tools that were opened earlier and are idle
(Srboli builds a tool the first time you open it and keeps it), drop Kivy's
image/text caches, delete Srboli's own cache folders and ask Python (and on
Android, Java) to collect garbage. It cannot close or clean other apps:
neither Android nor a normal desktop account lets one program do that.
"""
import gc
import os
import subprocess
import sys

# Tools that must never be unloaded by "Refresh": they run in the background or
# keep a live state that is not saved anywhere else (a playing track, a timer, a
# transfer in progress, a watcher, an overlay).
ALWAYS_KEEP = {
    "music": "may be playing",
    "pomodoro": "timer",
    "loading_timer": "timer / waiting for a task",
    "fast_transfer": "may be copying",
    "backup": "may be running",
    "sync": "may be running",
    "file_sorter": "may be mid-rename / sorting",
    "cover": "screen cover",
    "cursor_overlay": "overlay",
    "input_view": "overlay",
    "overlay_sandbox": "overlay",
    "floating_button": "overlay",
    "quickswitcher": "listens for shortcuts",
    "clipboard": "records the clipboard",
    "reminders": "reminders",
    "cleanup": "this tool",
}
# Tools that hold a document or work in progress. Kept by "Refresh", dropped only
# by "Free everything" (after a warning), because unsaved work in them is lost.
HOLDS_WORK = {
    "text_editor", "full_editor", "script_mode", "text_workbench", "drawing",
    "precision_canvas", "learn", "image_tools", "converter",
    "shape_gen", "gallery", "file_sorter", "math_steps",
    "plotter",
}
BUSY_FLAGS = ("_busy", "_dirty", "_running", "_playing", "_scanning")


# ---------- numbers ----------

def own_memory():
    """Bytes of RAM this program uses right now, or None if the OS won't say."""
    try:
        with open("/proc/self/status", encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            h = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                return int(pmc.WorkingSetSize)
            return None
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())],
                             capture_output=True, text=True, timeout=3).stdout.strip()
        return int(out) * 1024 if out else None
    except Exception:
        return None


def device_memory():
    """(total, available) bytes of the whole device, or None."""
    try:
        from core import psutil_lite
        vm = psutil_lite.virtual_memory()
        if vm.total:
            return vm.total, vm.available
    except Exception:
        pass
    try:
        import psutil
        vm = psutil.virtual_memory()
        return vm.total, vm.available
    except Exception:
        return None


# ---------- unloading tools ----------

def _screen_busy(screen):
    for flag in BUSY_FLAGS:
        try:
            if getattr(screen, flag, False):
                return flag.strip("_")
        except Exception:
            pass
    return None


def plan(loaded, screens, everything=False):
    """Decide what to unload.

    loaded:  routes currently built (only tools from the registry)
    screens: {route: screen widget} to look for busy flags
    Returns (unload, kept) where kept is a list of (route, reason).
    """
    unload, kept = [], []
    for route in loaded:
        if route in ALWAYS_KEEP:
            kept.append((route, ALWAYS_KEEP[route]))
            continue
        busy = _screen_busy(screens.get(route)) if screens.get(route) is not None else None
        if busy and not everything:
            kept.append((route, f"busy ({busy})"))
            continue
        if route in HOLDS_WORK and not everything:
            kept.append((route, "may hold your work"))
            continue
        unload.append(route)
    return unload, kept


def unload(sm, routes):
    """Remove the given built screens from the ScreenManager. Returns the routes removed.
    They are rebuilt the next time they are opened."""
    removed = []
    for route in routes:
        if sm.current == route or not sm.has_screen(route):
            continue
        scr = sm.get_screen(route)
        for ev in ("on_pre_leave", "on_leave"):       # let a tool stop its own timers
            try:
                scr.dispatch(ev)
            except Exception:
                pass
        try:
            sm.remove_widget(scr)
            removed.append(route)
        except Exception:
            pass
    return removed


# ---------- caches ----------

def clear_kivy_caches():
    """Drop Kivy's cached textures and images. Returns how many categories were cleared."""
    n = 0
    try:
        from kivy.cache import Cache
        for cat in ("kv.image", "kv.texture", "kv.atlas", "kv.loader"):
            try:
                Cache.remove(cat)
                n += 1
            except Exception:
                pass
    except Exception:
        pass
    return n


def clear_app_cache():
    """Delete Srboli's own cache folders (thumbnails, 'Open with' copies). Bytes freed."""
    try:
        import app_data
        return int(app_data.clear_cache())
    except Exception:
        return 0


def collect_garbage():
    """gc.collect(), plus a Java garbage collection on Android."""
    n = gc.collect()
    try:
        from jnius import autoclass
        autoclass("java.lang.Runtime").getRuntime().gc()
    except Exception:
        pass
    return n


def refresh(sm, registry_routes, everything=False, caches=True):
    """The whole job. Returns a report dict (all sizes in bytes, None if unknown)."""
    loaded = [r for r in registry_routes if sm.has_screen(r)]
    screens = {r: sm.get_screen(r) for r in loaded}
    todo, kept = plan(loaded, screens, everything)
    before = own_memory()
    removed = unload(sm, todo)
    del screens
    freed_cache = 0
    if caches:
        clear_kivy_caches()
        freed_cache = clear_app_cache()
    collect_garbage()
    after = own_memory()
    return {"before": before, "after": after, "unloaded": removed,
            "kept": kept, "cache_bytes": freed_cache}


def describe(report, label=lambda r: r, size=None):
    """Plain-language summary of a refresh() report."""
    size = size or (lambda n: f"{n / 1048576:.0f} MB")
    lines = []
    b, a = report.get("before"), report.get("after")
    if b is not None and a is not None:
        diff = b - a
        if diff > 0:
            lines.append(f"Srboli now uses {size(a)} (was {size(b)}): freed {size(diff)}.")
        else:
            lines.append(f"Srboli uses {size(a)}; nothing more to give back right now.")
    un = report.get("unloaded") or []
    lines.append(f"Unloaded {len(un)} tool(s): " + ", ".join(label(r) for r in un)
                 if un else "No idle tools to unload.")
    if report.get("cache_bytes"):
        lines.append(f"Cleared {size(report['cache_bytes'])} of cache files.")
    kept = report.get("kept") or []
    if kept:
        lines.append("Kept: " + ", ".join(f"{label(r)} ({why})" for r, why in kept))
    return "\n".join(lines)
