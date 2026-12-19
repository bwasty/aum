"""Aliases and resolve step 0.

  alias               list the table (built-ins, then local/aliases)
  alias W=VALUE       set W (bash style; quotes optional) in local/aliases, gitignored
  alias W             show one
  unalias W           remove W (a built-in is masked in local/aliases)
  !W                  the global command W: no label, no alias
  /t LEVEL            a directive prefix for the agent backend (noted when there is none)

Step 0: labels in the last output bind first. When the previous output listed labelled items (TOP …, MORE …,
#61 …, 1. …), a single-word input equal to a label selects that item instead of running the global command
(the innermost frame wins; one frame, the last output). The alias layer runs after step 0, before dispatch.
Stdlib only, Python 3.9+, Windows-safe.
"""
import json, os, re

from aum_define import CORE_WORDS
from aum_unix import gated

DEFAULTS = {"SU": "/t max", "SU!": "/t ultra", "exit": "/t high"}
LOCAL = os.path.join("local", "aliases")
LOCAL_HEAD = "# aum aliases (local, gitignored). 'unalias W' lines mask a built-in.\n"
NAME_RE = re.compile(r"^[^\s=!'\"][^\s='\"]*$")
SET_RE = re.compile(r"^alias\s+([^\s=]+)=(.*)$")
LINE_RE = re.compile(r"^alias\s+([^\s=]+)='((?:[^']|'\\'')*)'\s*$")
UNSET_RE = re.compile(r"^unalias\s+(\S+)\s*$")
LEVEL_RE = re.compile(r"^[a-z]+$")
MAX_DEPTH = 5


# --- the table -----------------------------------------------------------------------------------

def path(root):
    return os.environ.get("AUM_ALIASES") or os.path.join(root, LOCAL)


def read_local(root):
    """(set, masked): local aliases {W: V} and the built-ins masked by 'unalias W' lines."""
    try:
        with open(path(root), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return {}, set()
    out, masked = {}, set()
    for l in lines:
        m = LINE_RE.match(l.strip())
        if m:
            out[m.group(1)] = m.group(2).replace("'\\''", "'")
            masked.discard(m.group(1))
            continue
        m = UNSET_RE.match(l.strip())
        if m:
            masked.add(m.group(1))
            out.pop(m.group(1), None)
    return out, masked


def write_local(root, local, masked):
    p = path(root)
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    body = [f"alias {w}={quote(v)}" for w, v in sorted(local.items())] + [f"unalias {w}" for w in sorted(masked)]
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(LOCAL_HEAD + "".join(l + "\n" for l in body))


def quote(v):
    return "'" + v.replace("'", "'\\''") + "'"


def table(root):
    """The effective table: built-ins, minus masked ones, overridden by local ones."""
    local, masked = read_local(root)
    t = {w: v for w, v in DEFAULTS.items() if w not in masked}
    t.update({w: v for w, v in local.items() if not bad_name(w) and not gated(v)})  # a hand-edit can't add one
    return t


def expand(line, tbl):
    """Bash alias expansion of the first word, case-exact; a chain stops at a repeated word or MAX_DEPTH."""
    seen = set()
    for _ in range(MAX_DEPTH):
        head, sep, rest = line.strip().partition(" ")
        if head not in tbl or head in seen:
            break
        seen.add(head)
        line = (tbl[head] + (" " + rest.strip() if rest.strip() else "")).strip()
    return line


def bad_name(w):
    if w in CORE_WORDS:
        return "core word, fixed (like regex metacharacters)"
    if w in ("alias", "unalias") or not NAME_RE.match(w):
        return "not a name (no = ! quotes or spaces; alias/unalias are fixed)"
    return None


# --- alias / unalias ------------------------------------------------------------------------------

def is_alias_cmd(s):
    """alias, alias W=V, alias W, unalias W; prose ('alias is a bash thing') stays prose."""
    t = s.split()
    if not t or t[0] not in ("alias", "unalias"):
        return False
    if t[0] == "alias":
        return len(t) == 1 or "=" in t[1] or len(t) == 2
    return len(t) == 2


def command(root, s):
    """(code, text) for an alias/unalias line."""
    s = s.strip()
    if s == "alias":
        tbl, local = table(root), read_local(root)[0]
        rows = [f"alias {w}={quote(v)}" + ("" if w in local else "  # built-in") for w, v in sorted(tbl.items())]
        return "OK", "\n".join([f"OK · alias · {len(tbl)} ({len(tbl) - len(local)} built-in, {len(local)} local)"]
                               + rows)
    if s.startswith("unalias"):
        w = s.split()[1]
        tbl = table(root)
        if w not in tbl:
            return "PARTIAL", f"PARTIAL · unalias {w} · not an alias"
        local, masked = read_local(root)
        local.pop(w, None)
        if w in DEFAULTS:
            masked.add(w)
        try:
            write_local(root, local, masked)
        except OSError as e:
            return "FAIL", f"FAIL · unalias {w} · {e}"
        return "OK", f"OK · unalias {w} · was {quote(tbl[w])}"
    m = SET_RE.match(s)
    if not m:  # alias W: show one
        w = s.split()[1]
        tbl = table(root)
        if w not in tbl:
            return "PARTIAL", f"PARTIAL · alias {w} · not an alias"
        return "OK", f"OK · alias {w}={quote(tbl[w])}"
    w, v = m.group(1), m.group(2).strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1].strip()
    why = bad_name(w)
    if why:
        return "FAIL", f"FAIL · alias {w} · {why}"
    if not v:
        return "FAIL", f"FAIL · alias {w} · empty value (unalias {w} removes it)"
    if gated(v):
        return "FAIL", f"FAIL · alias {w} · gated value ({gated(v)}): type it, an alias can't stand in"
    local, masked = read_local(root)
    old = table(root).get(w)
    local[w] = v
    masked.discard(w)
    try:
        write_local(root, local, masked)
    except OSError as e:
        return "FAIL", f"FAIL · alias {w} · {e}"
    return "OK", f"OK · alias {w}={quote(v)} · " + ("replaced " + quote(old) if old is not None else "local +1")


