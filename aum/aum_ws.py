"""Workspaces: several projects under one aum session, a virtual root ~ and one virtual home per project.

The private home's workspaces.md holds one line per workspace:

  - **NAME**: PATH[, PATH…][ · board: jira KEY …]

A PATH ending in /* means every git repo directly inside it is one project. A plain PATH is one project; if it has no
.git itself but git repos as children, it is read as PATH/*. Relative paths are relative to the file's folder, ~ is the
user's home. The optional '· board: KIND ARGS…' is stored; TOP shows it as the tracker hint for projects without a
TASKS.md. Selection: aum --ws NAME, aum ui --ws NAME, $AUM_WS; a directory instead of a NAME is an ad-hoc workspace.
No workspace: aum behaves as before (one scope, the cwd).

Read-only: aum never writes into a project. Stdlib only, Python 3.9+, any OS.
"""
import os, re

import aum_define

WS_FILE = "workspaces.md"
LINE_RE = re.compile(r"^\s*[-*]\s+\*\*(.+?)\*\*:?\s*(.*?)\s*$")
FORMAT = "- **NAME**: PATH[, PATH…][ · board: jira KEY …]"


class Project:
    __slots__ = ("name", "root")

    def __init__(self, name, root):
        self.name, self.root = name, root

    def __repr__(self):
        return f"Project({self.name!r}, {self.root!r})"


class Workspace:
    def __init__(self, name, paths, board=None, line=None, adhoc=False):
        self.name, self.paths, self.board, self.line, self.adhoc = name, paths, board, line, adhoc
        self._projects, self.missing = None, []

    @property
    def projects(self):
        if self._projects is None:
            self._projects = expand(self.paths, self.missing, getattr(self, 'labels', {}))
        return self._projects

    def find(self, word):
        """(project, None) for a name: exact, then case-insensitive, then a unique prefix; (None, why) else."""
        ps = self.projects
        for test in (lambda p: p.name == word, lambda p: p.name.lower() == word.lower(),
                     lambda p: p.name.startswith(word), lambda p: p.name.lower().startswith(word.lower())):
            hits = [p for p in ps if test(p)]
            if len(hits) == 1:
                return hits[0], None
            if len(hits) > 1:
                return None, "ambiguous: " + ", ".join(p.name for p in hits)
        return None, "no such project (LS at ~ lists them)"


def is_repo(d):
    return os.path.exists(os.path.join(d, ".git"))


def has_board(d):
    try:
        return any(n.lower() == "tasks.md" for n in os.listdir(d))
    except OSError:
        return False


def child_repos(d):
    try:
        names = sorted(os.listdir(d), key=lambda n: (n.lower(), n))
    except OSError:
        return []
    return [os.path.join(d, n) for n in names if not n.startswith(".") and os.path.isdir(os.path.join(d, n))
            and is_repo(os.path.join(d, n))]


def expand(paths, missing=None, labels=None):
    """[Project] for the workspace's PATHs, in the file's order (children of one PATH by name)."""
    out, seen = [], set()
    for p in paths:
        star = p.endswith(("/*", "\\*"))
        d = os.path.realpath(p[:-2] if star else p)
        if not os.path.isdir(d):
            if missing is not None:
                missing.append(p)
            continue
        # a folder with its own board (TASKS.md) is one project, even if git repos sit inside it
        roots = child_repos(d) if star or (not is_repo(d) and not has_board(d) and child_repos(d)) else [d]
        for r in roots:
            r = os.path.realpath(r)
            if r in seen:
                continue
            seen.add(r)
            out.append(Project((labels or {}).get(r) or os.path.basename(r) or r, r))
    names = {}
    for pr in out:  # two repos with one name: name@parent
        names.setdefault(pr.name, []).append(pr)
    for same in names.values():
        if len(same) > 1:
            for pr in same:
                pr.name = f"{pr.name}@{os.path.basename(os.path.dirname(pr.root))}"
    return out


