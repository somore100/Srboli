# core/dashboard_core.py - what the Dashboard shows, Kivy-free.
#
# The Dashboard used to be one flat list of every tool. It now shows
#   * a search box: type a few letters and only matching tools are listed,
#   * a "Recent" row with the tools used last,
#   * collapsible sections (Writing, Files, ...), see screens/registry.GROUPS.
# This module only decides WHAT is shown; main.py draws it.
#
# menu = [(route, label), ...] in the user's own order, hidden tools already
# removed (settings_screen.effective_menu_order()).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

RECENT_SHOWN = 4          # tools in the "Recent" row
RECENT_KEPT = 8           # remembered (some may be hidden later)
OTHER_KEY, OTHER_TITLE = "other", "Other"


def group_menu(menu, groups, overrides=None):
    """-> [(key, title, [(route, label), ...])]. Sections in `groups` order,
    tools inside in menu (= the user's) order, empty sections left out, and any
    tool no section lists collected in a last "Other" section.
    `overrides` {route: section key} moves a tool to another section (or to
    "other") whatever the registry says."""
    by_route = dict(menu)
    order = {r: i for i, (r, _l) in enumerate(menu)}
    keys = {k for k, _t, _r in groups}
    ov = {r: g for r, g in (overrides or {}).items() if g in keys or g == OTHER_KEY}
    claimed = set()
    out = []
    for key, title, routes in groups:
        members = [r for r in routes if r in by_route and ov.get(r, key) == key]
        members += [r for r, g in ov.items() if g == key and r in by_route and r not in members]
        claimed.update(members)
        members.sort(key=order.__getitem__)    # the USER's order, not the registry's
        if members:
            out.append((key, title, [(r, by_route[r]) for r in members]))
    leftover = [(r, l) for r, l in menu if r not in claimed]
    if leftover:
        out.append((OTHER_KEY, OTHER_TITLE, leftover))
    return out


def load_order(menu, groups, overrides=None, pinned=(), recent=()):
    """Routes in the order the menu shows them, top to bottom: the order to build
    tools in behind it."""
    shown = dict(menu)
    first = [r for r in list(pinned) + list(recent) if r in shown]
    rest = [r for _k, _t, members in group_menu(menu, groups, overrides) for r, _l in members]
    return list(dict.fromkeys(first + rest))


STOPWORDS = {"a", "an", "the", "to", "my", "me", "i", "we", "it", "is", "are", "of", "in",
             "on", "at", "for", "with", "and", "or", "some", "any", "up", "out", "how",
             "do", "does", "can", "could", "want", "need", "like", "please", "make",
             "use", "get", "that", "this", "just", "using", "from", "into"}
GENERIC = {"file", "tool", "app", "thing", "stuff", "folder", "data"}   # weigh little


