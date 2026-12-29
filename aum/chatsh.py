#!/usr/bin/env python3
"""chatsh: the chat shell (read, eval, print, loop). Spec: README.md.

Modes
  chatsh.py                 interactive loop (or lines on stdin)
  chatsh.py --route LINE    one line; exit 3 if LINE is not a command (stays conversation)

P0: command table, exit codes (OK/PARTIAL/FAIL), dry run '?', HISTORY, SPEC
P1: --route (wire to chat), STATUS, did-you-mean, MORE paging, sentence guard, path confinement
P2: git-like spec view: DIFF, LOG, TAG, SHOW; head:arg concatenation
EL <form>: Emacs Lisp REPL, unsafep-gated
All commands are class 'none' (read-only). There is no code path to a public action.
"""
import difflib, json, os, re, shlex, shutil, subprocess, sys, tempfile, time

try:
    import resource  # Unix only; absent on native Windows Python
except ImportError:
    resource = None

HIST = os.path.expanduser(os.environ.get("CHATSH_HISTORY", "~/.chatsh_history"))
ROOT = os.path.realpath(os.environ.get("CHATSH_ROOT", os.getcwd()))
DATA = ROOT  # shipped specs and words.md; ROOT may move to the cwd for LS/RG/SHOW
PAGE = int(os.environ.get("CHATSH_PAGE", "8"))
MORE_FILE = HIST + ".more"
REVIEW_PATCH = HIST + ".spec.patch"
SPEC_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md")
NOT_A_COMMAND = 3
MAX_WORDS = 6  # longer lines are sentences, not commands
HERE = os.path.dirname(os.path.abspath(__file__))
EL_FILE = os.path.join(HERE, "elisp", "chatsh-el.el")
EL_TIMEOUT, EL_MAX_OUT = 10, 4000
NO_EMACS = "emacs not installed (EL needs emacs on PATH)"


def sh(cmd, timeout=30):
    p = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    out = (p.stdout or p.stderr).strip()
    return ("OK" if p.returncode == 0 else "FAIL"), out


def confine(path):
    """Resolve path inside ROOT; None if it escapes."""
    full = os.path.realpath(os.path.join(ROOT, path))
    return full if full == ROOT or full.startswith(ROOT + os.sep) else None


def ls(args):
    paths = []
    for a in args or ["."]:
        p = confine(a)
        if p is None:
            return "FAIL", f"{a}: outside the current folder"
        paths.append(shlex.quote(os.path.relpath(p, ROOT)))
    return sh("ls -p " + " ".join(paths))


def rg(args):
    if not args:
        return "FAIL", "RG needs a pattern"
    code, out = sh("rg -n -i --max-columns 120 --max-columns-preview -g '!repos' -g '!transcripts' "
                   + shlex.quote(" ".join(args)) + " . | head -30")
    return ("OK" if out else "PARTIAL"), out or "no hits"


def day(_):
    script = os.path.join(ROOT, "scripts", "day-start.sh")
    if not os.path.exists(script):
        return "FAIL", "scripts/day-start.sh not found"
    code, out = sh(shlex.quote(script), timeout=60)
    return code, out


def status(args):
    """Git status for the current working tree, independent of the AUM data root."""
    if args:
        return "FAIL", "STATUS takes no arguments"
    result = subprocess.run(["git", "--no-optional-locks", "status", "--short", "--branch"],
                            capture_output=True, text=True, timeout=30)
    return ("OK" if result.returncode == 0 else "FAIL"), (result.stdout or result.stderr).rstrip("\n")


def history(args):
    n = int(args[0]) if args and args[0].isdigit() else 10
    try:
        lines = open(HIST).read().splitlines()[-n:]
    except FileNotFoundError:
        lines = []
    return ("OK" if lines else "PARTIAL"), "\n".join(lines) or "empty"


def spec(args):
    text = open(SPEC_FILE).read().splitlines()
    if args:
        hits = [l for l in text if " ".join(args).lower() in l.lower()]
        return ("OK" if hits else "PARTIAL"), "\n".join(hits) or "no hits"
    heads = [l for l in text if l.startswith("#")]
    return "OK", "\n".join(heads) + f"\n({len(text)} lines · SPEC <word> to search)"


def more(_):
    try:
        rest = open(MORE_FILE).read()
    except FileNotFoundError:
        return "PARTIAL", "nothing more"
    os.remove(MORE_FILE)
    return "OK", rest.rstrip("\n")


GLOSSARY = "words.md"


