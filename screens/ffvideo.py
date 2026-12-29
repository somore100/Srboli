# screens/ffvideo.py - a video in a widget, drawn from core/video_stream.py. It answers to
# the same names as Kivy's Video (state, position, duration, eos, seek, unload).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import time

from kivy.clock import Clock
from kivy.graphics.texture import Texture
from kivy.properties import BooleanProperty, NumericProperty, OptionProperty
from kivy.uix.image import Image

from core import video_stream as vs


class Video(Image):
    state = OptionProperty("stop", options=("play", "pause", "stop"))
    position = NumericProperty(0.0)
    duration = NumericProperty(0.0)
    eos = BooleanProperty(False)

    def __init__(self, source_path, state="stop", speed=1.0, max_fps=vs.MAX_FPS,
                 quality="720p", **kw):
        super().__init__(**kw)
        self.path = source_path
        self.media = vs.probe(source_path)               # VideoError when it can't be played
        self.duration = self.media["duration"]
        self.speed, self.max_fps, self.quality = speed, max_fps, quality
        self._setup()
        self.live_fps = 0                   # pictures actually drawn in the last second
        self.behind = False                 # the computer is not keeping up
        self.frame = 0                      # number of the picture on screen
        self._marks = []                    # when each drawn picture was drawn
        self._stepper, self._step_next, self._wanted = None, 0, None
        self._stream = None
        self._still = None                  # one frame, to show where a paused seek landed
        self._clock = None                  # when the first frame was shown
        self._shown = 0
        self._tick = Clock.schedule_interval(self._draw, 1 / 60)
        self.bind(state=self._on_state)
        self.state = state

    def _setup(self):
        """The frame size, rate and picture buffer for the current choices."""
        self.info = vs.sized(self.media, self.quality)
        self.info["fps"] = vs.shown_rate(self.media["source_fps"], self.speed, self.max_fps)
        width, height = self.info["width"], self.info["height"]
        if self.texture is None or tuple(self.texture.size) != (width, height):
            texture = Texture.create(size=(width, height), colorfmt="rgb")
            texture.flip_vertical()
            texture.blit_buffer(bytes(width * height * 3), colorfmt="rgb", bufferfmt="ubyte")
            self.texture = texture

    def choose(self, speed=None, max_fps=None, quality=None):
        """Change speed, frame limit or sharpness, carrying on from the same place."""
        self.speed = speed or self.speed
        self.max_fps = max_fps or self.max_fps
        self.quality = quality or self.quality
        self._halt()
        self._setup()
        self.behind = False
        if self.state == "play":
            self._stream = vs.Stream(self.path, self.info, self.position, speed=self.speed)
        else:
            self._still = vs.Stream(self.path, self.info, self.position, count=1)

    def step(self, by):
        """One picture forward (1) or back (-1), pausing first. Uses the file's own rate."""
        if self.state == "play":
            self.state = "pause"
        rate = self.media["source_fps"]
        target = max(0, (self._wanted if self._wanted is not None else self.frame) + by)
        if self.duration:
            target = min(target, max(0, int(round(self.duration * rate)) - 1))
        if self._still is not None:
            self._still.close()
            self._still = None
        if not (by == 1 and self._stepper is not None and self._step_next == target):
            self._close_stepper()
            # a quarter frame early, so rounding cannot skip the one wanted
            start = max(0.0, (target - 0.25) / rate)
            self._stepper = vs.Stream(self.path, dict(self.info, fps=rate), start)
        self._wanted, self._step_next = target, target + 1
        self.eos = False

    def _close_stepper(self):
        if self._stepper is not None:
            self._stepper.close()
        self._stepper, self._wanted = None, None

    def _on_state(self, widget, state):
        self._halt()
        if state == "play":
            if self.eos or (self.duration and self.position >= self.duration - 0.1):
                self.position = 0.0
            self.eos = False
            self._stream = vs.Stream(self.path, self.info, self.position, speed=self.speed)
        elif state == "stop" and not self.eos:
            self.position = 0.0

    def _halt(self):
        for stream in (self._stream, self._still):
            if stream is not None:
                stream.close()
        self._stream = self._still = self._clock = None
        self._shown = 0
        self._marks, self.live_fps = [], 0
        self._close_stepper()

    def seek(self, share):
        """share: 0..1 of the whole."""
        if not self.duration:
            return
        self._halt()
        self.eos = False
        self.position = max(0.0, min(1.0, share)) * self.duration
        self.frame = int(round(self.position * self.media["source_fps"]))
        if self.state == "play":
            self._stream = vs.Stream(self.path, self.info, self.position, speed=self.speed)
        else:
            self._still = vs.Stream(self.path, self.info, self.position, count=1)

    def _blit(self, frame):
        self.texture.blit_buffer(frame, colorfmt="rgb", bufferfmt="ubyte")
        self.canvas.ask_update()

    def _draw(self, dt):
        if self._wanted is not None:                     # frame by frame
            if not self._stepper.frames.empty():
                frame = self._stepper.frames.get()
                if frame is None:                        # past the last one
                    self._close_stepper()
                    return
                self._blit(frame)
                self.frame, self._wanted = self._wanted, None
                self.position = self.frame / self.media["source_fps"]
            return
        if self._still is not None:
            if not self._still.frames.empty():
                frame = self._still.frames.get()
                if frame is not None:
                    self._blit(frame)
                self._still.close()
                self._still = None
            return
        stream = self._stream
        if stream is None or stream.frames.empty() and self._clock is None:
            return
        now = time.monotonic()
        if self._clock is None:
            self._clock = now
            stream.play_sound()
        rate = self.info["fps"]
        due = int((now - self._clock) * rate) + 1
        frame, ended = None, False
        while self._shown < due and not stream.frames.empty():    # late frames are skipped
            got = stream.frames.get()
            if got is None:
                ended = True
                break
            frame, self._shown = got, self._shown + 1
        if frame is not None:
            self._blit(frame)
            self._marks.append(now)
        self._marks = [t for t in self._marks if now - t <= 1.0]
        if now - self._clock >= 2.0:            # the first moments are always slow
            self.live_fps = len(self._marks)
            self.behind = due - self._shown > max(3, rate)
        at = stream.start + min(now - self._clock, self._shown / rate) * self.speed
        self.position = min(at, self.duration) if self.duration else at
        self.frame = int(round(self.position * self.media["source_fps"]))
        if ended:
            if self.duration:
                self.position = self.duration
            self.eos = True
            self.state = "stop"

    def unload(self):
        self._tick.cancel()
        self._halt()