def stem(word):
    """files -> file, sorting -> sort, compressed -> compress (good enough to match)."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for end in ("ing", "ed", "sses", "xes", "ches", "shes"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            return word[:-(len(end) - (2 if end in ("sses", "xes", "ches", "shes") else 0))]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        return word[:-1]
    return word


def _content_words(query):
    return [stem(w) for w in query.lower().replace(",", " ").replace("?", " ").split()
            if w not in STOPWORDS and len(w) > 1]


def smart_search(menu, query, aliases=None, intents=()):
    """Plain-language search: "sort files", "free up space", "compres photos".
    Scores every tool: a name word counts most, then an alias, then part of a word;
    common words (file, tool) count little; phrases in `intents` put their tools first;
    a misspelt word is matched to the nearest known word. Best first; [] if nothing
    matches at all."""
    import difflib
    words = _content_words(query)
    if not words:
        return []
    aliases = aliases or {}
    labels = {r: l.lower() for r, l in menu}
    vocab = {}                                  # route -> {word: weight}
    for r, l in menu:
        v = vocab.setdefault(r, {})
        for part in (l.lower().replace("&", " ") + " " + r.replace("_", " ")).split():
            v[stem(part)] = max(v.get(stem(part), 0), 3)
        for a in aliases.get(r, ()):
            for part in a.lower().split():
                v[stem(part)] = max(v.get(stem(part), 0), 2)
    known = sorted({w for v in vocab.values() for w in v})
    scores = {}
    for word in words:
        weight = 0.3 if word in GENERIC else 1.0
        use = [word]
        if len(word) >= 4 and word not in known and not any(word in k for k in known):
            use = difflib.get_close_matches(word, known, n=2, cutoff=0.8) or use
        for r, v in vocab.items():
            best = max((v[w] for w in use if w in v), default=0)
            if not best:
                best = max((1 for w in use for k in v if len(w) >= 3 and (w in k or k in w)),
                           default=0)
            if best:
                scores[r] = scores.get(r, 0) + best * weight
    present = set(words)
    for need, routes in intents:
        if set(need) <= present:
            for i, r in enumerate(routes):
                if r in vocab:
                    scores[r] = scores.get(r, 0) + 20 - i
    order = {r: i for i, (r, _l) in enumerate(menu)}
    ranked = sorted(scores, key=lambda r: (-scores[r], order[r]))
    return [(r, dict(menu)[r]) for r in ranked]


def search(menu, query, aliases=None, intents=()):
    """Tools whose name (or alias, see registry.ALIASES) contains every word of
    `query` (case-insensitive). Names that START with the first word come
    first. When nothing matches every word, the plain-language search (smart_search)
    ranks the closest tools instead. [] for an empty query."""
    words = query.lower().split()
    if not words:
        return []
    strict = _strict_search(menu, words, aliases)
    # a phrase we know ("sort files") is better than a lucky substring match
    phrase = [h for h in smart_search(menu, query, aliases, intents)
              if any(set(need) <= set(_content_words(query)) and h[0] in routes
                     for need, routes in intents)] if intents else []
    if phrase:
        return phrase + [h for h in strict if h not in phrase]
    return strict or smart_search(menu, query, aliases, intents)


def _strict_search(menu, words, aliases=None):
    aliases = aliases or {}

    def found(word, text):
        # one letter means "starts a word": anywhere, it matched nearly all
        if len(word) == 1:
            return any(part.startswith(word) for part in text.split())
        return word in text

    hits = [(r, l) for r, l in menu
            if all(found(w, l.lower()) or found(w, r.lower().replace("_", " "))
                   or any(found(w, a.lower()) for a in aliases.get(r, ()))
                   for w in words)]
    return sorted(hits, key=lambda rl: not rl[1].lower().startswith(words[0]))


def push_recent(recent, route, keep=RECENT_KEPT):
    """The new recent list after using `route`: it moves to the front."""
    return ([route] + [r for r in recent if r != route])[:keep]


def visible_recent(recent, menu, shown=RECENT_SHOWN):
    """[(route, label)] for the Recent row: only tools still in the menu
    (not hidden, not removed), newest first."""
    by_route = dict(menu)
    return [(r, by_route[r]) for r in recent if r in by_route][:shown]


def toggle_collapsed(collapsed, key):
    """A new list with `key` collapsed, or expanded if it was collapsed."""
    return [k for k in collapsed if k != key] if key in collapsed \
        else list(collapsed) + [key]


def all_group_keys(groups):
    """Every section key the Dashboard can show, "Other" included."""
    return [k for k, _t, _r in groups] + [OTHER_KEY]


def clean_overrides(d, known_routes, known_groups):
    """Only {known route: known section key} pairs from saved settings."""
    known_routes, known_groups = set(known_routes), set(known_groups)
    return {r: g for r, g in (d.items() if isinstance(d, dict) else [])
            if isinstance(r, str) and isinstance(g, str)
            and r in known_routes and g in known_groups}


def clean_state(recent, collapsed, known_routes, known_groups):
    """Drop unknown routes / groups from saved dashboard state."""
    known_routes, known_groups = set(known_routes), set(known_groups)
    seen, rec = set(), []
    for r in recent if isinstance(recent, list) else []:
        if isinstance(r, str) and r in known_routes and r not in seen:
            seen.add(r)
            rec.append(r)
    col = [k for k in (collapsed if isinstance(collapsed, list) else [])
           if isinstance(k, str) and k in known_groups]
    return rec[:RECENT_KEPT], col


# ── pinned tools, tile layout ───────────────────────────────────────────────
PINNED_KEPT = 12
TILE_MIN_DP = 220          # a tile is at least this wide (dp)
NARROW_DP = 480            # below this window width the Recent row is shorter
RECENT_NARROW = 3


def toggle_pin(pinned, route):
    """A new list with `route` pinned (appended), or unpinned if it was."""
    if route in pinned:
        return [r for r in pinned if r != route]
    return (list(pinned) + [route])[-PINNED_KEPT:]


def clean_routes(routes, known_routes, keep=PINNED_KEPT):
    """Drop unknown / repeated routes from a saved list."""
    known, seen, out = set(known_routes), set(), []
    for r in routes if isinstance(routes, list) else []:
        if isinstance(r, str) and r in known and r not in seen:
            seen.add(r)
            out.append(r)
    return out[:keep]


def tile_columns(width, dp_unit=1.0):
    """How many tiles fit side by side in a window `width` pixels wide;
    dp_unit is the pixels-per-dp factor (kivy.metrics.dp(1))."""
    return max(1, int(width // (TILE_MIN_DP * dp_unit)))


def recent_shown(width, dp_unit=1.0):
    return RECENT_NARROW if width < NARROW_DP * dp_unit else RECENT_SHOWN
