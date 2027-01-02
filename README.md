# Srboli

**Unlock abilities you didn't know you had.**

A pocket swiss-army knife: **71 tools in one app**, for Linux, Windows,
macOS and Android. Built with Python and Kivy.

![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS%20%7C%20Android-lightgrey)

<img width="1920" height="1008" alt="Screenshot From 2026-11-23 15-24-34" src="https://github.com/user-attachments/assets/dcc789af-2a73-4c54-bddf-74f7aef60e0a" />

[Download](#download) · [Tools](#tools) · [Status and roadmap](#status-and-roadmap) · [Run from source](#run-from-source) · [Docs](#more-documentation)

## Download

Get a build from the repository's **Releases** page: `.apk`, `.deb`, `.rpm`,
AppImage, Windows zip or macOS zip.

On Windows, **extract the whole zip first** (right-click, Extract All) and run
`Srboli.exe` from the extracted `Srboli` folder. Started from inside the zip it
fails with "Failed to load Python DLL".

## Tools

### Writing

- **Text Editor**: Notes, Markdown, JSON
- **Srboli Studio**: Canvas for docs, slides, diagrams
- **Teleprompter & Chunk Copy**: Copy a long text chunk by chunk
- **Clipboard History**: Everything you copied

### AI

- **AI Chat**: Talk to your own AI model
- **Speech**: Read text aloud, or dictate

### Learning and math

- **Learn**: Courses and quizzes, AI optional
- **Math Steps**: Solve equations step by step
- **Function Plotter**: Graph functions, zoom, trace
- **Morse Code**: Text to Morse and back

### Developer

- **Text Workbench**: Lines, regex, JSON, encode, links
- **Text Compressor**: Shrink long logs and repeated text
- **Script Builder**: Build scripts from blocks
- **Number Bases (Bin / Hex)**: Text to binary, hex, decimal

### Files

- **File Explorer**: Browse, open and manage files
- **File Rules**: Sort and rename files by rules
- **File Inspector**: Hashes, type, metadata
- **Archive Manager**: Look inside, extract and create zip and tar files
- **File Converter**: Images, PDF tools, Base64; SVG to PNG, JPG, WebP or PDF
- **Volume Splitter**: Split files to fit upload limits
- **Fast Copy**: Copy many small files quickly
- **Device Share**: Send files and text to another device on the same network, encrypted, after both show the same code
- **Backup**: Full or incremental backups
- **Folder Sync**: Mirror one folder to another
- **Folder Colors**: Colour and icon for folders
- **Vault**: Encrypted pictures and files
- **File Lock**: A password on a single file
- **Combine**: Put several files together into one
- **Add-ons**: Extra tools made by others, installed when you want them

### Images and media

- **Gallery Sorter**: Sort photos and videos fast
- **Image Tools**: Resize, compress, combine
- **Picture to Text**: Read the words in a picture
- **GIF Gallery**: Your GIFs and stickers, with search, favorites and your own order; flood them into the phone's gallery and clean up afterwards
- **Sticker & GIF Maker**: Video or picture to GIF or sticker
- **GIF Gallery**: Your GIFs and stickers with search, favorites and your own order; flood them into your gallery and clean up afterwards
- **Drawing**: Paint and sketch
- **Precision Canvas**: Exact shapes with maths
- **Logo & Pattern Maker**: Make logos and patterns
- **Colour Picker**: Pick colours from the screen
- **QR Code**: Make and read QR codes
- **Music Player**: Playlists, repeat, seek
- **Video Player**: Watch a batch of videos in a row
- **Image Viewer**: Look at pictures, one after another; SVG drawings too
- **Media Player**: Pictures, videos, sounds together
- **Video Downloader**: Save videos from a link (yt-dlp)

### Time

- **Countdown & Task Timer**: Countdown, or act when a task ends
- **Pomodoro**: Focus and break timer
- **Reminders**: Todos with alarms
- **Calendar**: A month view with your entries
- **Notebook & Diary**: Notebooks with pages, a diary with a month view, export to text
- **Case Board**: Cards joined by strings: a case, a plan, a family tree or a mind map
- **Clock & Calculator**: Clock, stopwatch, alarm, calculator

### System

- **System Stats**: CPU, RAM, disk, network graphs
- **Cleanup**: Free space and memory
- **Disk Space**: Disk use and duplicate files
- **Startup Manager**: Programs that start at login
- **Global Hotkeys**: Keyboard shortcuts for anything
- **Privacy Cover**: Hide parts of the screen
- **Cursor Overlay**: Highlight the mouse pointer
- **Screen & Keyboard Test**: Dead pixels, keys held together
- **Floating Button**: A button that stays over other apps, screen recording and instant replay (Android)
- **Desktop Shortcut Maker**: Make app menu launchers

### Games and fun

- **Minesweeper**: Classic and endless
- **Chess**: Play against the computer
- **Randomizer Tools**: Numbers, passwords, dice, wheel
- **Knowledge Index**: Your own indexes with stats, pictures, notes and charts, import from a web page, and JSON or CSV export; starts with the Backrooms levels
- **Unhelpful Calculator**: Never the right answer
- **Draw & Guess**: Multiplayer drawing game (LAN)
- **Untangle**: Move the dots until no lines cross
- **Last Card**: A card game against up to three bots
- **Word Games**: Guess the word, make words from letters, hangman
- **Sudoku**: Three levels, pencil notes, one answer to every puzzle
- **Little Games**: Small quiet games

What each one can do in detail: [docs/TOOLS.md](docs/TOOLS.md).

Good to know:

- **Find a tool** with the search box (Ctrl+K), or pin the ones you use.
- **Too many tools?** Settings has presets (Student, Casual, Developer, everything). They only
  hide tools.
- **Something broken?** Settings, "Run tests", checks the tools on your device.
- **AI is optional** and off until you turn it on in Settings.

## Status and roadmap

Latest release: **6.2.0**.

**New in 6.2.0** (much of it still being tried on real devices)

- **Knowledge Index:** your own indexes with stats, pictures, notes and charts; entries from web pages; export with pictures, as JSON or as CSV. It replaces the Backrooms screen.
- **Device Share:** send files and text to another device on the same network.
- **Archive Manager:** look inside, extract and create zip and tar files.
- **Instant replay:** keep the last moments of the screen and save them on demand.
- **GIF Gallery** and **SVG** viewing and converting.
- **Case Board,** **Notebook & Diary,** **Calendar,** **Word Games,** **Sudoku** and **Last Card.**
- **System Stats:** temperatures and fan speeds, with history.
- **Video Downloader:** asks before downloading a whole list, and sound-only downloads go to Srboli/Music as m4a where the site offers it.
- **Linux:** the window opens on newer distributions.

**Fixed in 6.1.1**

- **Video Downloader:** sites that answered "HTTP Error 410: Gone" or 403 are asked again as a web browser (computers only).
- **Android:** releases are now signed with a release key. It installs over 6.1 as a normal update.

**New in 6.1** (some of it still being tried on real devices)

- **Text Workbench:** four new tabs: encode and decode, JWT reader, token count, and a link check. A suspicious link scanned from a QR code now shows a warning.
- **System Stats:** a Network tab.
- **Cursor Overlay:** can stay in the middle of the screen, as a crosshair, on Linux too.
- **Video Downloader:** fixed "Operation not permitted" on phones for titles with characters such as `:`.
- **Phone text boxes:** holding one shows Select All / Paste again.

**New in 6.0**

- **New licence:** Apache-2.0 with the Commons Clause, and the name and logo stay Srboli's (see [License](#license)).
- **Image Viewer** and **Media Player:** look at pictures, or go through pictures, videos and sounds in one list.
- **Sharing to Srboli:** several files at once, and big videos open without the "too big" message.
- **Looks:** choose the current look or an older one, and Settings is sorted into groups.
- **Duplicates:** a same-folder mode, program folders skipped, and the list can be copied.
- **Linux:** no more freeze or silent sound when opening a sound, and the packages work on older systems.
- **Phone:** previews in list view, albums in the Gallery Sorter, one video can be removed from the list, and the video bar keeps its colour.

**New in 5.99** (some of it still being tried on real devices)

- **Duplicate finder:** a Duplicates tab in Disk Space finds files with the same contents. Nothing is removed unless you tick it, and one copy always stays.
- **Advanced search:** File Explorer can look through folders by name, by the text inside files, and by size or date.
- A big text file now says it is opening, instead of looking stuck while it loads.

**New in 5.98** (some of it still being tried on real devices)

- **Opening files with Srboli no longer freezes it:** a second launch hands the file over without opening a window, a phone copies a shared file in the background (with progress and Cancel), and a long song is streamed instead of loaded whole.
- Several files opened at once reach the players and the converter, and removed tools are no longer offered.
- A tool that fails while being built says why; Srboli still starts.

**New in 5.97** (some of it still being tried on real devices)

- **Phones: reminders ring with Srboli closed**, and come back after a restart. Force stopping the app still stops them.
- **Vault:** videos have pictures and play inside it, and fingerprint unlock is easier to turn on.
- **Phone fixes:** File Inspector opens again, "Share to Srboli" shows what you can do, opening a big folder no longer shows an error, and the video player has Back, the frame number and your accent colour.
- **Computers:** the System Stats overlay opens in the packaged app, and the self-test run from inside the app no longer fails on Fedora.
- **Easier to use:** outlined text boxes, a wider scroll bar, search in Settings (Ctrl+F), icons in the file list, and several reminder times at once or surprise reminders.
- Downloaded videos go to Downloads/Srboli/Videos. A new start-up option shows the menu first, then loads the tools behind it.

**New in 5.96** (some of it still being tried on real devices)

- **Phones: an update keeps downloading** when you leave or close Srboli. You see this from the update after this one.
- **Data safety:** a move to another drive deletes the original only once the copy is written to it. Folder Sync no longer treats a folder it can't read as emptied, and leaves alone names that differ only in capitals when a drive can't tell them apart.
- Backup can't delete a backup that a running one needs, and reports folders it can't read. Moving the data folder stops if the new place can't be saved.
- **Reminders fire while Srboli is open** on computers too, and one that can't be shown appears inside the app.
- Saving keeps a file's permissions and links, and Text Editor asks before replacing a file.
- The AI (MCP) can no longer ask to overwrite a file, and only one background service can run.

**New in 5.95** (some of it still being tried on real devices)

- **Fast Copy, fixed**: with several files at once, **Move could lose a file** when two ended up with the same name. Unreadable folders are now named instead of silently left out, empty folders come along, and a destination inside the source is refused.
- Fast Copy: files already there are **compared by contents** (identical ones are skipped), with rules for what to do, a choice of how many files at once, and at the end **every copy is read back and checked**. A move to another drive removes an original only after its copy passed.
- The Video Player opens downloaded stream files (`.ts`, `.m2ts`, `.mts`, `.mpg`).
- Video Player: **speed** from 0.25x to 2x, **frame by frame**, a frames-per-second limit and a choice of sharpness, with a line showing what is really being drawn. Large videos are cheaper to play. On phones: speed and frame by frame.
- **Vault, safer**: a damaged list of files falls back to its spare copy, files missing from the list can be brought back, the key file is kept twice, and a new vault never writes over an old one.

**New in 5.94** (some of it still being tried on real devices)

- New tool: **Little Games**: dig a path for a ball, squish a soft toy, wipe a window clean.
- **Playback speed** in the Music Player, from 0.5x to 2x without changing the pitch (computers need ffmpeg).
- File Inspector can **check for damaged files**: cut-off pictures, archives, documents, audio and video, one file or a whole folder.
- **Rename picked files together** in File Explorer (search and replace, numbering), with preview and undo.
- Linux: phones and network folders open in the file picker and File Explorer: paste an `mtp://` address, or press the device's button.

**New in 5.93** (some of it still being tried on real devices)

- **Updates from inside the app** (Settings, Updates): see what is new and get it with one button. On phones Android asks you to confirm; the Linux AppImage replaces itself; other computers get the checked file to install. Looking once a day is optional and off by default. New, and not yet tried on a phone.
- **Pick several files** in File Explorer (Shift for a range, Ctrl one by one, long-press on phones) to copy, move, delete or send them together; Shift+click also picks a range in file pickers that take several files.
- **Drawing keeps your pages** when you close Srboli.
- Drawing: **put pictures on a page**, move and resize them and draw on top; a compact toolbar gives the page more room.
- New tool: **Screen & Keyboard Test**, for dead pixels and keyboard ghosting.
- The home screen can **start with just the search box** (Settings, Dashboard).
- Video Player: a much bigger picture while playing, and **full screen** (button or double-click).
- Fixed: **Strip ALL metadata** re-compressed photos and lost their rotation and colour profile; it now leaves the picture untouched.
- **Type exact values**: tap the underlined number beside a slider (volume, brush size, zoom, quality, speed and more).
- **Shape assistant** in Drawing: draw a line, arrow, box, circle, triangle or diamond and hold still for a moment to have it redrawn cleanly. Lines are also smoothed; **Assist** turns both off.

**New in 5.92**

- Computer builds no longer include `ffpyplayer`, whose FFmpeg is GPL. Videos now play through **ffmpeg** on your computer (sound needs `ffplay`, which comes with it); Settings can download ffmpeg.
- **Send to** passes what one tool has straight to another: files, text or a folder. Text goes between Picture to Text, Text Editor, Text Workbench, Text Compressor, Studio, Chunk Copy, Speech and Learn; folders between Explorer, Disk Space, File Rules, Backup, Sync, Fast Copy and others. Nothing runs until you press it there.

**New in 5.91**

- **Vault**: an encrypted gallery and file store (AES-256-GCM), with a recovery key, fingerprint unlock on phones, encrypted backups, and a password for single files. Videos are stored but not played inside it.
- **Screen recording** from the floating button or its screen (Android), saved to Movies/Srboli, microphone optional. Not yet tried on a phone.
- **Instant replay** (Android 8 and newer): keeps the last 30 seconds to 5 minutes of the screen ready and saves a clip only when asked. Not yet tried on a phone.
- Learn: lines join the lessons of a course, and courses form a path you can reorder.
- Simpler screens: Fast Copy, Backup, File Rules, Shortcut Maker, Speech, Sticker & GIF and Privacy Cover show the main steps first, with the rest under **Advanced**.
- Fixed: the Reminders welcome text was cut off, hints in greyed-out boxes were nearly invisible, the math keys were misshapen on phones, and Sticker and Privacy Cover drew controls over each other.

**New in 5.90**

- File picker: a path you can click, the folder's name and item count, a shorter layout with "More" on a phone, and bigger tiles on wide windows. The parent folder shows as `..`.
- Drag files and folders onto the window (computers only).
- File Converter: formats sorted into categories, with search.
- Text Editor: buttons sorted into File, Format and View; Ctrl+scroll zooms.
- Tests page: recommends a start-up setting for your device; a warning on "All at start-up".
- Windows: Srboli's own icon in the taskbar.

**New in 5.89**

- Video Downloader: Pause / Continue, Skip, links added while it runs, automatic skip of a silent link, a box that fills the screen.
- Volume Splitter: more options, plus `split` and `join` commands for the terminal and AI apps.
- [All commands](docs/COMMANDS.md), also under Settings in the app.
- Video Downloader: an MP3 choice, and Japanese, Chinese and Korean titles show as letters instead of boxes.
- Send to...: hand finished files from the Video Downloader, Image Tools or File Converter straight to another tool.
- Image Tools: AI upscaling with Real-ESRGAN (computers only; downloaded on request).
- Phone: downloading videos failed with "'str' object has no attribute 'write'"; fixed.
- Tools that cannot run on your device are left out and named in one line.

**New in 5.88**

- Video Downloader: several links at once, one per line.

**New in 5.87** (5.86 had no Android file)

- Fixes the Android build, and the device check missing from 5.86 on Windows.

**New in 5.86 (some of it still being tried on real devices)**

- Add-ons: turn another command-line program (a GitHub project or one you have) into a screen; arrange its fields; go back to a version that worked.
- Add-ons run in a **sandbox** on Linux (needs `bubblewrap`): they see the folder and files you give them, not the rest of your home folder, and have no internet unless you allow it. Windows and macOS have no sandbox yet.
- Helper programs: Srboli can download ffmpeg and yt-dlp, checked against their published checksums (on by default, switch in Settings).
- Tests page: one tool or all, how long tools take to build, and what is cramped at your window size (on phones too).
- Settings: one choice for when tools are built, instead of two tick boxes.
- Video Downloader: save a page together with its stylesheets, scripts, pictures and fonts.
- Phones: secure downloads work again (certificates), no more bouncing past the end of pages, big folders show their first files at once.
- Fixes: touch test no longer calls quick tapping a duplicate, the QR text box has no dead area, lesson links survive punctuation.
- AI on phones: starts as an online service; Ollama and LM Studio are offered as being on your computer.
- Function plotter: a slider that an expression uses can now be deleted.

**New in 5.85 (some of it still being tried on real devices)**

- Learn: courses can be written lesson by lesson, so local models cover far more; the path stays narrow on wide screens.
- AI: add a service from a list, pick a model it offers, set temperature, context size and answer length.
- AI: finds LM Studio, Ollama and model files already on the computer; no key needed at home.
- AI Chat: long chats are summarized instead of being cut off.
- Feedback: pictures and files can be attached (the relay script needs redeploying first).
- Security: unpacking the downloaded voice can no longer write outside its folder on older Python.

**New in 5.84 (some of it still being tried on real devices)**

- Phone player: a short sound no longer leaves it dead; cyan bars with a colour choice, the time while dragging, a panel that can stay on screen, and a "Music" button for the floating ball.
- File Converter on phones: save the sound of a file as m4a or wav; results go to Pictures, Music, Movies or Documents.
- Learn: "Let the AI choose" the shape of a course, and pick its depth, from the basics to very long. Faster launch: Settings is built when first opened.

**New in 5.83 (some of it still being tried on real devices)**

- Phones read QR codes and barcodes from a picture; saved videos and stickers show in Gallery.
- Morse: two big keys or one key with your own timing. Text Compressor: "Best" tries the methods for you.
- "Open with Srboli" offers the sticker maker and the converter for videos and pictures.
- Fixes: sticker controls, "Reading folder" text, Studio zoom.
- Randomizer: counted lists with a formula, several passwords, delayed dice, history saved to a file.
- Text Editor and Randomizer start simple, with the rest behind "Options"; swiping scrolls text without opening the keyboard.
- Shapes can be resized and dragged; a "?" explains several screens; the plotter curve no longer knots.

**New in 5.82 (some of it still being tried on real devices)**

- [x] Sticker & GIF Maker: a video or picture to a GIF or a chat sticker, with green screen, black, white or colour removal (AI removal if `rembg` is installed)
- [x] Disk Space: folders as a tree, bars, columns or a map
- [x] File Rules: a readable full-size plan before anything moves
- [x] Floating button: tiny size, app-logo look, "how to allow it" pictures
- [x] Fixes: invisible on/off button, Folder Colors on Android, the phone self-test, the Windows test run and window icon

**New in 5.81 (some of it still being tried on real devices)**

- [x] Picture to Text: photo or picture in, text out
- [x] Natural Kokoro voices on phones
- [x] Combine: text files into one, pictures and video frames into one picture
- [x] Untangle: net puzzles, "Watch it solve", yellow points for an even circle
- [x] Drawing: straight lines, pages, PDF of all pages
- [x] "Start here" for first-time users
- [x] Speech: more room between controls
- [x] Looks: Classic, Modern and Liquid glass (Settings, "Look")
- [x] Sliders that show the exact spot, with fine control by dragging away from the bar
- [x] File Rules can keep the folder structure when moving or copying
- [x] Rules and reminders from any AI: copy the format, paste the answer
- [x] File Rules: a "Folder" condition, taking .txt files along, and choosing which files to
      apply after a preview

**What's next** is in [ROADMAP.md](ROADMAP.md).

## Run from source

Needs Python 3.10 or newer.

```bash
git clone https://github.com/somore100/Srboli.git
cd Srboli
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-desktop.txt
python3 main.py
```

## Tests

```bash
./tests.sh            # the test files, then every tool doing real work
./tests.sh tools      # only the per-tool checks
```

## More documentation

- [docs/TOOLS.md](docs/TOOLS.md): every tool in detail
- [docs/DEVELOPING.md](docs/DEVELOPING.md): building, Android, project layout, logging
- [ROADMAP.md](ROADMAP.md): what may come next

## Contributing

Issues and pull requests are welcome — new tool screens, bug fixes, or
packaging improvements are all fair game. Run `./tests.sh` before opening a pull request.

## License

From version 6.0, Srboli is licensed under the **Apache License 2.0 with the
Commons Clause**: you may use, study, change and share it, but you may not sell
it, or a service that is mostly Srboli. It is source-available, not OSI open
source. Versions up to 5.99 stay under the licence that came with them. Full
text in [license.txt](license.txt).

The name and logo are not part of that: a copy or fork needs its own. See
[BRAND.md](BRAND.md). Other people's code in the builds is listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
