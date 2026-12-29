# tests/test_compress.py - the methods, and that the lossless ones lose nothing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import compress_core as c


def expand(short):
    """Undo "Repeats in a row" and "Repeated blocks"."""
    out = []
    for line in short.split("\n"):
        again = re.fullmatch(r'\[original lines (\d+)-(\d+) again, starting ".*"\]', line)
        above = re.fullmatch(r"\[the (\d+) lines above, (\d+) times in all\]", line)
        times = re.fullmatch(r"(.*)  ×(\d+)", line)
        if again:
            out += out[int(again[1]) - 1:int(again[2])]
        elif above:
            out += out[-int(above[1]):] * (int(above[2]) - 1)
        elif times:
            out += [times[1]] * int(times[2])
        else:
            out.append(line)
    return out


assert c.compress("a\na\na\nb\n\n\na", "row") == "a  ×3\nb\n\n\na"
assert c.compress("a\nb\na\n\n\nb\nc\na\n", "anywhere") == "a  ×3\nb  ×2\n\nc\n"

log = ("12:00:01 GET https://x.org/a.jar failed, code 429\n"
       "12:00:07 GET https://x.org/b.jar failed, code 429\n"
       "12:00:09 job 3f2a9c1b7e done\n"
       "12:00:12 job 99aa00bb11 done\n")
assert c.compress(log, "similar", 1.0) == (
    "12:00:01 GET https://x.org/a.jar failed, code 429  ×2 similar\n"
    "12:00:09 job 3f2a9c1b7e done  ×2 similar\n")
words = "Could not load the sound file today\nCould not load the image file today"
assert c.compress(words, "similar", 1.0) == words
assert c.compress(words, "similar", 0.8) == words.split("\n")[0] + "  ×2 similar"

trace = "Traceback:\n  in main\n  in load\nKeyError: 'x'"
assert c.compress("\n".join([trace] * 40), "blocks") == (
    trace + "\n[the 4 lines above, 40 times in all]")
later = f"{trace}\nretrying\n{trace}\ndone"
assert c.compress(later, "blocks") == (
    f'{trace}\nretrying\n[original lines 1-4 again, starting "Traceback:"]\ndone')

# nothing is ever lost, whatever the text looks like
rng = random.Random(7)
for case in range(1500):
    pool = ["a", "b", "c", "d", "", "  e"][:rng.randint(2, 6)]
    lines = [rng.choice(pool) for _ in range(rng.randint(0, 60))]
    if rng.random() < 0.5 and lines:            # plant repeated chunks
        chunk = lines[:rng.randint(1, len(lines))]
        lines += chunk * rng.randint(1, 4) + ["z"] + chunk
    text = "\n".join(lines)
    for method in ("row", "blocks"):
        short = c.compress(text, method)
        assert expand(short) == expand(text), (case, method, lines, short)

trace2 = "start 1\n  step 2\n  end 3"
assert c.compress(trace2 + "\n" + trace2.replace("1", "7"), "loose") == (
    trace2 + "\n[the 3 lines above, 2 times in all, numbers may differ]")
assert c.compress("job 1 ok\njob 2 ok\njob 3 ok", "numbers") == "job 1 ok  ×3 similar"

mixed = ("12:00:01 start\n12:00:02 fine\n12:00:03 WARNING disk low\n12:00:04 fine\n"
         "12:01:00 next\nTraceback (most recent call last):\n  File x\n    boom()\n"
         "KeyError: 'x'\nall good\n")
errs = "Traceback (most recent call last):\n  File x\n    boom()\nKeyError: 'x'\n"
assert c.compress(mixed, "errors") == errs, c.compress(mixed, "errors")
assert c.compress(mixed, "warnings") == "12:00:03 WARNING disk low\n" + errs
assert c.compress(mixed, "minute") == (
    "12:00:01 start\n[+ 3 more lines in 12:00]\n12:01:00 next\n" + errs +
    "[+ 1 more lines in 12:01]\n"), c.compress(mixed, "minute")
assert c.compress("no times\nhere", "minute") == "no times\nhere"
assert c.compress("all fine\nstill fine", "errors") == ""
assert [k for k, *_ in c.METHODS if not c.compress(mixed, k)] == []

messy = "\x1b[31merror\x1b[0m:    bad   thing   \n\n\n\n    indented\tcode  \n\n"
assert c.compress(messy, "tidy") == "error: bad thing\n\n    indented code\n"
assert c.compress("", "blocks") == "" and c.compress("\n\n", "anywhere") == ""
assert c.summary("a\n" * 100, "a  ×100\n").startswith("96% smaller: 100 lines to 1,")

# the screen (skipped without a display)
if os.environ.get("DISPLAY"):
    from kivy.clock import Clock
    from screens import compressor_screen as cs

    scr = cs.CompressorScreen()
    Clock.tick()

    def run(method):
        scr.method.text = method
        scr.compress()
        scr.thread.join(30)
        Clock.tick()

    big = "Warning, too much iteration done before the next frame.\n" * 2000
    scr.set_text(big)
    assert scr.source == big and len(scr.input.text) == cs.PREVIEW and scr.input.readonly
    run("Repeats in a row")
    assert scr.result.endswith("frame.  ×2000\n"), scr.result
    assert scr.output.cursor == (0, 0)
    assert scr.status.text.startswith("99% smaller"), scr.status.text

    with tempfile.TemporaryDirectory() as tmp:
        cs._home = lambda: tmp
        scr.save()
        saved = scr.status.text[len("Saved to "):]
        with open(saved, encoding="utf-8") as f:
            assert f.read() == scr.result
        scr.use_result()
        assert scr.text().endswith("×2000\n") and not scr.input.readonly
        assert scr.result == "" and scr.output.text == ""
        run("Repeats in a row")
        assert "Nothing to shorten" in scr.status.text

        path = os.path.join(tmp, "b.bin")
        with open(path, "wb") as f:
            f.write(b"\x00\x01")
        scr.load(path)
        assert "binary" in scr.status.text

    assert scr.alike.disabled
    scr.method.text = "Similar lines"
    assert not scr.alike.disabled and scr.alike_row.height > 0

    # clearing while it works: the late answer is dropped
    scr.set_text(big)
    scr.compress()
    scr.clear()
    scr.thread.join(30)
    Clock.tick()
    assert scr.result == "" and scr.output.text == "" and scr.text() == ""

print("compress: OK")
