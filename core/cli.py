# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Srboli from the command line: `main.py --cli <command> [options]`
(or `python3 -m core.cli <command>`). No Kivy, no window.

    --cli list [--json]                what can be run (--json = a machine-readable schema)
    --cli inspect FILE                 what a file really is, size, dates
    --cli hash FILE [--algo sha256]    checksums
    --cli qr "text" --out code.png     make a QR code
    --cli convert FILE --to jpg        convert a file (never overwrites; --dry-run to preview)
    --cli color "#1a2b3c"              the same colour as HEX / RGB / HSL
    --cli disk FOLDER                  where the space went (read-only)
    --cli calc "2*(3+4)"  |  json FILE [--repair]  |  regex PAT --file F  |  text-stats F  |  diff A B
    --cli cleanup-scan                 junk Cleanup could remove (read-only, never deletes)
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


def command(name, summary, args=(), writes=False, ai=True):
    """Register a command. args: dicts with name ('file' or '--to'), help, and
    optional required / default / choices / type / flag (a switch)."""
    def deco(fn):
        COMMANDS[name] = {"name": name, "summary": summary, "args": list(args),
                          "writes": writes, "ai": ai, "run": fn}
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
         [_arg("path", "file or folder", path=True)])
def _inspect(a):
    from core import file_inspect_core as fi
    try:
        info = fi.inspect(a.path)
    except fi.InspectError as e:
        raise CliError(str(e))
    return fi.report(info), info


@command("hash", "Checksums of a file (md5, sha1, sha256, sha512).",
         [_arg("path", "file", path=True),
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
    _arg("--out", "PNG file to write", required=True, path=True),
    _arg("--level", "error correction", choices=["L", "M"], default="M"),
    _arg("--force", "replace the file if it exists", flag=True, user_only=True)])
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
             _arg("path", "file to convert", path=True),
             _arg("--to", "target extension, e.g. jpg, pdf, mp3", required=True),
             _arg("--out-dir", "folder for the result (default: next to the file)", path=True),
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
         [_arg("path", "folder or drive", path=True)])
def _disk(a):
    from core import disk_usage_core as du
    try:
        res = du.scan(a.path)
    except (OSError, ValueError) as e:
        raise CliError(str(e))
    if res is None:
        raise CliError(f"Not a folder: {a.path}")
    return du.report(res), {"path": res.root.path, "size": res.root.size, "files": res.root.files}


MAX_TEXT = 20 * 1024 * 1024


def _read_text(path):
    path = os.path.expanduser(path)
    if not os.path.isfile(path):
        raise CliError(f"Not a file: {path}")
    if os.path.getsize(path) > MAX_TEXT:
        raise CliError(f"{path} is too big for this command (limit {MAX_TEXT // 1048576} MB).")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as e:
        raise CliError(str(e))


@command("calc", "Work out an arithmetic expression (safe: numbers and + - * / ** % only).",
         [_arg("expression", "e.g. \"2*(3+4)\"")])
def _calc(a):
    from core import safe_math
    try:
        v = safe_math.arith(a.expression)
    except (ValueError, ZeroDivisionError, OverflowError) as e:
        raise CliError(f"Can't work that out: {e}")
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        v = int(v)                      # 2*(3+4) is 14, not 14.0
    return str(v),{"expression": a.expression, "value": v}


@command("json", "Check, pretty-print or minify a JSON file (read-only; prints the result).",
         [_arg("path", "JSON file", path=True),
          _arg("--mode", "what to do", choices=["check", "pretty", "minify"], default="pretty"),
          _arg("--repair", "first fix the usual chatbot slips (code fences, curly quotes, trailing commas)",
               flag=True)])
def _json(a):
    from core import json_repair, regex_json_core as rj
    text = _read_text(a.path)
    notes = []
    if a.repair:
        try:
            value, notes = json_repair.loads_tolerant(text)
        except ValueError as e:
            raise CliError(str(e))
    else:
        value, err = rj.parse(text)
        if err:
            raise CliError(err)
    data = {"valid": True, "repaired": list(notes)}
    if a.mode == "check":
        return "Valid JSON." + (f" Repaired: {', '.join(notes)}" if notes else ""), data
    out = rj.pretty(value) if a.mode == "pretty" else rj.minify(value)
    return out, {**data, "value": value}


