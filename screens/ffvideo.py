# screens/ffvideo.py - a video in a widget, drawn from core/video_stream.py. It answers to
# the same names as Kivy's Video (state, position, duration, eos, seek, unload).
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

    def __init__(self, source_path, state="stop", **kw):
        super().__init__(**kw)
        self.path = source_path
        self.info = vs.probe(source_path)                 # VideoError when it can't be played
        self.duration = self.info["duration"]
        width, height = self.info["width"], self.info["height"]
        texture = Texture.create(size=(width, height), colorfmt="rgb")
        texture.flip_vertical()
        texture.blit_buffer(bytes(width * height * 3), colorfmt="rgb", bufferfmt="ubyte")
        self.texture = texture
        self._stream = None
        self._still = None                  # one frame, to show where a paused seek landed
        self._clock = None                  # when the first frame was shown
        self._shown = 0
        self._tick = Clock.schedule_interval(self._draw, 1 / 60)
        self.bind(state=self._on_state)
        self.state = state

    def _on_state(self, widget, state):
        self._halt()
        if state == "play":
            if self.eos or (self.duration and self.position >= self.duration - 0.1):
                self.position = 0.0
            self.eos = False
            self._stream = vs.Stream(self.path, self.info, self.position)
        elif state == "stop" and not self.eos:
            self.position = 0.0

    def _halt(self):
        for stream in (self._stream, self._still):
            if stream is not None:
                stream.close()
        self._stream = self._still = self._clock = None
        self._shown = 0

    def seek(self, share):
        """share: 0..1 of the whole."""
        if not self.duration:
            return
        self._halt()
        self.eos = False
        self.position = max(0.0, min(1.0, share)) * self.duration
        if self.state == "play":
            self._stream = vs.Stream(self.path, self.info, self.position)
        else:
            self._still = vs.Stream(self.path, self.info, self.position, count=1)

    def _blit(self, frame):
        self.texture.blit_buffer(frame, colorfmt="rgb", bufferfmt="ubyte")
        self.canvas.ask_update()

    def _draw(self, dt):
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
        due = int((now - self._clock) * self.info["fps"]) + 1
        frame, ended = None, False
        while self._shown < due and not stream.frames.empty():    # late frames are skipped
            got = stream.frames.get()
            if got is None:
                ended = True
                break
            frame, self._shown = got, self._shown + 1
        if frame is not None:
            self._blit(frame)
        at = stream.start + min(now - self._clock, self._shown / self.info["fps"])
        self.position = min(at, self.duration) if self.duration else at
        if ended:
            if self.duration:
                self.position = self.duration
            self.eos = True
            self.state = "stop"

    def unload(self):
        self._tick.cancel()
        self._halt()
