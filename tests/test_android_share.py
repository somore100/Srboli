# "Share to Srboli": the shared file's address has to be told apart from "some Parcelable"
# before Java takes it, shared text may arrive as formatted text, and a file is copied
# away from the screen's thread (done there, a long video froze the app). (kivy's clock)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock                                  # noqa: E402
from core import android_intent                               # noqa: E402


class Intent:
    def __init__(self, action, mime="", stream=None, text=None, styled=None):
        self.values = (action, mime, stream, text, styled)

    def getAction(self):
        return "android.intent.action." + self.values[0]

    def getType(self):
        return self.values[1]

    def getParcelableExtra(self, key):
        return self.values[2]

    def getStringExtra(self, key):
        return self.values[3]

    def getCharSequenceExtra(self, key):
        if self.values[4] is None:
            return None
        return types.SimpleNamespace(toString=lambda: self.values[4])


class Cursor:
    names, values = ["_display_name", "_size"], ["clip.mp4", 5_000_000]

    def moveToFirst(self):
        return True

    def getColumnIndex(self, name):
        return self.names.index(name)

    def getString(self, at):
        return self.values[at]

    getLong = getString

    def close(self):
        pass


class Copier:
    states, started = [], []

    def start(self, activity, uri, dest, most):
        self.started.append((uri, dest))

    def state(self):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def copied(self):
        return 1_000_000

    def stop(self):
        self.states[:] = ["stopped"]


activity = types.SimpleNamespace(
    getContentResolver=lambda: types.SimpleNamespace(query=lambda *a: Cursor()),
    getIntent=lambda: Intent("SEND", "video/mp4", stream="parcel"))
copier, bound = Copier(), {}
jnius = types.ModuleType("jnius")
jnius.autoclass = lambda name: (
    types.SimpleNamespace(mActivity=activity) if name.endswith("PythonActivity")
    else copier if name.endswith("SharedCopy") else name)
jnius.cast = lambda name, thing: (name, thing)
sys.modules["jnius"] = jnius
android = types.ModuleType("android")
android.activity = types.SimpleNamespace(bind=lambda **kw: bound.update(kw))
sys.modules["android"] = android

found = android_intent.read_intent(Intent("SEND", "video/mp4", stream="parcel"), activity)
assert found == {"kind": "content", "uri": ("android.net.Uri", "parcel"), "mime": "video/mp4"}, found
assert android_intent.read_intent(Intent("SEND", text="https://x"), None) == {"kind": "text", "text": "https://x"}
assert android_intent.read_intent(Intent("SEND", styled="bold"), None) == {"kind": "text", "text": "bold"}
assert android_intent.read_intent(Intent("SEND"), None) is None


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        Clock.tick()
        time.sleep(0.01)


os.environ["ANDROID_ARGUMENT"] = "x"
got, errors, seen = [], [], []
copier.states[:] = ["copying", "copying", "done"]
assert android_intent.install(got.append, on_error=errors.append,
                              on_copy=lambda *a: seen.append(a))
assert got == [] and len(copier.started) == 1, (got, errors, copier.started)    # not copied on the caller's time
pump(1.0)
assert [(i["name"], i["mime"]) for i in got] == [("clip.mp4", "video/mp4")], (got, errors)
assert got[0]["path"] == copier.started[0][1] and seen[0] == ("clip.mp4", 1_000_000, 5_000_000)
assert seen[-1] == (None, 0, 0)

# a later share arrives on Android's thread: it waits for the app's own
del got[:]
copier.states[:] = ["copying", "That file is too big to open this way."]
bound["on_new_intent"](Intent("SEND", "video/mp4", stream="second"))
assert len(copier.started) == 1
pump(1.0)
assert len(copier.started) == 2 and not got and errors == ["That file is too big to open this way."]


# several shared at once: all fetched, one after another, and handed over together
class Many(list):
    size = list.__len__
    get = list.__getitem__


class Several(Intent):
    def getParcelableArrayListExtra(self, key):
        return Many(["one", "two"])


del got[:], errors[:]
copier.states[:] = ["done"]
bound["on_new_intent"](Several("SEND_MULTIPLE", "*/*"))
pump(1.5)
assert len(got) == 1 and len(got[0]["more"]) == 1 and not errors, (got, errors)
assert got[0]["mime"] == "video/mp4" and len(copier.started) == 4, (got, copier.started)
print("android share: OK")
