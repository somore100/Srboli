# core/knowledge_core.py - the Knowledge Index: any number of indexes (Backrooms levels,
# weapons, recipes...), each with its own fields, and entries with pictures and notes.
#
# One folder per index: index.json plus images/. An index travels as one zip file
# (".srbindex") holding exactly those.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import csv
import json
import os
import re
import shutil
import time
import uuid
import zipfile

from core.jsonio import read_json, write_json_atomic

EXPORT_EXT = ".srbindex"
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
MAX_SIDE = 1600                          # pictures are stored no bigger than this
MAX_IMAGE_BYTES = 20 * 1024 * 1024       # per picture, in an imported file
MAX_INDEX_BYTES = 20 * 1024 * 1024       # index.json, in an imported file or a JSON file
MAX_IMPORT_BYTES = 500 * 1024 * 1024     # everything in one imported file, unpacked
MAX_FIELDS = 20
BACKROOMS_FIELDS = ["Danger", "Expectation", "Entities"]
_IMAGE_NAME = re.compile(r"^[0-9a-f]{32}\.(png|jpg|gif)$")
_ID = re.compile(r"^[0-9a-f]{32}$")


def _new_id():
    return uuid.uuid4().hex


def _text(value, limit=100000):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(v) for v in value)
    return str(value)[:limit]


def field_list(text):
    """"Damage, Ammo, damage" -> ["Damage", "Ammo"]."""
    out, seen = [], set()
    for name in text if isinstance(text, (list, tuple)) else str(text).split(","):
        name = str(name).strip()[:40]
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out[:MAX_FIELDS]


def number(value):
    """The number a stat starts with ("45", "45 m", "1,200", "7.5/10"), or None."""
    m = re.match(r"\s*(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?![\d,.])", str(value))
    return float(m.group(1).replace(",", "")) if m else None


def renames(old, new):
    """{new name: old name} for the fields renamed in place."""
    return {b: a for a, b in zip(old, new) if a not in new and b not in old}


def _entry(raw, fields):
    """A well-formed entry from anything read off disk. Pictures keep only safe names."""
    raw = raw if isinstance(raw, dict) else {}
    values = raw.get("values") if isinstance(raw.get("values"), dict) else {}
    eid = str(raw.get("id", ""))
    images = raw.get("images") if isinstance(raw.get("images"), list) else []
    return {"id": eid if _ID.match(eid) else _new_id(),
            "title": _text(raw.get("title"), 200).strip() or "Untitled",
            "values": {f: _text(values.get(f), 2000) for f in fields},
            "text": _text(raw.get("text")),
            "notes": _text(raw.get("notes")),
            "source": _text(raw.get("source"), 2000),
            "images": [n for n in images if isinstance(n, str) and _IMAGE_NAME.match(n)]}


def entries_from_json(data):
    """(fields, entries) from a plain JSON file: a list of objects, or an object of them
    (the old Backrooms layout: {"0": {"nickname": ..., "danger": ...}}), or what
    "Export as JSON" writes."""
    if isinstance(data, dict) and isinstance(data.get("fields"), list) \
            and isinstance(data.get("entries"), list):
        fields = field_list(data["fields"])
        return fields, [_entry(e, fields) for e in data["entries"]]
    if isinstance(data, dict):
        rows = [(k, v) for k, v in data.items() if isinstance(v, dict)]
    elif isinstance(data, list):
        rows = [(None, v) for v in data if isinstance(v, dict)]
    else:
        rows = []
    if not rows:
        raise ValueError("No entries found in this file.")
    names = ("title", "name", "nickname")
    body = ("description", "text")
    special = names + body + ("tips", "notes", "source", "images", "id")
    fields = field_list([k.capitalize() if k.islower() else k for _key, row in rows for k in row
                         if k.lower() not in special])
    entries = []
    for key, row in rows:
        low = {str(k).lower(): v for k, v in row.items()}
        title = next((_text(low[n]) for n in names if low.get(n)), "Untitled")
        if key is not None and str(key).isdigit():
            title = f"Level {key}: {title}" if "nickname" in low else title
        text = next((_text(low[n]) for n in body if low.get(n)), "")
        tips = low.get("tips")
        if tips:
            tips = tips if isinstance(tips, list) else [tips]
            text += "\n\nTips:\n" + "\n".join(f"- {t}" for t in tips)
        entries.append(_entry({"title": title, "text": text.strip(), "notes": low.get("notes"),
                               "source": low.get("source"),
                               "values": {f: low.get(f.lower()) for f in fields}}, fields))
    return fields, entries