def glossary_names(bold, keep_case=False):
    """Names an entry answers to: 'd / drop, Factor semantics' -> d, drop.
    keep_case: as written; default lowercased (HELP)."""
    b = bold.replace("`", "").strip()
    extra = []
    m = re.match(r"^(.*?)\s*\((\w+)\)\s*:?$", b)  # ASCII Ursprache (AU)
    if m:
        b, extra = m.group(1), [m.group(2)]
    b = b.split(" = ")[0]
    b = re.split(r", | \(|: ", b)[0].strip()
    if b.endswith(":") and len(b) > 1:
        b = b[:-1]
    names = [n.strip() for n in b.split(" / ")] + extra
    return [n if keep_case else n.lower() for n in names if n]


def glossary_entries():
    """[(line_no, names, text)] for every '- **Name** ...' entry; text = rest of the line + indented continuation."""
    try:
        lines = open(os.path.join(DATA, GLOSSARY)).read().splitlines()
    except FileNotFoundError:
        return []
    out = []
    for i, l in enumerate(lines):
        m = re.match(r"^- \*\*(.+?)\*\*(.*)$", l)
        if not m:
            continue
        body = [m.group(2).lstrip(": ").strip()]
        notes = []
        for c in lines[i + 1:]:
            if c.startswith("  "):
                (notes or body).append(c.strip())
            elif c.startswith("- ") and not c.startswith("- **"):
                notes.append(c)  # dated status lines after the entry ("Status: reopened" ... "back to accepted")
            else:
                break
        if notes:
            body += ["", "Dated lines after it:"] + notes
        out.append((i + 1, glossary_names(m.group(1)), m.group(1), "\n".join(body)))
    return out


def describe(word):
    """describe-symbol: every facet the word has (command, key, glossary term). [] if none."""
    facets = []
    up = word.upper()
    if up in ALIASES and ALIASES[up] != up:
        facets.append(f"{word.lower()} is an alias for ‘{ALIASES[up]}’ in ‘chatsh.py’.")
        up = ALIASES[up]
    if word in COMMANDS:  # a lowercase command of its own (top): case carries meaning
        up = word
    c = COMMANDS.get(up)
    if c and not c.get("key_only"):
        facets.append(f"{up} is a chat-shell command in ‘chatsh.py’.\n\n({up}{' ' + c['args'] if c['args'] else ''})\n\n"
                      f"{c['help'][0].upper() + c['help'][1:]}.\nClass: {c['class']} · runs: {c['runs']}")
    if word in KEYMAP:
        k = KEYMAP[word]
        kc = COMMANDS.get(k)
        facets.append(f"{word} runs the command {k} (found in the chat-shell keymap)."
                      + (f"\n{kc['help'][0].upper() + kc['help'][1:]}." if kc else ""))
    for line_no, names, bold, text in glossary_entries():
        if word.lower() in names:
            facets.append(f"{bold.replace('`', '').rstrip(':')} is a term in ‘words.md’ (line {line_no}).\n\n{text}")
    return facets


def help_(args):
    if args:
        word = " ".join(args)
        facets = describe(word)
        if facets:
            return "OK", "\n\n".join(facets)
        names = sorted({n for _, ns, _, _ in glossary_entries() for n in ns})
        n = difflib.get_close_matches(word.lower(), names, n=1, cutoff=0.8)
        return "PARTIAL", (f"{word}: no command, key or glossary term"
                            + (f" · did you mean {n[0]}?" if n else " · HELP · MORE lists commands"))
    names = sorted(set(ROUTABLE) | set(ALIASES), key=lambda w: (len(w), w))  # shortest first (FRAME BOUNDS)
    keys = " ".join(f"{k}={c.lower()}" for k, c in sorted(KEYMAP.items()))
    shown = []
    for n in names:  # TOP and top are two commands: both shown, as cased
        n = n if n.lower() in COMMANDS and n.upper() in COMMANDS else n.lower()
        if n not in shown:
            shown.append(n)
    return "OK", (f"keys: {keys}\n<cmd>? = dry run · q = quit · SHOW:spec = one word\n" + " ".join(shown))


def find_emacs():
    """$CHATSH_EMACS, then the user-space wrapper, then emacs on PATH."""
    for c in (os.environ.get("CHATSH_EMACS"), shutil.which("emacs")):
        if c and os.access(c, os.X_OK):
            return c
    return shutil.which("emacs")


def _el_limits():
    resource.setrlimit(resource.RLIMIT_CPU, (EL_TIMEOUT, EL_TIMEOUT))
    resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))


