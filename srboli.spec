# srboli.spec
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
from importlib.metadata import PackageNotFoundError, distribution
from PyInstaller.utils.hooks import collect_data_files, collect_all
# Screens are loaded with importlib (main.try_import), so PyInstaller's import
# scan never sees them or the core.* modules only they use. List every module
# in screens/ and core/ as a hidden import so they (and their own imports)
# are compiled into the build. screens/ also stays as data: the overlay is
# started as a script from there, and the Knowledge Index starts from the json next to it.
def _modules(pkg):
    base = os.path.join(SPECPATH, pkg)
    return [pkg + '.' + f[:-3] for f in sorted(os.listdir(base))
            if f.endswith('.py') and f != '__init__.py'
            and '.sync-conflict-' not in f]

datas = [
    ('screens', 'screens'),
    ('app_data.py', '.'),
    ('feedback.json', '.'),
    ('presplash.png', '.'),
    ('loading.png', '.'),
    ('round.png', '.'),
    ('glass.png', '.'),
    ('logo.png', '.'),
    ('backrooms_data.json', '.'),
    ('backrooms_data.json', 'screens'),
    ('voice_samples', 'voice_samples'),
    ('core/words', 'core/words'),
]
datas += collect_data_files('kivy')
# the licence texts of what is bundled travel with the build
datas += [('THIRD_PARTY_NOTICES.md', '.'), ('license.txt', '.')]
for _name in ('kivy', 'pillow', 'filetype', 'pypdf', 'opencv-python', 'numpy', 'psutil',
              'pygame', 'send2trash', 'cryptography', 'vosk', 'certifi', 'sounddevice'):
    try:
        _dist = distribution(_name)
    except PackageNotFoundError:
        continue
    for _file in _dist.files or []:
        if _file.name.upper().startswith(('LICENSE', 'LICENCE', 'COPYING', 'NOTICE')):
            datas.append((str(_file.locate()), 'licenses/' + _name))
# Speech to text: vosk loads its own library, which PyInstaller cannot see
vosk_datas, vosk_binaries, vosk_hidden = collect_all('vosk')
datas += vosk_datas
hiddenimports = ['screens', 'core', 'feedback_kit'] + _modules('screens') + _modules('core') + _modules('feedback_kit') + [
    'kivy',
    'kivy.core.window',
    'kivy.core.text.markup',
    'PIL',
    'PIL.Image',
    'cv2',
    'psutil',
    'pygame',
    'pygame.mixer',
    'send2trash',
    'tkinter',
]
hiddenimports += vosk_hidden
hiddenimports += ['core.checks', 'core.checks.runner', 'core.checks.tools']
if os.name == 'nt' or os.uname().sysname == 'Darwin':
    hiddenimports += ['sounddevice']
# Global hotkeys (the Cover tool) are opt-in: keyboard-hook libraries inside a
# PyInstaller exe are a common antivirus false positive on Windows. Build with
# SROBOLI_HOTKEYS=1 and `pip install -r requirements-hotkeys.txt` to include them.
if os.environ.get('SROBOLI_HOTKEYS') == '1':
    hiddenimports += ['pynput', 'pynput.keyboard',
                      'pynput.keyboard._xorg', 'pynput.keyboard._win32']
a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=vosk_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pytest',
        'kivy.tests',
        # GPL: must never end up in a build (ci/check_licences.py fails if it does)
        'ffpyplayer',
        'readline',
        '_gdbm',
        'mutagen',
    ],
    noarchive=False,
)
# Linux: the C++ runtime must be the system's own. The graphics driver is the system's too,
# and on a newer distro it needs a newer libstdc++ than the one on the build machine; with
# ours loaded first the driver fails and the window never opens ("No matching FB config").
if sys.platform.startswith('linux'):
    a.binaries = [b for b in a.binaries
                  if os.path.basename(b[0]) not in ('libstdc++.so.6', 'libgcc_s.so.1')]
pyz = PYZ(
    a.pure,
    a.zipped_data
)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Srboli',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(SPECPATH, 'logo.ico') if os.name == 'nt' else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='Srboli',
)
