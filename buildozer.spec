# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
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
source.exclude_dirs = p4a-recipes,ci,tools,tests,docs,.git,.github,__pycache__,srboli_data,.venv,venv,build,dist,bin,.buildozer
source.exclude_patterns = *.pyc,*.spec,.srboli_config.json,*.log,*.zip,*.7z,*.keystore,*.apk,*.egg-info,build.txt,README.md,SrboliLight.spec,requirements-desktop.txt,requirements.txt

version = 6.2.0

# Core dependencies. Don't pin python3's own version here — p4a.branch
# below is what actually controls which CPython gets built.
# psutil deliberately excluded: it has a compiled C extension, there's no
# p4a recipe for it, and PyPI doesn't publish Android-tagged wheels for it
# either, so pip has nowhere to get it from during the cross-build. It only
# backs System Stats and the desktop overlay app — both gracefully show
# "not available" via main.py's try_import()+Placeholder instead of
# crashing the build or the app.
# cffi is pinned above the recipe's own version: curl_cffi (p4a-recipes/) needs 2.1.1
requirements = python3,kivy==2.3.1,libwebp,pillow,filetype,pypdf,yt-dlp,certifi,cffi==2.1.1,curl_cffi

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
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE,POST_NOTIFICATIONS,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK,FOREGROUND_SERVICE_DATA_SYNC,WAKE_LOCK,RECORD_AUDIO,SYSTEM_ALERT_WINDOW,QUERY_ALL_PACKAGES,USE_BIOMETRIC,FOREGROUND_SERVICE_MEDIA_PROJECTION,FOREGROUND_SERVICE_MICROPHONE,REQUEST_INSTALL_PACKAGES,RECEIVE_BOOT_COMPLETED,USE_EXACT_ALARM,SCHEDULE_EXACT_ALARM,CHANGE_WIFI_MULTICAST_STATE,ACCESS_WIFI_STATE

android.manifest.intent_filters = intent_filters.xml

# lets Speech find the phone's text-to-speech engine (Android 11+)
android.extra_manifest_xml = extra_manifest.xml
android.add_src = java

# Picture to Text: Google's on-device text recogniser, model included (works offline)
android.gradle_dependencies = com.google.mlkit:text-recognition:16.0.1,com.google.zxing:core:3.5.3,com.caverock:androidsvg-aar:1.4
android.enable_androidx = True

android.api = 34
android.minapi = 24
android.archs = arm64-v8a,armeabi-v7a
# The NDK the CI patches for 16 KB pages; change both together
android.ndk = 28c
android.accept_sdk_license = True
android.allow_backup = True

# p4a.python_version is NOT a real buildozer.spec key (buildozer silently
# ignores unknown keys): the python-for-android commit decides which CPython is
# built. This one builds 3.14.2.
#
# Why a commit of develop and not a release: v2026.05.09, the newest tag, adds
# ready-made Android wheels but then installs them without saying they are for
# Android, so pip refuses them (it failed here on charset_normalizer, which
# Kivy pulls in). Commit 5865575d fixed that; no release has it yet.
p4a.branch = develop
p4a.commit = bb42398b3eb7cf4d8c156b0612d98dd46e76e43b
p4a.local_recipes = ./p4a-recipes

[buildozer]
log_level = 2
warn_on_root = 1
