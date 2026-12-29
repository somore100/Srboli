# tests/test_draw_guess_core.py - Draw & Guess: game rules (Hub) and a real two-player
# loopback over TCP. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, time, random, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import draw_guess_core as g

def to(events, who):
    out = []
    for target, msg in events:
        if target == g.ALL or target == who or (isinstance(target, tuple) and target[1] != who):
            out.append(msg)
    return out

assert g.mask("cat") == "_ _ _" and g.mask("cat", (1,)) == "_ a _" and g.mask("ice-cream", (0,)).startswith("i _ _ -")
assert g.is_correct(" Ice Cream!", "ice-cream") and not g.is_correct("", "x") and not g.is_correct("dog", "cat")
assert g.guess_points(0, 60) == 100 and g.guess_points(60, 60) == 30 and g.guess_points(999, 60) == 30
assert g.clean_name("  a   b  " + "x" * 40) == "a b " + "x" * 12 and g.clean_name("") == "Player"
assert g.clean_stroke({"pts": [[2, -1], ["x", 1], [0.5, 0.5]], "c": 9}) == \
    {"t": "stroke", "pts": [[1.0, 0.0], [0.5, 0.5]], "c": 1, "w": 1, "new": False}
assert g.clean_stroke({"pts": []}) is None and g.clean_stroke({"pts": "zzz"}) is None
assert g.decode(b"nope") is None and g.decode(b"[1]") is None and g.decode(g.encode({"a": 1})) == {"a": 1}

h = g.Hub(random.Random(1), secs=60, between=2, rounds_each=1)
ev = h.join(1, "Ann"); assert h.host == 1 and to(ev, 1)[0]["t"] == "welcome"
assert h.start(1, 0)[0][1]["t"] == "error"                      # one player
h.join(2, "Bob"); h.join(3, "Cy")
assert h.start(2, 0) == []                                      # only the host starts
ev = h.start(1, 100.0)
drawer = h.drawer; assert drawer == 1 and h.phase == "drawing"
dm = [m for m in to(ev, 1) if m["t"] == "round"][0]
gm = [m for m in to(ev, 2) if m["t"] == "round"][0]
assert dm["word"] == h.word and "word" not in gm and gm["mask"].count("_") == len(h.word)
assert h.handle(2, {"t": "stroke", "pts": [[0, 0]]}, 101) == []                       # guessers can't draw
ev = h.handle(1, {"t": "stroke", "pts": [[0.1, 0.1], [0.2, 0.2]], "c": 1}, 101)
assert ev[0][0] == (g.OTHERS, 1) and len(ev[0][1]["pts"]) == 2
assert h.handle(1, {"t": "guess", "text": h.word}, 101) == []                         # drawer can't guess
ev = h.handle(2, {"t": "guess", "text": "zzzz"}, 102); assert ev[0][1]["t"] == "chat"
ev = h.handle(2, {"t": "guess", "text": h.word.upper()}, 110.0)
assert [m for m in to(ev, 3) if m["t"] == "correct"][0]["pts"] == guess_pts if (guess_pts := g.guess_points(10, 60)) else 0
assert h.players[2]["score"] == guess_pts and h.players[1]["score"] == 25
assert h.handle(2, {"t": "guess", "text": h.word}, 111) == []                         # only once
ev = h.handle(3, {"t": "guess", "text": h.word}, 112)
assert any(m["t"] == "round_end" and m["word"] == h.word for _t, m in ev) and h.phase == "between"
assert h.tick(113) == [] and h.phase == "between"
ev = h.tick(115); assert h.phase == "drawing" and h.drawer == 2 and h.turn == 1
word2 = h.word
assert h.tick(115 + 31)[0][1]["t"] == "hint"                                          # half time
assert h.tick(115 + 31) == []                                                        # one hint only
ev = h.tick(115 + 61); assert any(m["t"] == "round_end" for _t, m in ev)
h.tick(115 + 70)                                                                      # round 3
h.tick(115 + 70 + 31); ev = h.tick(115 + 70 + 61); ev += h.tick(115 + 70 + 61 + 3)
over = [m for _t, m in ev if m["t"] == "game_over"]
assert over and over[0]["ranking"][0]["score"] >= over[0]["ranking"][-1]["score"] and h.phase == "lobby"
assert h.join(9, "Late") and h.start(1, 0)[0][1]["t"] != "error"                      # play again works
h.leave(3, 1); h.leave(2, 1); h.leave(9, 1)
assert h.phase == "lobby" and h.order == [1]                                          # not enough players -> lobby
full = g.Hub()
for i in range(g.MAX_PLAYERS): full.join(i + 1, "p")
assert full.join(99, "x")[0][1]["t"] == "error"

# ---- real sockets: host + 2 clients on loopback
srv = g.Server(g.Hub(random.Random(2), secs=30, between=1, rounds_each=1), port=0, host="127.0.0.1").start()
inbox = {1: [], 2: []}
cl = {}
for k in (1, 2):
    c = g.Client(inbox[k].append); c.connect("127.0.0.1", srv.port, f"P{k}"); cl[k] = c
def wait(cond, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if cond(): return True
        time.sleep(0.02)
    return False
assert wait(lambda: any(m["t"] == "players" and len(m["list"]) == 2 for m in inbox[2]))
cl[2].send({"t": "start"}); time.sleep(0.2)
assert srv.hub.phase == "lobby"                                   # only the host (first joiner) can start
cl[1].send({"t": "start"})
assert wait(lambda: any(m["t"] == "round" for m in inbox[1]) and any(m["t"] == "round" for m in inbox[2]))
r1 = [m for m in inbox[1] if m["t"] == "round"][0]; r2 = [m for m in inbox[2] if m["t"] == "round"][0]
assert r1["drawer"] == 1 and "word" in r1 and "word" not in r2
cl[1].send({"t": "stroke", "pts": [[0.1, 0.2], [0.3, 0.4]]})
assert wait(lambda: any(m["t"] == "stroke" for m in inbox[2])) and not any(m["t"] == "stroke" for m in inbox[1])
cl[2].send({"t": "guess", "text": r1["word"]})
assert wait(lambda: any(m["t"] == "round_end" and m["word"] == r1["word"] for m in inbox[2]))
cl[2].close()
assert wait(lambda: len(srv.hub.players) == 1)                    # leaving is noticed
cl[1].close(); srv.close()
# ---- leaving a hosted game frees the port (it used to stay "already in use")
a = g.Server(port=0, host="127.0.0.1").start(); port = a.port; time.sleep(0.2); a.close(); time.sleep(0.2)
b = g.Server(port=port, host="127.0.0.1").start()
c2 = g.Server.open_any(first=port, host="127.0.0.1").start()       # port busy -> the next one
assert c2.port != port
c2.close()
# ---- finding a game without typing an address
probe = __import__("socket").socket(__import__("socket").AF_INET, __import__("socket").SOCK_DGRAM)
probe.bind(("", 0)); dport = probe.getsockname()[1]; probe.close()
assert g.find_games(0.3, dport, ["127.0.0.1"]) == []
assert b.announce("Ann", dport)
found = g.find_games(1.0, dport, ["127.0.0.1"])
assert found == [{"name": "Ann", "host": "127.0.0.1", "port": port, "players": 0, "open": True}], found
b.close()
print("draw guess core OK")
