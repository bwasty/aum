"""Unix tools in aum, each with a suggested next step.

git st -> git diff · find NAME -> cat HIT · du [DIR] -> du BIGGEST · head FILE -> next page · tail FILE -> follow ·
make [T] -> next target / test · cd DIR (REPL, inside the data root, shown in the HUD).
rm/kill/mv/cp and git commit -m MSG are gated: they run only on the typed line 'confirm <line>', once; Enter never
confirms and never accepts one. 'bashrc' prints bash functions that wrap aum for one-shot use (print only).
Every tool runs in the session cwd (cd), else the caller's. stdlib only; Python 3.9+; Windows falls back to os.walk."""
import contextlib, fnmatch, os, re, shlex, shutil, subprocess, time

import chatsh  # the pager (MORE), shared with chat-shell

GATED = ("rm", "kill", "mv", "cp")
CONFIRM = "confirm"
TIMEOUT = 20
MAKE_TIMEOUT = 300
PAGE = 10  # head/tail page
PENDING_TTL = 600  # a one-shot gate waits 10 min for its confirm line
PENDING_FILE = chatsh.HIST + ".gate"  # one-shot: 'aum rm x', then 'aum confirm rm x' (cwd + line)


def _toks(line):
    toks = (line or "").split()
    return toks[1:] if toks and toks[0] in ("aum", "AUM") else toks


def gated(line):
    """The gated word if LINE (or an aum suggestion) is rm/kill/mv/cp (also RM, ...), git commit, or a confirm line;
    else None. Such a line never becomes the Enter suggestion."""
    toks = _toks(line)
    w = toks[0] if toks else ""
    if w in GATED or w.lower() in GATED and w.isupper():
        return w.lower()
    if w == CONFIRM:
        return CONFIRM
    if toks[:2] == ["git", "commit"]:
        return "git commit"
    return None


def gate(word):
    """The old one-line refusal (no line to confirm)."""
    return "FAIL", f"FAIL · {word} · gated (core safety): use bash, or confirm in words"


def norm(line):
    """The confirm form of a gated line: no aum prefix, the head word lowercase, single spaces."""
    toks = _toks(line)
    return " ".join([toks[0].lower()] + toks[1:]) if toks else ""


def _pending(shell):
    p = getattr(shell, "unix_pending", None)
    if p or not getattr(shell, "persist", False):
        return p
    try:
        with open(PENDING_FILE, encoding="utf-8") as f:
            t, cwd, line = f.read().rstrip("\n").split("\t", 2)
        return (cwd, line) if time.time() - float(t) < PENDING_TTL else None
    except (OSError, ValueError):
        return None


def _set_pending(shell, p):
    shell.unix_pending = p
    if not getattr(shell, "persist", False):
        return
    try:
        if p:
            os.makedirs(os.path.dirname(PENDING_FILE) or ".", exist_ok=True)
            with open(PENDING_FILE, "w", encoding="utf-8") as f:
                f.write(f"{time.time():.0f}\t{p[0]}\t{p[1]}\n")
        elif os.path.exists(PENDING_FILE):
            os.remove(PENDING_FILE)
    except OSError:
        pass


def _commit_msg(toks):
    """git commit -m MSG -> MSG; '' = message missing; None = not this form (prose stays prose)."""
    if toks[2:] == []:
        return ""
    if toks[2] != "-m":
        return None
    try:
        a = shlex.split(" ".join(toks))
    except ValueError:
        return ""
    return " ".join(a[3:]).strip() if len(a) >= 4 else ""


def guard(shell, line):
    """gate: (code, text) for a gated line or a confirm line, else None.
    'rm x' -> FAIL · gated · type: confirm rm x. Exactly that typed line runs it once (in the cwd of the gate)."""
    toks = _toks(line)
    if not toks:
        return None
    if toks[0] == CONFIRM:
        want = " ".join(toks[1:])
        if getattr(shell, "accepted", False):
            return "FAIL", f"FAIL · confirm · typed only: Enter never confirms"
        p = _pending(shell)
        if not want:
            return "FAIL", "FAIL · confirm · confirm what? (type the line the gate showed)"
        if not p or p[1] != want:
            return "FAIL", f"FAIL · confirm · nothing pending for: {want} (run it first, then type the confirm line)"
        _set_pending(shell, None)
        return _confirmed(p[0], p[1])
    w = gated(line)
    if w is None or w == CONFIRM:
        return None
    if w == "git commit":
        msg = _commit_msg(toks)
        if msg is None:
            return None
        if not msg:
            return "FAIL", 'FAIL · git commit · message required: git commit -m "MSG"'
    n = norm(line)
    _set_pending(shell, (os.path.realpath(getattr(shell, "cwd", None) or os.getcwd()), n))
    return "FAIL", f"FAIL · gated · type: {CONFIRM} {n}"


