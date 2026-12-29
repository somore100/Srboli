# Add-ons and helper downloads. No network and nothing of the user's: stand-ins for GitHub.
# run: python3 tests/test_addons.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import threading
import urllib.error
import zipfile

os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import addons_core as A, addons_help as P, helpers_core as H

# ---- reading --help ----------------------------------------------------------
ARGPARSE = """usage: tool [-h] [--count N] {copy,list} ...

Copies things.

positional arguments:
  {copy,list}
    copy        copy a file
    list        list them

options:
  -h, --help     show this help message and exit
  --count N      how many
"""
spec = P.parse(ARGPARSE)
assert [c["name"] for c in spec["commands"]] == ["copy", "list"], spec
assert [f["name"] for f in spec["fields"]] == ["--count"] and P.safe_to_ask_subcommands(ARGPARSE)

CLAP = """Spends tokens while you sleep

Usage: st [OPTIONS] <COMMAND>

Commands:
  run   Run the queue
  help  Print this message

Options:
  -c, --config <FILE>    Config file
      --dry-run          Only show
      --level <LEVEL>    How loud [possible values: low, high]
  -h, --help             Print help
"""
spec = P.parse(CLAP)
kinds = {f["name"]: f["kind"] for f in spec["fields"]}
assert [c["name"] for c in spec["commands"]] == ["run"], spec
assert kinds == {"--config": "file", "--dry-run": "flag", "--level": "choice"}, kinds
assert spec["fields"][2]["choices"] == ["low", "high"] and spec["about"].startswith("Spends")

CLICK = """Usage: c [OPTIONS] SRC

Options:
  --out DIRECTORY      Where to
  --force / --no-force
  --type [a|b]         Kind
  --help               Show this message and exit.
"""
spec = P.parse(CLICK)
assert {f["name"]: f["kind"] for f in spec["fields"]} == {
    "--out": "folder", "--force": "flag", "--type": "choice", "SRC": "text"} or \
    {f["name"]: f["kind"] for f in spec["fields"]} == {"--out": "folder", "--force": "flag", "--type": "choice"}, spec

HAND = """Usage: graphify <command>

Commands:
  install [--platform P]  copy the skill
  path "A" "B"            shortest path
    --graph <path>          the graph file
"""
spec = P.parse(HAND)
assert [c["name"] for c in spec["commands"]] == ["install", "path"], spec
assert [f["name"] for f in spec["commands"][0]["fields"]] == ["--platform"]
assert [f["name"] for f in spec["commands"][1]["fields"]] == ["A", "B", "--graph"], spec["commands"][1]
assert not P.safe_to_ask_subcommands(HAND)

# a hand-made program is never asked "<command> --help": it might run the command
asked = []
A.read_screen(["x"], ".", lambda argv, cwd: asked.append(argv) or HAND)
assert asked == [["x", "--help"]]

# ---- choosing a download -----------------------------------------------------
assets = [{"name": n} for n in ("SHA256SUMS", "t-aarch64-apple-darwin.tar.gz", "t-x86_64-apple-darwin.tar.gz",
                                "t-x86_64-pc-windows-msvc.zip", "t-x86_64-unknown-linux-gnu.tar.gz", "t.rb")]
assert A.pick_asset(assets, "Windows", "AMD64")["name"].endswith("windows-msvc.zip")
assert A.pick_asset(assets, "Linux", "x86_64")["name"].endswith("linux-gnu.tar.gz")
assert A.pick_asset(assets, "Darwin", "arm64")["name"].startswith("t-aarch64")
assert A.pick_asset([{"name": "graph.tar.gz"}], "Linux", "x86_64") is None


# ---- a release from "GitHub", two versions, rollback ---------------------------
def program(folder, version, exit_code=0):
    """A .tar.gz holding a tiny program of this computer."""
    script = (f"#!{sys.executable}\nimport sys\nif '--help' in sys.argv:\n"
              f"    print('usage: t [-h] [--name NAME] [--loud]\\n\\noptions:\\n  -h, --help  show this help message and exit\\n"
              f"  --name NAME  who\\n  --loud  shout')\n    sys.exit(0)\n"
              f"print('{version}', sys.argv[1:])\nsys.exit({exit_code})\n").encode()
    path = os.path.join(folder, f"t-{version}-x86_64-unknown-linux-gnu.tar.gz")
    with tarfile.open(path, "w:gz") as tar:
        info = tarfile.TarInfo("t")
        info.size, info.mode = len(script), 0o755
        tar.addfile(info, io.BytesIO(script))
    return path


def fake_fetch(url, path, sha256="", progress=None, cancelled=lambda: False):
    shutil.copy(url, path)
    assert not sha256 or hashlib.sha256(open(path, "rb").read()).hexdigest() == sha256


