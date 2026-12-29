# core/script_builder_core.py - build a script from steps instead of typing one.
# No UI, no Kivy.
#
# A recipe is a list of steps: {"action": "zip", "values": {"src": "...", ...}}.
# Every action has a few named fields (folder, pattern, ...). generate() turns the
# recipe into a Bash, PowerShell or Python script. Nothing here runs a script: the
# user copies or saves it. Destructive actions default to a "show only" mode that
# prints what they would do.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import shlex

import app_data
from core.jsonio import read_json, write_json_atomic

TARGETS = ["Bash", "PowerShell", "Python"]

SHOW, DO = "Show only (safe)", "Really do it"

# kind: folder | text | rawtext (spaces kept) | number | choice | line
ACTIONS = {
    "zip": {
        "label": "Zip files",
        "about": "Put the files of a folder in one zip archive.",
        "fields": [
            {"key": "src", "label": "Folder", "kind": "folder", "default": "."},
            {"key": "include", "label": "Only files matching", "kind": "text", "default": "*"},
            {"key": "exclude", "label": "Except files matching", "kind": "text", "default": ""},
            {"key": "out", "label": "Zip file name", "kind": "text", "default": "archive.zip"},
        ]},
    "copy": {
        "label": "Copy or move files",
        "about": "Copy (or move) the files of a folder into another folder.",
        "fields": [
            {"key": "src", "label": "From folder", "kind": "folder", "default": "."},
            {"key": "include", "label": "Only files matching", "kind": "text", "default": "*"},
            {"key": "dst", "label": "To folder", "kind": "folder", "default": "backup"},
            {"key": "mode", "label": "Copy or move", "kind": "choice", "default": "Copy",
             "options": ["Copy", "Move"]},
            {"key": "existing", "label": "If the file is already there", "kind": "choice",
             "default": "Skip it", "options": ["Skip it", "Replace it"]},
        ]},
    "delete_old": {
        "label": "Delete old files",
        "about": "Remove files nobody touched for a number of days.",
        "fields": [
            {"key": "src", "label": "Folder", "kind": "folder", "default": "."},
            {"key": "include", "label": "Only files matching", "kind": "text", "default": "*.tmp"},
            {"key": "days", "label": "Older than (days)", "kind": "number", "default": "30"},
            {"key": "mode", "label": "What to do", "kind": "choice", "default": SHOW,
             "options": [SHOW, DO]},
        ]},
    "rename": {
        "label": "Rename files",
        "about": "Add a prefix or suffix to file names, or replace text in them.",
        "fields": [
            {"key": "src", "label": "Folder", "kind": "folder", "default": "."},
            {"key": "include", "label": "Only files matching", "kind": "text", "default": "*"},
            {"key": "how", "label": "How", "kind": "choice", "default": "Add a prefix",
             "options": ["Add a prefix", "Add a suffix", "Replace text"]},
            {"key": "text", "label": "Text (prefix, suffix, or the text to replace)",
             "kind": "rawtext", "default": "new_"},
            {"key": "with", "label": "Replace with (only for Replace text)", "kind": "rawtext",
             "default": ""},
        ]},
    "list": {
        "label": "List files into a text file",
        "about": "Write the names of the files in a folder to a text file.",
        "fields": [
            {"key": "src", "label": "Folder", "kind": "folder", "default": "."},
            {"key": "include", "label": "Only files matching", "kind": "text", "default": "*"},
            {"key": "out", "label": "Text file name", "kind": "text", "default": "files.txt"},
        ]},
    "custom": {
        "label": "My own line",
        "about": "A line of your own, copied into the script as it is.",
        "fields": [
            {"key": "line", "label": "Line", "kind": "line", "default": "echo done"},
        ]},
}


def defaults(action):
    return {f["key"]: f["default"] for f in ACTIONS[action]["fields"]}


