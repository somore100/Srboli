# "Share to Srboli": the shared file's address has to be told apart from "some Parcelable"
# before Java takes it, and shared text may arrive as formatted text.
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import android_intent                               # noqa: E402

jnius = types.ModuleType("jnius")
jnius.autoclass = lambda name: name
jnius.cast = lambda name, thing: (name, thing)
sys.modules["jnius"] = jnius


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


copied = []
android_intent._copy_uri = lambda activity, uri, mime: copied.append(uri) or {"kind": "file"}
assert android_intent.read_intent(Intent("SEND", "video/mp4", stream="parcel"), None) == {"kind": "file"}
assert copied == [("android.net.Uri", "parcel")], copied
assert android_intent.read_intent(Intent("SEND", text="https://x"), None) == {"kind": "text", "text": "https://x"}
assert android_intent.read_intent(Intent("SEND", styled="bold"), None) == {"kind": "text", "text": "bold"}
assert android_intent.read_intent(Intent("SEND"), None) is None
print("android share: OK")
