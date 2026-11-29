"""Srboli from the command line: `main.py --cli <command> [options]`
(or `python3 -m core.cli <command>`). No Kivy, no window.

    --cli list [--json]                what can be run (--json = a machine-readable schema)
    --cli inspect FILE                 what a file really is, size, dates
    --cli hash FILE [--algo sha256]    checksums
    --cli qr "text" --out code.png     make a QR code
    --cli convert FILE --to jpg        convert a file (never overwrites; --dry-run to preview)
    --cli color "#1a2b3c"              the same colour as HEX / RGB / HSL
    --cli disk FOLDER                  where the space went (read-only)
    --cli version

Every command takes --json for output a program or an AI can parse. Exit code 0 =
done, 1 = the command ran but failed (the reason is printed), 2 = bad usage. A
command that writes files never replaces an existing one and only writes where you
point it. The COMMANDS table below is the single list; MCP or a UI can use it too.
"""
import argparse
import json
import os
import sys


class CliError(Exception):
    """A failure to report to the user (exit code 1)."""


COMMANDS = {}


def command(name, summary, args=(), writes=False):
    """Register a command. args: dicts with name ('file' or '--to'), help, and
    optional required / default / choices / type / flag (a switch)."""
    def deco(fn):
        COMMANDS[name] = {"name": name, "summary": summary, "args": list(args),
                          "writes": writes, "run": fn}
        return fn
    return deco


def _arg(name, help, **kw):
    return dict(name=name, help=help, **kw)


# ---------- commands: each returns (text, data) ----------

@command("version", "Print the Srboli version.")
def _version(a):
    from core.version import VERSION
    return f"Srboli {VERSION}", {"version": VERSION}


@command("inspect", "What a file really is, its size, dates and permissions.",
         [_arg("path", "file or folder")])
def _inspect(a):
    from core import file_inspect_core as fi
    try:
        info = fi.inspect(a.path)
    except fi.InspectError as e:
        raise CliError(str(e))
    return fi.report(info), info


@command("hash", "Checksums of a file (md5, sha1, sha256, sha512).",
         [_arg("path", "file"),
          _arg("--algo", "one algorithm instead of all", choices=["md5", "sha1", "sha256", "sha512"])])
def _hash(a):
    from core import file_inspect_core as fi
    path = os.path.expanduser(a.path)
    if not os.path.isfile(path):
        raise CliError(f"Not a file: {a.path}")
    algos = (a.algo,) if a.algo else fi.HASHES
    try:
        digests = fi.hash_file(path, algos=algos)
    except OSError as e:
        raise CliError(str(e))
    return fi.hash_report(digests), digests


@command("qr", "Make a QR code picture from text.", writes=True, args=[
    _arg("text", "what the code says"),
    _arg("--out", "PNG file to write", required=True),
    _arg("--level", "error correction", choices=["L", "M"], default="M"),
    _arg("--force", "replace the file if it exists", flag=True)])
def _qr(a):
    from core import qr_core
    out = os.path.abspath(os.path.expanduser(a.out))
    if os.path.exists(out) and not a.force:
        raise CliError(f"{a.out} already exists (use --force to replace it).")
    try:
        matrix = qr_core.make(a.text, a.level)
        qr_core.to_png(matrix, out)
    except (ValueError, ImportError, OSError) as e:
        raise CliError(str(e))
    return f"Wrote {out}", {"path": out, "size": len(matrix)}


@command("convert", "Convert a file to another format (a new file; the original is untouched).",
         writes=True, args=[
             _arg("path", "file to convert"),
             _arg("--to", "target extension, e.g. jpg, pdf, mp3", required=True),
             _arg("--out-dir", "folder for the result (default: next to the file)"),
             _arg("--dry-run", "only say what would happen", flag=True)])
def _convert(a):
    from core import converter_core as cc
    src = os.path.abspath(os.path.expanduser(a.path))
    target = a.to.lower().lstrip(".")
    out_dir = os.path.abspath(os.path.expanduser(a.out_dir)) if a.out_dir else os.path.dirname(src)
    if not os.path.isfile(src):
        raise CliError(f"Not a file: {a.path}")
    if target not in cc.targets_for(src):
        have = ", ".join(cc.targets_for(src)) or "nothing"
        raise CliError(f".{cc.ext_of(src)} can't become .{target}. Possible: {have}")
    why = cc.unavailable_reason(src, target)
    if why:
        raise CliError(why)
    if a.dry_run:
        return (f"Would convert {src} to .{target} in {out_dir}",
                {"dry_run": True, "source": src, "target": target, "out_dir": out_dir})
    try:
        out = cc.convert_file(src, out_dir, target)
    except (cc.ConvertError, OSError) as e:
        raise CliError(str(e))
    return f"Wrote {out}", {"path": out}


@command("color", "Show one colour as HEX, RGB and HSL.", [_arg("value", "#1a2b3c, 1a2b3c, rgb(1,2,3) or 1,2,3")])
def _color(a):
    from core import color_core as cc
    rgb = cc.parse_color(a.value)
    if rgb is None:
        raise CliError(f"Not a colour: {a.value}")
    f = cc.formats(rgb)
    return "\n".join(f"{k}: {v}" for k, v in f.items()), f


@command("disk", "Where the space went in a folder (read-only).",
         [_arg("path", "folder or drive")])
def _disk(a):
    from core import disk_usage_core as du
    try:
        res = du.scan(a.path)
    except (OSError, ValueError) as e:
        raise CliError(str(e))
    if res is None:
        raise CliError(f"Not a folder: {a.path}")
    return du.report(res), {"path": res.root.path, "size": res.root.size, "files": res.root.files}


@command("list", "List the commands.", [_arg("--json", "ignored here: use the global --json", flag=True, hidden=True)])
def _list(a):
    rows = [{"name": c["name"], "summary": c["summary"], "writes": c["writes"],
             "args": [{k: v for k, v in x.items() if k != "hidden"} for x in c["args"] if not x.get("hidden")]}
            for c in sorted(COMMANDS.values(), key=lambda c: c["name"])]
    text = "\n".join(f"{r['name']:9} {r['summary']}" + ("  [writes files]" if r["writes"] else "")
                     for r in rows)
    return text, rows


# ---------- plumbing ----------

def build_parser():
    p = argparse.ArgumentParser(prog="srboli --cli", description="Srboli from the command line.")
    sub = p.add_subparsers(dest="command", metavar="command")
    for c in COMMANDS.values():
        sp = sub.add_parser(c["name"], help=c["summary"], description=c["summary"])
        sp.add_argument("--json", action="store_true", help="print JSON")
        for x in c["args"]:
            if x.get("hidden"):
                continue
            n = x["name"]
            kw = {"help": x["help"]}
            if x.get("flag"):
                kw["action"] = "store_true"
            else:
                for k in ("choices", "default", "required"):
                    if k in x:
                        kw[k] = x[k]
            sp.add_argument(n, **kw)
    return p


def _json_default(o):
    return str(o)


def main(argv=None, out=None, err=None):
    out, err = out or sys.stdout, err or sys.stderr
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    try:
        a = parser.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    if not a.command:
        print(_list(a)[0], file=out)
        return 0
    try:
        text, data = COMMANDS[a.command]["run"](a)
    except CliError as e:
        if getattr(a, "json", False):
            print(json.dumps({"ok": False, "error": str(e)}), file=out)
        else:
            print(f"Error: {e}", file=err)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=err)
        return 1
    if getattr(a, "json", False):
        print(json.dumps({"ok": True, "result": data}, default=_json_default, indent=2), file=out)
    else:
        print(text, file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
