[app]

title = Srboli
package.name = srboli
package.domain = org.somore100

source.dir = .
source.include_exts = py,png,jpg,jpeg,json,ttf,txt,wav

# srboli_data/ is the developer's own runtime data (settings, rules, reminders,
# autosaves, caches, daemon authkey). It must never ship inside the APK: it
# would overwrite a user's defaults with the developer's, and leak personal
# files. The app recreates it at first run. Same for tests/ and local state.
source.exclude_dirs = tests,docs,.git,.github,__pycache__,srboli_data,.venv,venv,build,dist,bin,.buildozer
source.exclude_patterns = *.pyc,*.spec,.srboli_config.json,*.log,*.zip,*.7z,*.keystore,*.apk,*.egg-info,build.txt,license.txt,README.md,SrboliLight.spec,requirements-desktop.txt,requirements.txt

version = 5.98

# Core dependencies. Don't pin python3's own version here — p4a.branch
# below is what actually controls which CPython gets built.
# psutil deliberately excluded: it has a compiled C extension, there's no
# p4a recipe for it, and PyPI doesn't publish Android-tagged wheels for it
# either, so pip has nowhere to get it from during the cross-build. It only
# backs System Stats and the desktop overlay app — both gracefully show
# "not available" via main.py's try_import()+Placeholder instead of
# crashing the build or the app.
requirements = python3,kivy==2.3.1,libwebp,pillow,filetype,pypdf,yt-dlp,certifi

# Follow the phone's own rotation: turn with the phone when auto-rotate is on, stay put when
# the rotation lock is on (fullUser = "as the user set it", all four directions).
orientation = portrait, landscape, portrait-reverse, landscape-reverse
android.manifest.orientation = fullUser
fullscreen = 0
icon.filename = %(source.dir)s/logo.png

# The picture shown while Android starts the app (replaces the Kivy logo).
presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #14171c

# Android specifics
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE,POST_NOTIFICATIONS,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK,WAKE_LOCK,RECORD_AUDIO,SYSTEM_ALERT_WINDOW,QUERY_ALL_PACKAGES,USE_BIOMETRIC,FOREGROUND_SERVICE_MEDIA_PROJECTION,FOREGROUND_SERVICE_MICROPHONE,REQUEST_INSTALL_PACKAGES,RECEIVE_BOOT_COMPLETED,USE_EXACT_ALARM,SCHEDULE_EXACT_ALARM

android.manifest.intent_filters = intent_filters.xml

# lets Speech find the phone's text-to-speech engine (Android 11+)
android.extra_manifest_xml = extra_manifest.xml
android.add_src = java

# Picture to Text: Google's on-device text recogniser, model included (works offline)
android.gradle_dependencies = com.google.mlkit:text-recognition:16.0.1,com.google.zxing:core:3.5.3
android.enable_androidx = True

android.api = 34
android.minapi = 24
android.archs = arm64-v8a,armeabi-v7a
# The NDK the CI patches for 16 KB pages; change both together
android.ndk = 25b
android.accept_sdk_license = True
android.allow_backup = True

# p4a.python_version is NOT a real buildozer.spec key (buildozer silently
# ignores unknown keys). The actual lever is which p4a branch/tag gets
# cloned.
#
# History of getting this pin right:
#   - unset / master -> mid-migration to CPython 3.14; broke on
#     charset_normalizer ("not a supported wheel on this platform").
#   - stable -> predates AAB support; buildozer refuses it.
#   - v2026.05.09 -> clones fine and compiles Kivy, but hits the same
#     charset_normalizer error. Root cause: commit 2f107b15 ("Add support
#     for prebuilt wheels", #3280) made run_pymodules_install do a dry-run
#     resolve WITH --platform flags, then a real install WITHOUT them, so
#     pip rejects the Android-tagged wheel. Triggered by the Kivy recipe's
#     own python_depends (certifi, chardet, idna, requests, urllib3,
#     filetype), not by anything in this project's requirements.
# v2024.01.21 is the last tag BEFORE that commit (verified with
# `git tag --contains 2f107b15` -> only v2026.05.09). It uses the older
# single-step pip install, builds CPython 3.11.5, and is well after AAB
# support. Note the git tag is v-prefixed and zero-padded.
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