def new_step(action, values=None):
    if action not in ACTIONS:
        raise ValueError(f"Unknown action {action!r}")
    step = {"action": action, "values": defaults(action)}
    clean = clean_values(action, values or {})
    step["values"].update(clean)
    return step


def clean_values(action, values):
    """Keep only known fields; a choice must be one of its options; a number a number."""
    out = {}
    for f in ACTIONS[action]["fields"]:
        if f["key"] not in values:
            continue
        v = values[f["key"]]
        v = "" if v is None else str(v) if f["kind"] in ("line", "rawtext") else str(v).strip()
        if f["kind"] == "rawtext":
            v = v.replace("\n", "").replace("\r", "")
        if f["kind"] == "choice":
            if v not in f["options"]:
                low = {o.lower(): o for o in f["options"]}
                v = low.get(v.lower(), f["default"])
        elif f["kind"] == "number":
            try:
                v = str(max(0, int(float(v))))
            except ValueError:
                v = f["default"]
        elif f["kind"] == "folder" and not v:
            v = f["default"]
        out[f["key"]] = v
    return out


def describe(step):
    """One short line for a step: 'Zip files: * in . -> archive.zip'."""
    a, v = step["action"], step["values"]
    if a == "zip":
        return f"Zip {v['include'] or '*'} in {v['src']} into {v['out']}"
    if a == "copy":
        return f"{v['mode']} {v['include'] or '*'} from {v['src']} to {v['dst']}"
    if a == "delete_old":
        return f"{'Delete' if v['mode'] == DO else 'Show'} {v['include'] or '*'} older than {v['days']} days in {v['src']}"
    if a == "rename":
        return f"{v['how']} \"{v['text']}\" on {v['include'] or '*'} in {v['src']}"
    if a == "list":
        return f"List {v['include'] or '*'} in {v['src']} into {v['out']}"
    return v.get("line", "")


# ---------- quoting ----------
def _sh(s):
    return shlex.quote(str(s))


def _ps(s):
    return "'" + str(s).replace("'", "''") + "'"


def _py(s):
    return repr(str(s))


def _pats(text):
    """'*.tmp, *.bak' -> ['*.tmp', '*.bak'] (empty -> [])."""
    return [p.strip() for p in str(text or "").replace(";", ",").split(",") if p.strip()]


# ---------- Bash ----------
def _bash_find_names(pats):
    if not pats:
        return ""
    parts = " -o ".join(f"-name {_sh(p)}" for p in pats)
    return f"\\( {parts} \\)" if len(pats) > 1 else parts


def _bash(step):
    a, v = step["action"], step["values"]
    inc = _pats(v.get("include", "*")) or ["*"]
    if a == "zip":
        exc = _pats(v["exclude"])
        x = (" -x " + " ".join(_sh(p) for p in exc)) if exc else ""
        i = " -i " + " ".join(_sh(p) for p in inc) if inc != ["*"] else ""
        return [f"OUT=$(realpath -m {_sh(v['out'])})",
                f"(cd {_sh(v['src'])} && zip -r -q \"$OUT\" .{i}{x})",
                f"echo \"Made $OUT\""]
    if a == "copy":
        verb = "mv" if v["mode"] == "Move" else "cp"
        flag = "" if v["existing"] == "Replace it" else "-n "
        return [f"mkdir -p {_sh(v['dst'])}",
                f"find {_sh(v['src'])} -maxdepth 1 -type f {_bash_find_names(inc)} "
                f"-exec {verb} {flag}{{}} {_sh(v['dst'] + '/')} \\;"]
    if a == "delete_old":
        act = "-delete" if v["mode"] == DO else "-print"
        pre = "" if v["mode"] == DO else 'echo "Would delete:"; '
        return [f"{pre}find {_sh(v['src'])} -type f {_bash_find_names(inc)} "
                f"-mtime +{int(v['days'])} {act}"]
    if a == "rename":
        text, rep = v["text"], v["with"]
        if v["how"] == "Add a suffix":
            body = ['  ext=""; case "$b" in *.*) ext=".${b##*.}"; stem="${b%.*}";; *) stem="$b";; esac',
                    f'  new="$d/${{stem}}"{_sh(text)}"$ext"']
        elif v["how"] == "Add a prefix":
            body = [f'  new="$d/"{_sh(text)}"$b"']
        else:
            body = ['  stem="$b"', f'  from={_sh(text)}; to={_sh(rep)}',
                    '  new="$d/${stem//"$from"/"$to"}"']
        return ([f"find {_sh(v['src'])} -maxdepth 1 -type f {_bash_find_names(inc)} -print0 "
                 "| while IFS= read -r -d '' f; do",
                 '  d=$(dirname "$f"); b=$(basename "$f")'] + body +
                ['  if [ "$new" != "$f" ] && [ ! -e "$new" ]; then mv -- "$f" "$new"; fi',
                 "done"])
    if a == "list":
        return [f"find {_sh(v['src'])} -maxdepth 1 -type f {_bash_find_names(inc)} "
                f"-printf '%f\\n' | sort > {_sh(v['out'])}"]
    return [v["line"]]


