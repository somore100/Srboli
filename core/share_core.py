# core/share_core.py - send files and text to another device on the same network
# (Kivy-free). One side receives, the other connects to it.
#
# Both screens show the same six digit code before anything is sent: the sender
# confirms it, then the receiver accepts. A device in the middle would give the two
# sides different codes. The sender commits to its key before it sees the
# receiver's, so the code cannot be searched for. Everything after the handshake is
# AES-256-GCM (core/vault_crypto), with keys made for this one connection.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import hmac
import json
import os
import platform
import secrets
import shutil
import socket
import struct
import tempfile
import threading
import time

from core import safe_write
from core import vault_crypto

PORT = 47130
PORT_TRIES = 8
DISCOVERY_PORT = 47129
QUERY = b"SRBOLI_SHARE?"
APP = "srboli-share"
CHUNK = 256 * 1024
MAX_FRAME = 1024 * 1024 + 64
MAX_TEXT = 200_000              # characters
MAX_FILES = 500
STEP_TIMEOUT = 30               # seconds for the machine to answer
PERSON_TIMEOUT = 180            # seconds for a person to press a button


class ShareError(Exception):
    pass


def available():
    return vault_crypto.available()


# -- X25519 (RFC 7748), so a phone needs no extra library ---------------------
_P = 2 ** 255 - 19


def x25519(key, point):
    k = bytearray(key)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, "little")
    u = int.from_bytes(point, "little") & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, u, 1, 0
    for t in range(254, -1, -1):
        bit = (k >> t) & 1
        if swap ^ bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b = x2 + z2, x2 - z2
        aa, bb = a * a, b * b
        e = aa - bb
        da, cb = (x3 - z3) * a, (x3 + z3) * b
        x3 = (da + cb) ** 2 % _P
        z3 = u * (da - cb) ** 2 % _P
        x2 = aa * bb % _P
        z2 = e * (aa + 121665 * e) % _P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, "little")


def keypair():
    private = secrets.token_bytes(32)
    return private, x25519(private, (9).to_bytes(32, "little"))


# -- names and addresses ------------------------------------------------------
def device_name():
    if "ANDROID_ARGUMENT" in os.environ:
        try:
            from jnius import autoclass
            return clean_label(autoclass("android.os.Build").MODEL)
        except Exception:
            return "Phone"
    return clean_label(platform.node() or "Computer")


def clean_label(text):
    return "".join(c for c in str(text) if c.isprintable()).strip()[:40] or "Device"


def safe_name(name):
    """A plain file name, whatever the other side sent."""
    name = str(name).replace("\\", "/").split("/")[-1]
    name = "".join("_" if c in '<>:"|?*' else c for c in name if c.isprintable())
    name = name.strip(" .")
    while len(name.encode("utf-8")) > 180:
        stem, ext = os.path.splitext(name)
        name = stem[:-1] + ext[:20]
    return name or "file"


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return ""


def find(timeout=1.5, port=DISCOVERY_PORT, targets=None):
    """Who is waiting to receive. -> [{"name", "host", "port"}]"""
    if targets is None:
        targets = ["255.255.255.255"]
        ip = local_ip()
        if ip:
            targets.append(ip.rsplit(".", 1)[0] + ".255")
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            try:
                s.sendto(QUERY, (t, port))
            except OSError:
                pass
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            s.settimeout(left)
            try:
                data, addr = s.recvfrom(1024)
                m = json.loads(data.decode("utf-8"))
                if m.get("app") != APP:
                    continue
                entry = {"name": clean_label(m.get("name")), "host": addr[0],
                         "port": int(m["port"])}
            except socket.timeout:
                break
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            found[(entry["host"], entry["port"])] = entry
    finally:
        s.close()
    return sorted(found.values(), key=lambda e: e["name"].lower())


