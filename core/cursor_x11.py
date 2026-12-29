# core/cursor_x11.py - the Cursor Overlay on Linux (experimental, the user switches it on).
#
# A borderless always-on-top tkinter window in the marker's colour, cut to the marker's shape
# with the X11 Shape extension (there is no see-through colour key on X11), with an empty
# input shape so clicks pass through. It follows XQueryPointer. On a Wayland desktop this
# runs through XWayland: the pointer is only reported while it is over X11 windows. In the
# middle of the screen ("centre") no pointer is needed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import ctypes
import ctypes.util
import os

from core import cursor_core as cc

TICK_MS = 15
RELOAD_MS = 400
SHAPE_BOUNDING, SHAPE_INPUT, SHAPE_SET = 0, 2, 0
LEFT_DOWN, RIGHT_DOWN = 1 << 8, 1 << 10


class XRectangle(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]


def mask_rects(cfg):
    """[(x, y, width, 1)] covering the marker's pixels, from the same shape list the
    Windows overlay draws."""
    from PIL import Image, ImageDraw
    n = cc.canvas_size(cfg)
    mask = Image.new("1", (n, n), 0)
    d = ImageDraw.Draw(mask)
    t = cfg["thickness"]
    for it in cc.shape_items(cfg):
        kind = it[0]
        if kind in ("oval", "rect"):
            _, x0, y0, x1, y1, filled = it
            box = [x0 - t / 2, y0 - t / 2, x1 + t / 2, y1 + t / 2]
            fn = d.ellipse if kind == "oval" else d.rectangle
            if filled:
                fn([x0, y0, x1, y1], fill=1)
            else:
                fn(box, outline=1, width=t)
        elif kind == "line":
            d.line(it[1:5], fill=1, width=t)
        else:
            d.polygon([tuple(p) for p in it[1]], fill=1)
    rects = []
    px = mask.load()
    for y in range(n):
        x = 0
        while x < n:
            if px[x, y]:
                start = x
                while x < n and px[x, y]:
                    x += 1
                rects.append((start, y, x - start, 1))
            else:
                x += 1
    return rects


class Monitor(ctypes.Structure):
    _fields_ = [("name", ctypes.c_ulong), ("primary", ctypes.c_int), ("automatic", ctypes.c_int),
                ("noutput", ctypes.c_int), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int), ("mwidth", ctypes.c_int),
                ("mheight", ctypes.c_int), ("outputs", ctypes.c_void_p)]


