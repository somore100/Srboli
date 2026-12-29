# core/compress_core.py - shorten long text (logs above all) and keep it
# readable. This is not zip: the result is text you can paste into a chat or a
# bug report. No models, no Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import re

MAX_CHARS = 5_000_000
MAX_PERIOD = 60         # longest block looked for when it repeats in a row
MIN_BLOCK = 3           # shortest block worth pointing back to
ALIKE = 0.8             # "Similar lines": share of words that must be equal

# (key, name, what it does)
METHODS = [
    ("best", "Best (try them all)",
     "Tries every method that keeps what the text says, and uses the shortest result."),
    ("row", "Repeats in a row",
     "One copy of lines that follow each other, with how many. Nothing is lost."),
    ("anywhere", "Repeats anywhere",
     "One copy of every line, with how often it appears. Where it was is lost."),
    ("numbers", "Number patterns",
     "Lines that differ only in numbers, times or IDs become one example."),
    ("similar", "Similar lines",
     "Like number patterns, but a few words may differ too."),
    ("blocks", "Repeated blocks",
     "A block that comes back, like an error trace, is shown once."),
    ("loose", "Blocks, ignore numbers",
     "Repeated blocks, even when their numbers or times are different."),
    ("minute", "Fold by minute",
     "For logs with times: each minute's first line and errors, the rest counted."),
    ("errors", "Only errors",
     "Keeps error lines and their traces, drops everything else."),
    ("warnings", "Warnings and errors",
     "Keeps warning and error lines, drops everything else."),
    ("tidy", "Tidy spaces",
     "Removes extra spaces, blank lines and terminal colour codes."),
]

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# the parts of a line that usually differ between two copies of one message
_VARYING = re.compile(r"""
      https?://\S+
    | \b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b
    | \b0x[0-9a-f]+\b
    | \b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,}\b      # hashes, ids
    | \d+(?:[.:,/_-]\d+)*                        # numbers, times, dates, IPs
""", re.IGNORECASE | re.VERBOSE)


def _times(line, n, what=""):
    return f"{line}  ×{n}{what}" if n > 1 else line


def in_a_row(lines):
    out, i, n = [], 0, len(lines)
    while i < n:
        j = i + 1
        while j < n and lines[j] == lines[i]:
            j += 1
        if lines[i].strip():
            out.append(_times(lines[i], j - i))
        else:
            out.extend(lines[i:j])
        i = j
    return out


def _grouped(lines, find_group, what):
    """One line per group, in the order they first appear; blank lines only
    as single separators."""
    order = []                  # [first line, count], or None for a blank
    for line in lines:
        if not line.strip():
            if order and order[-1] is not None:
                order.append(None)
            continue
        group, new = find_group(line)
        if new:
            order.append(group)
        group[1] += 1
    while order and order[-1] is None:
        order.pop()
    return ["" if g is None else _times(g[0], g[1], what) for g in order]


def anywhere(lines):
    seen = {}

    def find(line):
        if line in seen:
            return seen[line], False
        seen[line] = [line, 0]
        return seen[line], True

    return _grouped(lines, find, "")


def similar(lines, alike=ALIKE):
    """Lines match when they have the same number of words and at least
    `alike` of them are equal, after numbers and IDs are blanked out."""
    exact, buckets = {}, {}

    def find(line):
        words = tuple(_VARYING.sub("#", line).split())
        group = exact.get(words)
        if group:
            return group, False
        near = buckets.setdefault((len(words), words[0]), [])
        if alike < 1:
            for other in reversed(near[-100:]):     # enough, and stays fast
                if sum(a == b for a, b in zip(words, other[2])) >= alike * len(words):
                    exact[words] = other
                    return other, False
        group = exact[words] = [line, 0, words]
        near.append(group)
        return group, True

    return _grouped(lines, find, " similar")


def _quote(block):
    first = next((l.strip() for l in block if l.strip()), "")
    return first if len(first) <= 60 else first[:57] + "..."


