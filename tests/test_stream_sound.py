# Long sounds are read as they play, their length comes from the header, and one small
# player at a time. (kivy, a display; ffmpeg makes the test files; no sound card needed)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ffmpeg = shutil.which("ffmpeg")
try:
    import pygame                                             # noqa: F401
except ImportError:
    pygame = None
if not ffmpeg or pygame is None:
    print("stream sound SKIPPED (needs ffmpeg and pygame)")
    sys.exit(0)

from core import audio_length                                 # noqa: E402

folder = tempfile.mkdtemp()


def made(name, *options):
    path = os.path.join(folder, name)
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=6",
                    *options, path], check=True)
    return path


files = [made("cbr.mp3", "-b:a", "128k"), made("vbr.mp3", "-q:a", "6", "-ar", "22050"),
         made("a.wav"), made("a.flac"), made("a.ogg", "-c:a", "libvorbis"),
         made("a.opus", "-c:a", "libopus")]
for path in files:
    seconds = audio_length.from_header(path)
    assert abs(seconds - 6) < 0.4, (os.path.basename(path), seconds)
assert audio_length.from_header(made("a.m4a")) == 0.0          # said unknown, not guessed

from core.stream_sound import StreamSound                     # noqa: E402

sound = StreamSound(files[0])
assert abs(sound.length - 6) < 0.4 and sound.state == "stop"
sound.play()
time.sleep(0.4)
assert sound.state == "play" and 0.1 < sound.get_pos() < 2, (sound.state, sound.get_pos())
sound.seek(3.0)
time.sleep(0.3)
assert 3.0 <= sound.get_pos() < 4.5, sound.get_pos()
sound.volume, sound.loop = 0.5, True
assert sound.state == "play" and sound.loop
sound.stop()
assert sound.state == "stop" and sound.get_pos() == 0
sound.unload()

if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
    from kivy.base import EventLoop
    from core import mini_player, theme
    import app_data
    app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
    theme.install()
    EventLoop.ensure_window()
    from kivy.clock import Clock

    def opened(player):
        end = time.time() + 20
        while player.loading and time.time() < end:
            Clock.tick()
            time.sleep(0.01)
        assert not player.loading
        return player

    first = opened(mini_player.MiniPlayer(files[0], "one", on_open_in_app=lambda: None))
    assert type(first.sound).__name__ == "StreamSound"
    first.show()
    second = mini_player.MiniPlayer(files[2], "two", on_open_in_app=lambda: None)
    second.show()
    assert mini_player.MiniPlayer.current is second and first.sound is None
    mini_player.close_open()
    assert mini_player.MiniPlayer.current is None

    # a second streamed song while one plays: closing the first keeps the second
    one = mini_player.MiniPlayer(files[0], "one", on_open_in_app=lambda: None)
    one.show()
    opened(one)
    two = mini_player.MiniPlayer(files[1], "two", on_open_in_app=lambda: None)
    opened(two)
    two.show()
    assert one.sound is None and two.sound.state == "play", two.sound.state
    two.close()

    # a sound system that does not answer: the window carries on meanwhile
    import threading
    stuck = threading.Event()
    real = mini_player.streamed
    mini_player.streamed = lambda path: stuck.wait(30) and None
    try:
        began = time.time()
        slow = mini_player.MiniPlayer(files[0], "slow", on_open_in_app=lambda: None)
        slow.show()
        assert time.time() - began < 3 and slow.loading and slow.time.text == "Opening..."
        slow.close()                            # and it can be closed
        stuck.set()
        for _ in range(20):
            Clock.tick()
            time.sleep(0.01)
        assert slow.sound is None
    finally:
        mini_player.streamed = real
        stuck.set()
print("stream sound: OK")