# --- /t LEVEL: a directive for the agent backend ----------------------------------------------------

def parse_t(s):
    """'max' for '/t max', None for a bad line."""
    t = s.split()
    return t[1] if len(t) == 2 and t[0] == "/t" and LEVEL_RE.match(t[1]) else None


# --- resolve step 0: the last output's labels ---------------------------------------------------------

LABEL_RE = re.compile(r"^\s*(?:[-*•]\s+)?(TOP|MORE|#\d+|\d{1,2}[.)]|\(\d{1,2}\))(?:\s*(?:[:→]|->|—|–|-)\s*|\s+)(\S.*?)\s*$")


def labels(text):
    """[(key, label, item)] of the labelled lines in an output: TOP …, MORE …, #61 …, 1. … / 1) … / (1) ….
    key is what the user types (TOP, #61, 1). The CODE line and pager line never bind."""
    out = []
    for i, l in enumerate((text or "").splitlines()):
        if i == 0 and re.match(r"^(OK|FAIL|PARTIAL)\b", l):
            continue
        m = LABEL_RE.match(l)
        if m:
            label = m.group(1)
            key = label.strip("().") if label[0].isdigit() or label[0] == "(" else label
            out.append((key, label, m.group(2)))
    return out


def bind(word, frame):
    """The frame's items for a single-word input (exact key)."""
    return [x for x in (frame or []) if x[0] == word]


def dump_frame(p, frame):
    try:
        if frame:
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                json.dump([list(x) for x in frame], f)
        elif os.path.exists(p):
            os.remove(p)
    except OSError:
        pass


def load_frame(p):
    try:
        with open(p, encoding="utf-8") as f:
            return [tuple(x) for x in json.load(f) if isinstance(x, list) and len(x) == 3]
    except (OSError, ValueError, TypeError):
        return []
