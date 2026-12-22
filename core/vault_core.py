# core/vault_core.py - the Vault: files and pictures kept encrypted in one folder, and
# single files encrypted with a password. No Kivy.
#
# A vault folder holds vault.json (the master key, locked twice: with the password and
# with the recovery key), index.bin (the encrypted list of names) and files/.
# Without one of the two secrets (or the phone's fingerprint copy) nothing can be read.
import base64
import hashlib
import hmac
import io
import json
import os
import shutil
import struct
import time
import unicodedata

from core import vault_crypto as vc
from core.vault_crypto import WrongKey

MAGIC = b"SRBS1\n"              # an encrypted stream
SINGLE = b"SRBE1\n"             # a single file locked with a password
EXT = ".srbx"
CHUNK = 1 << 20
THUMB = 256
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
MIN_PASSWORD = 8


class VaultError(Exception):
    pass


# ── keys ────────────────────────────────────────────────────────────────────
def new_kdf():
    salt = os.urandom(16).hex()
    if hasattr(hashlib, "scrypt"):
        return {"name": "scrypt", "salt": salt, "n": 1 << 15, "r": 8, "p": 1}
    return {"name": "pbkdf2", "salt": salt, "rounds": 600000}


def derive(secret, kdf):
    data = unicodedata.normalize("NFC", secret).encode("utf-8")
    salt = bytes.fromhex(kdf["salt"])
    if kdf["name"] == "scrypt":
        n, r, p = int(kdf["n"]), int(kdf["r"]), int(kdf["p"])
        if n > 1 << 20 or r > 32 or p > 4:                # a doctored file, not ours
            raise VaultError("This file asks for far too much memory.")
        return hashlib.scrypt(data, salt=salt, n=n, r=r, p=p, dklen=32,
                              maxmem=256 * n * r + (1 << 20))
    if kdf["name"] == "pbkdf2":
        return hashlib.pbkdf2_hmac("sha256", data, salt, min(int(kdf["rounds"]), 5000000), 32)
    raise VaultError(f"Unknown key method: {kdf['name']}")


def new_recovery_key():
    text = base64.b32encode(os.urandom(20)).decode("ascii")
    return "-".join(text[i:i + 4] for i in range(0, len(text), 4))


def clean_recovery_key(text):
    """As typed by a person: any case and spacing; 0, 1 and 8 read as O, I and B."""
    text = "".join(c for c in text.upper() if c.isalnum())
    return text.translate(str.maketrans("018", "OIB"))


def _lock_key(master, secret):
    kdf, nonce = new_kdf(), os.urandom(12)
    return {"kdf": kdf, "nonce": nonce.hex(),
            "key": vc.seal(derive(secret, kdf), nonce, master, b"master").hex()}


def _open_key(slot, secret):
    return vc.unseal(derive(secret, slot["kdf"]), bytes.fromhex(slot["nonce"]),
                     bytes.fromhex(slot["key"]), b"master")


# ── streams ─────────────────────────────────────────────────────────────────
def encrypt_stream(src, dst, key, chunk=CHUNK):
    """src -> dst in sealed pieces. Returns the SHA-256 of what was read."""
    prefix = os.urandom(8)
    header = MAGIC + prefix + struct.pack(">I", chunk)
    own = hmac.new(key, header, hashlib.sha256).digest()      # a key of its own per file
    dst.write(header)
    seen = hashlib.sha256()
    data, number = src.read(chunk), 0
    while True:
        following = src.read(chunk) if data else b""
        seen.update(data)
        last = b"\x00" if following else b"\x01"              # so a cut-off file is noticed
        dst.write(vc.seal(own, prefix + struct.pack(">I", number), data, header + last))
        if not following:
            return seen.hexdigest()
        data, number = following, number + 1


def decrypt_stream(src, dst, key):
    """The reverse; dst may be None (only check). Returns the SHA-256 of the contents."""
    header = src.read(len(MAGIC) + 12)
    if len(header) != len(MAGIC) + 12 or not header.startswith(MAGIC):
        raise VaultError("This is not an encrypted Srboli file.")
    prefix, chunk = header[len(MAGIC):-4], struct.unpack(">I", header[-4:])[0]
    if not 0 < chunk <= 1 << 26:
        raise VaultError("This file is damaged.")
    own = hmac.new(key, header, hashlib.sha256).digest()
    seen = hashlib.sha256()
    data, number = src.read(chunk + vc.TAG), 0
    while True:
        following = src.read(chunk + vc.TAG)
        last = b"\x00" if following else b"\x01"
        plain = vc.unseal(own, prefix + struct.pack(">I", number), data, header + last)
        seen.update(plain)
        if dst is not None:
            dst.write(plain)
        if not following:
            return seen.hexdigest()
        data, number = following, number + 1


