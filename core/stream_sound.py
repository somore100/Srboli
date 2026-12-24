# core/stream_sound.py - a sound played while it is read, on a computer (pygame's music
# channel). Kivy's own loader decodes a whole file into memory first: 1.3 GB and a
# stuck window for an hour of MP3. Answers to the names of Kivy's Sound. No Kivy.
from core import audio_length


class StreamSound:
    def __init__(self, path):
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self._error = pygame.error
        self._music = pygame.mixer.music
        self._music.load(path)
        self.length = audio_length.length(path)
        self._at, self._on, self._loop, self._volume = 0.0, False, False, 1.0

    def play(self):
        self._start(self._at)

    def _start(self, at):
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
        if self._on:
            self._music.stop()
        self._at, self._on = 0.0, False

    def unload(self):
        self.stop()
        getattr(self._music, "unload", lambda: None)()

    def get_pos(self):
        if not self._on:
            return self._at
        position = self._at + max(0, self._music.get_pos()) / 1000.0
        return position % self.length if self._loop and self.length else position

    @property
    def state(self):
        return "play" if self._on and self._music.get_busy() else "stop"

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, value):
        self._volume = value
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