# ---------- PowerShell ----------
def _ps_filter(pats):
    return "@(" + ", ".join(_ps(p) for p in pats) + ")"


def _powershell(step):
    a, v = step["action"], step["values"]
    inc = _pats(v.get("include", "*")) or ["*"]
    if a == "zip":
        exc = _pats(v["exclude"])
        e = f" -Exclude {_ps_filter(exc)}" if exc else ""
        gci = (f"Get-ChildItem -Path {_ps(v.get('src', '.'))} -File -Recurse "
               f"-Include {_ps_filter(inc)}")
        return [f"{gci}{e} | "
                f"Compress-Archive -DestinationPath {_ps(v['out'])} -Force",
                f"Write-Host 'Made' {_ps(v['out'])}"]
    # -Include only works with a wildcard path, so use \* in the folder
    gci = (f"Get-ChildItem -Path (Join-Path {_ps(v.get('src', '.'))} '*') -File "
           f"-Include {_ps_filter(inc)}")
    if a == "copy":
        cmd = "Move-Item" if v["mode"] == "Move" else "Copy-Item"
        force = " -Force" if v["existing"] == "Replace it" else ""
        skip = "" if force else (f" if (Test-Path -LiteralPath (Join-Path {_ps(v['dst'])} $_.Name)) "
                                 "{ return }")
        return [f"New-Item -ItemType Directory -Force -Path {_ps(v['dst'])} | Out-Null",
                f"{gci} | ForEach-Object {{{skip} {cmd} -LiteralPath $_.FullName "
                f"-Destination {_ps(v['dst'])}{force} }}"]
    if a == "delete_old":
        sel = (f"{gci} -Recurse | Where-Object {{ $_.LastWriteTime -lt "
               f"(Get-Date).AddDays(-{int(v['days'])}) }}")
        if v["mode"] == DO:
            return [f"{sel} | Remove-Item"]
        return ["Write-Host 'Would delete:'", f"{sel} | ForEach-Object {{ $_.FullName }}"]
    if a == "rename":
        text, rep = v["text"], v["with"]
        if v["how"] == "Add a prefix":
            nn = f"({_ps(text)} + $_.Name)"
        elif v["how"] == "Add a suffix":
            nn = f"($_.BaseName + {_ps(text)} + $_.Extension)"
        else:
            nn = f"$_.Name.Replace({_ps(text)}, {_ps(rep)})"
        return [f"{gci} | ForEach-Object {{ $new = {nn}; "
                f"if ($new -ne $_.Name -and -not (Test-Path -LiteralPath (Join-Path $_.DirectoryName $new))) "
                f"{{ Rename-Item -LiteralPath $_.FullName -NewName $new }} }}"]
    if a == "list":
        return [f"{gci} | ForEach-Object {{ $_.Name }} | Sort-Object | Set-Content {_ps(v['out'])}"]
    return [v["line"]]