def parse_line(line, base):
    """Workspace for one '- **NAME**: …' line, or None."""
    m = LINE_RE.match(line)
    if not m:
        return None
    name, rest = m.group(1).strip(), m.group(2)
    parts = [x.strip() for x in rest.split(" · ")]
    board = None
    for x in parts[1:]:
        b = re.match(r"^board:\s*(\S+)\s*(.*)$", x, re.I)
        if b:
            board = {"kind": b.group(1).lower(), "args": b.group(2).split()}
    paths, labels = [], {}
    for raw in parts[0].split(","):
        raw = raw.strip().strip("`")
        if not raw:
            continue
        label = None
        m2 = re.match(r"^([A-Za-z0-9_.-]+)=(.+)$", raw)  # NAME=PATH: name one project (e.g. a board folder called "workspace")
        if m2 and not os.path.exists(os.path.expanduser(raw)):
            label, raw = m2.group(1), m2.group(2).strip()
        p = os.path.expanduser(raw)
        p = p if os.path.isabs(p) else os.path.join(base, p)
        paths.append(p)
        if label:
            labels[os.path.realpath(p)] = label
    if not paths:
        return None
    w = Workspace(name, paths, board, line.strip())
    w.labels = labels
    return w


def ws_path():
    return aum_define.home_file(WS_FILE)


def read_all():
    """[Workspace] from <home>/workspaces.md (file order); None when the file doesn't exist."""
    p = ws_path()
    lines = aum_define._lines(p) if os.path.isfile(p) else None
    if lines is None:
        return None
    base = os.path.dirname(p)
    return [w for w in (parse_line(l, base) for l in lines) if w]


def adhoc(d):
    """A directory as a workspace: its child git repos (or the directory itself, a repo)."""
    d = os.path.realpath(os.path.expanduser(d))
    return Workspace(os.path.basename(d) or d, [d], adhoc=True)


def is_multi(d):
    """True for a directory that is no repo itself but holds git repos: an ad-hoc multi-project workspace."""
    return os.path.isdir(d) and not is_repo(d) and bool(child_repos(d))


def select(spec):
    """(Workspace, None) for a NAME in workspaces.md (exact, then case-insensitive) or a directory; (None, why)."""
    spec = (spec or "").strip()
    if not spec:
        return None, "no workspace given"
    ws = read_all() or []
    for test in (lambda w: w.name == spec, lambda w: w.name.lower() == spec.lower()):
        hits = [w for w in ws if test(w)]
        if hits:
            return hits[0], None
    d = os.path.expanduser(spec)
    if os.path.isdir(d):
        return adhoc(d), None
    if not ws:
        return None, f"no workspace {spec} (no {aum_define.show_path(ws_path())}; format: {FORMAT})"
    return None, f"no workspace {spec} (ws lists them: {', '.join(w.name for w in ws)})"


def ws_cmd(shell, rest):
    """ws: the workspaces in workspaces.md (* = this session's). ws NAME: select it (this session) and list it."""
    arg = rest.strip()
    if arg:
        w, why = select(arg)
        if w is None:
            return "FAIL", f"FAIL · ws {arg} · {why}"
        shell.ws, shell.project, shell.oldproject, shell.cwd = w, None, None, None
        rows = [f"{p.name}/" for p in w.projects]
        miss = [f"missing: {m}" for m in w.missing]
        return "OK", "\n".join([f"OK · ws {w.name} · {len(w.projects)} projects · cd ~"] + rows + miss)
    ws = read_all()
    shown = aum_define.show_path(ws_path())
    if ws is None:
        return "PARTIAL", f"PARTIAL · ws · no {shown}\nformat: {FORMAT}"
    if not ws:
        return "PARTIAL", f"PARTIAL · ws · {shown} has no workspace lines\nformat: {FORMAT}"
    cur = getattr(shell, "ws", None)
    rows = []
    for w in ws:
        mark = "*" if cur is not None and cur.name == w.name and not cur.adhoc else " "
        board = f" · board: {w.board['kind']}" if w.board else ""
        rows.append(f"{mark} {w.name} · {len(w.projects)} projects{board}")
    extra = [f"* {cur.name} · {len(cur.projects)} projects (ad hoc)"] if cur is not None and cur.adhoc else []
    return "OK", "\n".join([f"OK · ws · {len(ws)} workspaces · {shown}"] + rows + extra)


# --- cd / pwd: the virtual root ~ and one home per project ------------------------------------------------------

