# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Device sharing: the key exchange, a real transfer over this computer's own
network, and the ways it must refuse."""
import os
import queue
import socket
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import share_core as s                          # noqa: E402

# RFC 7748, section 6.1
a = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
b = bytes.fromhex("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
nine = (9).to_bytes(32, "little")
pa, pb = s.x25519(a, nine), s.x25519(b, nine)
assert pa.hex() == "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a"
assert s.x25519(a, pb) == s.x25519(b, pa)
assert s.x25519(a, pb).hex() == "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742"

assert s.safe_name("../../etc/passwd") == "passwd"
assert s.safe_name("C:\\x\\.bashrc") == "bashrc"
assert s.safe_name("..") == "file" and s.safe_name("a\x00b?.txt") == "ab_.txt"
assert len(s.safe_name("é" * 300 + ".jpg").encode()) <= 180

if s.available():
    print("share: key exchange OK; no cryptography here, transfer not tried")
    sys.exit(0)

src, dst = tempfile.mkdtemp(), tempfile.mkdtemp()
one = os.path.join(src, "photo.bin")
with open(one, "wb") as f:
    f.write(os.urandom(700_000))
empty = os.path.join(src, "empty.txt")
open(empty, "w").close()

heard = queue.Queue()
codes = {}


def received(event, value, incoming):
    if event == "offer":
        codes["receiver"] = value["code"]
        incoming.answer(accept[0])
    if event in ("done", "error"):
        heard.put((event, value))


def send(paths=(), text="", agree=True):
    told = queue.Queue()

    def tell(event, value):
        if event == "code":
            codes["sender"] = value
            sender.answer(agree)
        if event in ("done", "error"):
            told.put((event, value))
    sender = s.Sender("127.0.0.1", r.port, paths, text, tell, name="test")
    sender.start()
    return told.get(timeout=20)


accept = [True]
r = s.Receiver(dst, received, name="box", port=0, discovery=0, host="127.0.0.1")
assert s.find(1.0, port=r.discovery, targets=["127.0.0.1"]) == [
    {"name": "box", "host": "127.0.0.1", "port": r.port}]

assert send([one, empty], "hello there") == ("done", 2)
event, value = heard.get(timeout=20)
assert event == "done" and value["text"] == "hello there", (event, value)
assert codes["sender"] == codes["receiver"] and len(codes["sender"]) == 6
with open(one, "rb") as f, open(os.path.join(dst, "photo.bin"), "rb") as g:
    assert f.read() == g.read()
assert sorted(os.listdir(dst)) == ["empty.txt", "photo.bin"]

assert send([one])[0] == "done" and heard.get(timeout=20)[0] == "done"
assert "photo (1).bin" in os.listdir(dst)                   # nothing is written over

accept[0] = False                                           # refused: nothing saved
before = sorted(os.listdir(dst))
assert send([one]) == ("error", "The other device said no.")
assert heard.get(timeout=20)[0] == "error" and sorted(os.listdir(dst)) == before

assert send([one], agree=False) == ("error", "Cancelled.")  # codes differ
assert heard.get(timeout=20)[0] == "error" and sorted(os.listdir(dst)) == before

c = socket.create_connection(("127.0.0.1", r.port))         # junk at the door
c.sendall(struct.pack(">I", 5) + b"junk!")
assert heard.get(timeout=20)[0] == "error"
c.close()
r.stop()
assert send([one])[0] == "error"                            # stopped: nobody there
print("share OK")
