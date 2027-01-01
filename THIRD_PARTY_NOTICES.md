# Third-party notices

Srboli's own licence is in [license.txt](license.txt). The builds also contain other
people's work, which stays under its own licence. The full licence texts of the bundled
Python packages are in the `licenses` folder of a computer build.

| Component | Licence | Used in |
|---|---|---|
| [Python](https://www.python.org/) | PSF License | all |
| [Kivy](https://kivy.org/) | MIT | all |
| [Moby Words II](https://en.wikipedia.org/wiki/Moby_Project) by Grady Ward (the word games' dictionary) | Public domain | all |
| [SDL2](https://libsdl.org/) and its image, mixer and font libraries | zlib (their codecs: various permissive and LGPL) | all |
| [Pillow](https://python-pillow.org/) | MIT-CMU | all |
| [pypdf](https://github.com/py-pdf/pypdf) | BSD-3-Clause | all |
| [filetype](https://github.com/h2non/filetype.py) | MIT | all |
| [certifi](https://github.com/certifi/python-certifi) | MPL-2.0 | all |
| [pygame](https://www.pygame.org/) | LGPL-2.1 | computer |
| [OpenCV](https://opencv.org/) (opencv-python, with its LGPL FFmpeg) | Apache-2.0; LGPL-2.1 | computer |
| [NumPy](https://numpy.org/) | BSD-3-Clause | computer |
| [psutil](https://github.com/giampaolo/psutil) | BSD-3-Clause | computer |
| [Send2Trash](https://github.com/arsenetar/send2trash) | BSD-3-Clause | computer |
| [cryptography](https://github.com/pyca/cryptography) | Apache-2.0 or BSD-3-Clause | computer |
| [Vosk](https://alphacephei.com/vosk/) | Apache-2.0 | computer |
| [sounddevice](https://python-sounddevice.readthedocs.io/) (PortAudio) | MIT | Windows, macOS |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense | Android |
| [libwebp](https://chromium.googlesource.com/webm/libwebp) | BSD-3-Clause | Android |
| [ZXing](https://github.com/zxing/zxing) | Apache-2.0 | Android |
| [AndroidSVG](https://github.com/BigBadaboom/androidsvg) | Apache-2.0 | Android |
| [resvg-py](https://github.com/baseplate-admin/resvg-py), with [resvg](https://github.com/linebender/resvg) inside | MIT; resvg: Apache-2.0 or MIT | Linux, Windows, macOS |
| [ML Kit text recognition](https://developers.google.com/ml-kit) | Google's ML Kit terms | Android |

The LGPL libraries are separate files that can be replaced with your own build of them.

## Programs Srboli can download for you

These are not part of Srboli. They are fetched from their publishers only when you ask (or
have switched automatic downloads on), and run as separate programs: ffmpeg (GPL or LGPL,
depending on the build), yt-dlp (Unlicense), sherpa-onnx with Kokoro voices (Apache-2.0,
with espeak-ng data under GPL-3.0), Vosk speech models, Real-ESRGAN.
