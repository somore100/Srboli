# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Srboli as an MCP server (Model Context Protocol, stdio): lets an AI app call
Srboli's command-line tools. `main.py --mcp` speaks JSON-RPC, one message per line.
No Kivy, no extra packages.

OFF BY DEFAULT, and the user decides everything (the AI cannot change any of it):

    main.py --cli mcp-enable                 switch it on
    main.py --cli mcp-allow inspect          let the AI use one command (or: all-readonly)
    main.py --cli mcp-allow-folder ~/Docs    folders the AI's file arguments must stay inside
    main.py --cli mcp-writes on              also allow commands that create files
    main.py --cli mcp-status                 see it all;  mcp-deny NAME / mcp-disable undo

Rules enforced here, on every call (the file is re-read each time, so changes apply live):
  * only commands in the allowed list exist as tools; commands that write files also need
    "writes on"; the mcp-* setup commands are never offered;
  * any file or folder argument must be inside an allowed folder (none allowed = no file tools);
  * arguments go to the command as data, never through a shell, and a value that starts with
    "-" can't turn into an option;
  * nothing is ever deleted: no command here deletes or overwrites.
Client setup (Claude Desktop, Claude Code, ...): command = path to Srboli / python, args =
["main.py", "--mcp"].
"""
import contextlib
import io
import json
import os
import shlex
import subprocess
import sys

import app_data
from core import cli

PROTOCOL = "2024-11-05"
MAX_OUTPUT = 200_000
DEFAULT_CFG = {"enabled": False, "commands": [], "folders": [], "allow_writes": False}


# ---------- configuration (owned by the user) ----------

def config_path():
    return os.path.join(app_data.subdir("mcp"), "mcp.json")


def load_config():
    cfg = dict(DEFAULT_CFG)
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg["enabled"] = data.get("enabled") is True
            cfg["allow_writes"] = data.get("allow_writes") is True
            cfg["commands"] = [c for c in data.get("commands", []) if isinstance(c, str)]
            cfg["folders"] = [c for c in data.get("folders", []) if isinstance(c, str)]
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    from core.jsonio import write_json_atomic
    write_json_atomic(config_path(), {k: cfg[k] for k in DEFAULT_CFG})


def ai_commands():
    """Commands that may ever be offered to an AI (everything except setup/meta)."""
    return {n: c for n, c in cli.COMMANDS.items() if c.get("ai", True)}


def offered(cfg):
    """{command name: command} the AI can use right now."""
    if not cfg["enabled"]:
        return {}
    out = {}
    for n, c in ai_commands().items():
        if n in cfg["commands"] and (not c["writes"] or cfg["allow_writes"]):
            out[n] = c
    return out


# ---------- how an AI app starts it ----------

def launch_command(environ=None, frozen=None, executable=None):
    """[program, arguments...] that starts this copy of Srboli."""
    environ = os.environ if environ is None else environ
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    executable = executable or sys.executable
    if environ.get("APPIMAGE"):
        return [environ["APPIMAGE"]]
    if frozen:
        return [executable]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [executable, os.path.join(root, "main.py")]


def program_line():
    """The same, as typed in a terminal."""
    command = launch_command()
    if command[0].startswith("/opt/srboli/"):
        return "srboli"                          # the .deb and .rpm put it on the path
    return subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)


def setup_text():
    """What an AI app's settings file wants."""
    program, *args = launch_command()
    return json.dumps({"mcpServers": {"srboli": {"command": program, "args": args + ["--mcp"]}}},
                      indent=2)


# ---------- tools ----------

def _key(arg_name):
    return arg_name.lstrip("-").replace("-", "_")


def tool_name(cmd):
    return "srboli_" + cmd.replace("-", "_")


def tool_def(c):
    props, required = {}, []
    for a in c["args"]:
        if a.get("hidden") or a.get("user_only") or _key(a["name"]) == "json":
            continue
        p = {"type": "boolean" if a.get("flag") else "string", "description": a["help"]}
        if a.get("choices"):
            p["enum"] = list(a["choices"])
        if "default" in a and a["default"] is not None:
            p["default"] = a["default"]
        props[_key(a["name"])] = p
        if a.get("required") or not a["name"].startswith("--") and not a.get("flag"):
            required.append(_key(a["name"]))
    desc = c["summary"] + (" Creates a new file; never replaces one." if c["writes"] else " Read-only.")
    return {"name": tool_name(c["name"]), "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": required,
                            "additionalProperties": False}}