def el(form):
    """EL <form>: one Elisp form, unsafep-checked, evaluated in emacs --batch, printed with prin1.
    The form is the raw rest of the line (a string), not split words."""
    if not form:
        return "FAIL", "EL needs a form, e.g. EL (+ 1 2)"
    emacs = find_emacs()
    if not emacs:
        return "FAIL", NO_EMACS
    with tempfile.TemporaryDirectory(prefix="chatsh-el-") as home:
        env = {"PATH": "/usr/bin:/bin", "HOME": home, "EMACS_HOME": home, "LANG": "C.UTF-8",
               "CHATSH_ROOT": ROOT, "CHATSH_EL_FORM": form}  # replaced, not inherited: no secrets reach Emacs
        try:
            p = subprocess.run([emacs, "--batch", "-Q", "-l", EL_FILE, "-f", "chatsh-el-main"], env=env, cwd=home,
                               capture_output=True, text=True, timeout=EL_TIMEOUT, preexec_fn=_el_limits if resource else None)
        except subprocess.TimeoutExpired:
            return "FAIL", f"timeout ({EL_TIMEOUT} s)"
    out = p.stdout if p.stdout else p.stderr.strip()[-300:]
    if len(out) > EL_MAX_OUT:
        out = out[:EL_MAX_OUT] + f" … (cut at {EL_MAX_OUT} chars)"
    if p.returncode < 0:
        return "FAIL", f"limit hit (signal {-p.returncode})"
    return ("OK" if p.returncode == 0 else "FAIL"), out


def raw_rest(line):
    """The rest of the line after the head word (or after HEAD:), untouched."""
    s = line.strip()
    first = s.split()[0]
    if ":" in first and not first.startswith(":"):
        return s.partition(":")[2].strip()
    return s[len(first):].strip()


def one_sexp(rest):
    """Routing for EL: the rest looks like one s-expression (Emacs's reader decides for real)."""
    return not rest or rest[0] in "('`\"?[" or rest.startswith("#'") or len(rest.split()) == 1


STACK_FILE = HIST + ".stack.json"


def stack_load():
    try:
        with open(STACK_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"items": [], "log": [], "pending": None, "last": None}


def stack_save(st):
    os.makedirs(os.path.dirname(STACK_FILE) or ".", exist_ok=True)
    with open(STACK_FILE + ".tmp", "w") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(STACK_FILE + ".tmp", STACK_FILE)


def stack_view(st):
    items = st["items"]
    return f"stack ({len(items)}): " + (" · ".join(reversed(items)) if items else "empty")


def add(args, st=None):
    """a:<item>: push an item on the stack."""
    st = st or stack_load()
    item = " ".join(args).strip()
    if not item:
        return "PARTIAL", "nothing added · a:<item>\n" + stack_view(st)
    st["items"].append(item)
    record(st, "add", item)
    stack_save(st)
    return "OK", f"+ {item}\n" + stack_view(st)


def drop(args, st=None):
    """d: drop the top item (x --)."""
    st = st or stack_load()
    if not st["items"]:
        return "PARTIAL", "stack empty"
    item = st["items"].pop()
    record(st, "drop", item)
    stack_save(st)
    return "OK", f"- {item}\n" + stack_view(st)


UNDO_LIMIT = 200  # records kept (Emacs undo-limit, by count)


def record(st, op, item, by_undo=False):
    st["log"].append([op, item, by_undo])
    extra = len(st["log"]) - UNDO_LIMIT
    if extra > 0:
        del st["log"][:extra]
        if st.get("pending") is not None:
            st["pending"] = max(0, st["pending"] - extra)


def undo(args, st=None, dry=False):
    """UNDO: Emacs undo for the stack.
    Undo is a change too; a run of UNDOs walks back via 'pending'; any other command breaks the run,
    so the next UNDO undoes the undo (Redo)."""
    st = st or stack_load()
    pending = st.get("pending") if st.get("last") == "UNDO" else None
    if pending is None:
        pending = len(st["log"])
    if pending <= 0:
        return "PARTIAL", "No further undo information\n" + stack_view(st)
    op, item, by_undo = (st["log"][pending - 1] + [False])[:3]
    word = "Redo" if by_undo else "Undo"
    inverse = "drop" if op == "add" else "add"
    sign = "-" if inverse == "drop" else "+"
    if dry:
        return "OK", f"would {word} · {sign} {item}\n" + stack_view(st)
    if inverse == "drop":
        if not st["items"] or st["items"][-1] != item:
            return "FAIL", f"undo record does not match the stack top ({item!r}); nothing changed"
        st["items"].pop()
    else:
        st["items"].append(item)
    st["pending"] = pending - 1  # before record(): trimming at UNDO_LIMIT shifts it (bug found by the oracle)
    record(st, inverse, item, by_undo=True)
    stack_save(st)  # 'last' = UNDO is written by run() after this
    return "OK", f"{word} · {sign} {item}\n" + stack_view(st)


