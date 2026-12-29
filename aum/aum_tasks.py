"""TASKS adapters: read a project's board file and return its items, whatever shape the file has.

  find_board(dir)      the board in DIR: TASKS.md, the name matched case-insensitively (tasks.md, Tasks.md); None
  parse(text)          (format, [Item]) with the format detected from the text:
    aum        # N [open] Title · # N [DONE 2026-01-02] Title · # N Title (no state = open)
    heading    ### #N Title, done when the heading has [DONE …] / (done) / a DONE word in brackets, or a
               'State: done' / 'Status: done' / '[DONE' / 'DONE' line below it (blocked likewise)
    checkbox   - [ ] title · - [x] title (ids are the item numbers, 1-based)
    headings   any other markdown headings, each one open item (the file's title heading skipped)
  ranked(items)        the open items, most important first: TOP PRIO (in progress first, then the highest id, as
                       aum's summary always did), then an explicit 'prio: N' / '(prio N)' (1 = first), then file order
  counts(items)        {'open': n, 'done': n, 'blocked': n}

Read-only. Stdlib only, Python 3.9+, any OS.
"""
import os, re

DONE_RE = re.compile(r"\b(DONE|CLOSED|REJECTED|MOVED|NOTE|WONTFIX|CANCELL?ED)\b", re.I)
BLOCKED_RE = re.compile(r"\b(BLOCKED|WAITING|ON HOLD)\b", re.I)
AUM_RE = re.compile(r"^#[ \t]+(\d+[A-Za-z]?)[ \t]+(?:\[([^\]]*)\][ \t]*)?(.*)$")
HEAD_RE = re.compile(r"^#{2,6}[ \t]+#(\d+[A-Za-z]?)\b[ \t:.-]*(.*)$")
BOX_RE = re.compile(r"^[ \t]*[-*+][ \t]+\[([ xX])\][ \t]+(.*)$")
ANY_HEAD_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
STATE_LINE_RE = re.compile(r"^[ \t]*(?:[-*][ \t]+)?\**(?:State|Status)\**:[ \t]*\**([^\n]*)", re.I)
PRIO_RE = re.compile(r"(?:\bprio(?:rity)?:[ \t]*|\(prio[ \t]+)(\d+)", re.I)
FENCE_RE = re.compile(r"^[ \t]*(```|~~~)")


class Item:
    __slots__ = ("id", "title", "status", "order", "state", "prio", "top")

    def __init__(self, id, title, status, order, state="", prio=None, top=False):
        self.id, self.title, self.status, self.order = id, title, status, order
        self.state, self.prio, self.top = state, prio, top

    def __repr__(self):
        return f"Item(#{self.id} {self.status} {self.title!r})"


def find_board(d):
    """The board file in directory D: TASKS.md exactly, else the one entry whose name is tasks.md in any case.
    None without one (or when two names differ only in case and neither is exact)."""
    try:
        names = os.listdir(d)
    except OSError:
        return None
    if "TASKS.md" in names and os.path.isfile(os.path.join(d, "TASKS.md")):
        return os.path.join(d, "TASKS.md")
    hits = [n for n in names if n.lower() == "tasks.md" and os.path.isfile(os.path.join(d, n))]
    return os.path.join(d, hits[0]) if len(hits) == 1 else None


