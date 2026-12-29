# core/fonts.py - names in other writing systems. Kivy's own font has no Japanese,
# Chinese or Korean letters and no emoji: they draw as boxes. Borrow a system font
# for the first three; leave out what nothing here can draw.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import itertools
import os

CANDIDATES = (
    "/system/fonts/NotoSansCJK-Regular.ttc",                                  # Android
    "/system/fonts/DroidSansFallback.ttf",
    "/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf",     # Fedora
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",              # Debian
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",                      # Arch
    "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/google-noto-sans-cjk-vf-fonts/NotoSansCJK-VF.ttc",
)
_SKIP = ((0x2600, 0x27BF), (0x2B00, 0x2BFF), (0xFE00, 0xFE0F), (0x200D, 0x200D),
         (0x10000, 0x10FFFF))                   # symbols and emoji
_WIDE = ((0x2E80, 0x9FFF), (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0xFF00, 0xFFEF))


def _in(char, ranges):
    return any(low <= ord(char) <= high for low, high in ranges)


def drawable(text):
    """The text without emoji and picture symbols."""
    return "".join(c for c in text if not _in(c, _SKIP))


def wide_font(candidates=CANDIDATES):
    return next((path for path in candidates if os.path.isfile(path)), "")


def markup(text, font=None):
    """(text, is_markup) for a Label. Only the Asian letters get the borrowed font (some
    of those fonts have nothing else), so the rest keeps the normal one."""
    font = wide_font() if font is None else font
    if not font or not any(_in(c, _WIDE) for c in text):
        return text, False
    out = []
    for wide, run in itertools.groupby(text, lambda c: _in(c, _WIDE)):
        run = "".join(run).replace("&", "&amp;").replace("[", "&bl;").replace("]", "&br;")
        out.append(f"[font={font}]{run}[/font]" if wide else run)
    return "".join(out), True