class X11:
    def __init__(self):
        self.x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        self.ext = ctypes.CDLL(ctypes.util.find_library("Xext") or "libXext.so.6")
        W, P = ctypes.c_ulong, ctypes.c_void_p
        self.x.XOpenDisplay.restype, self.x.XOpenDisplay.argtypes = P, [ctypes.c_char_p]
        self.x.XDefaultRootWindow.restype, self.x.XDefaultRootWindow.argtypes = W, [P]
        self.x.XQueryPointer.argtypes = [P, W] + [ctypes.POINTER(W)] * 2 + [ctypes.POINTER(ctypes.c_int)] * 4 \
            + [ctypes.POINTER(ctypes.c_uint)]
        self.x.XQueryTree.argtypes = [P, W, ctypes.POINTER(W), ctypes.POINTER(W),
                                      ctypes.POINTER(ctypes.POINTER(W)), ctypes.POINTER(ctypes.c_uint)]
        self.x.XFree.argtypes = [P]
        self.x.XFlush.argtypes = [P]
        self.ext.XShapeCombineRectangles.argtypes = [P, W, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                                     ctypes.POINTER(XRectangle), ctypes.c_int,
                                                     ctypes.c_int, ctypes.c_int]
        self.display = self.x.XOpenDisplay(None)
        if not self.display:
            raise OSError("no X display")
        self.root = self.x.XDefaultRootWindow(self.display)

    def pointer(self):
        """(x, y, a button is held)"""
        W = ctypes.c_ulong
        r, c = W(), W()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        self.x.XQueryPointer(self.display, self.root, r, c, rx, ry, wx, wy, mask)
        return rx.value, ry.value, bool(mask.value & (LEFT_DOWN | RIGHT_DOWN))

    def centre(self):
        """Middle of the primary monitor; of the whole screen if XRandR is missing."""
        try:
            r = ctypes.CDLL(ctypes.util.find_library("Xrandr") or "libXrandr.so.2")
            r.XRRGetMonitors.restype = ctypes.POINTER(Monitor)
            r.XRRGetMonitors.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                                         ctypes.POINTER(ctypes.c_int)]
            r.XRRFreeMonitors.argtypes = [ctypes.POINTER(Monitor)]
            count = ctypes.c_int()
            found = r.XRRGetMonitors(self.display, self.root, 1, ctypes.byref(count))
            if found and count.value > 0:
                all_ = [found[i] for i in range(count.value)]
                m = next((m for m in all_ if m.primary), all_[0])
                middle = m.x + m.width // 2, m.y + m.height // 2
                r.XRRFreeMonitors(found)
                return middle
        except (OSError, AttributeError):
            pass
        for f in (self.x.XDisplayWidth, self.x.XDisplayHeight):
            f.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XDefaultScreen.argtypes = [ctypes.c_void_p]
        screen = self.x.XDefaultScreen(self.display)
        return (self.x.XDisplayWidth(self.display, screen) // 2,
                self.x.XDisplayHeight(self.display, screen) // 2)

    def toplevel(self, window):
        """The window manager's child of the root that holds `window`."""
        W = ctypes.c_ulong
        while True:
            root, parent, count = W(), W(), ctypes.c_uint()
            children = ctypes.POINTER(W)()
            if not self.x.XQueryTree(self.display, window, root, parent, children, count):
                return window
            if children:
                self.x.XFree(children)
            if not parent.value or parent.value == root.value:
                return window
            window = parent.value

    def shape(self, window, rects):
        arr = (XRectangle * max(1, len(rects)))(*[XRectangle(*r) for r in rects])
        self.ext.XShapeCombineRectangles(self.display, window, SHAPE_BOUNDING, 0, 0, arr, len(rects),
                                         SHAPE_SET, 0)
        empty = (XRectangle * 1)()                  # nothing takes input: clicks pass through
        self.ext.XShapeCombineRectangles(self.display, window, SHAPE_INPUT, 0, 0, empty, 0, SHAPE_SET, 0)
        self.x.XFlush(self.display)


def run(log, max_ms=0):
    try:
        import tkinter as tk
        x11 = X11()
        root = tk.Tk()
    except Exception as e:
        log(f"could not start: {e}")
        return 1
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    state = {"cfg": cc.load(), "mtime": 0.0, "shown": True, "drawn": None,
             "centre": x11.centre()}

    def redraw(cfg, flash):
        c = dict(cfg)
        if flash:
            c["size"] = int(cfg["size"] * 1.35)
            c["thickness"] = cfg["thickness"] + 2
        key = (c["shape"], c["size"], c["thickness"], c["color"], c["opacity"])
        if state["drawn"] != key:
            state["drawn"] = key
            n = cc.canvas_size(c)
            root.configure(bg=c["color"])
            root.geometry(f"{n}x{n}")
            root.attributes("-alpha", c["opacity"])
            root.update_idletasks()
            x11.shape(x11.toplevel(root.winfo_id()), mask_rects(c))
        return c

    def reload_cfg():
        try:
            m = os.path.getmtime(cc.config_path())
        except OSError:
            m = 0.0
        if m != state["mtime"]:
            state["mtime"] = m
            state["cfg"] = cc.load()
            state["drawn"] = None
        if state["cfg"]["centre"] and state["cfg"]["visible"]:
            state["centre"] = x11.centre()          # the screen may have changed
            root.lift()                             # nothing moves it back up otherwise
        root.after(RELOAD_MS, reload_cfg)

    def beat():
        cc.touch_alive()
        root.after(1000, beat)

    def tick():
        cfg = state["cfg"]
        if cfg["quit"] or not cfg.get("try_linux"):
            root.destroy()
            return
        if not cfg["visible"]:
            if state["shown"]:
                root.withdraw()
                state["shown"] = False
        else:
            if not state["shown"]:
                root.deiconify()
                state["shown"], state["drawn"] = True, None
            x, y, down = x11.pointer()
            if cfg["centre"]:
                x, y = state["centre"]
            c = redraw(cfg, bool(cfg["click_flash"] and down))
            hx, hy = cc.hotspot(c)
            root.geometry(f"+{x - hx}+{y - hy}")
        root.after(TICK_MS, tick)

    reload_cfg()
    beat()
    tick()
    if max_ms:                                       # for tests
        root.after(max_ms, root.destroy)
    log("started (Linux, experimental)")
    try:
        root.mainloop()
    finally:
        try:
            os.remove(cc.alive_path())
        except OSError:
            pass
        log("stopped")
    return 0
