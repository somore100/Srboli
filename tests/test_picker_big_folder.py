# A folder still loading piece by piece when another one is opened: that load must stop.
# (On a phone: "Something went wrong: AttributeError" and a progress bar that never left.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("picker big folder: OK (needs a display)")
    sys.exit(0)

from kivy.base import EventLoop                               # noqa: E402
import core.pathbar as pb                                     # noqa: E402
pb.install()
from kivy.uix.filechooser import FileChooserListView          # noqa: E402

root = tempfile.mkdtemp()
for name, count in (("medium", pb.TREE_LIMIT - 40), ("big", pb.TREE_LIMIT + 100)):
    os.makedirs(os.path.join(root, name))
    for i in range(count):
        with open(os.path.join(root, name, f"{i:05d}.mp4"), "w") as f:
            f.write("x")

EventLoop.ensure_window()
chooser = FileChooserListView(path=root, multiselect=True)
EventLoop.window.add_widget(chooser)


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        EventLoop.idle()                # an error in a scheduled load is raised here
        time.sleep(0.005)


def node(name):
    return next(n for n in chooser.layout.ids.treeview.root.nodes
                if getattr(n, "path", "").endswith(name))


pump(0.5)
chooser.entry_subselect(node("big"))                    # its arrow: opens it instead
pump(0.8)
assert chooser.path == os.path.join(root, "big") and chooser.layout.VIEWNAME == "virtual"
assert not chooser._progress

chooser.path = root
pump(0.5)
chooser.entry_subselect(node("medium"))                 # expands, piece by piece
chooser.path = os.path.join(root, "big")                # opened before it finished
pump(1.5)
assert chooser.layout.VIEWNAME == "virtual" and not chooser._progress
assert len(chooser.files) == pb.TREE_LIMIT + 100, len(chooser.files)
print("picker big folder: OK")
