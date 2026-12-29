# core/stream_sound.py - a sound played while it is read, on a computer (pygame's music
# channel). Kivy's own loader decodes a whole file into memory first: 1.3 GB and a
# stuck window for an hour of MP3. Answers to the names of Kivy's Sound. No Kivy.
#
# A file is opened on a thread of its own. Two threads in pygame's music calls at once
# corrupt memory and kill the app, so they take turns. Closing a song never waits for that
# turn (the file being opened may be slow): the new file replaces the old one anyway.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import contextlib
import threading

from core import audio_length

_turn = threading.RLock()


@contextlib.contextmanager
def _if_free():
    """True while the music channel is ours; False when a file is being opened."""
    got = _turn.acquire(blocking=False)
    try:
        yield got
    finally:
        if got:
            _turn.release()


class StreamSound:
    owner = None            # there is one music channel: whose file is in it

    def __init__(self, path):
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self._error = pygame.error
        self._music = pygame.mixer.music
        self.path = path
        self._load()
        self.length = audio_length.length(path)
        self._at, self._on, self._loop, self._volume = 0.0, False, False, 1.0

    def _load(self):
        with _turn:
            self._music.load(self.path)
            StreamSound.owner = self

    def _mine(self):
        return StreamSound.owner is self

    def play(self):
        self._start(self._at)

    def _start(self, at):
        with _turn:
            self._play_from(at)

    def _play_from(self, at):
        if not self._mine():
            self._load()
        loops = -1 if self._loop else 0
        try:
            self._music.play(loops, start=at)
        except self._error:                     # this kind can't start in the middle
            self._music.play(loops)
            at = 0.0
        self._music.set_volume(self._volume)
        self._at, self._on = at, True

    def seek(self, position):
        if self._on:
            self._start(position)
        else:
            self._at = position

    def stop(self):
        with _if_free() as free:
            if free and self._on and self._mine():
                self._music.stop()
        self._at, self._on = 0.0, False

    def unload(self):
        self.stop()
        with _if_free() as free:
            if free and self._mine():           # never another song's file
                StreamSound.owner = None
                getattr(self._music, "unload", lambda: None)()

    def get_pos(self):
        if not self._on or not self._mine():
            return self._at
        position = self._at + max(0, self._music.get_pos()) / 1000.0
        return position % self.length if self._loop and self.length else position

    @property
    def state(self):
        return "play" if self._on and self._mine() and self._music.get_busy() else "stop"

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, value):
        self._volume = value
        with _if_free() as free:
            if free and self._mine():
                self._music.set_volume(value)

    @property
    def loop(self):
        return self._loop

    @loop.setter
    def loop(self, on):
        if bool(on) != self._loop:
            at = self.get_pos()
            self._loop = bool(on)
            if self._on:
                self._start(at)
