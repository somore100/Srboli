# core/vault_core.py - the Vault: files and pictures kept encrypted in one folder, and
# single files encrypted with a password. No Kivy.
#
# A vault folder holds vault.json (the master key, locked twice: with the password and
# with the recovery key), index.bin (the encrypted list of names) and files/.
# Without one of the two secrets (or the phone's fingerprint copy) nothing can be read.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import base64
import hashlib
import hmac
import io
import json
import os
import shutil
import tempfile
import subprocess
import struct
import threading
import time
import unicodedata

from core import vault_crypto as vc
from core.video_player_core import is_video
from core.vault_crypto import WrongKey

MAGIC = b"SRBS1\n"              # an encrypted stream
SINGLE = b"SRBE1\n"             # a single file locked with a password
EXT = ".srbx"
CHUNK = 1 << 20
THUMB = 256
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
MIN_PASSWORD = 8
PLAY = "srboli-vault-"          # folders holding a decrypted copy, while it is watched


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
HEADERS = ("vault.json", "vault.bak")       # the same twice: without it nothing opens
_LOCKS, _GUARD = {}, threading.Lock()
_ADDING = set()                             # ids being written right now


def _lock_for(folder):
    """One at a time per vault, even after the screen locked and opened it again while
    an earlier job was still adding files."""
    with _GUARD:
        return _LOCKS.setdefault(os.path.realpath(folder), threading.RLock())


def exists(folder):
    return any(os.path.isfile(os.path.join(folder, n)) for n in HEADERS)


def holds_data(folder):
    """Anything a new vault would write over, or bury."""
    if any(os.path.exists(os.path.join(folder, n)) for n in HEADERS + ("index.bin", "index.bak")):
        return True
    try:
        return any(n.endswith(".bin") for n in os.listdir(os.path.join(folder, "files")))
    except OSError:
        return False


def _read_header(folder):
    for name in HEADERS:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                head = json.load(f)
            head["password"], head["recovery"], head["id"]
            return head
        except (OSError, ValueError, KeyError, TypeError):
            continue
    raise VaultError("No vault can be read in that folder.")