def read_board(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _status(state):
    if DONE_RE.search(state or ""):
        return "done"
    if BLOCKED_RE.search(state or ""):
        return "blocked"
    return "open"


def _prio(text):
    m = PRIO_RE.search(text or "")
    return int(m.group(1)) if m else None


def _lines(text):
    """The text's lines outside fenced code blocks (an example heading inside ``` is no task)."""
    out, fence = [], False
    for l in (text or "").splitlines():
        if FENCE_RE.match(l):
            fence = not fence
            out.append("")
            continue
        out.append("" if fence else l)
    return out


def _aum(lines):
    items = []
    for l in lines:
        m = AUM_RE.match(l)
        if m:
            state, title = (m.group(2) or "").strip(), m.group(3).strip()
            # `# NUM ✅ Title` and `# NUM ✅ [DONE …] Title` are done too (the tasks view already said so; TOP and NEXT now agree)
            status = "done" if closed(l.split(m.group(1), 1)[-1]) else _status(state)
            items.append(Item(m.group(1), title or state, status, len(items), state,
                              _prio(title), "TOP PRIO" in title or "TOP PRIO" in state))
    return items


def _heading(lines):
    items, cur, body = [], None, []

    def close():
        if cur is None:
            return
        state = cur.state
        for b in body:
            s = STATE_LINE_RE.match(b)
            if s:
                state = s.group(1).strip().strip("*").strip()
            elif re.match(r"^[ \t]*\[?(DONE|BLOCKED)\b", b):
                state = b.strip().strip("[]")
        cur.state, cur.status = state, _status(state)
        cur.prio = cur.prio if cur.prio is not None else _prio("\n".join(body))
        items.append(cur)

    for l in lines:
        m = HEAD_RE.match(l)
        if m:
            close()
            title = m.group(2).strip()
            tags = re.findall(r"\[([^\]]*)\]|\(((?:done|blocked)[^)]*)\)", title, re.I)
            state = " ".join(a or b for a, b in tags)
            clean = re.sub(r"\[[^\]]*\]|\((?:done|blocked)[^)]*\)", "", title, flags=re.I).strip(" ·-—:")
            cur, body = Item(m.group(1), clean or title, "open", len(items), state, _prio(title),
                             "TOP PRIO" in title), []
            if "✅" in title:  # the TASKS.md convention for done (`# NUM ✅ Title`); TOP and NEXT skip it
                cur.state = ("DONE " + cur.state).strip()
        elif ANY_HEAD_RE.match(l) and cur is not None and len(ANY_HEAD_RE.match(l).group(1)) <= 2:
            close()  # a higher section ends the item
            cur, body = None, []
        elif cur is not None:
            body.append(l)
    close()
    return items


def _checkbox(lines):
    items = []
    for l in lines:
        m = BOX_RE.match(l)
        if m:
            title = m.group(2).strip()
            state = "done" if m.group(1) in "xX" else ("blocked" if BLOCKED_RE.search(title) else "")
            items.append(Item(str(len(items) + 1), title, _status(state) if state else "open", len(items), state,
                              _prio(title), "TOP PRIO" in title))
    return items


def _headings(lines):
    heads = [(len(m.group(1)), m.group(2).strip()) for m in (ANY_HEAD_RE.match(l) for l in lines) if m]
    if len(heads) > 1 and heads[0][0] == 1:
        heads = heads[1:]  # the file's title (# Tasks) is no task
    items = []
    for _, title in heads:
        state = " ".join(re.findall(r"\[([^\]]*)\]", title))
        items.append(Item(str(len(items) + 1), title, _status(state), len(items), state, _prio(title),
                          "TOP PRIO" in title))
    return items


def parse(text):
    """(format, items) for a board's text; ('none', []) for an empty or missing one."""
    lines = _lines(text)
    for name, fn in (("aum", _aum), ("heading", _heading), ("checkbox", _checkbox), ("headings", _headings)):
        items = fn(lines)
        if items:
            return name, items
    return "none", []


def load(d):
    """(path, format, items) for the board in directory D; (None, 'none', []) without one."""
    p = find_board(d)
    if p is None:
        return None, "none", []
    fmt, items = parse(read_board(p))
    return p, fmt, items


def _num(item):
    m = re.match(r"\d+", item.id)
    return int(m.group()) if m else 0


def ranked(items):
    """Open items, most important first (see the module doc)."""
    open_ = [i for i in items if i.status == "open"]
    tops = sorted((i for i in open_ if i.top), key=lambda i: ("in progress" in i.state.lower(), _num(i)),
                  reverse=True)
    prio = sorted((i for i in open_ if not i.top and i.prio is not None), key=lambda i: (i.prio, i.order))
    rest = [i for i in open_ if not i.top and i.prio is None]
    return tops + prio + rest


NEXT_STATES = (("DEMO", "waiting for you"), ("RUNNING", "running"), ("NEXT", "next"))


def next_items(items):
    """[(label, item)] for NEXT: the aum states DEMO / RUNNING / NEXT first (as aum's NEXT always read them),
    else the ranked open items labelled 'next'."""
    out = []
    for key, label in NEXT_STATES:
        out += [(label, i) for i in items if i.status == "open" and i.state.upper().startswith(key)]
    return out or [("next", i) for i in ranked(items)]


def counts(items):
    c = {"open": 0, "done": 0, "blocked": 0}
    for i in items:
        c[i.status] += 1
    return c


# --- the live view (aum tasks): every open ticket ranked by its state, both heading formats in one file -------------
#
#   tickets      `# 12 [STATE] Title` (aum) and `## #12 Title` … `###### #12 Title` with an optional `State:` / `Status:`
#                line below it (before any sub-heading), mixed freely; a ticket runs to the next ticket heading or a
#                heading of its level or above
#   tiers        DOING · TOP · NEXT · WAITING · NEW · LATER, from the keywords below; the [STATE] in the heading decides,
#                else the State: line, else the title. The EARLIEST keyword in that text wins ("WAITING: next visit" is
#                WAITING); a [STATE] without a keyword, or no state at all, is NEW. TOP PRIO anywhere in the heading
#                (top_prio's convention, case as written) = TOP, unless the ticket is DOING.
#   closed       ✅, or a closed word in a [STATE], in a parenthesis ("(done 2026-01-02)", "(… DONE)"), at the start of
#                the title, or in the first sentence of the State: line. Closed tickets are not listed.
#   order        tier, then the highest id first (the newest ticket on top).

TIERS = (
    (0, "DOING", r"in progress|\bdoing\b|in development|\brunning\b|\bwip\b"),
    (1, "TOP", r"top prio|\burgent\b|\bdue\b|\btoday\b"),
    (2, "NEXT", r"\bnext\b|\bready\b|groomed|approved|authori[sz]ed|\bopen\b"),
    (3, "WAITING", r"waiting|review|blocked|on hold|queued|staged|\bdemo\b"),
    (5, "LATER", r"backlog|maybe|\bideas?\b|postponed|parked|tabled|\boff\b|\blater\b|dormant|someday"),
)
NEW_TIER = (4, "NEW")
TIER_LABELS = ("DOING", "TOP", "NEXT", "WAITING", "NEW", "LATER")
CLOSED_WORDS = r"DONE|CLOSED|REJECTED|MOVED|DROPPED|WONTFIX|CANCELL?ED"
_CLOSED_I = re.compile(rf"\b(?:{CLOSED_WORDS})\b", re.I)
_CLOSED_UP = re.compile(rf"\b(?:{CLOSED_WORDS})\b")
_LIVE_AUM = re.compile(r"^#[ \t]?(\d+[A-Za-z0-9_]*)[ \t]+(\S.*)$")
_LIVE_HEAD = re.compile(r"^(#{2,6})[ \t]+#(\d+[A-Za-z0-9_]*)\b[ \t:.-]*(.*)$")


def _ticket_head(line):
    """(level, id, rest) when LINE is a ticket heading, else None."""
    m = _LIVE_HEAD.match(line)
    if m:
        return len(m.group(1)), m.group(2), m.group(3).strip()
    m = _LIVE_AUM.match(line)
    return (1, m.group(1), m.group(2).strip()) if m else None


def _spans(text):
    """(lines, [(start, end, id, rest)]): each ticket's line range [start, end), fenced code blocks ignored."""
    lines = _lines(text)
    heads = [(i,) + h for i, h in ((i, _ticket_head(l)) for i, l in enumerate(lines)) if h]
    out = []
    for i, level, tid, rest in heads:
        end = len(lines)
        for j in range(i + 1, len(lines)):
            a = ANY_HEAD_RE.match(lines[j])
            if _ticket_head(lines[j]) or (a and len(a.group(1)) <= level):
                end = j
                break
        out.append((i, end, tid, rest))
    return lines, out


def tier(head, state=""):
    """(tier, label) of a ticket from its heading text (after the id) and its State: line."""
    t = _tier(head, state)
    return TIERS[1][:2] if "TOP PRIO" in head and t[0] > 1 else t  # TOP PRIO in the heading: TOP (DOING stays)


def _tier(head, state):
    b = re.match(r"^\[([^\]]*)\]", head)
    for text in ([b.group(1)] if b else []) + ([state] if state else []) + [head]:
        hits = [(m.start(), t, label) for t, label, pat in TIERS for m in [re.search(pat, text, re.I)] if m]
        if hits:
            _, t, label = min(hits)  # the earliest keyword in the text wins
            return t, label
        if b:
            break  # a [STATE] without a keyword: plain open
    return NEW_TIER


def closed(head, state=""):
    if "✅" in head or re.match(rf"(?:{CLOSED_WORDS})\b", head):
        return True
    # a [tag] or (note) closes the ticket only if it starts with a closed word, or names one in capitals:
    # "[DONE 2026-01-02]", "[dropped]", "(done …)", "[REVIEW, then CLOSED]"; never "[WAITING: … notes are done]"
    for p in re.findall(r"\[([^\]]*)\]", head) + re.findall(r"\(([^)]*)\)", head):
        if _CLOSED_UP.search(p) or re.match(rf"\s*(?:{CLOSED_WORDS})\b", p, re.I):
            return True
    return bool(state) and bool(_CLOSED_I.search(state.split(".")[0]))


def live_title(head):
    return re.sub(r"^(\[[^\]]*\]\s*)+", "", head).strip() or head.strip()


def live(text):
    """[(label, id, title)] of the open tickets in TEXT, ranked (see the block above)."""
    lines, spans = _spans(text)
    rows = []
    for start, end, tid, rest in spans:
        state = ""
        for l in lines[start + 1:end]:
            if ANY_HEAD_RE.match(l):
                break  # a sub-section's State: line is not the ticket's
            s = STATE_LINE_RE.match(l)
            if s:
                state = s.group(1).strip().strip("*").strip()
        if closed(rest, state):
            continue
        t, label = tier(rest, state)
        num = int(re.match(r"\d+", tid).group())
        rows.append((t, -num, start, label, tid, live_title(rest)))
    rows.sort()
    return [(label, tid, title) for _, _, _, label, tid, title in rows]


def ticket(text, tid):
    """(line number, [lines]) of ticket TID verbatim (heading to the line before the next ticket), else None."""
    tid = tid.lstrip("#")
    raw = (text or "").splitlines()
    _, spans = _spans(text)
    hit = next((s for s in spans if s[2] == tid), None) or next((s for s in spans if s[2].lower() == tid.lower()), None)
    if hit is None:
        return None
    out = raw[hit[0]:hit[1]]
    while out and not out[-1].strip():
        out.pop()
    return hit[0] + 1, out