def _confirmed(cwd, line):
    try:
        argv = shlex.split(line)
    except ValueError as e:
        return "FAIL", f"FAIL · confirm · {e}"
    if argv[:2] == ["git", "commit"]:
        argv = ["git", "commit", "-m", " ".join(argv[3:])]
    if not os.path.isdir(cwd):
        return "FAIL", f"FAIL · confirm · directory gone: {cwd}"
    with in_dir(cwd):
        rc, out, err = _run(argv)
    if rc:
        return _err(line, rc, err or out)
    first = next((l.strip() for l in (out + err).splitlines() if l.strip()), "done")
    head = f"OK · {line} · {first}"
    return "OK", head + ("\n⏎ git st" if argv[0] == "git" else "")


@contextlib.contextmanager
def in_dir(path):
    """Run the block in PATH (the session cwd), then go back; None = stay."""
    old = os.getcwd() if path else None
    if path:
        os.chdir(path)
    try:
        yield
    finally:
        if old:
            os.chdir(old)


def _run(argv, timeout=TIMEOUT):
    """(rc, stdout, stderr) of a real command; rc 127 when it is not on PATH."""
    if not shutil.which(argv[0]):
        return 127, "", f"{argv[0]}: not on PATH"
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)
    return p.returncode, p.stdout, p.stderr


def _err(word, rc, err):
    return "FAIL", f"FAIL · {word} · exit {rc} · {' '.join(err.strip().splitlines()[-1:])}".rstrip(" ·")


def git(rest):
    """git st: status (short, branch); dirty -> ⏎ git diff. git diff: stat + patch; ⏎ git st."""
    sub = rest.split()
    if sub[:1] in (["st"], ["status"]):
        rc, out, err = _run(["git", "status", "--short", "--branch"])
        if rc:
            return _err("git st", rc, err)
        lines = out.rstrip("\n").splitlines()
        branch = lines[0][3:] if lines and lines[0].startswith("## ") else "?"
        changes = lines[1:]
        if not changes:
            return "OK", f"OK · git st · {branch} · clean"
        return "OK", "\n".join([f"OK · git st · {branch} · {len(changes)} changed"] + changes + ["⏎ git diff"])
    if sub[:1] == ["diff"]:
        rc, out, err = _run(["git", "diff", "--stat"] + sub[1:])
        if rc:
            return _err("git diff", rc, err)
        if not out.strip():
            return "OK", "OK · git diff · no unstaged changes\n⏎ git st"
        _, patch, _ = _run(["git", "diff"] + sub[1:])
        stat = out.rstrip("\n").splitlines()
        body = chatsh.page("\n".join(stat[:-1] + [patch.rstrip("\n")]))
        return "OK", "\n".join([f"OK · git diff · {stat[-1].strip()}", body] + ([] if "· MORE)" in body else ["⏎ git st"]))
    return "FAIL", f"FAIL · git {rest} · prototype knows: git st, git diff (anything else: bash)"


def _walk_find(name):
    for d, dirs, files in os.walk("."):
        dirs[:] = sorted(x for x in dirs if x != ".git")
        for f in sorted(dirs + files):
            if fnmatch.fnmatch(f, name):
                return os.path.join(d, f)
    return None


def find(rest):
    """find NAME (a glob): the first hit under '.', ⏎ cat HIT."""
    name = rest.strip()
    if not name or len(name.split()) > 1:
        return "FAIL", "FAIL · find · needs one name: find NAME (glob ok)"
    hit = None
    if os.name != "nt" and shutil.which("find"):  # Windows' find.exe is a different tool
        rc, out, err = _run(["find", ".", "-name", ".git", "-prune", "-o", "-name", name, "-print"])
        if rc and not out:
            return _err("find", rc, err)
        hit = next((l for l in out.splitlines() if l.strip()), None)
    else:
        hit = _walk_find(name)
    if not hit:
        return "PARTIAL", f"PARTIAL · find {name} · no hits under {os.getcwd()}"
    nxt = f"cat {hit}" if os.path.isfile(hit) else f"du {hit}"
    return "OK", f"OK · find {name} · {hit}\n⏎ {nxt}"