@command("regex", "Find regular-expression matches in a file or in text.",
         [_arg("pattern", "the pattern"),
          _arg("--file", "file to search", path=True),
          _arg("--text", "text to search (instead of --file)"),
          _arg("--flags", "i = ignore case, m = multiline, s = dot matches newline", default="")])
def _regex(a):
    from core import regex_json_core as rj
    if (a.file is None) == (a.text is None):
        raise CliError("Give exactly one of --file or --text.")
    text = _read_text(a.file) if a.file else a.text
    res = rj.find_matches(a.pattern, a.flags, text)
    if res["error"]:
        raise CliError(f"Bad pattern: {res['error']}")
    lines = [f"{res['count']} match(es)"]
    lines += [f"{m['start']}-{m['end']}: {m['text']!r}" for m in res["matches"]]
    if res["truncated"]:
        lines.append("... more not shown")
    return "\n".join(lines), res


@command("text-stats", "Counts for a text file: characters, words, lines and the most used words.",
         [_arg("path", "text file", path=True)])
def _text_stats(a):
    from core import text_workbench_core as tw
    text = _read_text(a.path)
    try:
        return tw.stats_report(text), tw.stats(text)
    except tw.TextError as e:
        raise CliError(str(e))


@command("diff", "Compare two text files line by line.",
         [_arg("a", "first file", path=True), _arg("b", "second file", path=True),
          _arg("--ignore-space", "ignore spaces", flag=True),
          _arg("--ignore-case", "ignore upper/lower case", flag=True)])
def _diff(a):
    from core import text_workbench_core as tw
    try:
        report, (added, removed, blocks) = tw.diff_texts(
            _read_text(a.a), _read_text(a.b), ignore_space=a.ignore_space,
            ignore_case=a.ignore_case)
    except tw.TextError as e:
        raise CliError(str(e))
    return report, {"added": added, "removed": removed, "changed_blocks": blocks,
                    "identical": not (added or removed)}


@command("cleanup-scan", "List the junk Srboli's Cleanup could remove and how big it is "
         "(read-only: this never deletes).")
def _cleanup_scan(a):
    from core import cleanup_core as cl
    rows = []
    for r in cl.scan(cl.categories()):
        rows.append({"key": r["key"], "label": r["label"], "files": len(r["files"]),
                     "bytes": r["total"], "default_on": r["default_on"], "note": r["note"]})
    text = "\n".join(f"{r['label']}: {cl.human(r['bytes'])} in {r['files']} file(s)"
                     + ("" if r["default_on"] else "  [off by default]") for r in rows)
    return text or "Nothing to scan on this system.", rows


@command("split", "Split a file or folder into volumes no bigger than a limit (for upload and "
         "attachment limits); join puts them back. Originals are never changed.", writes=True, args=[
             _arg("path", "file or folder to split", path=True),
             _arg("--out-dir", "folder that gets the new folder of volumes", required=True, path=True),
             _arg("--max-mb", "most MB per volume (1 MB = 1,000,000 bytes); default 25"),
             _arg("--count", "a number of volumes instead of a size (files stay whole)"),
             _arg("--max-files", "most files in one volume"),
             _arg("--packing", "folders, or zips", choices=["folder", "store", "normal", "best"],
                  default="normal"),
             _arg("--name", "start of the volume names", default="volume"),
             _arg("--exclude", "names to leave out, e.g. \"*.tmp, Thumbs.db\""),
             _arg("--keep-whole", "never cut a file into parts", flag=True),
             _arg("--dry-run", "only show the plan", flag=True)])
