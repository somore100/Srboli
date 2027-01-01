# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""The overlay player's manifest and Java sources are wired up (no kivy needed)."""
import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()

x = rd("intent_filters.xml")
main_part = x.split("</activity>")[0]
assert "audio/*" not in main_part.split("<action android:name=\"android.intent.action.SEND\"")[0]
assert "android.intent.action.SEND_MULTIPLE" in main_part
assert "MiniPlayerActivity" in x and "PlayerService" in x
# two extra activities: the self-closed video player, then the mini player, which
# the template's own closing tag ends
assert x.count("<activity") == 3 and x.count("</activity>") == 1    # the recorder's closes itself
assert x.index("VideoActivity") < x.index("MiniPlayerActivity")
# the whole manifest piece is well formed once the template's tags are around it
import xml.dom.minidom
xml.dom.minidom.parseString('<a xmlns:android="x"><activity>' + x + '</activity></a>')
spec = rd("buildozer.spec")
assert "android.add_src = java" in spec and "FOREGROUND_SERVICE_MEDIA_PLAYBACK" in spec
# No accessibility service: Android blocks a sideloaded APK that declares one.
assert "ACCESSIBILITY" not in (x + rd("extra_manifest.xml") + spec).upper()
assert "SYSTEM_ALERT_WINDOW" in spec
assert 'foregroundServiceType="mediaProjection|microphone"' in x and "ScreenRecordActivity" in x
for need in ("FOREGROUND_SERVICE_MEDIA_PROJECTION", "FOREGROUND_SERVICE_MICROPHONE", "FOREGROUND_SERVICE_DATA_SYNC", "USE_BIOMETRIC"):
    assert need in spec, need
for f in ("PlayerService", "MiniPlayerActivity", "VideoActivity", "FloatingButton",
          "ScreenRecordService", "ScreenRecordActivity", "DownloadService", "VaultCrypto", "VaultBiometric"):
    assert os.path.exists(os.path.join(ROOT, "java/org/somore100/srboli", f + ".java"))
print("overlay manifest OK")