def _real_name(path):
    """True when PATH's last part is spelled as on disk (a case-insensitive file system also opens tasks.md for
    TASKS.md; that is a match, not the exact name)."""
    d, name = os.path.split(path)
    try:
        return name in os.listdir(d or ".")
    except OSError:
        return False


def cat_resolve(arg, base):
    """(path, note) for cat ARG inside BASE: the exact name first; else the one file in that folder whose name is
    ARG (or ARG.md) in any case, noted '(matched NAME)'. (None, why) when absent, ambiguous or outside BASE."""
    full = os.path.realpath(os.path.expanduser(arg))
    if not _within(full, base):
        return None, f"outside the scope ({base})"
    if os.path.isfile(full) and _real_name(os.path.abspath(os.path.expanduser(arg))):
        return full, None
    d, name = os.path.split(os.path.abspath(os.path.expanduser(arg)))
    try:
        entries = sorted(os.listdir(d))
    except OSError:
        return None, "No such file or directory"
    want = {name.lower(), name.lower() + ".md"}
    hits = [e for e in entries if e.lower() in want and os.path.isfile(os.path.join(d, e))]
    if len(hits) > 1:
        return None, "ambiguous: " + ", ".join(hits)
    if hits:
        p = os.path.realpath(os.path.join(d, hits[0]))
        if not _within(p, base):
            return None, f"outside the scope ({base})"
        return p, f"(matched {hits[0]})"
    return None, "Is a directory" if os.path.isdir(full) else "No such file or directory"


def cat(args, base=None, strict=True):
    """cat FILE…: the real cat, read-only, confined to BASE (the project, the data root after cd, else the cwd).
    Exact name first, then one case-insensitive match (.md may be left out) with a '(matched NAME)' note; two
    matches FAIL with the candidates. Never chat-shell's CAT (SHOW): that is the uppercase register.
    STRICT=False (several words): None unless every word is a file here, so prose stays prose."""
    if isinstance(args, str):
        args = args.split()
    base = os.path.realpath(base or os.getcwd())
    word = "cat " + " ".join(args) if args else "cat"
    if not args:
        return "FAIL", "FAIL · cat · needs a FILE (read-only: cat FILE…)"
    if any(a.startswith("-") for a in args):
        return "FAIL", f"FAIL · {word} · options and stdin are not supported (read-only: cat FILE…)"
    found = []
    for a in args:
        p, note = cat_resolve(a, base)
        if p is None:
            return ("FAIL", f"FAIL · {word} · {a}: {note}") if strict else None
        found.append((p, note))
    parts, notes = [], []
    for p, note in found:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                parts.append(f.read())
        except OSError as e:
            return "FAIL", f"FAIL · {word} · {e}"
        if note:
            notes.append(note)
    body = "".join(parts)
    n = body.count("\n") + (0 if body.endswith("\n") or not body else 1)
    return "OK", "\n".join([f"OK · {word} · {n} lines"] + notes + [body.rstrip("\n")])


def _walk_size(path):
    total = 0
    for d, _, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(d, f)).st_size
            except OSError:
                pass
    return total // 1024


def du(rest):
    """du [DIR]: its 5 biggest subdirectories (KiB), ⏎ du BIGGEST."""
    top = rest.strip() or "."
    if not os.path.isdir(top):
        return "FAIL", f"FAIL · du · not a directory: {top}"
    subs = sorted(os.path.join(top, e) if top != "." else e for e in os.listdir(top)
                  if os.path.isdir(os.path.join(top, e)) and not os.path.islink(os.path.join(top, e)))
    if not subs:
        return "OK", f"OK · du {top} · no subdirectories"
    if os.name != "nt" and shutil.which("du"):
        rc, out, err = _run(["du", "-sk"] + subs, timeout=60)
        sizes = []
        for l in out.splitlines():
            k, _, p = l.partition("\t")
            if k.isdigit():
                sizes.append((int(k), p))
        if not sizes:
            return _err("du", rc, err)
    else:
        sizes = [(_walk_size(s), s) for s in subs]
    sizes.sort(key=lambda x: -x[0])
    rows = [f"{k:>9} K  {p}" for k, p in sizes[:5]]
    return "OK", "\n".join([f"OK · du {top} · top {len(rows)} of {len(sizes)}"] + rows + [f"⏎ du {sizes[0][1]}"])


