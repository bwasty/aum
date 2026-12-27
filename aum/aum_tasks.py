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
            items.append(Item(m.group(1), title or state, _status(state), len(items), state,
                              _prio(title), "TOP PRIO" in title))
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