# -- the wire -----------------------------------------------------------------
class _Line:
    """Length-prefixed messages over a socket; sealed once keys are set."""

    def __init__(self, sock):
        self.sock = sock
        self.out_key = self.in_key = None
        self.out_count = self.in_count = 0

    def _read(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(min(65536, n - len(buf)))
            if not chunk:
                raise ShareError("The other device hung up.")
            buf += chunk
        return bytes(buf)

    def send(self, data):
        if self.out_key:
            data = vault_crypto.seal(self.out_key, self.out_count.to_bytes(12, "big"), data)
            self.out_count += 1
        self.sock.sendall(struct.pack(">I", len(data)) + data)

    def recv(self):
        n = struct.unpack(">I", self._read(4))[0]
        if n > MAX_FRAME:
            raise ShareError("The other device sent too much at once.")
        data = self._read(n)
        if self.in_key:
            try:
                data = vault_crypto.unseal(self.in_key, self.in_count.to_bytes(12, "big"), data)
            except vault_crypto.WrongKey:
                raise ShareError("The data was changed on the way.") from None
            self.in_count += 1
        return data

    def send_json(self, value):
        self.send(json.dumps(value).encode("utf-8"))

    def recv_json(self):
        try:
            value = json.loads(self.recv().decode("utf-8"))
        except ValueError:
            raise ShareError("The other device sent something unreadable.") from None
        if not isinstance(value, dict):
            raise ShareError("The other device sent something unreadable.")
        return value


def _agree(private, peer, transcript):
    """-> (key sender→receiver, key receiver→sender, code)"""
    shared = x25519(private, peer)
    if shared == bytes(32):
        raise ShareError("The other device sent a bad key.")

    def made(label):
        return hmac.new(shared, label + transcript, hashlib.sha256).digest()
    code = int.from_bytes(made(b"code")[:8], "big") % 1_000_000
    return made(b"s2r"), made(b"r2s"), f"{code:06d}"


def _hex(message, key, size=32):
    try:
        value = bytes.fromhex(message[key])
    except (KeyError, ValueError, TypeError):
        value = b""
    if len(value) != size:
        raise ShareError("The other device is not a Srboli, or is a different version.")
    return value


def _close(sock):
    for step in (lambda: sock.shutdown(socket.SHUT_RDWR), sock.close):
        try:
            step()
        except OSError:
            pass


def _why(error):
    if isinstance(error, ShareError):
        return str(error)
    if isinstance(error, socket.timeout):
        return "The other device did not answer in time."
    return f"Could not finish: {getattr(error, 'strerror', None) or error}"


class _Side:
    """One connection, run on its own thread. A person answers with answer()."""

    def __init__(self, tell):
        self.tell = tell                    # tell(event, value), from the thread
        self.sock = None
        self._said = threading.Event()
        self._yes = False

    def answer(self, yes):
        self._yes = bool(yes)
        self._said.set()

    def cancel(self):
        self.answer(False)
        if self.sock is not None:
            _close(self.sock)

    def _ask(self):
        return self._said.wait(PERSON_TIMEOUT) and self._yes


class Sender(_Side):
    """Events: "code" (then call answer), "waiting", "progress" (0-1), "done", "error"."""

    def __init__(self, host, port, paths=(), text="", tell=lambda *a: None, name=None):
        super().__init__(tell)
        self.host, self.port = host, port
        self.paths, self.text = list(paths), text
        self.name = name or device_name()

    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        return self

    def run(self):
        try:
            self._run()
        except Exception as e:                  # a thread must end with a word
            self.tell("error", _why(e))
        finally:
            if self.sock is not None:
                _close(self.sock)
            vault_crypto.leave()

    def _run(self):
        if not self.paths and not self.text:
            raise ShareError("Choose files or type some text first.")
        if len(self.paths) > MAX_FILES:
            raise ShareError(f"At most {MAX_FILES} files at once.")
        if len(self.text) > MAX_TEXT:
            raise ShareError("That text is too long: send it as a file.")
        files = [{"name": os.path.basename(p), "size": os.path.getsize(p)} for p in self.paths]
        self.sock = socket.create_connection((self.host, self.port), timeout=STEP_TIMEOUT)
        line = _Line(self.sock)
        private, public = keypair()
        nonce = secrets.token_bytes(32)
        commit = hashlib.sha256(public + nonce).digest()
        line.send_json({"app": APP, "v": 1, "commit": commit.hex(), "name": self.name})
        reply = line.recv_json()
        if reply.get("busy"):
            raise ShareError("That device is busy with another transfer.")
        peer, peer_nonce = _hex(reply, "key"), _hex(reply, "nonce")
        line.send_json({"key": public.hex(), "nonce": nonce.hex()})
        line.out_key, line.in_key, code = _agree(
            private, peer, commit + peer + peer_nonce + public + nonce)
        self.tell("code", code)
        if not self._ask():
            raise ShareError("Cancelled.")
        line.send_json({"files": files, "text": self.text})
        self.tell("waiting", "")
        self.sock.settimeout(PERSON_TIMEOUT + STEP_TIMEOUT)
        if not line.recv_json().get("accept"):
            raise ShareError("The other device said no.")
        self.sock.settimeout(STEP_TIMEOUT)
        total, sent = sum(f["size"] for f in files), 0
        for path, f in zip(self.paths, files):
            left = f["size"]
            with open(path, "rb") as source:
                while left:
                    chunk = source.read(min(CHUNK, left))
                    if not chunk:
                        raise ShareError(f"{f['name']} changed while it was being sent.")
                    line.send(chunk)
                    left -= len(chunk)
                    sent += len(chunk)
                    self.tell("progress", sent / total)
        if not line.recv_json().get("saved"):
            raise ShareError("The other device could not save it.")
        self.tell("done", len(files))


class _Incoming(_Side):
    """What one sender offers. Events: "offer" (call answer), "progress", "done", "error"."""

    def __init__(self, sock, folder, tell):
        super().__init__(tell)
        self.sock, self.folder = sock, folder

    def run(self):
        try:
            self._run()
        except Exception as e:
            self.tell("error", _why(e))
        finally:
            _close(self.sock)
            vault_crypto.leave()

    def _run(self):
        self.sock.settimeout(STEP_TIMEOUT)
        line = _Line(self.sock)
        hello = line.recv_json()
        if hello.get("app") != APP or hello.get("v") != 1:
            raise ShareError("Something else knocked, or a different version of Srboli.")
        commit = _hex(hello, "commit")
        private, public = keypair()
        nonce = secrets.token_bytes(32)
        line.send_json({"key": public.hex(), "nonce": nonce.hex()})
        reveal = line.recv_json()
        peer, peer_nonce = _hex(reveal, "key"), _hex(reveal, "nonce")
        if not hmac.compare_digest(hashlib.sha256(peer + peer_nonce).digest(), commit):
            raise ShareError("The other device changed its key: nothing was accepted.")
        line.in_key, line.out_key, code = _agree(
            private, peer, commit + public + nonce + peer + peer_nonce)
        name = clean_label(hello.get("name"))
        self.tell("hello", {"code": code, "name": name})
        self.sock.settimeout(PERSON_TIMEOUT + STEP_TIMEOUT)
        files, text = self._offer(line.recv_json())
        self.tell("offer", {"code": code, "name": name, "files": files, "text": len(text)})
        if not self._ask():
            line.send_json({"accept": False})
            raise ShareError("Refused.")
        total = sum(size for _n, size in files)
        os.makedirs(self.folder, exist_ok=True)
        if total >= shutil.disk_usage(self.folder).free:
            line.send_json({"accept": False})
            raise ShareError("There is not enough free space for this.")
        line.send_json({"accept": True})
        self.sock.settimeout(STEP_TIMEOUT)
        saved, got = [], 0
        for file_name, size in files:
            handle, part = tempfile.mkstemp(prefix=".srboli-", suffix=".part", dir=self.folder)
            try:
                with os.fdopen(handle, "wb") as out:
                    left = size
                    while left:
                        chunk = line.recv()
                        if not chunk or len(chunk) > left:
                            raise ShareError("The files did not match what was offered.")
                        out.write(chunk)
                        left -= len(chunk)
                        got += len(chunk)
                        self.tell("progress", got / total)
                path = safe_write.unique_path(self.folder, file_name)
                os.replace(part, path)
                saved.append(path)
            finally:
                if os.path.exists(part):
                    os.remove(part)
        line.send_json({"saved": True})
        self.tell("done", {"files": saved, "text": text})

    @staticmethod
    def _offer(message):
        try:
            files = [(safe_name(f["name"]), int(f["size"])) for f in message["files"]]
            text = str(message.get("text") or "")
        except (KeyError, TypeError, ValueError):
            raise ShareError("The other device sent something unreadable.") from None
        if (len(files) > MAX_FILES or len(text) > MAX_TEXT
                or any(size < 0 for _n, size in files) or not (files or text)):
            raise ShareError("The offer was too big or empty.")
        return files, text


class Receiver:
    """Waits for senders, one at a time. tell(event, value, incoming) from a thread."""

    def __init__(self, folder, tell, name=None, port=PORT, discovery=DISCOVERY_PORT,
                 host="0.0.0.0"):
        self.folder, self.tell = folder, tell
        self.name = name or device_name()
        self.current = None
        self.sock = self._listen(host, port)
        self.port = self.sock.getsockname()[1]
        self.udp = None
        try:
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            udp.bind((host, discovery))
            self.udp = udp
        except OSError:
            pass                    # not findable: the address still works
        self.discovery = self.udp.getsockname()[1] if self.udp else 0
        for job in (self._accept, self._answer):
            threading.Thread(target=job, daemon=True).start()

    @staticmethod
    def _listen(host, port):
        for number in ([port + i for i in range(PORT_TRIES)] if port else [0]):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, number))
                s.listen(4)
                return s
            except OSError:
                s.close()
        raise ShareError("No free port to receive on.")

    def _accept(self):
        while True:
            try:
                conn, _addr = self.sock.accept()
            except OSError:
                return
            if self.current is not None:
                try:
                    conn.settimeout(5)
                    line = _Line(conn)
                    line.recv()
                    line.send_json({"busy": True})
                except (OSError, ShareError):
                    pass
                _close(conn)
                continue
            incoming = _Incoming(conn, self.folder, None)
            incoming.tell = lambda event, value, i=incoming: self.tell(event, value, i)
            self.current = incoming
            threading.Thread(target=self._serve, args=(incoming,), daemon=True).start()

    def _serve(self, incoming):
        try:
            incoming.run()
        finally:
            self.current = None

    def _answer(self):
        while self.udp is not None:
            try:
                data, addr = self.udp.recvfrom(256)
                if data == QUERY:
                    self.udp.sendto(json.dumps(
                        {"app": APP, "name": self.name, "port": self.port}).encode(), addr)
            except OSError:
                return

    def stop(self):
        """No new senders. A transfer already running finishes."""
        _close(self.sock)
        udp, self.udp = self.udp, None
        if udp is not None:
            _close(udp)