BASHRC = """\
# aum in bash. Printed only, nothing was written. To try it in this shell:
#   eval "$(aum bashrc | tail -n +2)"
# After a call, 'aum .' runs the suggested next step (the ⏎ line).
ast()   { aum git st "$@"; }
afind() { aum find "$@"; }"""


def bashrc(rest=""):
    return "OK", "OK · bashrc · 2 functions (ast, afind) · print only\n" + BASHRC


def _within(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def rel(path, root):
    r = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
    return "." if r == "." else r


def cd(shell, arg, root):
    """cd [DIR]: the session cwd, inside the data root only (REPL). No arg = the root; '-' = the previous one."""
    if not getattr(shell, "interactive", False):
        return "PARTIAL", "PARTIAL · cd · only inside the REPL (in bash, use bash's cd)"
    base = getattr(shell, "cwd", None) or os.getcwd()
    if not arg:
        dest = root
    elif arg == "-":
        dest = getattr(shell, "oldcwd", None)
        if not dest:
            return "FAIL", "FAIL · cd - · no previous directory"
    else:
        dest = os.path.join(base, os.path.expanduser(arg))
        if not (os.path.isdir(dest) and _within(dest, root)) and not os.path.isabs(arg):
            dest = os.path.join(root, arg)  # the REPL started outside the root: names are root-relative
    dest = os.path.realpath(dest)
    if not _within(dest, root):
        return "FAIL", f"FAIL · cd {arg} · outside the data root ({root})"
    if not os.path.isdir(dest):
        return "FAIL", f"FAIL · cd {arg} · not a directory"
    shell.oldcwd, shell.cwd = base, dest
    return "OK", f"OK · cd {rel(dest, root)}"


def hud_cwd(shell, root):
    """' · cwd notes/aum' for the HUD once the session has a cwd, else ''. In a workspace: ' · NAME:~/project'."""
    ws = getattr(shell, "ws", None)
    if ws is not None:
        p = getattr(shell, "project", None)
        return f" · {ws.name if len(ws.name) <= 12 else ws.name[:11] + '…'}:~{'/' + p.name if p else ''}"
    c = getattr(shell, "cwd", None)
    if not c:
        return ""
    r = rel(c, root)
    return f" · cwd {r if len(r) <= 18 else '…' + r[-17:]}"


def _read_lines(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def _page_args(args):
    """[-n N | -N] [-f] FILE [+K] -> (n, follow, file, start) or None (not this shape: prose / chat-shell)."""
    n, follow, start, files = PAGE, False, None, []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-n" and i + 1 < len(args) and args[i + 1].isdigit():
            n, i = int(args[i + 1]), i + 2
            continue
        if re.fullmatch(r"-\d+", a):
            n = int(a[1:])
        elif a == "-f":
            follow = True
        elif re.fullmatch(r"\+\d+", a):
            start = int(a[1:])
        else:
            files.append(a)
        i += 1
    if len(files) != 1 or not os.path.isfile(files[0]) or n < 1:
        return None
    return n, follow, files[0], start


def _nflag(n):
    return "" if n == PAGE else f"-n {n} "


def head(args):
    """head [-n N] FILE [+K]: lines K..K+N-1 (K=1); ⏎ the next page."""
    a = _page_args(args)
    if not a or a[1]:
        return None
    n, _, p, start = a
    try:
        lines = _read_lines(p)
    except OSError as e:
        return "FAIL", f"FAIL · head · {e}"
    k = max(1, start or 1)
    chunk = lines[k - 1:k - 1 + n]
    if not chunk:
        return "PARTIAL", f"PARTIAL · head {p} · no line {k} ({len(lines)} lines)"
    end = k - 1 + len(chunk)
    out = [f"OK · head {p} · lines {k}–{end} of {len(lines)}"] + chunk
    if end < len(lines):
        out.append(f"⏎ head {_nflag(n)}{p} +{end + 1}")
    return "OK", "\n".join(out)


_FOLLOW = {}  # realpath -> lines seen by tail (this session); tail -f shows what came after


def tail(args):
    """tail [-n N] FILE: the last N lines, ⏎ tail -f FILE. tail -f FILE: the lines added since (no blocking)."""
    a = _page_args(args)
    if not a or a[3] is not None:
        return None
    n, follow, p, _ = a
    try:
        lines = _read_lines(p)
    except OSError as e:
        return "FAIL", f"FAIL · tail · {e}"
    key, total = os.path.realpath(p), len(lines)
    seen = _FOLLOW.get(key)
    _FOLLOW[key] = total
    nxt = f"⏎ tail -f {p}"
    if follow and seen is not None and seen <= total:
        new = lines[seen:]
        if not new:
            return "OK", f"OK · tail -f {p} · no new lines ({total})\n{nxt}"
        new = new[-max(n, PAGE * 5):]
        return "OK", "\n".join([f"OK · tail -f {p} · {total - seen} new · lines {seen + 1}–{total}"] + new + [nxt])
    chunk = lines[-n:] if lines else []
    word = f"tail -f {p}" if follow else f"tail {p}"
    note = " · following from here" if follow else ""
    return "OK", "\n".join([f"OK · {word} · lines {total - len(chunk) + 1}–{total} of {total}{note}"] + chunk + [nxt])


MAKEFILES = ("GNUmakefile", "makefile", "Makefile")
NO_SUGGEST = {"clean", "distclean", "mrproper", "install", "uninstall", "deploy", "publish", "release", "push",
              "upload", "dist"}
TEST_TARGETS = ("test", "check", "tests")
_TARGET_RE = re.compile(r"^([A-Za-z0-9_][^:#=$%\t]*?)\s*:(?![:=])")


def make_targets(path):
    """Targets of a Makefile in file order (no special .TARGETS, variables or pattern rules)."""
    out = []
    try:
        lines = _read_lines(path)
    except OSError:
        return out
    for l in lines:
        m = _TARGET_RE.match(l)
        if m:
            for t in m.group(1).split():
                if t not in out:
                    out.append(t)
    return out


def _next_target(targets, ran):
    after = targets[targets.index(ran) + 1:] if ran in targets else targets
    nxt = next((t for t in after if t not in NO_SUGGEST), None)
    if nxt:
        return nxt
    return next((t for t in TEST_TARGETS if t in targets and t != ran), None)


def make(args):
    """make [TARGET] with a Makefile here: the real make. OK -> ⏎ the next target (file order) or the test target;
    FAIL -> the first error line. None: no Makefile here / an unknown word (prose)."""
    mf = next((f for f in MAKEFILES if os.path.isfile(f)), None)
    if not mf or len(args) > 1:
        return None
    targets = make_targets(mf)
    if args and args[0] not in targets:
        return None
    ran = args[0] if args else (targets[0] if targets else "")
    word = f"make {args[0]}" if args else "make"
    rc, out, err = _run(["make"] + args, timeout=MAKE_TIMEOUT)
    if rc == 127:
        return "FAIL", f"FAIL · {word} · make: not on PATH"
    text = (out + err).rstrip("\n").splitlines()
    if rc:
        first = next((l for l in (err + out).splitlines() if re.search(r"error|\*\*\*", l, re.I)), None)
        first = first or (text[-1] if text else "")
        return "FAIL", f"FAIL · {word} · exit {rc} · {first.strip()}"
    nxt = _next_target(targets, ran)
    body = [f"OK · {word} · exit 0 · {len(text)} lines"] + text[-8:]
    return "OK", "\n".join(body + ([f"⏎ make {nxt}"] if nxt else []))


def route(shell, s, root):
    """The words of one line: (code, text), or None when the line is not one of them (prose, chat-shell)."""
    t = s.split()
    if not t:
        return None
    if t[0] == "cd" and len(t) <= 2:
        return cd(shell, t[1] if len(t) == 2 else "", root)
    with in_dir(getattr(shell, "cwd", None)):
        if t[0] == "git" and t[1:2] and t[1] in ("st", "status", "diff"):
            return git(s[3:].strip())
        if t[0] == "find" and len(t) == 2 or t[0] == "du" and len(t) <= 2 or s == "bashrc":
            return TOOLS[t[0]](s[len(t[0]):].strip())
        if t[0] == "cat" and len(t) <= 4:  # lowercase cat is cat, never SHOW (TASKS #17)
            p = getattr(shell, "project", None)
            base = p.root if p else (root if getattr(shell, "cwd", None) else os.getcwd())
            return cat(t[1:], base, strict=len(t) <= 2)
        if t[0] in ("head", "tail") and 2 <= len(t) <= 5:
            return (head if t[0] == "head" else tail)(t[1:])
        if t[0] == "make" and len(t) <= 2:
            return make(t[1:])
    return None


TOOLS = {"git": git, "find": find, "du": du, "bashrc": bashrc}