def where(shell):
    """'~' or '~/NAME' for a shell in a workspace."""
    p = getattr(shell, "project", None)
    return f"~/{p.name}" if p else "~"


def _go(shell, project):
    shell.oldproject = getattr(shell, "project", None) or "~"
    shell.project = project
    shell.cwd = project.root if project else None  # aum_unix's tools (git st, find, head, ...) run there


def cd(shell, arg):
    """cd NAME (unique prefix ok) · cd ~/NAME · cd ~ · cd .. (back to ~) · cd (= cd ~) · cd -. Never a real path:
    a workspace has projects, and nothing above or between them."""
    ws, arg = shell.ws, (arg or "").strip()
    a = arg.replace("\\", "/").rstrip("/") if arg not in ("", "/") else arg
    if a in ("", "~"):
        _go(shell, None)
    elif a == "..":
        if shell.project is None:
            return "FAIL", f"FAIL · cd .. · outside the workspace (~ is its root)"
        _go(shell, None)
    elif a == "-":
        prev = getattr(shell, "oldproject", None)
        if prev is None:
            return "FAIL", "FAIL · cd - · no previous directory"
        _go(shell, None if prev == "~" else prev)
    else:
        name = a[2:] if a.startswith("~/") else a
        if not name or "/" in name or name in (".", "..") or os.path.isabs(arg) or name.startswith("."):
            return "FAIL", f"FAIL · cd {arg} · outside the workspace (cd NAME, cd ~, cd ..)"
        p, why = ws.find(name)
        if p is None:
            return "FAIL", f"FAIL · cd {arg} · {why}"
        _go(shell, p)
    note = "" if shell.interactive or getattr(shell, "json", False) else \
        f"\n(one-shot: --project {shell.project.name} keeps it)" if shell.project else ""
    head = f"OK · cd {where(shell)}" + ("" if shell.project else f" · {ws.name} · {len(ws.projects)} projects")
    return "OK", head + note + "\n⏎ TOP"


def pwd(shell):
    """pwd: ~ or ~/NAME plus the real path; outside a workspace the session's (or the process's) cwd."""
    ws = getattr(shell, "ws", None)
    if ws is None:
        return "OK", f"OK · pwd · {os.path.realpath(getattr(shell, 'cwd', None) or os.getcwd())}"
    if shell.project:
        return "OK", f"OK · pwd · {where(shell)}\n{shell.project.root}"
    return "OK", "\n".join([f"OK · pwd · ~ · {ws.name} · {len(ws.projects)} projects"] + ws.paths)


# --- the scope: per-project words run inside the project's root -------------------------------------------------

SCOPED = {"LS", "RG", "SHOW", "STATUS", "DIFF", "LOG", "TAG"}  # chat-shell heads that read the scope root
NEEDS_PROJECT = SCOPED - {"LS", "STATUS"}  # at ~ they have no single root
UNIX = {"cat", "head", "tail", "find", "du", "make", "git"}  # aum_unix words, run in shell.cwd
PATH_ARGS = {"cat", "head", "tail", "du"}


def chat_head(s):
    """The chat-shell command a line would run (LS for ls, STATUS for s), or None."""
    import chatsh
    k = chatsh.key_lookup(s)
    if k:
        return k[1]
    p = chatsh.parse(s)
    return p[0] if p else None


def scoped_word(s):
    return chat_head(s) in SCOPED


class scoped:
    """with scoped(root): chat-shell's root and the process cwd are ROOT for one command, then restored."""

    def __init__(self, root):
        self.root = root

    def __enter__(self):
        import chatsh
        self.old = (chatsh.ROOT, os.getcwd())
        chatsh.ROOT = os.path.realpath(self.root)
        os.chdir(self.root)
        return self

    def __exit__(self, *exc):
        import chatsh
        chatsh.ROOT = self.old[0]
        os.chdir(self.old[1])
        return False


