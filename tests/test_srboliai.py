# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""SrboliAI: model choice, download, checks, running the engine, AI provider.
Uses a fake engine and model served from this computer; no network, no kivy."""
import hashlib
import io
import os
import sys
import tarfile
import tempfile
import pathlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()

import app_data
from core import ai_core, ai_search, learn_core as L
from core import srboliai_core as s

# the pinned downloads are complete
assert all(len(e[1]) == 64 for e in s.ENGINES.values())
assert all(len(m["sha256"]) == 64 and len(m["revision"]) == 40 for m in s.MODELS.values())
assert [s.suggest(r, 8) for r in (4, 7.6, 15.5, 64)] == ["small", "small", "medium", "medium"]   # never the biggest
assert s.suggest(32, 2) == "small"

# ---- Learn: close answers
item = {"type": "type", "answer": ["photosynthesis"]}
assert L.close_hint(item, "photosynthesis") == ""
assert "missing" in L.close_hint(item, "photosynthsis")
assert "way round" in L.close_hint(item, "photosyntheiss")
assert L.close_hint(item, "respiration") == ""
assert L.close_hint({"type": "type", "answer": ["3.14"]}, "3.15") == ""
assert L.close_hint({"type": "type", "answer": ["1984"]}, "1985") == ""
assert L.close_hint({"type": "type", "answer": ["cat"]}, "car") == ""
assert "accents" in L.close_hint({"type": "type", "answer": ["café"]}, "cafe")

if os.name != "nt":
    # ---- install from local files, with checksums
    src = pathlib.Path(tempfile.mkdtemp())
    fake = ("#!%s\n" % sys.executable + '''
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[sys.argv.index("--port") + 1])
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)
    def do_GET(self): self.send({"status": "ok"})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.headers["Authorization"] != "Bearer " + os.environ["LLAMA_API_KEY"]:
            return self.send({}, 401)
        self.send({"choices": [{"message": {"content": '{"tools": ["music", "nope", "music"]}'}}]})
HTTPServer(("127.0.0.1", port), H).serve_forever()
''').encode()
    with tarfile.open(src / "engine.tar.gz", "w:gz") as t:
        info = tarfile.TarInfo("build/llama-server")
        info.size, info.mode = len(fake), 0o755
        t.addfile(info, io.BytesIO(fake))
    (src / "m.gguf").write_bytes(b"model" * 1000)
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    s.engine_for = lambda *a: ("engine.tar.gz", digest(src / "engine.tar.gz"), 1)
    s.engine_url = lambda suffix: (src / suffix).as_uri()
    s.MODELS = {"small": dict(s.MODELS["small"], file="m.gguf", sha256="0" * 64, mb=1)}
    s.model_url = lambda mid: (src / "m.gguf").as_uri()

    assert ai_core.problem(dict(ai_core.load(), provider="srboliai"))
    try:
        s.install("small")
        raise SystemExit("a changed model was accepted")
    except s.SrboliAIError as e:
        assert "damaged or was changed" in str(e), e
    assert not s.installed() and not os.listdir(os.path.join(s.folder(), "models"))
    try:
        s.MODELS["small"]["sha256"] = digest(src / "m.gguf")
        s.install("small", cancelled=lambda: True)
        raise SystemExit("cancel ignored")
    except s.SrboliAIError as e:
        assert "cancelled" in str(e), e
    seen = []
    s.install("small", lambda step, d, t: seen.append(step))
    assert s.ready("small") and s.download_size("small") == 0 and "Model" in seen

    # ---- the server, through the normal AI calls
    cfg = ai_core.load()
    cfg["profiles"] = [ai_core.new_profile("srboliai", model="small", pid="x")]
    cfg["active"], cfg["enabled"] = "x", True
    cfg["tools"]["search"] = True
    ai_core.set_view(cfg)
    assert ai_core.enabled("search", cfg)
    assert ai_search.ask("play my songs please", [("music", "Music")], {}, cfg) == [("music", "Music")]
    proc = s._server["proc"]
    s.ensure_running("small")
    assert s._server["proc"] is proc, "a second question started a second server"
    s.stop()
    assert proc.poll() is not None
    s.remove("small")
    assert not s.installed()
print("srboliai OK")
