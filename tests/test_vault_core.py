# The Vault's encryption: what goes in comes out, and nothing opens without a secret.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import vault_core as v                         # noqa: E402
from core import vault_crypto as vc                      # noqa: E402

if vc.available():
    print("vault core: skipped -", vc.available())
    sys.exit(0)


def refused(fn, *errors):
    try:
        fn()
    except errors or (v.WrongKey, v.VaultError):
        return True
    return False


key = os.urandom(32)
for size in (0, 1, 99, 100, 101, 1000):                  # around the piece size
    data = os.urandom(size)
    box = io.BytesIO()
    v.encrypt_stream(io.BytesIO(data), box, key, chunk=100)
    out = io.BytesIO()
    v.decrypt_stream(io.BytesIO(box.getvalue()), out, key)
    assert out.getvalue() == data, size
blob = box.getvalue()
assert data not in blob
assert refused(lambda: v.decrypt_stream(io.BytesIO(blob), None, os.urandom(32)))
assert refused(lambda: v.decrypt_stream(io.BytesIO(blob[:-116]), None, key))   # a piece cut off
broken = bytearray(blob)
broken[60] ^= 1
assert refused(lambda: v.decrypt_stream(io.BytesIO(bytes(broken)), None, key))

tmp = tempfile.mkdtemp()
src = os.path.join(tmp, "secret.txt")
open(src, "wb").write(b"the plan is under the mat")
from PIL import Image                                    # noqa: E402
pic = os.path.join(tmp, "cat.png")
Image.new("RGB", (900, 600), (200, 30, 30)).save(pic)

assert refused(lambda: v.encrypt_file(src, "short"))
locked = v.encrypt_file(src, "a long password")
assert locked.endswith("secret.txt.srbx") and b"under the mat" not in open(locked, "rb").read()
assert refused(lambda: v.decrypt_file(locked, "wrong password"))
opened = v.decrypt_file(locked, "a long password")
assert opened.endswith("secret (2).txt") and open(opened, "rb").read() == b"the plan is under the mat"
assert not [n for n in os.listdir(tmp) if n.endswith(".part")]

folder = os.path.join(tmp, "vault")
vault, recovery = v.Vault.create(folder, "a long password")
assert refused(lambda: v.Vault.create(folder, "another password"))
a, b = vault.add(src), vault.add(pic)
assert os.path.exists(src) and b["picture"] and not a["picture"]
for root, _dirs, files in os.walk(folder):               # no names, contents or key in the clear
    for name in files:
        raw = open(os.path.join(root, name), "rb").read()
        assert b"under the mat" not in raw and b"secret.txt" not in raw and vault.master not in raw
        assert recovery.encode() not in raw
assert vault.thumb(a["id"]) is None and max(Image.open(io.BytesIO(vault.thumb(b["id"]))).size) == 256

assert refused(lambda: v.Vault.unlock(folder, "A long password"), v.WrongKey)
again = v.Vault.unlock(folder, "a long password")
assert sorted(e["name"] for e in again.entries()) == ["cat.png", "secret.txt"]
assert again.read(a["id"]) == b"the plan is under the mat"
typed = recovery.lower().replace("-", " ")
rescued = v.Vault.unlock_recovery(folder, typed)
rescued.set_password("a new password")
assert refused(lambda: v.Vault.unlock(folder, "a long password"), v.WrongKey)
v.Vault.unlock(folder, "a new password")
second = rescued.renew_recovery_key()
assert refused(lambda: v.Vault.unlock_recovery(folder, recovery), v.WrongKey)
v.Vault.unlock_recovery(folder, second)
assert v.Vault.unlock_key(folder, rescued.master).entries()
assert refused(lambda: v.Vault.unlock_key(folder, os.urandom(32)), v.WrongKey)

out = tempfile.mkdtemp()
assert open(rescued.export(a["id"], out), "rb").read() == b"the plan is under the mat"
assert rescued.export(a["id"], out).endswith("secret (2).txt")
copy = rescued.backup(out)
assert len(v.Vault.unlock(copy, "a new password").entries()) == 2
assert refused(lambda: rescued.backup(os.path.join(folder, "files")))
rescued.remove(a["id"])
assert len(v.Vault.unlock(folder, "a new password").entries()) == 1
assert not os.path.exists(os.path.join(folder, "files", a["id"] + ".bin"))

# ── nothing gets lost ──
def damage(path):
    with open(path, "r+b") as f:
        f.seek(20)
        f.write(b"\x00" * 8)


safe = os.path.join(tmp, "safe")
one_, _key = v.Vault.create(safe, "a long password")
first, second_ = one_.add(src), one_.add(pic)
# the list of names is damaged: the spare is used, and saving does not overwrite it with junk
damage(os.path.join(safe, "index.bin"))
two = v.Vault.unlock(safe, "a long password")
assert "copy from before" in two.notice and [e["name"] for e in two.entries()] == ["secret.txt"]
assert two.unlisted() == [second_["id"]]
assert two.recover() == 1 and not two.unlisted()
assert sorted(e["name"] for e in two.entries()) == ["recovered 1.png", "secret.txt"]
assert any(n.startswith("index.damaged") for n in os.listdir(safe))
# both copies damaged: it still opens, and every file can be brought back
damage(os.path.join(safe, "index.bin"))
damage(os.path.join(safe, "index.bak"))
three = v.Vault.unlock(safe, "a long password")
assert "damaged" in three.notice and not three.entries()
assert refused(lambda: v.Vault.unlock_key(safe, three.master), v.WrongKey)
assert three.recover() == 2 and three.read(first["id"]) == b"the plan is under the mat"
assert [e for e in three.entries() if e["picture"]][0]["name"].endswith(".png")
# the header: a damaged one is not the end, and older vaults get the spare on opening
os.remove(os.path.join(safe, "vault.bak"))
v.Vault.unlock(safe, "a long password")
assert os.path.isfile(os.path.join(safe, "vault.bak"))
with open(os.path.join(safe, "vault.json"), "w") as f:
    f.write("{ cut off")
assert v.exists(safe) and v.Vault.unlock(safe, "a long password").entries()
with open(os.path.join(safe, "vault.json")) as f:
    assert f.read().endswith("}")                       # mended
# a new vault never writes over what is left of an old one
for name in ("vault.json", "vault.bak"):
    os.remove(os.path.join(safe, name))
assert refused(lambda: v.Vault.create(safe, "another password"), v.VaultError)
# two open copies (the screen locked while one was still adding): neither drops the other's
pair = os.path.join(tmp, "pair")
left, _key = v.Vault.create(pair, "a long password")
right = v.Vault.unlock(pair, "a long password")
left.add(src)
right.add(pic)
assert len(v.Vault.unlock(pair, "a long password").entries()) == 2
import threading                                          # noqa: E402
jobs = [threading.Thread(target=vault_.add, args=(src,)) for vault_ in (left, right) * 4]
for job in jobs:
    job.start()
for job in jobs:
    job.join()
last = v.Vault.unlock(pair, "a long password")
assert len(last.entries()) == 10 and not last.unlisted() and not last.notice
# a file still being written is not taken (its original might be deleted next)
real = v.encrypt_stream


def growing(source, target, key, **kw):
    out_ = real(source, target, key, **kw)
    with open(src, "ab") as f:
        f.write(b"more")
    return out_


v.encrypt_stream = growing
assert refused(lambda: last.add(src), v.VaultError)
v.encrypt_stream = real
assert len(last.entries()) == 10 and not last.unlisted()
print("vault core: OK")