def _inside(path, folders):
    real = os.path.realpath(os.path.expanduser(path))
    for f in folders:
        root = os.path.realpath(os.path.expanduser(f))
        try:
            if os.path.commonpath([real, root]) == root:
                return True
        except ValueError:
            continue
    return False


def build_argv(c, arguments, cfg):
    """(argv, None) for cli.main, or (None, error text). Options first, then "--" and the
    positionals, so a value like "--force" stays a value."""
    known = {_key(a["name"]): a for a in c["args"] if not a.get("hidden") and not a.get("user_only") and _key(a["name"]) != "json"}
    if not isinstance(arguments, dict):
        return None, "arguments must be an object"
    extra = set(arguments) - set(known)
    if extra:
        return None, "unknown argument(s): " + ", ".join(sorted(extra))
    opts, pos = [], []
    for key, a in known.items():
        if key not in arguments or arguments[key] in (None, ""):
            if a.get("required") or (not a["name"].startswith("--") and not a.get("flag")):
                return None, f"missing argument: {key}"
            continue
        v = arguments[key]
        if a.get("flag"):
            if v is True:
                opts.append(a["name"])
            elif v is not False:
                return None, f"{key} must be true or false"
            continue
        if not isinstance(v, str):
            return None, f"{key} must be text"
        if "\x00" in v:
            return None, f"{key} has an invalid character"
        if a.get("choices") and v not in a["choices"]:
            return None, f"{key} must be one of: {', '.join(a['choices'])}"
        if a.get("path"):
            if not cfg["folders"]:
                return None, ("no folder is allowed yet: the user must add one in Srboli's "
                              "Settings, under AI apps (MCP)")
            if not _inside(v, cfg["folders"]):
                return None, f"{key} is outside the folders the user allowed"
        if a["name"].startswith("--"):
            opts += [a["name"], v]
        else:
            pos.append(v)
    argv = [c["name"], "--json"] + opts
    if pos:
        argv += ["--"] + pos
    return argv, None


def call_tool(name, arguments, cfg):
    """(text, is_error)."""
    avail = offered(cfg)
    cmd = next((c for n, c in avail.items() if tool_name(n) == name), None)
    if cmd is None:
        if not cfg["enabled"]:
            return "Srboli's AI access is switched off. The user can turn it on in Srboli's Settings, under AI apps (MCP).", True
        return f"'{name}' is not available (not allowed by the user, or it creates files and writes are off).", True
    argv, bad = build_argv(cmd, arguments or {}, cfg)
    if bad:
        return bad, True
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(io.StringIO()):          # stdout belongs to the protocol
            code = cli.main(argv, out=out, err=err)
    except Exception as e:                                        # a tool bug must not end the server
        return f"The command failed: {e}", True
    text = out.getvalue() or err.getvalue()
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n... (output cut)"
    return text, code != 0


# ---------- JSON-RPC ----------

def _ok(rid, result):
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _err(rid, code, msg):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}


def handle(msg, cfg=None):
    """One decoded JSON-RPC message in, the response dict out (None for notifications)."""
    if not isinstance(msg, dict) or "method" not in msg:
        return _err(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
    method, rid = msg["method"], msg.get("id")
    notification = "id" not in msg
    cfg = cfg or load_config()
    params = msg.get("params") or {}
    if method == "initialize":
        info = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "srboli", "version": _version()}}
        info["instructions"] = ("Each tool runs one Srboli command on the user's files, only inside "
                                "folders they allowed. To split a file for an upload limit use "
                                "srboli_split (try dry_run first), and srboli_join to rebuild.")
        if not cfg["enabled"]:
            info["instructions"] = ("Srboli's AI access is switched off, so no tools are offered. "
                                    "The user turns it on in Srboli's Settings, under AI apps (MCP).")
        return _ok(rid, info)
    if notification:
        return None                                              # e.g. notifications/initialized
    if method == "ping":
        return _ok(rid, {})
    if method == "tools/list":
        tools = [tool_def(c) for _n, c in sorted(offered(cfg).items())]
        return _ok(rid, {"tools": tools})
    if method == "tools/call":
        text, is_err = call_tool(params.get("name", ""), params.get("arguments"), cfg)
        return _ok(rid, {"content": [{"type": "text", "text": text}], "isError": is_err})
    return _err(rid, -32601, f"Method not found: {method}")


def _version():
    try:
        from core.version import VERSION
        return VERSION
    except Exception:
        return "?"


def _stream(stream, number, mode):
    if stream is None:
        return open(number, mode, encoding="utf-8", closefd=False)
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")
    return stream