def note_command(head):
    """Emacs last-command: every chatsh command breaks an UNDO run. Only if stack.json exists."""
    if not os.path.exists(STACK_FILE):
        return
    st = stack_load()
    st["last"] = head
    if head != "UNDO":
        st["pending"] = None
    stack_save(st)


KEYMAP = {}


def top_view():
    """TOP in the precise AUM output style: standard formats stay raw (load averages,
    as in uptime); everything else is labelled, ' · '-separated, zero/noise columns dropped."""
    try:
        with open("/proc/loadavg") as f:
            load = " ".join(f.read().split()[:3])
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                mem[k] = int(v.split()[0]) // 1024
        total, avail = mem["MemTotal"], mem.get("MemAvailable", mem.get("MemFree", 0))
        used = total - mem.get("MemFree", 0) - mem.get("Buffers", 0) - mem.get("Cached", 0) - mem.get("SReclaimable", 0)
        return "OK", f"{load}\nMem: {total} total · {used} used · {avail} available"
    except (OSError, KeyError, ValueError):
        if sys.platform == "darwin":
            load = " ".join(f"{v:.2f}" for v in os.getloadavg())
            code, vm = sh("vm_stat")
            if code != "OK":
                return "PARTIAL", f"{load}\nMem: unavailable"
            try:
                page_size = os.sysconf("SC_PAGESIZE")
                total = os.sysconf("SC_PHYS_PAGES") * page_size
                pages = dict(re.findall(r"^(Pages [\w ]+):\s+(\d+)\.", vm, re.M))
                # Inactive pages are potential reclaimable memory, so availability is an estimate.
                available = sum(int(pages[name]) for name in (
                    "Pages free", "Pages inactive", "Pages speculative"
                )) * page_size
                gib = 1024 ** 3
                return "OK", (f"{load}\nMem: {total / gib:.1f} GiB total · "
                              f"~{(total - available) / gib:.1f} used · ~{available / gib:.1f} available")
            except (OSError, KeyError, ValueError):
                return "PARTIAL", f"{load}\nMem: unavailable"
        return sh("uptime; vm_stat 2>/dev/null | head -3 || true")

def define_key(keymap, key, command):
    """(define-key KEYMAP KEY DEF): bind one lowercase letter to a command name."""
    assert len(key) == 1 and key.islower(), key
    keymap[key] = command


define_key(KEYMAP, "q", "QUIT")
define_key(KEYMAP, "s", "STATUS")
define_key(KEYMAP, "a", "ADD")
define_key(KEYMAP, "d", "DROP")
define_key(KEYMAP, "n", "NEXT")


def key_lookup(line):
    """(key, command, args, dry) if LINE is a key press: the whole message, or key:arg. Else None."""
    words = line.strip().split()
    if not words:
        return None
    k, colon, rest = words[0].partition(":")
    dry = k.endswith("?") and len(k) == 2
    k = k[:-1] if dry else k
    if k not in KEYMAP or (not colon and len(words) > 1):
        return None  # "d is for drop", "a good point" stay conversation
    args = ([rest] if rest else []) + words[1:]
    if len(args) + 1 > MAX_WORDS:
        return None
    return k, KEYMAP[k], args, dry


W_SPECS = {"spec": "notes/spec", "aum": "notes/aum/spec-v4", "grammar": "notes/aum/grammar", "git": "notes/aum/git-spec",
           "matrix": "notes/aum/matrix", "cli": "notes/aum/cli-layer", "transform": "notes/transform/spec-v1",
           "obfuscation": "notes/obfuscation/spec"}
# Shipped skill files (aum-data/). First hit wins over the legacy notes/*.txt layout.
DATA_SPECS = {"spec": "spec.md", "aum": "spec.md", "grammar": "grammar.md", "words": "words.md",
              "dictionary": "dictionary.md", "resolution": "resolution.md", "vocabularies": "vocabularies.md",
              "am": "am.md"}


def diff(args):
    """One unified root-spec patch, suitable for inline review."""
    ref = args[0] if args else ""
    if ref and ref[0].isdigit():
        ref = "spec-" + ref
    result = subprocess.run("scripts/spec-diff.sh " + shlex.quote(ref), shell=True, cwd=ROOT,
                            capture_output=True, text=True, timeout=60)
    code = "OK" if result.returncode == 0 else "FAIL"
    out = (result.stdout or result.stderr).rstrip("\n")
    if code != "OK":
        return code, out
    return "OK", out or f"no spec changes since {ref or 'the last snapshot'}"


def is_spec_patch(out):
    return out.startswith(("--- ", "diff --git "))


