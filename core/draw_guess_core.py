# core/draw_guess_core.py - Draw & Guess engine (Kivy-free): one player draws a secret
# word, the others guess it in chat. The HOST runs the game (Hub, pure logic) and a small
# TCP layer (Server / Client, newline-delimited JSON) connects players on the same network.
# The host's own player joins through the same loopback connection as everyone else.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import random
import socket
import threading
import time

PORT = 47123
PORT_TRIES = 8                  # if the port is taken (another game), try the next ones
DISCOVERY_PORT = 47122          # "who is hosting?" broadcasts
QUERY = b"SRBOLI_DRAW?"
ROUND_SECS = 75
BETWEEN_SECS = 5
ROUNDS_EACH = 2                 # every player draws this many times
MAX_PLAYERS = 8
MAX_LINE = 64 * 1024
MAX_POINTS = 200                # per stroke message
MAX_NAME = 16
MAX_GUESS = 60

WORDS = """apple banana house tree car bicycle sun moon star cloud rain snow fish bird cat dog
horse cow pig sheep duck frog snake spider bee butterfly flower mountain river beach island
bridge castle tower boat ship plane rocket train bus truck clock phone computer keyboard
guitar piano drum violin book pencil scissors key door window chair table bed lamp umbrella
hat shoe sock shirt glasses ring crown sword shield bottle cup fork spoon pizza burger
cake cookie ice-cream carrot potato tomato corn egg cheese bread candle balloon gift robot
ghost dragon pirate wizard snowman volcano tent campfire lighthouse windmill cactus
pyramid anchor ladder hammer saw magnet battery camera headphones bell flag kite""".split()


def pick_word(rng=None, used=()):
    rng = rng or random
    pool = [w for w in WORDS if w not in used] or WORDS
    return rng.choice(pool)


def norm(text):
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def is_correct(guess, word):
    return bool(norm(guess)) and norm(guess) == norm(word)


def mask(word, shown=()):
    """'_ _ _ _ _' for the guessers; letters at the `shown` positions are revealed."""
    out = []
    for i, ch in enumerate(word):
        out.append(ch if (i in shown or not ch.isalnum()) else "_")
    return " ".join(out)


def guess_points(elapsed, secs):
    """Faster guesses score more: 100 down to 30."""
    left = max(0.0, 1.0 - elapsed / float(secs))
    return int(30 + 70 * left)


def clean_name(text):
    n = " ".join(str(text or "").split())[:MAX_NAME]
    return n or "Player"


def clean_stroke(msg):
    """Validated stroke: points as floats in 0..1, a colour index and a width index."""
    pts = []
    for p in (msg.get("pts") or [])[:MAX_POINTS]:
        try:
            x, y = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError):
            continue
        if x == x and y == y:
            pts.append([min(1.0, max(0.0, x)), min(1.0, max(0.0, y))])
    if not pts:
        return None
    return {"t": "stroke", "pts": pts, "c": int(msg.get("c", 0)) % 8, "w": int(msg.get("w", 1)) % 4,
            "new": bool(msg.get("new"))}


# ── the game (host side) ──────────────────────────────────────────────────
ALL, OTHERS = "all", "others"