if os.name != "nt" and sys.platform.startswith("linux"):
    with tempfile.TemporaryDirectory() as tmp:
        state = {"tag": "v1", "path": program(tmp, "v1")}

        def opener(request, timeout=0):
            url = request.full_url
            digest = hashlib.sha256(open(state["path"], "rb").read()).hexdigest()
            body = ({"tag_name": state["tag"], "assets": [{
                "name": f"t-x86_64-linux.tar.gz", "digest": "sha256:" + digest,
                "size": 10, "browser_download_url": state["path"]}]}
                if url.endswith("/releases/latest") else {"name": "t", "description": "d"})
            return io.BytesIO(json.dumps(body).encode())

        import platform
        if platform.machine() == "x86_64":
            made = A.plan("github.com/someone/t", opener)
            assert made["kind"] == "release" and made["version"] == "v1" and "someone/t" in made["say"]
            addon = A.install(made, fetcher=fake_fetch)
            assert addon["id"] == "t" and [f["name"] for f in A.fields(addon)] == ["--name", "--loud"]

            values = {"--name": "a b", "--loud": True}
            argv = A.build_argv(addon, "", values, 'x "y z"')
            assert argv[1:] == ["--name", "a b", "--loud", "x", "y z"], argv
            got, done = [], threading.Event()
            A.Running(argv, tmp, got.append, lambda code: (got.append(code), done.set()))
            assert done.wait(20) and got[-1] == 0 and got[0].startswith("v1"), got
            A.mark_works(addon)

            # arranging survives an update
            A.arrange(addon, "", "--loud", move=-1)
            A.arrange(addon, "", "--name", label="Who")
            A.arrange(addon, "", "--loud", hidden=True)
            assert [f["label"] for f in A.fields(addon)] == ["Who"]
            assert [f["name"] for f in A.fields(addon, everything=True)] == ["--loud", "--name"]

            for tag in ("v2", "v3"):                            # v2, v3 never proven
                state.update(tag=tag, path=program(tmp, tag, 1))
                addon = A.install(A.plan("someone/t", opener), addon, fetcher=fake_fetch)
            assert addon["current"] == "v3" and [f["label"] for f in A.fields(addon)] == ["Who"]
            assert [v["id"] for v in addon["versions"]] == ["v1", "v2", "v3"]    # v1 works, v2 before
            state.update(tag="v4", path=program(tmp, "v4"))
            addon = A.install(A.plan("someone/t", opener), addon, fetcher=fake_fetch)
            assert [v["id"] for v in addon["versions"]] == ["v1", "v3", "v4"], addon["versions"]
            A.use_version(addon, "v1")
            assert "/v1/" in A.command_of(addon)[0].replace(os.sep, "/")

            # a broken download leaves the version that works alone
            def broken(*a, **k):
                raise A.FetchError("no network")
            state.update(tag="v5")
            try:
                A.install(A.plan("someone/t", opener), addon, fetcher=broken)
                raise AssertionError("installed")
            except A.AddonError:
                pass
            assert A.load("t")["current"] == "v1" and not os.path.exists(A.version_dir(addon, "v5"))
            A.remove("t")
            assert A.all_addons() == []

# a program the computer already has
made = A.plan("tool", which=lambda name: sys.executable)
assert made["kind"] == "command"
addon = A.install(made, ask=lambda argv, cwd: ARGPARSE if argv[-2] != "copy" else "options:\n  --fast  quickly")
assert [f["name"] for f in A.fields(addon, "copy")] == ["--fast", "--count"], A.fields(addon, "copy")
assert A.build_argv(addon, "copy", {"--fast": True, "--count": "2"})[1:] == ["copy", "--fast", "--count", "2"]
A.remove(addon["id"])
try:
    A.plan("no such thing here", which=lambda n: None)
    raise AssertionError("planned nothing")
except A.AddonError:
    pass

# nothing lands outside the folder
with tempfile.TemporaryDirectory() as tmp:
    bad = os.path.join(tmp, "bad.zip")
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../../escaped", "x")
    A.unpack(bad, os.path.join(tmp, "in", "deep"))
    assert not os.path.exists(os.path.join(tmp, "escaped"))

# ---- helpers -----------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    pack = os.path.join(tmp, "f.zip")
    exe = ".exe" if os.name == "nt" else ""
    with zipfile.ZipFile(pack, "w") as z:
        for n in ("ffmpeg", "ffprobe", "ffplay"):
            z.writestr(f"ffmpeg-9/bin/{n}{exe}", n)
    digest = hashlib.sha256(open(pack, "rb").read()).hexdigest()

    def release(body):
        return lambda request, timeout=0: io.BytesIO(json.dumps(body).encode())
    good = {"assets": [{"name": "x-essentials_build.zip", "digest": "sha256:" + digest,
                        "browser_download_url": "u"}]}
    assert H.release_asset("a", "essentials_build.zip", release(good)) == ("u", digest)
    try:
        H.release_asset("a", "essentials_build.zip", release({"assets": [{"name": "x-essentials_build.zip"}]}))
        raise AssertionError("no checksum, yet taken")
    except H.FetchError:
        pass
    H.take_programs(pack, os.path.join(tmp, "tools"), ("ffmpeg", "ffprobe"))
    assert sorted(os.listdir(os.path.join(tmp, "tools"))) == ["ffmpeg" + exe, "ffprobe" + exe]

H.add_to_path()
H.add_to_path()
parts = os.environ["PATH"].split(os.pathsep)
assert parts[-1] == H.tools_dir() and parts.count(H.tools_dir()) == 1
os.environ["SRBOLI_NO_DOWNLOADS"] = "1"
assert H.download_missing() is None
H.remove("ffmpeg")
print("addons and helpers OK")