def remember_spec_patch(code, out):
    if code == "OK" and is_spec_patch(out):
        with open(REVIEW_PATCH, "w", encoding="utf-8", newline="\n") as f:
            f.write(out + "\n")
    elif os.path.exists(REVIEW_PATCH):
        os.remove(REVIEW_PATCH)


def log(args):
    """git log for the day: today's notes, newest first."""
    n = int(args[0]) if args and args[0].isdigit() else 8
    note = os.path.join(ROOT, "memory", time.strftime("%Y-%m-%d") + ".md")
    try:
        lines = [l[:110] for l in open(note).read().splitlines() if l.startswith("- ")]
    except FileNotFoundError:
        return "PARTIAL", "no notes today"
    return "OK", "\n".join(reversed(lines[-n:]))


def tag(_):
    """git tag -l: spec and archetype tags in the current repo, oldest first."""
    return sh("git tag -l 'spec-*' 'archetype/*' --sort=version:refname "
              "--format='%(refname:short)  %(taggerdate:format:%H:%M)  %(objectname:short)'")


def cat_file(name):
    """A workspace file for CAT: exact path, then +.md, then a case-insensitive top-level match. None if absent
    or outside the root. First line: '<path> · <n> lines' (output style)."""
    cands = [name, name + ".md"]
    try:
        low = {e.lower(): e for e in os.listdir(ROOT)}
        cands += [low[c.lower()] for c in (name, name + ".md") if c.lower() in low]
    except OSError:
        pass
    for c in cands:
        full = confine(c)
        if full and os.path.isfile(full):
            try:
                text = open(full, encoding="utf-8", errors="replace").read().rstrip()
            except OSError:
                return None
            rel = os.path.relpath(full, ROOT)
            return f"{rel} · {text.count(chr(10)) + 1} lines\n{text}"
    return None


NEXT_STATES = (("DEMO", "waiting for you"), ("RUNNING", "running"), ("NEXT", "next"))


NO_BOARD = "no TASKS.md here (agent: ask the tracker for my open tickets, most important first)"


def tasks_file():
    """The board for TASKS and NEXT: $AUM_TASKS, the private <home>/TASKS.md, the repo's, else <root>/TASKS.md
    (aum_define.tasks_path; without aum_define next to this file, <root>/TASKS.md). None: no board here."""
    try:
        import aum_define
    except ImportError:
        p = os.path.join(ROOT, "TASKS.md")
        return p if os.path.isfile(p) else None
    return aum_define.tasks_path(ROOT)[0]


def starter_view():
    """TASKS starter: the example list next to the data, labelled as such (never shown as your board)."""
    for p in (os.path.join(DATA, "TASKS.starter.md"), os.path.join(HERE, "aum-data", "TASKS.starter.md")):
        try:
            text = open(p, encoding="utf-8", errors="replace").read().rstrip()
        except OSError:
            continue
        return "OK", f"starter list (no board; your own: TASKS.md) · {text.count(chr(10)) + 1} lines\n{text}"
    return "FAIL", "starter list missing (TASKS.starter.md)"


def tasks_view(args):
    """TASKS: the board in use, like SHOW TASKS: '<path> · <n> lines' then the text. TASKS starter: the example."""
    if args and args[0].lower() == "starter":
        return starter_view()
    if args:
        return "FAIL", "TASKS [starter]"
    p = tasks_file()
    if p is None:
        return "PARTIAL", NO_BOARD
    if os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.join(ROOT, "TASKS.md")):
        return show(["TASKS"])
    try:
        text = open(p, encoding="utf-8", errors="replace").read().rstrip()
    except OSError:
        return "FAIL", f"{p} missing"
    h = os.path.expanduser("~")
    shown = ("~" + p[len(h):] if h and h != "~" and p.startswith(h + os.sep) else p).replace(os.sep, "/")
    return "OK", f"{shown} · {text.count(chr(10)) + 1} lines\n{text}"


def board_items():
    """(path, items) of the board in use, through the TASKS adapters (aum_tasks: any of its formats). None: no board.
    Without aum_tasks next to this file: the aum format only."""
    p = tasks_file()
    if p is None:
        return None
    try:
        text = open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return p, None
    try:
        import aum_tasks
    except ImportError:
        return p, [(n, s, title) for n, s, title in re.findall(r"^# (\d+[a-z]?) \[([^\]]*)\]\s*(.*)$", text, re.M)
                   if not re.search(r"DONE|CLOSED|REJECTED|MOVED", s, re.I)]
    return p, [(i.id, i.state, i.title) for i in aum_tasks.ranked(aum_tasks.parse(text)[1])]


