# core/input_sources.py - what is held down right now, asked from Windows or X11. Polled:
# nothing is hooked into other programs.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import ctypes

WIN_KEYS = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x13: "Pause", 0x14: "Caps Lock",
            0x1B: "Esc", 0x20: "Space", 0x21: "Page Up", 0x22: "Page Down", 0x23: "End",
            0x24: "Home", 0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down",
            0x2C: "Print Screen", 0x2D: "Insert", 0x2E: "Delete", 0x5B: "Super", 0x5C: "Super",
            0x5D: "Menu", 0x10: "Shift", 0x11: "Ctrl", 0x12: "Alt", 0x6A: "Num *",
            0x6B: "Num +", 0x6D: "Num -", 0x6E: "Num .", 0x6F: "Num /", 0x90: "Num Lock"}
WIN_KEYS.update({c: chr(c) for c in range(0x30, 0x3A)})
WIN_KEYS.update({c: chr(c) for c in range(0x41, 0x5B)})
WIN_KEYS.update({0x60 + i: f"Num {i}" for i in range(10)})
WIN_KEYS.update({0x6F + i: f"F{i}" for i in range(1, 25)})
WIN_PUNCTUATION = (0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xBF, 0xC0, 0xDB, 0xDC, 0xDD, 0xDE, 0xE2)

X_KEYS = {"Control_L": "Ctrl", "Control_R": "Ctrl", "Shift_L": "Shift", "Shift_R": "Shift",
          "Alt_L": "Alt", "Alt_R": "Alt", "Meta_L": "Alt", "ISO_Level3_Shift": "AltGr",
          "Super_L": "Super", "Super_R": "Super", "Return": "Enter", "KP_Enter": "Enter",
          "BackSpace": "Backspace", "Escape": "Esc", "space": "Space", "Prior": "Page Up",
          "Next": "Page Down", "Print": "Print Screen", "Caps_Lock": "Caps Lock",
          "Num_Lock": "Num Lock", "ISO_Left_Tab": "Tab", "minus": "-", "equal": "=",
          "comma": ",", "period": ".", "slash": "/", "backslash": "\\", "semicolon": ";",
          "apostrophe": "'", "grave": "`", "bracketleft": "[", "bracketright": "]",
          "less": "<", "plus": "+"}


def x_name(symbol):
    """An X keysym name as a person would write the key."""
    if symbol in X_KEYS:
        return X_KEYS[symbol]
    if len(symbol) == 1:
        return symbol.upper()
    return symbol.replace("KP_", "Num ").replace("_", " ")


class Windows:
    def __init__(self):
        self.u = ctypes.windll.user32
        self.u.GetAsyncKeyState.restype = ctypes.c_short
        self.private = [self.u.RegisterClipboardFormatW(n) for n in (
            "ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")]
        self.names = dict(WIN_KEYS)
        for vk in WIN_PUNCTUATION:
            char = self.u.MapVirtualKeyW(vk, 2) & 0xFFFF       # follows the keyboard layout
            if char:
                self.names[vk] = chr(char).upper()

    def _down(self, vk):
        return bool(self.u.GetAsyncKeyState(vk) & 0x8000)

    def keys(self):
        return {name for vk, name in self.names.items() if self._down(vk)}

    def buttons(self):
        left, right = (0x02, 0x01) if self.u.GetSystemMetrics(23) else (0x01, 0x02)  # swapped
        return {n for n, vk in (("Left", left), ("Middle", 0x04), ("Right", right))
                if self._down(vk)}

    def clipboard_private(self):
        """Password managers mark what they copy."""
        return any(f and self.u.IsClipboardFormatAvailable(f) for f in self.private)


class X11Input:
    def __init__(self):
        from core.cursor_x11 import X11
        self.x11 = X11()
        x, d = self.x11.x, self.x11.display
        x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char * 32]
        x.XkbKeycodeToKeysym.restype = ctypes.c_ulong
        x.XkbKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.c_int]
        x.XKeysymToString.restype = ctypes.c_char_p
        x.XKeysymToString.argtypes = [ctypes.c_ulong]
        self.names = {}
        for code in range(8, 256):
            sym = x.XkbKeycodeToKeysym(d, code, 0, 0)
            text = x.XKeysymToString(sym) if sym else None
            if text:
                self.names[code] = x_name(text.decode("ascii", "replace"))

    def keys(self):
        held = (ctypes.c_char * 32)()
        self.x11.x.XQueryKeymap(self.x11.display, held)
        bits = held.raw
        return {name for code, name in self.names.items() if bits[code // 8] & (1 << code % 8)}

    def buttons(self):
        W = ctypes.c_ulong
        r, c = W(), W()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        mask = ctypes.c_uint()
        self.x11.x.XQueryPointer(self.x11.display, self.x11.root, r, c, rx, ry, wx, wy, mask)
        return {n for n, bit in (("Left", 8), ("Middle", 9), ("Right", 10))
                if mask.value & (1 << bit)}

    def clipboard_private(self):
        return False
