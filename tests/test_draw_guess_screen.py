# tests/test_draw_guess_screen.py - Draw & Guess screen: hosts a game and plays a round
# against a second (raw) client over loopback.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock
from core import draw_guess_core as core
from screens import draw_guess_screen as ds

def wait(cond, secs=6):
    end = time.time() + secs
    while time.time() < end:
        Clock.tick()
        if cond():
            return True
        time.sleep(0.02)
    return False

s = ds.DrawGuessScreen(name="draw_guess")
assert s.connect_box.parent is s.body                       # starts on the connect panel
s.join_game(); assert "address" in s.status.text            # no address typed
s.name_in.text = "Host"; s.host_game()
assert wait(lambda: s.my_id is not None and s.server), "host never joined itself"
assert s.connect_box.parent is None and s.start_btn.parent is s.body and s.start_btn.disabled
got = []
guest = core.Client(got.append); guest.connect("127.0.0.1", s.server.port, "Guest")
assert wait(lambda: len(s.players) == 2) and not s.start_btn.disabled
s.start_btn.dispatch("on_release")
assert wait(lambda: s.phase == "drawing"), s.status.text
assert any(m["t"] == "round" for m in got)
assert s.drawer == s.my_id                                  # the host draws first
assert s.board.enabled and s.guess_row.disabled and s.secret in s.word_lbl.text
s.board.on_stroke([[0.1, 0.1], [0.4, 0.4]], 2, 1, True)
assert wait(lambda: any(m["t"] == "stroke" for m in got))
guest.send({"t": "guess", "text": s.secret})
assert wait(lambda: s.phase == "between"), s.status.text
assert "The word was" in s.word_lbl.text and "guessed it" in "".join(c.text for c in s.chat.children)
# round 2: the guest draws, the screen guesses
with s.server.lock:
    s.server.hub.next_at = 0
assert wait(lambda: s.phase == "drawing" and s.drawer != s.my_id), s.status.text
assert not s.board.enabled and not s.guess_row.disabled and "_" in s.word_lbl.text
assert wait(lambda: any(m["t"] == "round" and "word" in m for m in got[1:] if m.get("n") == 2))
word = [m for m in got if m["t"] == "round" and "word" in m][-1]["word"]
guest.send({"t": "stroke", "pts": [[0.2, 0.2], [0.6, 0.6]], "c": 1, "w": 1, "new": True})
assert wait(lambda: len(s.board.strokes) == 1)
guest.send({"t": "stroke", "pts": [[0.7, 0.7]], "new": False})
assert wait(lambda: len(s.board.strokes[0][2]) == 3)        # continued the same line
s.guess_in.text = "wrongword"; s.send_guess()
assert wait(lambda: len(s.chat.children) == 1) and s.guess_in.text == ""
s.guess_in.text = word; s.send_guess()
assert wait(lambda: s.phase == "between")
s.board.clear(); assert s.board.strokes == []
guest.close()
s.on_leave()
s.host_game()                                               # hosting again works straight away
assert s.server, s.status.text
assert wait(lambda: s.my_id is not None) and "Find games nearby" in s.status.text
s.disconnect()
s._found([{"name": "Ann", "host": "127.0.0.1", "port": 1, "players": 2, "open": True},
          {"name": "Bo", "host": "127.0.0.1", "port": 2, "players": 3, "open": False}])
btns = list(reversed(s.found_box.children))
assert "Ann" in btns[0].text and not btns[0].disabled and btns[1].disabled
s._found([]); assert "No games found" in s.found_box.children[0].text
srv = core.Server(port=0, host="127.0.0.1").start()
s.join_found({"host": "127.0.0.1", "port": srv.port})
assert wait(lambda: s.my_id is not None), s.status.text
srv.close()
assert wait(lambda: s.client is None) and "Disconnected" in s.status.text
assert s.server is None and s.client is None and s.connect_box.parent is s.body
print("draw guess screen OK")