def top_tasks_view(args):
    """TOP: the board's top open task (TOP PRIO first, then prio: N, then file order); the others via MORE."""
    if args:
        return "FAIL", "TOP takes no arguments (lowercase top: load and memory)"
    b = board_items()
    if b is None:
        return "PARTIAL", NO_BOARD
    p, items = b
    if items is None:
        return "FAIL", f"{p} missing"
    if not items:
        return "OK", "nothing open"
    rows = [f"#{n} {title[:70]}" for n, _, title in items]
    if len(rows) > 1:
        with open(MORE_FILE, "w") as f:
            f.write("\n".join(rows[1:]) + "\n")
        return "OK", "\n".join([rows[0], f"… (+{len(rows) - 1} lines · MORE)"])
    return "OK", rows[0]


def next_view(args):
    p = tasks_file()
    if p is None:
        return "PARTIAL", NO_BOARD
    try:
        text = open(p, encoding="utf-8").read()
    except OSError:
        return "FAIL", "TASKS.md missing"
    try:  # the TASKS adapters: DEMO / RUNNING / NEXT first, else the open tasks by priority (any board format)
        import aum_tasks
        out = [f"#{i.id} · {label} · {i.title[:60]}" for label, i in aum_tasks.next_items(aum_tasks.parse(text)[1])]
    except ImportError:
        items = re.findall(r"^# (\d+[a-z]?) \[([^\]]*)\]\s*(.*)$", text, re.M)
        out = []
        for key, label in NEXT_STATES:
            for num, state, title in items:
                st = state.upper()
                if st.startswith(key):
                    out.append(f"#{num} · {label} · {title[:60]}")
    if not out:
        return "OK", "nothing open"
    if len(out) > 1:
        with open(MORE_FILE, "w") as f:
            f.write("\n".join(out[1:]) + "\n")
        return "OK", "\n".join(out[:1] + ["⏎ .", f"… (+{len(out) - 1} · MORE)"])
    return "OK", "\n".join(out[:1] + ["⏎ ."])