def within(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def confined(shell, toks):
    """FAIL for a path argument of cat/head/tail/du that leaves the project; None when all stay inside."""
    root = shell.project.root
    for a in toks[1:]:
        if a.startswith(("-", "+")) and not os.path.exists(os.path.join(root, a)):
            continue
        if not within(os.path.join(root, os.path.expanduser(a)), root):
            return "FAIL", f"FAIL · {toks[0]} {a} · outside the project ({where(shell)})"
    return None


def status_all(ws):
    """s / status at ~: one line per project, its branch and how many files changed."""
    import subprocess
    rows, dirty = [], 0
    for p in ws.projects:
        if not is_repo(p.root):
            rows.append(f"{p.name} · no git")
            continue
        try:
            r = subprocess.run(["git", "--no-optional-locks", "-C", p.root, "status", "--short", "--branch"],
                               capture_output=True, text=True, timeout=30, errors="replace")
        except (OSError, subprocess.SubprocessError) as e:
            rows.append(f"{p.name} · {e}")
            continue
        lines = r.stdout.splitlines()
        if r.returncode or not lines:
            rows.append(f"{p.name} · {(r.stderr or 'git failed').strip().splitlines()[-1]}")
            continue
        branch, n = lines[0][3:].split("...")[0], len(lines) - 1
        dirty += bool(n)
        rows.append(f"{p.name} · {branch} · " + (f"{n} changed" if n else "clean"))
    return "OK", "\n".join([f"OK · STATUS · ~ · {len(ws.projects)} projects · {dirty} dirty"] + rows)


def ls_all(ws):
    """LS at ~: the projects."""
    rows = [f"{p.name}/" for p in ws.projects] + [f"missing: {m}" for m in ws.missing]
    return ("OK" if ws.projects else "PARTIAL"), "\n".join([f"OK · LS · ~ · {len(ws.projects)} projects"
                                                             if ws.projects else "PARTIAL · LS · ~ · no projects"] + rows)


def unix_shape(toks):
    """True when aum_unix would take these words (its route()); at ~ they have no folder to run in."""
    w, n = toks[0], len(toks)
    return (w == "git" and n >= 2 and toks[1] in ("st", "status", "diff") or w == "find" and n == 2
            or w in ("du", "make") and n <= 2 or w == "cat" and n <= 4 or w in ("head", "tail") and 2 <= n <= 5)


# --- the board words: TOP, NEXT, TASKS per project and across the workspace at ~ ---------------------------------

BOARD = {"TOP": "TOP", "t": "TOP", "T": "TOP", "NEXT": "NEXT", "next": "NEXT", "n": "NEXT",
         "TASKS": "TASKS", "tasks": "TASKS"}  # lowercase top is top(1), load and memory, everywhere
W = 76


def _cut(s, n=W):
    return s if len(s) <= n else s[:n - 1] + "…"


def _board(p):
    import aum_tasks
    return aum_tasks.load(p.root)


def _tracker(ws):
    b = ws.board
    return f"{b['kind']}{' ' + ' '.join(b['args']) if b['args'] else ''}" if b else None


def _more(first, rest):
    """TOP PER PAGE: FIRST lines, the REST in the MORE file behind one pager line."""
    import chatsh
    if not rest:
        return "\n".join(first)
    os.makedirs(os.path.dirname(chatsh.MORE_FILE) or ".", exist_ok=True)
    with open(chatsh.MORE_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(rest) + "\n")
    return "\n".join(first + [f"… (+{len(rest)} lines · MORE)"])


def _no_board(word, shell):
    import aum_define
    tr = _tracker(shell.ws)
    if tr:
        return "PARTIAL", f"PARTIAL · {word} · {where(shell)} · via tracker ({tr}) · {aum_define.TRACKER_HINT}"
    return "PARTIAL", f"PARTIAL · {word} · {where(shell)} · {aum_define.BOARD_HINT}"


def project_board(shell, word):
    """TOP / NEXT / TASKS inside a project: its own board (aum_tasks), whatever its format."""
    import aum_tasks, chatsh
    path, fmt, items = _board(shell.project)
    if path is None:
        return _no_board(word, shell)
    here = where(shell)
    if word == "TASKS":
        text = (aum_tasks.read_board(path) or "").rstrip()
        c = aum_tasks.counts(items)
        head = (f"OK · TASKS · {here}/{os.path.basename(path)} · {text.count(chr(10)) + 1} lines · "
                f"{c['open']} open/{c['done']} done" + (f" · {c['blocked']} blocked" if c["blocked"] else ""))
        return "OK", head + "\n" + chatsh.page(text)
    if word == "TOP":
        r = aum_tasks.ranked(items)
        if not r:
            return "OK", f"OK · TOP · {here}\nnothing open"
        rows = [_cut(f"#{i.id} {i.title}") for i in r]
        return "OK", _more([f"OK · TOP · {here}", rows[0]], rows[1:])
    nx = aum_tasks.next_items(items)
    if not nx:
        return "OK", f"OK · NEXT · {here}\nnothing open"
    rows = [_cut(f"#{i.id} · {label} · {i.title}") for label, i in nx]
    return "OK", _more([f"OK · NEXT · {here}", rows[0], "⏎ ."], rows[1:])


def global_board(shell, word):
    """At ~: TOP = one line per project (its top open item), NEXT = the one item across the workspace (workspace
    order, then the project's priority) with ⏎ cd NAME, TASKS = open/done per project."""
    import aum_tasks, aum_define
    ws = shell.ws
    boards = [(p,) + _board(p) for p in ws.projects]
    tr = _tracker(ws)
    if word == "NEXT":
        for p, path, fmt, items in boards:
            nx = aum_tasks.next_items(items)
            if nx:
                label, i = nx[0]
                return "OK", _cut(f"OK · NEXT · {p.name} · #{i.id} {i.title}") + f"\n⏎ cd {p.name}"
        tail = f" · via tracker ({tr}) · {aum_define.TRACKER_HINT}" if tr else ""
        return "PARTIAL", f"PARTIAL · NEXT · ~ · nothing open in {len(boards)} projects{tail}"
    rows, found, via = [], 0, []
    for p, path, fmt, items in boards:
        if path is None:
            if tr:
                via.append(p.name)
            rows.append(f"{p.name} · via tracker" if tr else f"{p.name} · —")
        elif word == "TOP":
            r = aum_tasks.ranked(items)
            found += bool(r)
            rows.append(_cut(f"{p.name} · #{r[0].id} {r[0].title}") if r else f"{p.name} · nothing open")
        else:
            c = aum_tasks.counts(items)
            found += 1
            rows.append(f"{p.name} · {c['open']} open/{c['done']} done" + (f" · {c['blocked']} blocked"
                                                                            if c["blocked"] else ""))
    if via:
        rows.append(f"via tracker ({tr}): {aum_define.TRACKER_HINT}")  # whole: the agent reads it
    code = "OK" if found or via else "PARTIAL"
    return code, "\n".join([f"{code} · {word} · ~ · {ws.name} · {len(boards)} projects"] + rows)


def dispatch(shell, s):
    """The workspace's own handling of a line: cd, pwd, the views at ~, the confinement checks in a project.
    (code, text) or None (the line runs as usual, scoped to the project when it is a per-project word)."""
    toks = s.split()
    if not toks:
        return None
    w = toks[0]
    if s in BOARD:
        return project_board(shell, BOARD[s]) if shell.project else global_board(shell, BOARD[s])
    if w == "cd" and len(toks) <= 2:
        return cd(shell, toks[1] if len(toks) == 2 else "")
    if s in ("pwd", "PWD"):
        return pwd(shell)
    head = chat_head(s) if len(toks) <= 6 else None
    if shell.project is None:  # at ~
        if head == "LS" and len(toks) == 1:
            return ls_all(shell.ws)
        if head == "STATUS" and len(toks) == 1 or s in ("git st", "git status"):
            return status_all(shell.ws)
        if unix_shape(toks) or head in NEEDS_PROJECT or head == "LS":
            return "PARTIAL", f"PARTIAL · {w} · at ~ (workspace {shell.ws.name}): cd NAME first (LS lists them)"
        return None
    if w in PATH_ARGS and len(toks) >= 2:
        return confined(shell, toks)
    if head in ("LS", "SHOW") and len(toks) >= 2:
        for a in toks[1:]:
            if not within(os.path.join(shell.project.root, a), shell.project.root):
                return "FAIL", f"FAIL · {w} {a} · outside the project ({where(shell)})"
    return None