def serve(stdin=None, stdout=None):
    """Read one JSON message per line until stdin closes. Config is re-read on every message."""
    # a Windows build without a console has no sys.stdin / stdout, only the pipes the
    # AI app gave it; and the protocol is UTF-8 whatever the system's code page is
    stdin = stdin or _stream(sys.stdin, 0, "r")
    stdout = stdout or _stream(sys.stdout, 1, "w")
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            resp = _err(None, -32700, "Parse error")
        else:
            try:
                resp = handle(msg)
            except Exception as e:                               # never let one message end the server
                resp = _err(msg.get("id") if isinstance(msg, dict) else None, -32603, f"Internal error: {e}")
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


# ---------- setup commands (the user's side; never offered to the AI) ----------

def _status_text(cfg):
    lines = [f"AI access: {'ON' if cfg['enabled'] else 'off'}",
             f"Writing commands: {'allowed' if cfg['allow_writes'] else 'not allowed'}",
             "Allowed commands: " + (", ".join(cfg["commands"]) or "none"),
             "Allowed folders: " + (", ".join(cfg["folders"]) or "none (file commands are refused)")]
    avail = ", ".join(sorted(offered(cfg))) or "nothing"
    lines.append("Offered to the AI right now: " + avail)
    return "\n".join(lines)


def _readonly_names():
    return sorted(n for n, c in ai_commands().items() if not c["writes"])


@cli.command("mcp-status", "Show what an AI may do through Srboli's MCP server.", ai=False)
def _mcp_status(a):
    cfg = load_config()
    return _status_text(cfg), {**cfg, "offered": sorted(offered(cfg))}


@cli.command("mcp-enable", "Switch the MCP server on (it starts with no commands allowed).", ai=False)
def _mcp_enable(a):
    cfg = load_config(); cfg["enabled"] = True; save_config(cfg)
    return "AI access is ON. Now choose commands with `mcp-allow` and folders with `mcp-allow-folder`.", cfg


@cli.command("mcp-disable", "Switch the MCP server off.", ai=False)
def _mcp_disable(a):
    cfg = load_config(); cfg["enabled"] = False; save_config(cfg)
    return "AI access is off.", cfg


@cli.command("mcp-allow", "Allow the AI to use a command (or all-readonly).", ai=False,
             args=[cli._arg("name", "command name, or all-readonly")])
def _mcp_allow(a):
    cfg = load_config()
    names = _readonly_names() if a.name == "all-readonly" else [a.name]
    for n in names:
        if n not in ai_commands():
            raise cli.CliError(f"No such command: {n}. Allowed names: {', '.join(sorted(ai_commands()))}")
    cfg["commands"] = sorted(set(cfg["commands"]) | set(names))
    save_config(cfg)
    return _status_text(cfg), cfg


@cli.command("mcp-deny", "Stop the AI from using a command (or all).", ai=False,
             args=[cli._arg("name", "command name, or all")])
def _mcp_deny(a):
    cfg = load_config()
    cfg["commands"] = [] if a.name == "all" else [c for c in cfg["commands"] if c != a.name]
    save_config(cfg)
    return _status_text(cfg), cfg


@cli.command("mcp-allow-folder", "Let the AI's file arguments point inside this folder.", ai=False,
             args=[cli._arg("path", "folder", path=True)])
def _mcp_allow_folder(a):
    folder = os.path.realpath(os.path.expanduser(a.path))
    if not os.path.isdir(folder):
        raise cli.CliError(f"Not a folder: {a.path}")
    if folder in (os.path.sep, os.path.expanduser("~")) or os.path.dirname(folder) == folder:
        raise cli.CliError("Pick a specific folder, not the whole drive or your whole home folder.")
    cfg = load_config()
    cfg["folders"] = sorted(set(cfg["folders"]) | {folder})
    save_config(cfg)
    return _status_text(cfg), cfg


@cli.command("mcp-deny-folder", "Remove an allowed folder (or all).", ai=False,
             args=[cli._arg("path", "folder, or all")])
def _mcp_deny_folder(a):
    cfg = load_config()
    if a.path == "all":
        cfg["folders"] = []
    else:
        folder = os.path.realpath(os.path.expanduser(a.path))
        cfg["folders"] = [f for f in cfg["folders"] if f != folder]
    save_config(cfg)
    return _status_text(cfg), cfg


@cli.command("mcp-writes", "Allow or refuse commands that create files (qr, convert).", ai=False,
             args=[cli._arg("mode", "on or off", choices=["on", "off"])])
def _mcp_writes(a):
    cfg = load_config(); cfg["allow_writes"] = a.mode == "on"; save_config(cfg)
    return _status_text(cfg), cfg


if __name__ == "__main__":
    sys.exit(serve())
