# core/input_app.py - the Input Visualizer's panel (`Srboli --input-view`): a small
# click-through window in a corner of the screen, drawn with tkinter. It is only as big as
# what it is showing and disappears when there is nothing to show.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import time

from core import input_core as ic

TICK_MS = 15
RELOAD_MS = 400
CLIP_MS = 250
BG, CHIP, TEXT, DIM = "#14161b", "#2c313c", "#f4f5f7", "#9aa1ad"
LIT = {"Left": "#3d8bfd", "Middle": "#f0b429", "Right": "#e5484d"}
MARGIN = 24
TASKBAR = 48                                     # keep bottom panels clear of it


def position(corner, width, height, screen_w, screen_h):
    x = MARGIN if corner.endswith("l") else screen_w - width - MARGIN
    y = MARGIN if corner.startswith("t") else screen_h - height - MARGIN - TASKBAR
    return max(0, x), max(0, y)


def draw(canvas, view, scale, font):
    """Draw `view` (ic.Tracker.view) and return the size it needs, or None if empty."""
    canvas.delete("all")
    k = scale / 100
    pad, gap = int(10 * k), int(6 * k)
    big, small = (font, -int(22 * k), "bold"), (font, -int(15 * k))
    y, widest = pad, 0

    def chip(x, top, text, fill, f, fg=TEXT):
        label = canvas.create_text(x + pad, top + gap, text=text, font=f, fill=fg, anchor="nw")
        x0, y0, x1, y1 = canvas.bbox(label)
        box = canvas.create_rectangle(x, top, x1 + pad, y1 + gap, fill=fill, width=0)
        canvas.tag_lower(box, label)
        return x1 + pad, y1 + gap

    def row(items, f):
        nonlocal y, widest
        x, bottom = pad, y
        for text, fill, fg in items:
            right, low = chip(x, y, text, fill, f, fg)
            x, bottom = right + gap, max(bottom, low)
        widest = max(widest, x - gap)
        y = bottom + gap

    if view["paused"]:
        row([("Paused (Ctrl + Alt + P)", CHIP, DIM)], small)
    if view["clip"]:
        row([("\n".join(view["clip"]), CHIP, TEXT)], small)
    if view["buttons"]:
        row([(b, LIT[b] if on else CHIP, TEXT if on else DIM)
             for b, on in view["buttons"].items()], small)
    if view["keys"]:
        row([(t, CHIP, TEXT) for t in view["keys"]], big)
    if y == pad:
        return None
    return widest + pad, y - gap + pad


def run(max_ms=0, source=None):
    def log(msg):
        """Starting and stopping only: never anything that was typed or copied."""
        try:
            with open(os.path.join(ic._dir(), "input_view.log"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
        except OSError:
            pass

    windows = os.name == "nt"
    if not ic.usable(ic.load()):
        print("The Input Visualizer works on Windows (and, experimentally, on Linux with X11).")
        return 1
    try:
        import ctypes
        import tkinter as tk
        from core import input_sources
        if windows:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass
        source = source or (input_sources.Windows() if windows else input_sources.X11Input())
        root = tk.Tk()
    except Exception as e:
        log(f"could not start: {e}")
        return 1
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    canvas = tk.Canvas(root, bg=BG, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)
    tracker = ic.Tracker()
    state = {"cfg": ic.load(), "mtime": 0.0, "drawn": None, "clip": None, "clip_at": 0.0}
    font = "Segoe UI" if windows else "DejaVu Sans"

    def click_through(w, h):
        if windows:
            from core.cursor_app import _click_through
            _click_through(ctypes, root)
        else:
            x11 = source.x11
            x11.shape(x11.toplevel(root.winfo_id()), [(0, 0, w, h)])

    def read_clipboard():
        if source.clipboard_private():
            return ""
        try:
            return root.clipboard_get()[:4000]
        except tk.TclError:                      # empty, or not text
            return ""

    def reload_cfg():
        try:
            m = os.path.getmtime(ic.config_path())
        except OSError:
            m = 0.0
        if m != state["mtime"]:
            state["mtime"], state["cfg"], state["drawn"] = m, ic.load(), None
        root.after(RELOAD_MS, reload_cfg)

    def beat():
        ic.touch_alive()
        root.after(1000, beat)

    def tick():
        cfg = state["cfg"]
        if cfg["quit"] or not ic.usable(cfg):
            root.destroy()
            return
        now = time.monotonic()
        if cfg["clipboard"] and not tracker.paused:
            if now - state["clip_at"] >= CLIP_MS / 1000:
                state["clip_at"], state["clip"] = now, read_clipboard()
        else:
            state["clip"] = None
        tracker.update(source.keys(), source.buttons(), state["clip"], cfg, now)
        view = tracker.view(cfg, now)
        key = repr(view)
        if state["drawn"] != key:
            state["drawn"] = key
            size = draw(canvas, view, cfg["scale"], font)
            if size is None:
                root.withdraw()
            else:
                w, h = size
                x, y = position(cfg["corner"], w, h, root.winfo_screenwidth(),
                                root.winfo_screenheight())
                canvas.config(width=w, height=h)
                root.geometry(f"{w}x{h}+{x}+{y}")
                root.attributes("-alpha", cfg["opacity"])
                root.deiconify()
                root.update_idletasks()
                click_through(w, h)
                root.attributes("-topmost", True)
        root.after(TICK_MS, tick)

    reload_cfg()
    beat()
    tick()
    if max_ms:                                   # for tests
        root.after(max_ms, root.destroy)
    log("started")
    try:
        root.mainloop()
    finally:
        try:
            os.remove(ic.alive_path())
        except OSError:
            pass
        log("stopped")
    return 0
