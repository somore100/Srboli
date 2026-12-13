# core/compress_core.py - shorten long text (logs above all) and keep it
# readable. This is not zip: the result is text you can paste into a chat or a
# bug report. No models, no Kivy.
import re

MAX_CHARS = 5_000_000
MAX_PERIOD = 60         # longest block looked for when it repeats in a row
MIN_BLOCK = 3           # shortest block worth pointing back to
ALIKE = 0.8             # "Similar lines": share of words that must be equal

# (key, name, what it does)
METHODS = [
    ("row", "Repeats in a row",
     "One copy of lines that follow each other, with how many. Nothing is lost."),
    ("anywhere", "Repeats anywhere",
     "One copy of every line, with how often it appears. Where it was is lost."),
    ("similar", "Similar lines",
     "Lines that differ only in numbers, IDs or a few words become one example."),
    ("blocks", "Repeated blocks",
     "A block that comes back, like an error trace, is shown once."),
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


def blocks(lines):
    """Groups of lines that repeat: straight after each other, or later on."""
    out, seen, i, n = [], {}, 0, len(lines)
    while i < n:
        period, count = 0, 1                        # repeating in a row
        for p in range(1, min(MAX_PERIOD, (n - i) // 2) + 1):
            if lines[i + p] != lines[i]:
                continue
            c = 1
            while i + (c + 1) * p <= n and lines[i + c * p:i + (c + 1) * p] == lines[i:i + p]:
                c += 1
            if p * (c - 1) > period * (count - 1):
                period, count = p, c
        start, length = 0, 0                        # already seen earlier
        for j in seen.get(tuple(lines[i:i + MIN_BLOCK]), ()):
            k = 0
            while i + k < n and j + k < i and lines[j + k] == lines[i + k]:
                k += 1
            if k > length:
                start, length = j, k
        saved = period * (count - 1)

        if length >= MIN_BLOCK and length > saved and _quote(lines[i:i + length]):
            out.append(f'[original lines {start + 1}-{start + length} again, '
                       f'starting "{_quote(lines[i:i + length])}"]')
            step = length
        elif saved and _quote(lines[i:i + period]):
            if period == 1:
                out.append(_times(lines[i], count))
            else:
                out.extend(lines[i:i + period])
                out.append(f"[the {period} lines above, {count} times in all]")
            step = period * count
        else:
            out.append(lines[i])
            step = 1
        for k in range(i, min(i + step, n - MIN_BLOCK + 1)):
            places = seen.setdefault(tuple(lines[k:k + MIN_BLOCK]), [])
            if len(places) < 8:
                places.append(k)
        i += step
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


def compress(text, method, alike=ALIKE):
    lines = text.splitlines()
    if method == "similar":
        out = similar(lines, alike)
    else:
        out = {"row": in_a_row, "anywhere": anywhere,
               "blocks": blocks, "tidy": tidy}[method](lines)
    result = "\n".join(out)
    return result + "\n" if result and text.endswith(("\n", "\r")) else result


def summary(before, after):
    """'93% smaller: 512 lines to 6, 61,200 characters to 4,100 ...'"""
    percent = int(100 * (1 - len(after) / len(before))) if before else 0
    return (f"{percent}% smaller: {len(before.splitlines()):,} lines to "
            f"{len(after.splitlines()):,}, {len(before):,} characters to "
            f"{len(after):,} (about {len(after) // 4:,} AI tokens).")