def _split(a):
    from core import volume_core as vc
    src = os.path.abspath(os.path.expanduser(a.path))
    out_dir = os.path.abspath(os.path.expanduser(a.out_dir))
    if not os.path.exists(src):
        raise CliError(f"No such file or folder: {a.path}")
    try:
        count = int(a.count) if a.count else None
        cap = int(a.max_files) if a.max_files else None
        limit = None if count else int(float(a.max_mb or 25) * 1_000_000)
    except (ValueError, OverflowError):
        raise CliError("--max-mb, --count and --max-files take numbers.")
    try:
        plan = vc.make_plan([src], limit=limit, count=count, max_files=cap,
                            keep_whole=a.keep_whole, exclude=a.exclude)
        data = {"files": len(plan["files"]), "volumes": [
            {"files": [vc.piece_name(p) for p in v], "bytes": sum(p["length"] for p in v)}
            for v in plan["volumes"]]}
        if a.dry_run:
            return (f"{data['files']} file(s) in {len(plan['volumes'])} volume(s). Nothing written.",
                    {**data, "dry_run": True})
        if not os.path.isdir(out_dir):
            raise CliError(f"Not a folder: {a.out_dir}")
        out = vc.write(plan, out_dir, a.packing, limit, name=a.name)
    except (vc.VolumeError, OSError) as e:
        raise CliError(str(e))
    return f"Wrote {len(plan['volumes'])} volume(s) to {out}", {**data, "path": out}


@command("join", "Put the volumes made by split back into the original files, and check them.",
         writes=True, args=[
             _arg("path", "folder holding the volumes", path=True),
             _arg("--out-dir", "folder that gets the rebuilt files (default: the volume folder)",
                  path=True)])
def _join(a):
    from core import volume_core as vc
    folder = os.path.abspath(os.path.expanduser(a.path))
    out_dir = os.path.abspath(os.path.expanduser(a.out_dir)) if a.out_dir else folder
    if not os.path.isdir(folder) or not os.path.isdir(out_dir):
        raise CliError("Both the volume folder and the output folder must exist.")
    try:
        out, count = vc.join(folder, out_dir)
    except vc.VolumeError as e:
        raise CliError(str(e))
    return f"Rebuilt and checked {count} file(s) in {out}", {"path": out, "files": count}


@command("upscale", "Make a picture 4x (or 2x) bigger with AI. A new file; needs the upscaler "
         "installed from Image Tools first.", writes=True, args=[
             _arg("path", "picture", path=True),
             _arg("--out-dir", "folder for the result", required=True, path=True),
             _arg("--kind", "what the picture is", choices=["photo", "drawing"], default="photo"),
             _arg("--factor", "how many times bigger", choices=["2", "4"], default="4")])
def _upscale(a):
    from core import upscale_core as up
    src = os.path.abspath(os.path.expanduser(a.path))
    out_dir = os.path.abspath(os.path.expanduser(a.out_dir))
    if not os.path.isfile(src) or not os.path.isdir(out_dir):
        raise CliError("Give an existing picture and an existing output folder.")
    model = up.MODELS["Photos" if a.kind == "photo" else "Drawings and anime"]
    try:
        out, (w, h) = up.upscale(src, out_dir, model, int(a.factor))
    except (up.UpscaleError, OSError, ValueError) as e:
        raise CliError(str(e))
    return f"Wrote {out} ({w} x {h})", {"path": out, "width": w, "height": h}


@command("list", "List the commands.", ai=False, args=[_arg("--json", "ignored here: use the global --json", flag=True, hidden=True)])
def _list(a):
    rows = [{"name": c["name"], "summary": c["summary"], "writes": c["writes"],
             "args": [{k: v for k, v in x.items() if k != "hidden"} for x in c["args"] if not x.get("hidden")]}
            for c in sorted(COMMANDS.values(), key=lambda c: c["name"])]
    text = "\n".join(f"{r['name']:9} {r['summary']}" + ("  [writes files]" if r["writes"] else "")
                     for r in rows)
    return text, rows


# ---------- plumbing ----------

def build_parser():
    from core import mcp_server  # noqa: F401  (registers the mcp-* setup commands)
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
    from core import cli as _cli          # one module copy, so mcp-* commands register on it
    sys.exit(_cli.main())
