# core/notes_core.py - notebook pages, the diary and calendar entries. No Kivy.
# Three separate files under <data>/notes. A file that can't be parsed is set
# aside by read_json, so saving never writes over it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime
import os

from core.jsonio import read_json, write_json_atomic


def _path(data_dir, kind):
    return os.path.join(data_dir, "notes", f"{kind}.json")


BOOK = "Notebook"


class Store:
    """notes: [{"title", "text", "book"}], a notebook's pages in order; diary: {day: text}; events: {day: [text]}.
    A day is "YYYY-MM-DD"."""

    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.load()

    def load(self):
        def read(kind, empty):
            found = read_json(_path(self.data_dir, kind), empty)
            return found if isinstance(found, type(empty)) else empty

        self.notes = [n for n in read("notebook", []) if isinstance(n, dict)]
        self.diary = read("diary", {})
        self.events = read("calendar", {})

    def save_notes(self):
        write_json_atomic(_path(self.data_dir, "notebook"), self.notes)

    def books(self):
        return list(dict.fromkeys(book_of(n) for n in self.notes))

    def pages(self, book):
        return [n for n in self.notes if book_of(n) == book]

    def new_note(self, book=BOOK):
        note = {"title": "", "text": "", "book": book}
        self.notes.append(note)
        return note

    def delete_note(self, note):
        self.notes = [n for n in self.notes if n is not note]
        self.save_notes()

    def rename_book(self, old, new):
        """False if the name is empty or another notebook has it."""
        new = new.strip()
        if new != old and (not new or new in self.books()):
            return False
        for note in self.pages(old):
            note["book"] = new
        self.save_notes()
        return True

    def free_book_name(self):
        taken, i = self.books(), 2
        while f"{BOOK} {i}" in taken:
            i += 1
        return f"{BOOK} {i}"

    def book_text(self, book):
        parts = [f"{book}\n"]
        for i, note in enumerate(self.pages(book), 1):
            parts.append(f"--- Page {i}: {note.get('title', '')}\n{note.get('text', '')}\n")
        return "\n".join(parts)

    def diary_text(self):
        return "\n".join(f"--- {day}\n{self.diary[day]}\n" for day in sorted(self.diary))

    def set_diary(self, day, text):
        if text.strip():
            self.diary[day] = text
        elif self.diary.pop(day, None) is None:
            return                  # nothing was there, nothing to write
        write_json_atomic(_path(self.data_dir, "diary"), self.diary)

    def add_event(self, day, text):
        if not text.strip():
            return
        self.events.setdefault(day, []).append(text.strip())
        write_json_atomic(_path(self.data_dir, "calendar"), self.events)

    def delete_event(self, day, index):
        entries = self.events.get(day, [])
        if 0 <= index < len(entries):
            del entries[index]
            if not entries:
                del self.events[day]
            write_json_atomic(_path(self.data_dir, "calendar"), self.events)


def book_of(note):
    return note.get("book") or BOOK


def note_name(note):
    """Its title, else its first line."""
    text = (note.get("title") or note.get("text") or "").strip()
    return text.splitlines()[0][:40] if text else "Empty page"


def shift_day(day, days):
    return (datetime.date.fromisoformat(day) + datetime.timedelta(days=days)).isoformat()


def shift_month(year, month, step):
    total = year * 12 + month - 1 + step
    return total // 12, total % 12 + 1
