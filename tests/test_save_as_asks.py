# Text Editor's Save As: asks before replacing another file, not when saving the open one.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("save as: OK (needs a display)")
    sys.exit(0)

from kivy.core.window import Window                      # noqa: E402
from screens.text_editor_screen import TextEditorScreen  # noqa: E402

folder = tempfile.mkdtemp()
mine, other = os.path.join(folder, "test.txt"), os.path.join(folder, "other.txt")
for path in (mine, other):
    with open(path, "w") as f:
        f.write("old")
screen = TextEditorScreen(name="text_editor")
screen._file = mine
saved = []
screen._ask_replace(mine, lambda: saved.append("open file"))
screen._ask_replace(os.path.join(folder, "new.txt"), lambda: saved.append("new name"))
assert saved == ["open file", "new name"], saved
screen._ask_replace(other, lambda: saved.append("other"))
assert saved == ["open file", "new name"], "replaced another file without asking"
assert any(getattr(w, "title", "") == "Replace file" for w in Window.children)
print("save as: OK")
