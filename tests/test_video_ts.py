# .ts is a video only when it really is a transport stream (not TypeScript).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import video_player_core as v                  # noqa: E402

d = tempfile.mkdtemp()
with open(os.path.join(d, "clip.mp4.ts"), "wb") as f:
    f.write((b"G" + b"\x00" * 187) * 5)
with open(os.path.join(d, "app.ts"), "w") as f:
    f.write("const x: number = 1;\n" * 40)
assert v.is_video(os.path.join(d, "clip.mp4.ts")) and not v.is_video(os.path.join(d, "app.ts"))
assert [os.path.basename(p) for p in v.videos_in(d)] == ["clip.mp4.ts"]
assert v.is_video("/x/a.MKV") and not v.is_video("/x/missing.ts")
print("video ts: OK")