def blocks(lines, ignore_numbers=False):
    """Groups of lines that repeat: straight after each other, or later on."""
    out, seen, i, n = [], {}, 0, len(lines)
    keys = [_VARYING.sub("#", l) for l in lines] if ignore_numbers else lines
    differ = ", numbers may differ" if ignore_numbers else ""
    while i < n:
        period, count = 0, 1                        # repeating in a row
        for p in range(1, min(MAX_PERIOD, (n - i) // 2) + 1):
            if keys[i + p] != keys[i]:
                continue
            c = 1
            while i + (c + 1) * p <= n and keys[i + c * p:i + (c + 1) * p] == keys[i:i + p]:
                c += 1
            if p * (c - 1) > period * (count - 1):
                period, count = p, c
        start, length = 0, 0                        # already seen earlier
        for j in seen.get(tuple(keys[i:i + MIN_BLOCK]), ()):
            k = 0
            while i + k < n and j + k < i and keys[j + k] == keys[i + k]:
                k += 1
            if k > length:
                start, length = j, k
        saved = period * (count - 1)

        if length >= MIN_BLOCK and length > saved and _quote(lines[i:i + length]):
            out.append(f'[original lines {start + 1}-{start + length} again{differ}, '
                       f'starting "{_quote(lines[i:i + length])}"]')
            step = length
        elif saved and _quote(lines[i:i + period]):
            if period == 1:
                out.append(_times(lines[i], count, " similar" if ignore_numbers else ""))
            else:
                out.extend(lines[i:i + period])
                out.append(f"[the {period} lines above, {count} times in all{differ}]")
            step = period * count
        else:
            out.append(lines[i])
            step = 1
        for k in range(i, min(i + step, n - MIN_BLOCK + 1)):
            places = seen.setdefault(tuple(keys[k:k + MIN_BLOCK]), [])
            if len(places) < 8:
                places.append(k)
        i += step
    return out


_ERROR = re.compile(r"\b(error|errors|fatal|critical|failed|failure|panic|traceback)\b"
                    r"|\w+(Error|Exception)\b|\bexception\b", re.IGNORECASE)
_WARNING = re.compile(r"\bwarn(ing)?s?\b|\w+Warning\b", re.IGNORECASE)
_MINUTE = re.compile(r"(?:\d{4}-\d\d-\d\d[ T])?\b(?:[01]?\d|2[0-3]):[0-5]\d(?=:[0-5]\d)")


def only(lines, *patterns):
    """The matching lines, each with the indented lines under it (a trace)."""
    out, inside, trace = [], False, False
    for line in lines:
        indented = line[:1] in (" ", "\t")
        if any(p.search(line) for p in patterns):
            out.append(line)
            inside = True
            if not indented:                # a new message ends an open trace
                trace = line.startswith("Traceback")
        elif inside and indented and line.strip():
            out.append(line)
        elif trace and line.strip():        # the line that names what went wrong
            out.append(line)
            inside = trace = False
        else:
            inside = False
    return in_a_row(out)


def by_minute(lines):
    """Lines without a time belong to the minute above them."""
    groups = []                     # [minute, lines]
    for line in lines:
        found = _MINUTE.search(line[:80])
        minute = found.group() if found else None
        if not groups or (minute and minute != groups[-1][0]):
            groups.append([minute, []])
        groups[-1][1].append(line)
    if not any(minute for minute, _ in groups):
        return lines
    out = []
    for minute, group in groups:
        first, rest = group[0], group[1:]
        bad = only(rest, _ERROR)
        out.append(first)
        out.extend(bad)
        hidden = len(rest) - len(bad)
        if hidden > 0:
            out.append(f"[+ {hidden} more lines{' in ' + minute if minute else ''}]")
    return out


def tidy(lines):
    out = []
    for line in lines:
        line = _ANSI.sub("", line).rstrip()
        body = line.lstrip(" \t")               # indentation is kept
        line = line[:len(line) - len(body)] + re.sub(r"[ \t]{2,}|\t", " ", body)
        if line or (out and out[-1]):
            out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


# "Only errors" and the like drop whole messages, so "Best" never picks them
BEST_OF = ("row", "anywhere", "numbers", "similar", "blocks", "loose")


def best(text, alike=ALIKE):
    """(shortest result, key of the method that made it). A tie goes to the one listed
    first, which loses the least."""
    results = [(compress(text, key, alike), key) for key in BEST_OF]
    return min(results, key=lambda r: len(r[0]))


def compress(text, method, alike=ALIKE):
    if method == "best":
        return best(text, alike)[0]
    lines = text.splitlines()
    out = {"row": in_a_row, "anywhere": anywhere, "blocks": blocks,
           "tidy": tidy, "minute": by_minute,
           "numbers": lambda l: similar(l, 1.0),
           "similar": lambda l: similar(l, alike),
           "loose": lambda l: blocks(l, ignore_numbers=True),
           "errors": lambda l: only(l, _ERROR),
           "warnings": lambda l: only(l, _ERROR, _WARNING)}[method](lines)
    result = "\n".join(out)
    return result + "\n" if result and text.endswith(("\n", "\r")) else result


def summary(before, after):
    """'93% smaller: 512 lines to 6, 61,200 characters to 4,100 ...'"""
    percent = int(100 * (1 - len(after) / len(before))) if before else 0
    return (f"{percent}% smaller: {len(before.splitlines()):,} lines to "
            f"{len(after.splitlines()):,}, {len(before):,} characters to "
            f"{len(after):,} (about {len(after) // 4:,} AI tokens).")