def free_name(folder, name):
    """folder/name, or "name (2)" ... so that nothing is ever written over."""
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 2
    while os.path.exists(path):
        path, n = os.path.join(folder, f"{stem} ({n}){ext}"), n + 1
    return path


def _write_whole(path, write):
    """write(file) into path.part, renamed only when it went through."""
    part = path + ".part"
    try:
        with open(part, "wb") as f:
            write(f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


# ── one file with a password ────────────────────────────────────────────────
def encrypt_file(path, password):
    """path -> path.srbx beside it. The original stays. Returns the new path."""
    check_password(password)
    out = free_name(os.path.dirname(os.path.abspath(path)), os.path.basename(path) + EXT)
    kdf = new_kdf()
    head = json.dumps(kdf).encode("ascii")

    def write(dst):
        dst.write(SINGLE + struct.pack(">H", len(head)) + head)
        with open(path, "rb") as src:
            encrypt_stream(src, dst, derive(password, kdf))
    _write_whole(out, write)
    return out


def decrypt_file(path, password, folder=None):
    """A .srbx back into the file it was, beside it or in folder."""
    with open(path, "rb") as src:
        if src.read(len(SINGLE)) != SINGLE:
            raise VaultError("This is not a file Srboli encrypted.")
        try:
            size = struct.unpack(">H", src.read(2))[0]
            key = derive(password, json.loads(src.read(size).decode("ascii")))
        except (ValueError, KeyError, struct.error):
            raise VaultError("This file is damaged.") from None
        name = os.path.basename(path)
        name = name[:-len(EXT)] if name.lower().endswith(EXT) else name + ".opened"
        out = free_name(folder or os.path.dirname(os.path.abspath(path)), name or "file")
        _write_whole(out, lambda dst: decrypt_stream(src, dst, key))
    return out


def check_password(password):
    if len(password) < MIN_PASSWORD:
        raise VaultError(f"Use at least {MIN_PASSWORD} characters.")


# ── the vault ───────────────────────────────────────────────────────────────
def exists(folder):
    return os.path.isfile(os.path.join(folder, "vault.json"))


def _read_header(folder):
    try:
        with open(os.path.join(folder, "vault.json"), encoding="utf-8") as f:
            head = json.load(f)
        head["password"], head["recovery"], head["id"]
    except (OSError, ValueError, KeyError, TypeError):
        raise VaultError("No vault can be read in that folder.") from None
    return head


class Vault:
    """An unlocked vault. Forget the object and it is locked again."""

    def __init__(self, folder, head, master):
        self.folder, self.head, self.master = folder, head, master
        self._index = self._load_index()

    # opening
    @classmethod
    def create(cls, folder, password):
        """(vault, recovery key). The recovery key is never stored as text."""
        check_password(password)
        if exists(folder):
            raise VaultError("There is already a vault in that folder.")
        os.makedirs(os.path.join(folder, "files"), exist_ok=True)
        master, recovery = os.urandom(32), new_recovery_key()
        head = {"v": 1, "id": os.urandom(8).hex(),
                "password": _lock_key(master, password),
                "recovery": _lock_key(master, clean_recovery_key(recovery))}
        vault = cls(folder, head, master)
        vault._save_index()
        vault._save_header()
        return vault, recovery

    @classmethod
    def unlock(cls, folder, password):
        head = _read_header(folder)
        return cls(folder, head, _open_key(head["password"], password))

    @classmethod
    def unlock_recovery(cls, folder, recovery):
        head = _read_header(folder)
        return cls(folder, head, _open_key(head["recovery"], clean_recovery_key(recovery)))

    @classmethod
    def unlock_key(cls, folder, master):
        """With the copy of the key the phone's fingerprint reader guards."""
        head = _read_header(folder)
        vault = cls(folder, head, master)
        if not os.path.exists(vault._path("index.bin")):
            raise WrongKey()
        return vault

    # secrets
    def set_password(self, password):
        check_password(password)
        self.head["password"] = _lock_key(self.master, password)
        self._save_header()

    def renew_recovery_key(self):
        """A new one; the old one stops working."""
        recovery = new_recovery_key()
        self.head["recovery"] = _lock_key(self.master, clean_recovery_key(recovery))
        self._save_header()
        return recovery

    # storage
    def _path(self, *parts):
        return os.path.join(self.folder, *parts)

    def _save_header(self):
        data = json.dumps(self.head, indent=1).encode("ascii")
        _write_whole(self._path("vault.json"), lambda f: f.write(data))

    def _load_index(self):
        for name in ("index.bin", "index.bak"):
            try:
                with open(self._path(name), "rb") as f:
                    blob = f.read()
            except FileNotFoundError:
                continue
            return json.loads(vc.unseal(self.master, blob[:12], blob[12:], b"index"))
        return {}

    def _save_index(self):
        nonce = os.urandom(12)
        blob = nonce + vc.seal(self.master, nonce, json.dumps(self._index).encode(), b"index")
        if os.path.exists(self._path("index.bin")):
            shutil.copyfile(self._path("index.bin"), self._path("index.bak"))
        _write_whole(self._path("index.bin"), lambda f: f.write(blob))

    def _file(self, fid, suffix=".bin"):
        return self._path("files", fid + suffix)

    # contents
    def entries(self):
        """Newest first: dicts with id, name, size, added, picture."""
        return sorted((dict(e, id=fid) for fid, e in self._index.items()),
                      key=lambda e: (e["added"], e["name"]), reverse=True)

    def entry(self, fid):
        return dict(self._index[fid], id=fid)

    def add(self, path):
        """Encrypt a copy of path in, and prove it reads back. The original is not touched."""
        fid = os.urandom(12).hex()
        os.makedirs(self._path("files"), exist_ok=True)
        wrote = []

        def write(dst):
            with open(path, "rb") as src:
                wrote.append(encrypt_stream(src, dst, self.master))
        _write_whole(self._file(fid), write)
        with open(self._file(fid), "rb") as f:
            if decrypt_stream(f, None, self.master) != wrote[0]:
                os.remove(self._file(fid))
                raise VaultError("The encrypted copy did not read back the same.")
        name = os.path.basename(path)
        picture = name.lower().endswith(IMAGES)
        if picture:
            thumb = make_picture(path, THUMB)
            if thumb:
                nonce = os.urandom(12)
                sealed = nonce + vc.seal(self.master, nonce, thumb, fid.encode())
                _write_whole(self._file(fid, ".tmb"), lambda f: f.write(sealed))
        self._index[fid] = {"name": name, "size": os.path.getsize(path),
                            "added": time.time(), "picture": picture}
        self._save_index()
        return self.entry(fid)

    def thumb(self, fid):
        """The small JPEG of a picture, or None."""
        try:
            with open(self._file(fid, ".tmb"), "rb") as f:
                blob = f.read()
        except FileNotFoundError:
            return None
        return vc.unseal(self.master, blob[:12], blob[12:], fid.encode())

    def read(self, fid):
        """A whole file, in memory only."""
        out = io.BytesIO()
        with open(self._file(fid), "rb") as f:
            decrypt_stream(f, out, self.master)
        return out.getvalue()

    def export(self, fid, folder):
        """Decrypt into folder. Returns the path."""
        out = free_name(folder, self._index[fid]["name"])
        with open(self._file(fid), "rb") as src:
            _write_whole(out, lambda dst: decrypt_stream(src, dst, self.master))
        return out

    def remove(self, fid):
        self._index.pop(fid)
        self._save_index()
        for suffix in (".bin", ".tmb"):
            if os.path.exists(self._file(fid, suffix)):
                os.remove(self._file(fid, suffix))

    def backup(self, folder):
        """A copy of the whole vault, still encrypted, into folder. Returns its path."""
        inside = os.path.abspath(folder) + os.sep
        if inside.startswith(os.path.abspath(self.folder) + os.sep):
            raise VaultError("Choose a folder outside the vault.")
        out = free_name(folder, "Srboli vault backup " + time.strftime("%Y-%m-%d"))
        shutil.copytree(self.folder, out, ignore=shutil.ignore_patterns("*.part"))
        return out


def make_picture(source, side):
    """A JPEG no larger than side x side of an image (path or bytes), turned upright."""
    try:
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((side, side))
            out = io.BytesIO()
            im.convert("RGB").save(out, "JPEG", quality=85)
            return out.getvalue()
    except Exception:
        return None                     # not a picture after all
