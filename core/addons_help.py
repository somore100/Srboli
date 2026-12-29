# core/addons_help.py - read a program's --help text into commands and options, so a screen
# with fields and tick boxes can be built for it. Knows the usual layouts (argparse, click,
# clap, commander) and makes a fair guess at hand-written ones; what it misses can still be
# typed into the "extra arguments" box.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import re

_HEAD = re.compile(r"^\s{0,2}([A-Za-z][A-Za-z ]*?)\s*:\s*$")
_FLAG = r"--?[A-Za-z0-9?][\w-]*"
_VALUE = r"(?:<[^>]+>|\[[^\]]*\]|\{[^}]*\}|[A-Z][A-Z0-9_|.]*(?![a-z])\.{0,3})"
# "-o, --output <FILE>   text"  /  "--format {a,b}"  /  "--flag / --no-flag"
_OPTION = re.compile(rf"^\s*\[?({_FLAG})(?:[ =]({_VALUE}))?"
                     rf"(?:\s*(?:,|/|\|)\s*({_FLAG})(?:[ =]({_VALUE}))?)?\]?(.*)$")
# signs that "<program> <command> --help" only prints help and does not run the command
_SAFE_HELP = ("show this help message", "print help", "show this message and exit",
              "display help for command")


def safe_to_ask_subcommands(text):
    low = text.lower()
    return any(sign in low for sign in _SAFE_HELP)


def _kind(value):
    word = re.sub(r"[<>\[\]{}. ]", "", value).upper()
    if any(k in word for k in ("DIR", "FOLDER")):
        return "folder"
    if any(k in word for k in ("FILE", "PATH")):
        return "file"
    return "text"


def _choices(value, text):
    m = re.search(r"\[possible values: ([^\]]+)\]", text)
    if m:
        return [c.strip() for c in m.group(1).split(",") if c.strip()]
    if value.startswith("{"):
        return [c.strip() for c in value[1:-1].split(",") if c.strip()]
    if value.startswith("[") and "|" in value:
        return [c.strip() for c in value[1:-1].split("|") if c.strip()]
    return []


def option(line):
    """The option a help line describes, or None."""
    m = _OPTION.match(line)
    if not m:
        return None
    first, v1, second, v2, rest = m.groups()
    if rest and not rest[0].isspace():              # "--x.y" or prose starting with a dash
        return None
    flags = [f for f in (first, second) if f]
    value = v2 or v1 or ""
    name = next((f for f in flags if f.startswith("--") and not f.startswith("--no-")), flags[0])
    if name in ("--help", "-h", "--version", "-V"):
        return None
    help_text = rest.strip()
    choices = _choices(value, help_text)
    return {"name": name, "value": value, "choices": choices, "help": help_text,
            "kind": "choice" if choices else (_kind(value) if value else "flag"),
            "positional": False, "required": False}


def _positional(token, help_text=""):
    bare = token.strip("<>[]").rstrip(".")
    if not bare or bare.lower() in ("options", "option", "command", "commands", "args", "flags"):
        return None
    choices = _choices(token, help_text)
    return {"name": bare, "value": token, "choices": choices, "help": help_text,
            "kind": "choice" if choices else _kind(bare), "positional": True,
            "required": not token.startswith("["), "many": token.endswith("...")}


def parse(text):
    """{"about": str, "commands": [{"name", "help", "fields": [...]}], "fields": [...]}"""
    lines = text.expandtabs().splitlines()
    about, fields, commands = [], [], []
    section, usage, seen_head = "", "", False
    base = None                             # indent of the command names
    last = None                             # what a wrapped description belongs to
    for line in lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if stripped.lower().startswith("usage:"):
            usage, seen_head, section = stripped[6:].strip(), True, "usage"
            continue
        head = _HEAD.match(line)
        if head:
            section, seen_head, base, last = head.group(1).lower(), True, None, None
            continue
        if not stripped:
            last = None
            if section == "usage":
                section = ""
            continue
        if not seen_head:
            about.append(stripped)
            continue
        under = last is not None and "fields" in last and base is not None and indent > base
        if "command" in section and not stripped.startswith("{") \
                and (under or not stripped.startswith("-")):
            base = indent if base is None else base
            if indent <= base:
                parts = stripped.split()
                name = parts[0].rstrip(",")
                if re.match(r"^[a-z][\w:-]*$", name) and name != "help":
                    gap = re.split(r"\s{2,}", stripped, maxsplit=1)
                    entry = {"name": name, "help": gap[1] if len(gap) > 1 else "", "fields": []}
                    for token in re.findall(r"(<[^>]+>|\[[^\]]+\]|\"[A-Z_ ]+\")", gap[0]):
                        if token.startswith("[-") or token.startswith("[--"):
                            found = option(token.strip("[]"))
                        else:
                            found = _positional(token.replace('"', "<", 1).replace('"', ">")
                                                if token.startswith('"') else token)
                        if found:
                            entry["fields"].append(found)
                    commands.append(entry)
                    last = entry
                else:
                    last = None
            elif last is not None:
                found = option(stripped)
                if found and "fields" in last:          # an option listed under its command
                    last["fields"].append(found)
                elif not last["help"]:
                    last["help"] = stripped
            continue
        found = option(line) if stripped.startswith(("-", "[-")) else None
        if found:
            fields.append(found)
            last = found
            continue
        if section in ("arguments", "positional arguments", "args"):
            m = re.match(r"^(<[^>]+>(?:\.\.\.)?|\[[^\]]+\](?:\.\.\.)?|\{[^}]+\}|[A-Za-z_][\w-]*)"
                         r"(?:\s{2,}(.*))?$", stripped)
            if m and m.group(1).startswith("{"):        # argparse: the subcommands follow
                section, base = "commands", None
                continue
            found = _positional(m.group(1), m.group(2) or "") if m else None
            if found:
                if section != "arguments" or not m.group(1).startswith(("<", "[")):
                    found["required"] = True
                fields.append(found)
                last = found
                continue
        if last is not None and indent > 8 and "help" in last:  # a wrapped description
            last["help"] = (last["help"] + " " + stripped).strip()
            if not last.get("choices"):
                last["choices"] = _choices(last.get("value", ""), last["help"])
                if last["choices"]:
                    last["kind"] = "choice"
    if not commands and not any(f["positional"] for f in fields):
        for token in re.findall(r"(<[^>]+>(?:\.\.\.)?|\[[A-Z][A-Z_]*\](?:\.\.\.)?)",
                                re.sub(r"\[?-\S+(?: <[^>]+>)?\]?", "", usage)):
            found = _positional(token)
            if found:
                fields.append(found)
    for c in commands:                      # click writes choices as [a|b|c]
        for f in c["fields"]:
            f.setdefault("many", False)
    return {"about": " ".join(about)[:300], "commands": commands, "fields": fields}