def _read_text(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read().rstrip()
    except OSError:
        return None


def _data_dirs():
    """Folders that may hold the shipped specs: the data root, then aum-data next to this file."""
    dirs = [DATA]
    skill = os.path.realpath(os.path.join(HERE, "aum-data"))
    if skill not in dirs and os.path.isdir(skill):
        dirs.append(skill)
    return dirs


def show(args):
    """Show a shipped spec (aum-data/*.md), a legacy notes/*.txt view, or a file in the current folder."""
    if not args:
        names = list(DATA_SPECS) + [k for k in W_SPECS if k not in DATA_SPECS]
        return "OK", "SHOW <" + "|".join(names) + ">"
    key = args[0].lower().rsplit(".", 1)[0]
    if "/" in args[0] or "." in args[0]:  # SHOW README.md / SHOW ./spec.md: the file in this folder first
        f = cat_file(args[0])
        if f:
            return "OK", f
    if key in DATA_SPECS:
        for d in _data_dirs():
            text = _read_text(os.path.join(d, DATA_SPECS[key]))
            if text is not None:
                return "OK", text
    if key in W_SPECS:
        text = _read_text(os.path.join(ROOT, W_SPECS[key] + ".txt"))
        if text is not None:
            return "OK", text
    f = cat_file(args[0])
    if f:
        return "OK", f
    n = difflib.get_close_matches(key, list(DATA_SPECS) + list(W_SPECS), n=1, cutoff=0.6)
    if key in W_SPECS or key in DATA_SPECS:
        missing = DATA_SPECS.get(key) or (W_SPECS[key] + ".txt")
        return "FAIL", missing + " missing"
    return "FAIL", f"{key}: no such spec" + (f" · did you mean {n[0]}?" if n else "")


# The command table (spec section 4). Single source of truth for HELP.
# class: none | local | private-remote | public. 'public' is never accepted.
COMMANDS = {
    "LS":      {"args": "[path]", "class": "none", "help": "list a directory", "runs": "ls -p", "fn": ls},
    "RG":      {"args": "pattern", "class": "none", "help": "search the workspace", "runs": "rg -n -i <pattern> .", "fn": rg},
    "TOP":     {"args": "", "class": "none", "help": "the board's top open task, the rest via MORE (lowercase top: load and memory)",
                "runs": "TASKS.md", "fn": lambda a: top_tasks_view(a), "max_args": 0},
    "top":     {"args": "", "class": "none", "help": "load and memory, like top(1) (uppercase TOP: the top task)",
                "runs": "/proc/loadavg; free -m", "fn": lambda a: top_view(), "max_args": 0},
    "TIME":    {"args": "", "class": "none", "help": "local time", "runs": "date",
                "fn": lambda a: ("OK", time.strftime("%a %d %b %H:%M"))},
    "STATUS":  {"args": "", "class": "none", "help": "current Git working tree status", "runs": "git status --short --branch", "fn": status, "max_args": 0},
    "DAY":     {"args": "", "class": "none", "help": "day snapshot", "runs": "scripts/day-start.sh", "fn": day},
    "HISTORY": {"args": "[n]", "class": "none", "help": "last n commands with exit codes", "runs": "tail HISTORY", "fn": history},
    "SPEC":    {"args": "[words]", "class": "none", "help": "spec outline, or lines matching words", "runs": "README.md", "fn": spec},
    "MORE":    {"args": "", "class": "none", "help": "rest of the last cut output", "runs": "(builtin)", "fn": more},
    "HELP":    {"args": "[cmd]", "class": "none", "help": "commands, or one command's row", "runs": "(builtin)", "fn": help_},
    "DIFF":    {"args": "[tag|version]", "class": "none", "help": "single unified spec patch", "runs": "scripts/spec-diff.sh", "fn": diff},
    "LOG":     {"args": "[n]", "class": "none", "help": "today's notes, newest first", "runs": "memory/<today>.md", "fn": log},
    "TAG":     {"args": "", "class": "none", "help": "spec and archetype tags", "runs": "git tag -l", "fn": tag},
    "PS":      {"args": "", "class": "none", "help": "running agent turns", "runs": "ps (claude --mcp)",
                "fn": lambda a: sh("ps -eo etime,args | grep '^ *[0-9:-]* /usr/local/bin/claude --mcp' | cut -c1-40 | sed 's|/usr/local/bin/||' || true")},
    "DF":      {"args": "", "class": "none", "help": "disk: workspace and container", "runs": "df -h; du -sh",
                "fn": lambda a: sh("df -h . | tail -1 | awk '{print $3\" used of \"$2\", \"$5}'; du -sh --exclude=repos --exclude=projects . 2>/dev/null | cut -f1")},
    "WC":      {"args": "", "class": "none", "help": "root-spec sizes (lines words)", "runs": "wc -lw",
                "fn": lambda a: sh("grep -v '^#' notes/rootspecs.txt | sed 's/^ *//' | grep . | xargs wc -lw | sed 's|notes/||'")},
    "NEXT":    {"args": "", "class": "none", "help": "what's next: open TASKS, top item first; Enter approves", "runs": "TASKS.md", "fn": lambda a: next_view(a)},
    "TASKS":   {"args": "[#N|--watch [S]|--raw|starter]", "class": "none",
                "help": "the board ranked: DOING TOP NEXT WAITING NEW LATER ($AUM_TASKS, private, repo, else workspace); "
                        "#N one ticket; --watch [S] redraws until Ctrl-C; --raw the whole file; starter the example",
                "runs": "TASKS.md (aum_tasks.live)", "fn": tasks_view, "max_args": 2},
    "SHOW":    {"args": "<spec|file>", "class": "none", "help": "a shipped spec, or a file in the current folder", "runs": "spec.md / the file", "fn": show},
    "EL":      {"args": "<form>", "class": "none", "help": "evaluate one Emacs Lisp form (unsafep-checked)",
                "runs": "emacs --batch: (prin1 (eval FORM))", "fn": el, "raw": True},
    "ADD":     {"args": "<item>", "class": "local", "help": "push an item on the stack (key a, as a:<item>)",
                "runs": "push onto stack.json", "fn": add, "key_only": True},
    "DROP":    {"args": "", "class": "local", "help": "drop the top item, x -- (key d)",
                "runs": "pop from stack.json", "fn": drop, "key_only": True},
    "UNDO":    {"args": "", "class": "local", "help": "Emacs undo for the stack (undo of an undo = redo)",
                "runs": "stack.json undo log", "fn": undo, "max_args": 0, "dry_fn": True},
}
# FRAME BOUNDS: prioritize by shortest, most used linux bash cli tools:
# the shortest common bash words, mapped onto the table. Lowercase aliases route only as 1-2 word messages.
ALIASES = {"PS": "PS", "DF": "DF", "WC": "WC", "CAT": "SHOW", "MAN": "HELP", "DATE": "TIME", "LESS": "MORE",
           "GREP": "RG", "HIST": "HISTORY", "T": "TOP"}
EXIT_WORDS = ("Q", "EXIT", "SLEEP")
assert all(c["class"] != "public" for c in COMMANDS.values())  # the gate, by construction


ROUTABLE = [c for c in COMMANDS if not COMMANDS[c].get("key_only")]  # words that route; key-only ones don't


def parse(line):
    words = line.strip().split()
    if not words:
        return None
    if ":" in words[0] and not words[0].startswith(":"):  # head:arg concatenation (AU head syntax), e.g. DIFF:0.5.5
        h, _, rest = words[0].partition(":")
        words = [h] + ([rest] if rest else []) + words[1:]
    if len(words) >= 2 and words[0].upper() == "GIT" and words[1].upper().rstrip("?") == "STATUS":
        words = words[1:]
    dry = words[0].endswith("?") or line.strip().endswith("?")
    words = [w.rstrip("?") for w in words]
    if words[0] == "top":  # case is register: lowercase top is top(1), TOP / t the task view
        return "top", words[1:], dry
    head = words[0].upper()
    return ALIASES.get(head, head), words[1:], dry


def is_command(line):
    """Routing rule: a known head and a short line. Everything else stays conversation."""
    if key_lookup(line):
        return True
    p = parse(line)
    if p is None:
        return False
    head, args, _ = p
    if COMMANDS.get(head, {}).get("key_only"):
        return False  # "drop it", "add milk" stay conversation
    if COMMANDS.get(head, {}).get("max_args") is not None and len(args) > COMMANDS[head]["max_args"]:
        return False  # "undo the merge" stays conversation
    if COMMANDS.get(head, {}).get("raw"):
        return one_sexp(raw_rest(line))  # EL (form ...) of any length; "EL is great" stays conversation
    if len(args) + 1 > MAX_WORDS:
        return False
    if line.split()[0].upper().rstrip("?") in ALIASES and len(args) > 1:
        return False  # "man, that is great" stays conversation
    if head in COMMANDS or head in EXIT_WORDS:
        return True
    return near(head) is not None  # a typo of a command (STAUS) fails loudly; other words stay conversation


def near(head):
    m = difflib.get_close_matches(head, ROUTABLE, n=1, cutoff=0.8)
    return m[0] if m else None


def page(out, limit=None):
    limit = PAGE if limit is None else limit
    lines = out.splitlines()
    if len(lines) <= limit:
        return out
    with open(MORE_FILE, "w") as f:
        f.write("\n".join(lines[limit:]) + "\n")
    return "\n".join(lines[:limit]) + f"\n… (+{len(lines) - limit} lines · MORE)"


def run(line):
    kl = key_lookup(line)
    if kl:
        key, head, args, dry = kl
        label = f"{key} → {head}"
    else:
        p = parse(line)
        if p is None:
            return None
        head, args, dry = p
        label = head
    if head in EXIT_WORDS or head == "QUIT":
        return "EXIT"
    cmd = COMMANDS.get(head)
    if cmd and cmd.get("key_only") and not kl:
        cmd = None  # ADD/DROP are reached through their keys only
    if cmd and cmd.get("raw"):  # the form is the raw rest; only HEAD? is a dry run (EL ?a is a form)
        args, dry = raw_rest(line), line.split()[0].split(":")[0].endswith("?")
    if cmd is None:
        n = near(head)
        code, out = "FAIL", f"{head}: not found" + (f" · did you mean {n}?" if n else " · HELP · MORE lists commands")
    elif dry and cmd.get("dry_fn"):
        code, out = cmd["fn"](args, dry=True)
    elif dry:
        code, out = "OK", f"dry run · would run: {cmd['runs']} · class: {cmd['class']}"
    else:
        try:
            code, out = cmd["fn"](args)
        except Exception as e:  # keep the loop alive
            code, out = "FAIL", f"{type(e).__name__}: {e}"
    if not dry:
        note_command(head if cmd else "?")
    os.makedirs(os.path.dirname(HIST) or ".", exist_ok=True)
    with open(HIST, "a") as h:
        h.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {code:7} {line.strip()}\n")
    if head == "DIFF" and not args and not dry:
        remember_spec_patch(code, out)
    limit = 2 if head == "HELP" and not args and not dry else PAGE
    body = out if head in ("MORE", "DIFF") else page(out, limit)
    return f"{code} · {label}{'?' if dry else ''}\n{body}"


def main(argv):
    if len(argv) > 1 and argv[1] == "--route":
        line = " ".join(argv[2:])
        if not is_command(line):
            return NOT_A_COMMAND
        reply = run(line)
        print("OK · bye" if reply == "EXIT" else reply)
        return 0
    tty = sys.stdin.isatty()
    while True:
        if tty:
            print("chatsh$ ", end="", flush=True)
        line = sys.stdin.readline()
        if not line:
            break
        reply = run(line)
        if reply == "EXIT":
            print("OK · bye")
            break
        if reply:
            print(reply)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