class Library:
    def __init__(self, root):
        self.root = root
        os.makedirs(root, exist_ok=True)

    # -- indexes ---------------------------------------------------------
    def folder(self, index_id):
        if not _ID.match(index_id):
            raise ValueError("Not an index.")
        return os.path.join(self.root, index_id)

    def load(self, index_id):
        raw = read_json(os.path.join(self.folder(index_id), "index.json"))
        if not isinstance(raw, dict):
            return None
        fields = field_list(raw.get("fields") or [])
        entries = raw.get("entries") if isinstance(raw.get("entries"), list) else []
        return {"id": index_id, "name": _text(raw.get("name"), 80) or "Index",
                "made": raw.get("made", 0), "fields": fields,
                "entries": [_entry(e, fields) for e in entries]}

    def save(self, index):
        write_json_atomic(os.path.join(self.folder(index["id"]), "index.json"),
                          {k: index[k] for k in ("name", "made", "fields", "entries")})

    def indexes(self):
        """Every index, oldest first."""
        found = [self.load(n) for n in os.listdir(self.root) if _ID.match(n)]
        return sorted((i for i in found if i), key=lambda i: (i["made"], i["name"]))

    def create(self, name, fields=(), entries=()):
        name = name.strip()[:80]
        if not name:
            raise ValueError("Give the index a name.")
        index = {"id": _new_id(), "name": name, "made": time.time(),
                 "fields": field_list(list(fields)), "entries": list(entries)}
        self.save(index)
        return index

    def delete(self, index_id):
        shutil.rmtree(self.folder(index_id), ignore_errors=True)

    def set_details(self, index, name, fields):
        """Rename, and change the fields. Values of fields that stay are kept; a field
        renamed in place (same position, new name) keeps its values too."""
        new = field_list(list(fields))
        renamed = renames(index["fields"], new)
        for entry in index["entries"]:
            entry["values"] = {f: entry["values"].get(renamed.get(f, f), "") for f in new}
        index["name"] = name.strip()[:80] or index["name"]
        index["fields"] = new
        self.save(index)

    def seed(self, source):
        """The first time only: the Backrooms levels that ship with the app (or the file
        the old Backrooms Guide was pointed at). Deleting the index afterwards sticks."""
        marker = os.path.join(self.root, "seeded")
        if os.path.exists(marker) or not source or not os.path.isfile(source):
            return None
        try:
            index = self.import_json(source, "Backrooms", BACKROOMS_FIELDS)
        except ValueError as e:
            print(f"Knowledge Index: {source}: {e}")
            return None
        with open(marker, "w", encoding="utf-8") as f:
            f.write("done\n")
        return index

    # -- entries ---------------------------------------------------------
    def add_entry(self, index, title="", **parts):
        entry = _entry(dict(parts, title=title), index["fields"])
        index["entries"].append(entry)
        self.save(index)
        return entry

    def lost_fields(self, index, fields):
        """The fields whose values set_details would throw away."""
        new = field_list(list(fields))
        kept = set(new) | set(renames(index["fields"], new).values())
        return [f for f in index["fields"]
                if f not in kept and any(e["values"].get(f) for e in index["entries"])]

    def delete_entry(self, index, entry):
        for name in list(entry["images"]):
            self._forget(index, name)
        index["entries"].remove(entry)
        self.save(index)

    def search(self, index, query):
        """Every word of the query somewhere in the entry."""
        words = query.lower().split()
        out = []
        for e in index["entries"]:
            hay = " ".join([e["title"], e["text"], e["notes"], *e["values"].values()]).lower()
            if all(w in hay for w in words):
                out.append(e)
        # names that match come first
        return sorted(out, key=lambda e: not all(w in e["title"].lower() for w in words))

    # -- pictures --------------------------------------------------------
    def image_path(self, index, name):
        return os.path.join(self.folder(index["id"]), "images", name)

    def add_image(self, index, entry, source):
        """A copy of the picture, shrunk if huge. ValueError if it is not a picture."""
        from PIL import Image, ImageOps
        folder = os.path.join(self.folder(index["id"]), "images")
        os.makedirs(folder, exist_ok=True)
        try:
            with Image.open(source) as im:
                if getattr(im, "is_animated", False) and im.format == "GIF" \
                        and os.path.getsize(source) <= MAX_IMAGE_BYTES:
                    name = _new_id() + ".gif"
                    shutil.copyfile(source, os.path.join(folder, name))
                else:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((MAX_SIDE, MAX_SIDE))
                    clear = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
                    name = _new_id() + (".png" if clear else ".jpg")
                    im.convert("RGBA" if clear else "RGB").save(os.path.join(folder, name),
                                                                quality=88)
        except (OSError, Image.DecompressionBombError) as e:
            raise ValueError(f"Not a picture: {os.path.basename(source)} ({e})")
        entry["images"].append(name)
        self.save(index)
        return name

    def remove_image(self, index, entry, name):
        entry["images"].remove(name)
        self._forget(index, name)
        self.save(index)

    def _forget(self, index, name):
        try:
            os.remove(self.image_path(index, name))
        except OSError:
            pass

    # -- charts ----------------------------------------------------------
    def chart(self, index, field, limit=30):
        """("numbers", [(title, value)] biggest first) when most of the field is numbers,
        else ("counts", [(value, how many)] most common first)."""
        filled = [(e["title"], e["values"].get(field, "").strip()) for e in index["entries"]]
        filled = [(t, v) for t, v in filled if v]
        numbers = [(t, number(v)) for t, v in filled if number(v) is not None]
        if filled and len(numbers) * 3 >= len(filled) * 2:
            return "numbers", sorted(numbers, key=lambda r: -r[1])[:limit]
        counts = {}
        for _title, value in filled:
            key = value.lower()
            counts[key] = (counts.get(key, (value, 0))[0], counts.get(key, (value, 0))[1] + 1)
        return "counts", sorted(counts.values(), key=lambda r: (-r[1], r[0].lower()))[:limit]

    def best(self, index, field):
        """The largest number in a field, for drawing one entry's stat as a bar."""
        values = [number(e["values"].get(field, "")) for e in index["entries"]]
        return max((v for v in values if v is not None and v > 0), default=0)

    # -- in and out ------------------------------------------------------
    def _new_path(self, index, folder, ext):
        """A file name for an export that overwrites nothing."""
        os.makedirs(folder, exist_ok=True)
        stem = re.sub(r"[^\w .-]+", "_", index["name"]).strip(" .") or "index"
        path, n = os.path.join(folder, stem + ext), 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(folder, f"{stem} ({n}){ext}")
        return path

    def export_json(self, index, folder):
        """The data alone (no pictures), readable by anything and importable again."""
        path = self._new_path(index, folder, ".json")
        keep = ("title", "values", "text", "notes", "source")
        write_json_atomic(path, {"name": index["name"], "fields": index["fields"],
                                 "entries": [{k: e[k] for k in keep} for e in index["entries"]]})
        return path

    def export_csv(self, index, folder):
        """A table for spreadsheets: one row per entry."""
        def safe(value):
            # text from a web page must not run as a formula when a spreadsheet opens it
            risky = value[:1] in ("=", "@") or (value[:1] in ("+", "-") and value[1:2] != " "
                                                and number(value.lstrip("+")) is None)
            return "'" + value if risky else value

        path = self._new_path(index, folder, ".csv")
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            out = csv.writer(f)
            out.writerow([safe(h) for h in ["Name", *index["fields"], "Description", "Notes", "Source"]])
            for e in index["entries"]:
                out.writerow([safe(v) for v in [e["title"], *(e["values"][f] for f in index["fields"]),
                                                e["text"], e["notes"], e["source"]]])
        return path

    def export(self, index, folder):
        """One .srbindex file, pictures included, in `folder`."""
        path = self._new_path(index, folder, EXPORT_EXT)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("index.json", json.dumps(
                {k: index[k] for k in ("name", "made", "fields", "entries")},
                ensure_ascii=False, indent=1))
            for entry in index["entries"]:
                for name in entry["images"]:
                    source = self.image_path(index, name)
                    if os.path.isfile(source):
                        z.write(source, "images/" + name)
        return path

    def import_file(self, path):
        """A new index from a .srbindex or a .json file. ValueError says why not."""
        if path.lower().endswith(".json"):
            name = os.path.splitext(os.path.basename(path))[0].replace("_", " ")
            try:                                    # our own export says its name
                if os.path.getsize(path) <= MAX_INDEX_BYTES:
                    with open(path, encoding="utf-8-sig") as f:
                        data = json.load(f)
                    if isinstance(data, dict) and isinstance(data.get("name"), str):
                        name = data["name"].strip() or name
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError):
                pass                                # import_json says what is wrong
            return self.import_json(path, name)
        try:
            return self._import_zip(path)
        except (OSError, zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError) as e:
            raise ValueError(f"This is not an index file ({e}).")

    def import_json(self, path, name, fields=None):
        try:
            if os.path.getsize(path) > MAX_INDEX_BYTES:
                raise ValueError("This file is too large.")
            with open(path, encoding="utf-8-sig") as f:
                found, entries = entries_from_json(json.load(f))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
            raise ValueError(f"Could not read this file ({e}).")
        return self.create(name, fields or found, entries)

    def _import_zip(self, path):
        with zipfile.ZipFile(path) as z:
            sizes = {i.filename: i.file_size for i in z.infolist()}
            if sum(sizes.values()) > MAX_IMPORT_BYTES or sizes.get("index.json", 0) > MAX_INDEX_BYTES:
                raise ValueError("This index is too large.")
            try:
                raw = json.loads(z.read("index.json").decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
                raise ValueError(f"This index is damaged ({e}).")
            if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
                raise ValueError("This is not an index file.")
            fields = field_list(raw.get("fields") or [])
            entries = [_entry(e, fields) for e in raw["entries"]]
            index = self.create(_text(raw.get("name"), 80) or "Imported", fields)
            folder = os.path.join(self.folder(index["id"]), "images")
            os.makedirs(folder, exist_ok=True)
            try:
                for entry in entries:
                    kept = []
                    for name in entry["images"]:      # only names _entry allowed: no paths
                        if 0 < sizes.get("images/" + name, 0) <= MAX_IMAGE_BYTES:
                            with z.open("images/" + name) as src, \
                                    open(os.path.join(folder, name), "wb") as dst:
                                shutil.copyfileobj(src, dst)
                            kept.append(name)
                    entry["images"] = kept
                index["entries"] = entries
                self.save(index)
            except BaseException:
                self.delete(index["id"])
                raise
        return index
