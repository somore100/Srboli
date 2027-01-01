# core/cli_docs.py - the commands document, made from the command table itself, so it
# cannot drift. `python3 -m core.cli_docs` rewrites docs/COMMANDS.md; the app shows
# the same text. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from core import cli

START = [
    ("Open the app", "main.py"),
    ("Open one tool", "main.py --open drawing"),
    ("Open files", "main.py song.mp3"),
    ("Test the tools (report file optional)", "main.py --functest report.txt"),
    ("Check that every screen loads", "main.py --selftest"),
]

MCP = [
    "MCP lets an AI app (Claude Desktop, Claude Code and others) use the commands below.",
    "You only need it if you want an AI to work with your files. It is off until you",
    "switch it on (in the app: Settings, AI apps (MCP)), and the AI can never change",
    "these settings. The same from a terminal:",
    "",
    "    main.py --cli mcp-enable",
    "    main.py --cli mcp-allow all-readonly      (or one command name)",
    "    main.py --cli mcp-allow split             (commands that create files: by name)",
    "    main.py --cli mcp-writes on               (needed for those)",
    "    main.py --cli mcp-allow-folder ~/Documents",
    "    main.py --cli mcp-status",
    "",
    "The app's AI apps (MCP) page shows what to put in the AI app, ready to copy:",
    "the program that starts Srboli, then --mcp.",
]


def _usage(c):
    parts = [c["name"]]
    for a in c["args"]:
        if a.get("hidden"):
            continue
        name = a["name"]
        if not name.startswith("--"):
            parts.append(name.upper())
        elif a.get("required"):
            parts.append(f"{name} {name[2:].upper()}")
    return " ".join(parts)


def markdown(program=None):
    """`program`: how this copy is started, for the app; None for the file in the project."""
    cli.build_parser()                       # registers the mcp-* commands too
    intro = ["From the source folder put `.venv/bin/python3` in front; a downloaded build",
             "is its own program, so `main.py` becomes the program's name.",
             "This file is generated: `python3 -m core.cli_docs`."]
    if program:
        intro = ["These are written for the copy of Srboli you are using now."]
    lines = ["# Srboli commands", "", *intro, "", "## Starting Srboli", ""]
    lines += [f"- {what}: `{how}`" for what, how in START]
    lines += ["", "## Command line (`main.py --cli ...`)", "",
              "Add `--json` for output a program can read. Commands marked *writes* create new",
              "files and never replace one.", ""]
    ai = [c for c in cli.COMMANDS.values() if c.get("ai", True)]
    setup = [c for c in cli.COMMANDS.values() if not c.get("ai", True)]
    for title, group in (("Tools", ai), ("Setup", setup)):
        lines += [f"### {title}", ""]
        for c in group:
            lines.append(f"**`{_usage(c)}`**" + (" *writes*" if c["writes"] else "") + "  ")
            lines.append(c["summary"])
            options = [a for a in c["args"] if a["name"].startswith("--")
                       and not a.get("hidden") and not a.get("required")]
            if options:
                lines.append("")
                lines += [f"- `{a['name']}`: {a['help']}" for a in options]
            lines.append("")
    lines += ["## AI apps (MCP)", ""] + MCP
    text = "\n".join(lines) + "\n"
    return text.replace("main.py", program) if program else text


def plain(program=None):
    """The same, without the Markdown marks, for showing in the app."""
    out = []
    for line in markdown(program).splitlines():
        out.append(line.lstrip("#").strip() if line.startswith("#") else
                   line.replace("**", "").replace("`", "").replace("*writes*", "(writes)").rstrip())
    return "\n".join(out)


def path():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "docs", "COMMANDS.md")


if __name__ == "__main__":
    from core import cli_docs as me
    with open(me.path(), "w", encoding="utf-8") as f:
        f.write(me.markdown())
    print("Wrote", me.path())