# ---------- Python ----------
def _python(step):
    a, v = step["action"], step["values"]
    inc = _pats(v.get("include", "*")) or ["*"]
    if a == "zip":
        return [f"with zipfile.ZipFile({_py(v['out'])}, 'w', zipfile.ZIP_DEFLATED) as z:",
                f"    for p in files({_py(v['src'])}, {inc!r}, {_pats(v['exclude'])!r}, recursive=True):",
                f"        z.write(p, os.path.relpath(p, {_py(v['src'])}))",
                f"print('Made', {_py(v['out'])})"]
    if a == "copy":
        verb = "shutil.move" if v["mode"] == "Move" else "shutil.copy2"
        out = [f"os.makedirs({_py(v['dst'])}, exist_ok=True)",
               f"for p in files({_py(v['src'])}, {inc!r}):",
               f"    target = os.path.join({_py(v['dst'])}, os.path.basename(p))"]
        if v["existing"] != "Replace it":
            out.append("    if os.path.exists(target): continue")
        out.append(f"    {verb}(p, target)")
        return out
    if a == "delete_old":
        out = [f"limit = time.time() - {int(v['days'])} * 86400",
               f"for p in files({_py(v['src'])}, {inc!r}, recursive=True):",
               "    if os.path.getmtime(p) < limit:"]
        if v["mode"] == DO:
            out.append("        os.remove(p)")
        else:
            out.append("        print('Would delete:', p)")
        return out
    if a == "rename":
        text, rep = v["text"], v["with"]
        if v["how"] == "Add a prefix":
            new = f"{_py(text)} + name"
        elif v["how"] == "Add a suffix":
            new = f"stem + {_py(text)} + ext"
        else:
            new = f"name.replace({_py(text)}, {_py(rep)})"
        return [f"for p in files({_py(v['src'])}, {inc!r}):",
                "    folder, name = os.path.split(p)",
                "    stem, ext = os.path.splitext(name)",
                f"    new = os.path.join(folder, {new})",
                "    if new != p and not os.path.exists(new):",
                "        os.rename(p, new)"]
    if a == "list":
        return [f"with open({_py(v['out'])}, 'w') as f:",
                f"    for p in sorted(files({_py(v['src'])}, {inc!r})):",
                "        f.write(os.path.basename(p) + '\\n')"]
    return [v["line"]]


HEADERS = {
    "Bash": ["#!/usr/bin/env bash", "set -euo pipefail", ""],
    "PowerShell": ["$ErrorActionPreference = 'Stop'", ""],
    "Python": ["#!/usr/bin/env python3", "import fnmatch, os, shutil, time, zipfile", "",
               "def files(folder, include=('*',), exclude=(), recursive=False):",
               "    \"\"\"Paths of the files in `folder` that match, and do not match `exclude`.\"\"\"",
               "    for root, dirs, names in os.walk(folder):",
               "        for n in sorted(names):",
               "            if any(fnmatch.fnmatch(n, p) for p in include) and \\",
               "               not any(fnmatch.fnmatch(n, p) for p in exclude):",
               "                yield os.path.join(root, n)",
               "        if not recursive:",
               "            break",
               ""],
}
GEN = {"Bash": _bash, "PowerShell": _powershell, "Python": _python}


def generate(steps, target="Bash"):
    """The whole script as text."""
    if target not in GEN:
        raise ValueError(f"Unknown target {target!r}")
    lines = list(HEADERS[target])
    if not steps:
        lines.append("# (no steps yet)")
    for i, st in enumerate(steps, 1):
        lines.append(f"# {i}. {describe(st)}" if st["action"] != "custom" else f"# {i}. my own line")
        lines += GEN[target](st)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def default_target(platform_name):
    p = (platform_name or "").lower()
    return "PowerShell" if p.startswith("win") else "Bash"


