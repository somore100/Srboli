# core/help_texts.py - "how do I use this?", behind the "?" button of a screen. Plain words.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
HELP = {
    "drawing": "Draw with a finger or the mouse.\n\nShape assistant: draw a line, arrow, box, "
               "circle, triangle or diamond and HOLD STILL for a moment before lifting; it is "
               "redrawn cleanly. 'Assist' also takes the shake out of lines; switch it off for "
               "raw strokes.\n\n+ Picture puts a copy of a picture on the page: with Move, drag it "
               "or its corner, then draw on top.\n\nThe > arrow past a used page starts a new one. More opens colours, zoom, "
               "pages and saving.\n\nYour pages are kept when you close Srboli. Save PNG or Save PDF "
               "makes a copy to share.",
    "fast_transfer": "Choose what to copy and where to, then press Copy.\n\nIt keeps several "
                     "files moving at once, which helps with many small files and not with a few "
                     "huge ones or a spinning hard drive.\n\nAdvanced: move instead, overwrite, "
                     "how many at once, and Auto-tune, which measures the best number on your "
                     "own files. Files still being written are left alone, and a moved file is "
                     "checked before the original is removed.",
    "vault": "Create a password, keep the recovery key it shows, then Add files. Tap a tile to "
             "look, export or delete. Leaving the screen locks the vault.\n\nWith no password, "
             "recovery key or fingerprint, nothing can be read: not by you, not by anyone.",
    "media_viewer": "Add files, or share several to Srboli. Swipe or use < and > to go through them; "
                    "Play starts a video or a sound. x in the List takes one off; no file is changed.",
    "image_viewer": "Open a picture, then swipe or use < and > for the others in its folder. "
                    "Pinch, double-tap or the mouse wheel zooms. Nothing is changed.",
    "file_lock": "Press Lock a file, pick it and type a password twice. The locked copy (.srbx) "
                 "sits beside the original, which stays.\n\nTo get it back, press Open a locked "
                 "file and type the password. A forgotten password cannot be recovered.",
    "addons": "Paste a GitHub link (or a program's name) and press Add. Srboli shows what it will "
              "download and asks first: it is someone else's program and can reach your files.\n\n"
              "Then pick a command, fill the fields and press Run. 'Arrange' renames, moves and "
              "hides fields. 'Versions' updates, or goes back to one that worked.",
    "image_tools": "Add pictures, pick a tab and press the button. Originals are never changed.\n\n"
                   "Resize stretches and sharpens. AI upscale draws new detail with Real-ESRGAN: "
                   "a one-time download, for computers with a Vulkan graphics card.",
    "volumes": "Add files or a folder, say how big one volume may be, and press Split. 'Join' "
               "rebuilds the files and checks them against the originals.\n\n'More options': where "
               "the volumes go, their name, files to leave out, and never cutting a file.\n\n"
               "From a terminal or an AI app: the split and join commands (Settings > Commands).",
    "sticker": "1. Choose a video or a picture.\n2. For video: where it starts, how long, and "
               "pictures per second.\n3. GIF, or a sticker for chat apps.\n4. Background: keep it, "
               "or remove one colour (green screen, black, white).\n5. Preview, then Make it.",
    "gif_gallery": "Add your GIFs, stickers and pictures; tap one to copy, share or save it.\n"
                   "Flood my gallery puts copies into your Pictures folder (album \"Srboli "
                   "Flood\"),\nso any app's picture picker has them. Clean up deletes those "
                   "copies, and only those.\nSearch or Favorites first to flood just some.",
    "knowledge": "Each index is a collection with its own stat fields: levels, weapons, anything.\n"
                 "Open one to search it. An entry holds pictures, stats, text and your notes.\n"
                 "From web reads one page into a new entry; trim it before saving.\n"
                 "Charts compares a field across entries. Options exports the index: with pictures, as JSON, or as a CSV table.",
    "qr": "Type text or a link and the code appears; Save PNG keeps it.\nRead from picture reads "
          "a QR code or barcode out of a photo.",
    "compressor": "Paste a long log or text, pick a method and press Compress.\n\"Best\" tries "
                  "the methods that keep what the text says and uses the shortest.",
    "random_tools": "Number: random numbers, or a counted list with a formula (x+1, x*x).\n"
                    "Password: Generate; Options changes what it is made of.\n"
                    "Pick list: add items, then pick some at random.\n"
                    "Dice: roll or flip; a delay holds the answer back.\n"
                    "Wheel: add names or numbers, then Spin.\n"
                    "History: everything so far, and saving it to a file.",
    "shape_gen": "Choose styles and press Generate. Complexity is how many shapes, Size how much "
                 "they overlap.\nDrag any shape to move it. Save as PNG or SVG.",
    "word_games": "Guess: find the hidden 5-letter word. Green is the right place, amber is "
                  "in the word but elsewhere.\nLetters: make words from six letters; the dashes "
                  "are the ones still hidden.\nHangman: pick letters; six wrong ones pop every "
                  "balloon.",
    "board": "+ Add puts a card on the wall. Drag cards to arrange them; drag the wall to "
             "look around, pinch or scroll to zoom. Link, then tap two cards, ties them with a "
             "string. On a computer, Shift-click ties the chosen card to others, and Ctrl+C and "
             "Ctrl+V copy cards. Tap a card or a string and press Edit or Remove; double-tap a "
             "card to edit it. The board grows when your cards need room. New starts a board from a ready layout, and Save picture makes an image.",
    "system_stats": "System shows processor, memory, disk and network use. Sensors shows how "
                    "hot the computer is and how fast its fans turn; Advanced lists every "
                    "sensor with its lowest and highest, and sets the graph length, how often "
                    "to read and °C or °F. Nothing is changed, only read, and the history is "
                    "kept while System Stats is open.",
    "archive": "Open: choose a zip or tar file, then Extract all, or tap names to take only "
               "some. Files go into a new folder next to the archive, so nothing is "
               "overwritten. Create: add files or folders and press Create. Advanced has a "
               "name filter, the password of a zip, other folders, tar formats, compression "
               "and a damage test. RAR and 7z are not supported, and Srboli cannot put a "
               "password on a new archive.",
    "sudoku": "Each row, column and box holds 1 to 9 once. Tap a cell, then a number. Notes "
              "writes small pencil numbers. A red number clashes with another. Your game is "
              "kept when you leave.",
    "last_card": "Play a card of the same colour and shape, or the same number or word, as the "
                 "one in the middle. \"Any\" cards go on anything. With two cards left, press "
                 "\"Last card!\" before you play one, or you draw two.",
    "device_share": "Both devices on the same network, with Srboli open.\n1. On the one that "
                    "gets the files: Receive, then Start receiving.\n2. On the other: choose "
                    "files or type text, Find devices, press its name.\n3. Check that both show "
                    "the same code, then accept.\nFiles land in Download, in \"Srboli received\".",
    "notebook": "Keep several notebooks, each with its pages; < and > turn them. Diary holds one "
                "text for each day, and Month shows which days have one. Both save by "
                "themselves. Export writes a text file to your Download folder.",
    "calendar": "Press a day, write and press Add. Reminders set for a date show there too; "
                "for an alarm, use Reminders.",
    "text_editor": "Write, then Save (inside Srboli) or Save As (anywhere).\nOptions: file format, "
                   "zoom and formatting buttons.\nSwipe to scroll; tap to type.",
}


def show(route, title="How to use this"):
    from kivy.metrics import dp, sp
    from kivy.uix.label import Label
    from kivy.uix.popup import Popup
    from kivy.uix.scrollview import ScrollView
    text = Label(text=HELP.get(route, ""), font_size=sp(14), size_hint_y=None, halign="left",
                 valign="top", padding=(dp(6), dp(6)))
    text.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
              texture_size=lambda w, v: setattr(w, "height", v[1]))
    page = ScrollView(do_scroll_x=False)
    page.add_widget(text)
    pop = Popup(title=title, content=page, size_hint=(0.9, 0.7))
    pop.open()
    return pop