class Hub:
    """Pure game logic. handle()/tick()/leave() return [(target, message)] where target is a
    player id, ALL, or (OTHERS, id) meaning everyone except that player."""

    def __init__(self, rng=None, secs=ROUND_SECS, between=BETWEEN_SECS, rounds_each=ROUNDS_EACH):
        self.rng = rng or random.Random()
        self.secs, self.between, self.rounds_each = secs, between, rounds_each
        self.players = {}              # id -> {"name", "score"}
        self.order = []
        self.host = None
        self.phase = "lobby"           # lobby | drawing | between
        self.turn = 0
        self.total = 0
        self.word = ""
        self.drawer = None
        self.started = 0.0
        self.next_at = 0.0
        self.correct = set()
        self.used = []
        self.hint_shown = ()
        self.hinted = False

    # -- helpers
    def _roster(self):
        return {"t": "players", "host": self.host, "phase": self.phase,
                "list": [{"id": i, "name": self.players[i]["name"], "score": self.players[i]["score"]}
                         for i in self.order]}

    def _guessers(self):
        return [i for i in self.order if i != self.drawer]

    # -- joining / leaving
    def join(self, pid, name):
        if len(self.players) >= MAX_PLAYERS:
            return [(pid, {"t": "error", "text": "The room is full."})]
        if self.phase != "lobby":
            return [(pid, {"t": "error", "text": "A game is already running - join when it ends."})]
        self.players[pid] = {"name": clean_name(name), "score": 0}
        self.order.append(pid)
        if self.host is None:
            self.host = pid
        return [(pid, {"t": "welcome", "id": pid}), (ALL, self._roster())]

    def leave(self, pid, now):
        if pid not in self.players:
            return []
        out = []
        del self.players[pid]
        self.order.remove(pid)
        self.correct.discard(pid)
        if self.host == pid:
            self.host = self.order[0] if self.order else None
        if self.phase != "lobby" and len(self.order) < 2:
            return out + self._game_over(now, "Not enough players left.")
        if self.phase == "drawing" and pid == self.drawer:
            out += self.end_round(now, "The drawer left.")
        out.append((ALL, self._roster()))
        return out

    # -- the game
    def start(self, pid, now):
        if pid != self.host or self.phase != "lobby":
            return []
        if len(self.order) < 2:
            return [(pid, {"t": "error", "text": "You need at least 2 players."})]
        self.total = self.rounds_each * len(self.order)
        self.turn = 0
        self.used = []
        for p in self.players.values():
            p["score"] = 0
        return self._begin_round(now)

    def _begin_round(self, now):
        self.drawer = self.order[self.turn % len(self.order)]
        self.word = pick_word(self.rng, self.used)
        self.used.append(self.word)
        self.phase = "drawing"
        self.started = now
        self.correct = set()
        self.hint_shown, self.hinted = (), False
        base = {"t": "round", "drawer": self.drawer, "n": self.turn + 1, "of": self.total,
                "secs": self.secs, "len": len(self.word), "mask": mask(self.word)}
        return [(self.drawer, dict(base, word=self.word)),
                ((OTHERS, self.drawer), base), (ALL, self._roster())]

    def handle(self, pid, msg, now):
        if pid not in self.players or not isinstance(msg, dict):
            return []
        t = msg.get("t")
        if t == "start":
            return self.start(pid, now)
        if self.phase != "drawing":
            return []
        if t in ("stroke", "clear") and pid == self.drawer:
            if t == "clear":
                return [((OTHERS, pid), {"t": "clear"})]
            s = clean_stroke(msg)
            return [((OTHERS, pid), s)] if s else []
        if t == "guess" and pid != self.drawer and pid not in self.correct:
            text = str(msg.get("text", "")).strip()[:MAX_GUESS]
            if not text:
                return []
            if is_correct(text, self.word):
                pts = guess_points(now - self.started, self.secs)
                self.players[pid]["score"] += pts
                self.players[self.drawer]["score"] += 25
                self.correct.add(pid)
                out = [(ALL, {"t": "correct", "id": pid, "name": self.players[pid]["name"], "pts": pts}),
                       (ALL, self._roster())]
                if len(self.correct) >= len(self._guessers()):
                    out += self.end_round(now, "Everybody got it!")
                return out
            return [(ALL, {"t": "chat", "id": pid, "name": self.players[pid]["name"], "text": text})]
        return []

    def end_round(self, now, why=""):
        if self.phase != "drawing":
            return []
        self.phase = "between"
        self.next_at = now + self.between
        return [(ALL, {"t": "round_end", "word": self.word, "why": why}), (ALL, self._roster())]

    def _game_over(self, now, why=""):
        self.phase = "lobby"
        ranking = sorted(self.order, key=lambda i: -self.players[i]["score"])
        return [(ALL, {"t": "game_over", "why": why, "ranking": [
            {"id": i, "name": self.players[i]["name"], "score": self.players[i]["score"]}
            for i in ranking]}), (ALL, self._roster())]

    def tick(self, now):
        if self.phase == "drawing":
            if not self.hinted and now - self.started >= self.secs / 2.0 and len(self.word) > 3:
                self.hinted = True
                idx = list(range(len(self.word)))
                self.rng.shuffle(idx)
                self.hint_shown = tuple(idx[:max(1, len(self.word) // 3)])
                return [(ALL, {"t": "hint", "mask": mask(self.word, self.hint_shown)})]
            if now - self.started >= self.secs:
                return self.end_round(now, "Time is up.")
        elif self.phase == "between" and now >= self.next_at:
            self.turn += 1
            if self.turn >= self.total:
                return self._game_over(now, "")
            return self._begin_round(now)
        return []


# ── network: JSON lines over TCP ──────────────────────────────────────────
def encode(msg):
    return (json.dumps(msg, separators=(",", ":")) + "\n").encode("utf-8")


def decode(line):
    try:
        msg = json.loads(line.decode("utf-8") if isinstance(line, bytes) else line)
    except (ValueError, UnicodeDecodeError):
        return None
    return msg if isinstance(msg, dict) else None


def local_ip():
    """This computer's address on the network (for friends to type in), '' if unknown."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return ""


def _hang_up(sock):
    """shutdown + close: close() alone leaves a thread blocked in accept()/recv() and the
    port stays taken ("address already in use" on the next host)."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def find_games(timeout=1.5, port=DISCOVERY_PORT, targets=None):
    """Ask the network who is hosting. -> [{"name", "host", "port", "players", "open"}]"""
    if targets is None:
        targets = ["255.255.255.255", "127.0.0.1"]
        ip = local_ip()
        if ip:
            targets.insert(1, ip.rsplit(".", 1)[0] + ".255")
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
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            s.settimeout(left)
            try:
                data, addr = s.recvfrom(1024)
            except OSError:
                break
            m = decode(data)
            if not m or m.get("game") != "srboli-draw":
                continue
            try:
                entry = {"name": clean_name(m.get("name")), "host": addr[0], "port": int(m["port"]),
                         "players": int(m.get("players", 0)), "open": bool(m.get("open"))}
            except (KeyError, TypeError, ValueError):
                continue
            key = str(m.get("id"))
            # the same game can answer on several addresses: keep a network one
            if key not in found or found[key]["host"].startswith("127."):
                found[key] = entry
    finally:
        s.close()
    return sorted(found.values(), key=lambda e: e["name"].lower())


def _reader(sock):
    """Yield complete lines from a socket (bytes); stops on close or an oversized line."""
    buf = b""
    while True:
        try:
            chunk = sock.recv(4096)
        except OSError:
            return
        if not chunk:
            return
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            yield line
        if len(buf) > MAX_LINE:
            return


class Server:
    """Runs a Hub for everyone who connects. start() opens the port; close() stops it."""

    def __init__(self, hub=None, port=PORT, host="0.0.0.0", clock=time.monotonic):
        self.hub = hub or Hub()
        self.clock = clock
        self.lock = threading.Lock()
        self.conns = {}                 # pid -> socket
        self.next_id = 1
        self._stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen(MAX_PLAYERS)
        self.port = self.sock.getsockname()[1]

    @classmethod
    def open_any(cls, hub=None, first=PORT, tries=PORT_TRIES, **kw):
        """A server on the first free port from `first`."""
        for port in range(first, first + tries):
            try:
                return cls(hub, port=port, **kw)
            except OSError:
                continue
        return cls(hub, port=0, **kw)

    def announce(self, name, port=DISCOVERY_PORT):
        """Answer find_games() so friends don't have to type an address. False if it can't."""
        try:
            u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            u.bind(("", port))
        except OSError:
            return False
        u.settimeout(0.5)
        ident = f"{random.getrandbits(48):x}"

        def answer():
            while not self._stop.is_set():
                try:
                    data, addr = u.recvfrom(256)
                    if data == QUERY:
                        u.sendto(encode({"game": "srboli-draw", "id": ident, "name": clean_name(name),
                                         "port": self.port, "players": len(self.hub.players),
                                         "open": self.hub.phase == "lobby"}), addr)
                except socket.timeout:
                    continue
                except OSError:
                    break
            u.close()
        threading.Thread(target=answer, daemon=True).start()
        return True

    def start(self):
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._ticker, daemon=True).start()
        return self

    def close(self):
        self._stop.set()
        for s in [self.sock] + list(self.conns.values()):
            _hang_up(s)

    def _send(self, events):
        for target, msg in events:
            if msg is None:
                continue
            if isinstance(target, tuple):
                ids = [i for i in self.conns if i != target[1]]
            elif target == ALL:
                ids = list(self.conns)
            else:
                ids = [target] if target in self.conns else []
            data = encode(msg)
            for i in ids:
                try:
                    self.conns[i].sendall(data)
                except OSError:
                    pass

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _addr = self.sock.accept()
            except OSError:
                return
            conn.settimeout(None)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        pid = None
        try:
            for line in _reader(conn):
                msg = decode(line)
                if msg is None:
                    continue
                with self.lock:
                    if pid is None:
                        if msg.get("t") != "join":
                            continue
                        pid = self.next_id
                        self.next_id += 1
                        self.conns[pid] = conn
                        events = self.hub.join(pid, msg.get("name"))
                        if pid not in self.hub.players:
                            self._send(events)
                            del self.conns[pid]
                            pid = None
                            return
                    else:
                        events = self.hub.handle(pid, msg, self.clock())
                    self._send(events)
        finally:
            with self.lock:
                if pid is not None:
                    self.conns.pop(pid, None)
                    self._send(self.hub.leave(pid, self.clock()))
            try:
                conn.close()
            except OSError:
                pass

    def _ticker(self):
        while not self._stop.wait(0.5):
            with self.lock:
                self._send(self.hub.tick(self.clock()))


class Client:
    """A player's connection. on_msg(dict) is called from a background thread."""

    def __init__(self, on_msg, on_close=None):
        self.on_msg, self.on_close = on_msg, on_close
        self.sock = None

    def connect(self, host, port, name, timeout=5.0):
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        self.sock.settimeout(None)
        threading.Thread(target=self._read, daemon=True).start()
        self.send({"t": "join", "name": name})

    def send(self, msg):
        if self.sock:
            try:
                self.sock.sendall(encode(msg))
            except OSError:
                pass

    def _read(self):
        for line in _reader(self.sock):
            msg = decode(line)
            if msg:
                self.on_msg(msg)
        if self.on_close:
            self.on_close()

    def close(self):
        if self.sock:
            _hang_up(self.sock)
            self.sock = None
