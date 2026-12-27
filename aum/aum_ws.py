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
            self._projects = expand(self.paths, self.missing)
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


def child_repos(d):
    try:
        names = sorted(os.listdir(d), key=lambda n: (n.lower(), n))
    except OSError:
        return []
    return [os.path.join(d, n) for n in names if not n.startswith(".") and os.path.isdir(os.path.join(d, n))
            and is_repo(os.path.join(d, n))]


def expand(paths, missing=None):
    """[Project] for the workspace's PATHs, in the file's order (children of one PATH by name)."""
    out, seen = [], set()
    for p in paths:
        star = p.endswith(("/*", "\\*"))
        d = os.path.realpath(p[:-2] if star else p)
        if not os.path.isdir(d):
            if missing is not None:
                missing.append(p)
            continue
        roots = child_repos(d) if star or (not is_repo(d) and child_repos(d)) else [d]
        for r in roots:
            r = os.path.realpath(r)
            if r in seen:
                continue
            seen.add(r)
            out.append(Project(os.path.basename(r) or r, r))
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
    paths = []
    for raw in parts[0].split(","):
        raw = raw.strip().strip("`")
        if not raw:
            continue
        p = os.path.expanduser(raw)
        paths.append(p if os.path.isabs(p) else os.path.join(base, p))
    return Workspace(name, paths, board, line.strip()) if paths else None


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
