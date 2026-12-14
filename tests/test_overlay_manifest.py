"""The overlay player's manifest and Java sources are wired up (no kivy needed)."""
import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()

x = rd("intent_filters.xml")
main_part = x.split("</activity>")[0]
assert "audio/*" not in main_part.split("<action android:name=\"android.intent.action.SEND\"")[0]
assert "MiniPlayerActivity" in x and "PlayerService" in x
# two extra activities: the self-closed video player, then the mini player, which
# the template's own closing tag ends
assert x.count("<activity") == 2 and x.count("</activity>") == 1
assert x.index("VideoActivity") < x.index("MiniPlayerActivity")
# the whole manifest piece is well formed once the template's tags are around it
import xml.dom.minidom
xml.dom.minidom.parseString('<a xmlns:android="x"><activity>' + x + '</activity></a>')
spec = rd("buildozer.spec")
assert "android.add_src = java" in spec and "FOREGROUND_SERVICE_MEDIA_PLAYBACK" in spec
assert "BIND_ACCESSIBILITY_SERVICE" in x and "@xml/srboli_accessibility" in x
assert "android.res_xml = res_xml/srboli_accessibility.xml" in spec
acc = xml.dom.minidom.parseString(rd("res_xml/srboli_accessibility.xml")).documentElement
assert acc.getAttribute("android:canPerformGestures") == "true"
assert acc.getAttribute("android:canRetrieveWindowContent") == "false"
for f in ("PlayerService", "MiniPlayerActivity", "VideoActivity", "OverlayService"):
    assert os.path.exists(os.path.join(ROOT, "java/org/somore100/srboli", f + ".java"))
print("overlay manifest OK")
