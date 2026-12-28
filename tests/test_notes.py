# tests/test_notes.py - python3 tests/test_notes.py (the screens need a display)
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import notes_core as n

data = tempfile.mkdtemp()
s = n.Store(data)
s.new_note()["text"] = "Milk\neggs"
s.save_notes()
s.set_diary("2026-12-28", "A good day")
s.add_event("2026-12-31", " party ")
s.add_event("2026-12-31", "  ")
again = n.Store(data)
assert n.note_name(again.notes[0]) == "Milk"
assert again.diary == {"2026-12-28": "A good day"} and again.events == {"2026-12-31": ["party"]}
again.set_diary("2026-12-28", " ")
again.delete_event("2026-12-31", 0)
assert n.Store(data).diary == {} and n.Store(data).events == {}
assert n.shift_day("2026-12-31", 1) == "2027-01-01"
assert n.shift_month(2026, 12, 1) == (2027, 1) and n.shift_month(2027, 1, -1) == (2026, 12)

# a damaged file is set aside, not written over
with open(os.path.join(data, "notes", "diary.json"), "w") as f:
    f.write("{not json")
assert n.Store(data).diary == {}
assert any(x.startswith("diary.json.corrupt-") for x in os.listdir(os.path.join(data, "notes")))

if os.environ.get("DISPLAY"):
    os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
    from screens.calendar_screen import CalendarScreen, reminders_on
    from screens.notebook_screen import NotebookScreen

    assert reminders_on("2027-01-02", [{"title": "x", "due": "2027-01-02T10:00"},
                                       {"title": "y", "due": None}]) == ["x"]

    book = NotebookScreen(name="notebook")
    book.store = n.Store(tempfile.mkdtemp())
    book.note = None
    book.show("notes")
    book.title_box.text = "List"
    book.text.text = "bread"
    book.new_page()                 # saves the one before
    book.text.text = "second"
    book.show("diary")
    book.text.text = "today was fine"
    book.go_day(-1)
    assert book.text.text == ""
    book.go_day(1)
    assert book.text.text == "today was fine"
    kept = n.Store(book.store.data_dir)
    assert [x["text"] for x in kept.notes] == ["second", "bread"]
    book.show("notes")
    book.pages.text = book.pages.values[1]
    assert book.text.text == "bread"
    book.delete_page()
    assert [x["text"] for x in n.Store(book.store.data_dir).notes] == ["second"]

    cal = CalendarScreen(name="calendar")
    cal.store = n.Store(tempfile.mkdtemp())
    cal.entry.text = "dentist"
    cal.add()
    assert cal.store.events[cal.day] == ["dentist"] and len(cal.grid.children) == 49
    cal.go_month(1)
    cal.go_today()
    cal.remove(0)
    assert cal.store.events == {}

print("notes OK")