def _kind(data):
    """An ending for a file whose name was lost, from how it starts."""
    for start, ending in ((b"\xff\xd8", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif"),
                          (b"%PDF", ".pdf"), (b"PK\x03\x04", ".zip"), (b"ID3", ".mp3")):
        if data.startswith(start):
            return ending
    if data[4:8] == b"ftyp":
        return ".mp4"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".bin"


class _Peek:
    """Takes a decrypted stream, keeping only its start and its length."""

    def __init__(self):
        self.head, self.size = b"", 0

    def write(self, data):
        if len(self.head) < 16:
            self.head += data[:16]
        self.size += len(data)


class Vault:
    """An unlocked vault. Forget the object and it is locked again."""

    def __init__(self, folder, head, master):
        self.folder, self.head, self.master = folder, head, master
        with _lock_for(folder):
            index, self.notice = self._read_index()
        self.readable = index is not None
        self._index = index or {}

    # opening
    @classmethod
    def create(cls, folder, password):
        """(vault, recovery key). The recovery key is never stored as text."""
        check_password(password)
        if exists(folder):
            raise VaultError("There is already a vault in that folder.")
        if holds_data(folder):
            raise VaultError("That folder holds files of an earlier vault. Choose another, "
                             "so nothing there is written over.")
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
        return cls(folder, head, _open_key(head["password"], password))._mend_header()

    @classmethod
    def unlock_recovery(cls, folder, recovery):
        head = _read_header(folder)
        return cls(folder, head,
                   _open_key(head["recovery"], clean_recovery_key(recovery)))._mend_header()

    @classmethod
    def unlock_key(cls, folder, master):
        """With the copy of the key the phone's fingerprint reader guards."""
        head = _read_header(folder)
        vault = cls(folder, head, master)
        stored = [vault._path(n) for n in ("index.bin", "index.bak")]
        if not vault.readable or not any(map(os.path.exists, stored)):
            raise WrongKey()
        return vault._mend_header()

    def _mend_header(self):
        """Opening worked: make both copies of the header good (older vaults have one)."""
        try:
            data = json.dumps(self.head, indent=1).encode("ascii")
            for name in HEADERS:
                try:
                    with open(self._path(name), "rb") as f:
                        if json.load(f) == self.head:
                            continue
                except (OSError, ValueError):
                    pass
                _write_whole(self._path(name), lambda f: f.write(data))
        except OSError:
            pass                        # a read-only copy still opens
        return self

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
        with _lock_for(self.folder):
            for name in HEADERS:
                _write_whole(self._path(name), lambda f: f.write(data))

    def _open_index(self, name):
        """(the list, its bytes) of one copy, or (None, None) when it is damaged.
        FileNotFoundError when there is none."""
        with open(self._path(name), "rb") as f:
            blob = f.read()
        try:
            data = json.loads(vc.unseal(self.master, blob[:12], blob[12:], b"index"))
        except (WrongKey, ValueError):
            return None, None
        return data, blob

    def _read_index(self):
        """(the list of names or None if it can't be read, what to tell the person)."""
        found = False
        for name in ("index.bin", "index.bak"):
            try:
                data = self._open_index(name)[0]
            except FileNotFoundError:
                continue
            found = True
            if data is not None:
                said = "" if name == "index.bin" else (
                    "The list of files was damaged; the copy from before was used.")
                return data, said
        if found or self._stored():
            return None, "The list of files is damaged."
        return {}, ""

    def _save_index(self):
        nonce = os.urandom(12)
        blob = nonce + vc.seal(self.master, nonce, json.dumps(self._index).encode(), b"index")
        now = self._path("index.bin")
        if os.path.exists(now):
            good = self._open_index("index.bin")[1]
            if good is not None:        # only a sound list may become the spare
                _write_whole(self._path("index.bak"), lambda f: f.write(good))
            else:                       # keep the damaged one, it may still be of use
                os.replace(now, free_name(self.folder, "index.damaged"))
        _write_whole(now, lambda f: f.write(blob))

    def _change(self, change):
        """change(list) applied to what is on disk now, then saved."""
        with _lock_for(self.folder):
            latest = self._read_index()[0]
            if latest is not None:
                self._index = latest
            change(self._index)
            self._save_index()
            self.readable = True

    # files that fell off the list (a crash, a damaged list) are still there
    def _stored(self):
        try:
            names = os.listdir(self._path("files"))
        except OSError:
            return []
        return [n[:-4] for n in names if n.endswith(".bin")]

    def unlisted(self):
        with _lock_for(self.folder):
            return sorted(f for f in self._stored() if f not in self._index and f not in _ADDING)

    def recover(self):
        """Put them back on the list. Their names are gone. Returns how many."""
        found = {}
        for fid in self.unlisted():
            peek = _Peek()
            try:
                with open(self._file(fid), "rb") as f:
                    decrypt_stream(f, peek, self.master)
            except (OSError, WrongKey, VaultError):
                continue                # damaged or not ours: left where it is
            ending = _kind(peek.head)
            found[fid] = {"name": f"recovered {len(found) + 1}{ending}", "size": peek.size,
                          "added": os.path.getmtime(self._file(fid)),
                          "picture": ending in IMAGES}
        if found:
            self._change(lambda index: index.update(found))
        return len(found)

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
        _ADDING.add(fid)
        try:
            before = os.stat(path)
            _write_whole(self._file(fid), write)
            after = os.stat(path)
            # the original may be deleted next, so a half-written one must not pass
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                os.remove(self._file(fid))
                raise VaultError("The file changed while it was being added (still "
                                 "downloading or recording?). Add it when it is finished.")
            with open(self._file(fid), "rb") as f:
                if decrypt_stream(f, None, self.master) != wrote[0]:
                    os.remove(self._file(fid))
                    raise VaultError("The encrypted copy did not read back the same.")
            name = os.path.basename(path)
            picture = name.lower().endswith(IMAGES)
            thumb = (make_picture(path, THUMB) if picture
                     else video_picture(path) if is_video(path) else None)
            if thumb:
                self.set_thumb(fid, thumb)
            entry = {"name": name, "size": before.st_size, "added": time.time(),
                     "picture": picture}
            self._change(lambda index: index.__setitem__(fid, entry))
        finally:
            _ADDING.discard(fid)
        return self.entry(fid)

    def set_thumb(self, fid, jpeg):
        nonce = os.urandom(12)
        sealed = nonce + vc.seal(self.master, nonce, jpeg, fid.encode())
        _write_whole(self._file(fid, ".tmb"), lambda f: f.write(sealed))

    def play_copy(self, fid):
        """A decrypted copy to watch, in a private folder of its own, until
        clear_played() removes it."""
        return self.export(fid, tempfile.mkdtemp(prefix=PLAY, dir=_play_base()))

    def thumb(self, fid):
        """The small JPEG of a picture or video, or None."""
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
        self._change(lambda index: index.pop(fid, None))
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


def _play_base():
    # on a phone, Srboli's own storage: no other app can read it
    return os.environ.get("ANDROID_PRIVATE") or tempfile.gettempdir()


def clear_played():
    """Remove every decrypted copy made for watching, also ones a crash left behind."""
    base = _play_base()
    for name in os.listdir(base) if os.path.isdir(base) else []:
        if name.startswith(PLAY):
            shutil.rmtree(os.path.join(base, name), ignore_errors=True)


def video_picture(path, side=THUMB):
    """A small JPEG of a frame near the start of a video, or None."""
    try:
        if "ANDROID_ARGUMENT" in os.environ:
            from core import android_media
            folder = tempfile.mkdtemp(prefix=PLAY, dir=_play_base())
            try:
                out = os.path.join(folder, "frame.jpg")
                return make_picture(out, side) if android_media.video_frame_jpeg(path, out) else None
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        ffmpeg = shutil.which("ffmpeg")
        for start in ("1", "0") if ffmpeg else ():      # a second in, or a very short one
            done = subprocess.run(
                [ffmpeg, "-v", "error", "-nostdin", "-ss", start, "-i", path, "-frames:v", "1",
                 "-f", "image2pipe", "-c:v", "mjpeg", "-"], capture_output=True, timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if done.stdout:
                return make_picture(done.stdout, side)
    except Exception as e:
        print(f"video picture failed: {e}")
    return None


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