def extension(target):
    return {"Bash": ".sh", "PowerShell": ".ps1", "Python": ".py"}[target]


# ---------- remembered values ("presets") and the last recipe ----------
MAX_PRESETS = 8


def _path():
    return os.path.join(app_data.subdir("config"), "script_builder.json")


def load_state():
    raw = read_json(_path(), {})
    raw = raw if isinstance(raw, dict) else {}
    steps = []
    for st in raw.get("steps", []) if isinstance(raw.get("steps"), list) else []:
        try:
            steps.append(new_step(st["action"], st.get("values")))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    presets = raw.get("presets") if isinstance(raw.get("presets"), dict) else {}
    presets = {k: [str(x) for x in v][:MAX_PRESETS] for k, v in presets.items()
               if isinstance(v, list)}
    target = raw.get("target") if raw.get("target") in TARGETS else ""
    return {"steps": steps, "presets": presets, "target": target}


def save_state(steps, presets, target):
    try:
        write_json_atomic(_path(), {"steps": steps, "presets": presets, "target": target})
        return True
    except Exception:
        return False


def remember(presets, action, key, value):
    """Put a value at the front of that field's list of recent values (in place)."""
    value = str(value).strip()
    if not value:
        return presets
    slot = f"{action}.{key}"
    lst = [x for x in presets.get(slot, []) if x != value]
    presets[slot] = ([value] + lst)[:MAX_PRESETS]
    return presets


def presets_for(presets, action, field):
    """Values to offer for a field: its choices, or what was used before + the default."""
    if field["kind"] == "choice":
        return list(field["options"])
    seen = list(presets.get(f"{action}.{field['key']}", []))
    if field["default"] and field["default"] not in seen:
        seen.append(field["default"])
    return seen


# ---------- AI: steps from plain words ----------
def ai_prompt():
    lines = ["You turn a request into steps for a script builder. Reply with ONLY a JSON "
             'object: {"steps": [{"action": "<name>", "values": {...}}]}. '
             "Use only these actions and field names; leave out fields you don't need.", ""]
    for name, a in ACTIONS.items():
        fields = []
        for f in a["fields"]:
            extra = f" one of {f['options']}" if f["kind"] == "choice" else ""
            fields.append(f'"{f["key"]}" ({f["label"]}{extra})')
        lines.append(f'- "{name}": {a["about"]} Fields: ' + "; ".join(fields))
    lines += ["", "Patterns use * as a wildcard (for example *.jpg); several patterns are "
              "separated by commas. For anything destructive prefer the safe 'show only' choice "
              "unless the user clearly asked to really do it."]
    return "\n".join(lines)


def steps_from_text(text):
    """Steps from an AI answer (tolerant of fences and chatter). Raises ValueError."""
    from core import ai_core
    obj = ai_core.extract_json(text)
    if not obj or not isinstance(obj.get("steps"), list):
        raise ValueError("The AI's answer had no steps in it.")
    steps = []
    for st in obj["steps"]:
        if isinstance(st, dict) and st.get("action") in ACTIONS:
            vals = st.get("values") if isinstance(st.get("values"), dict) else {}
            steps.append(new_step(st["action"], vals))
    if not steps:
        raise ValueError("None of the AI's steps were something this tool can do.")
    return steps


def ai_steps(request, cfg=None):
    """Ask the configured AI for steps. Returns a list of steps. Raises ai_core.AIError."""
    from core import ai_core
    request = (request or "").strip()
    if not request:
        raise ai_core.AIError("Say what the script should do.")
    out = ai_core.chat(ai_prompt(), request, cfg, max_tokens=1200, tool="script_builder")
    try:
        return steps_from_text(out)
    except ValueError as e:
        raise ai_core.AIError(str(e))
