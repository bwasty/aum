#!/usr/bin/env python3
"""aum: the AUM command-line tool (one-shot, or a REPL with no arguments). Rules: SKILL.md and aum-data/spec.md.

  aum                 REPL, prompt 'aum> ', HUD line above it, readline history in ~/.aum_history
  aum status          Git working tree status
  aum summary         one screen: spec-v4, grammar, primary dictionary, TOP PRIO tasks
  aum def WORD        WORD, case-sensitive, in words.md, grammar.md and the primary dictionary
  aum tasks           the board ranked: DOING TOP NEXT WAITING NEW LATER (aum_tasks.py); --watch [S] redraws until
                      Ctrl-C; --raw the whole file; aum #N (show #N, TASKS #N) one ticket verbatim
  aum HUD             the one-line HUD (the summary in one line)
  aum <chatsh line>   any chat-shell command, e.g. aum LS, aum HELP d (chatsh.py's dispatch, not a copy)
  aum WORD -> meaning a private word (~/.config/aum/words.md, $AUM_HOME); aum pr WORD shares it as a draft PR
  aum .               run the stored suggestion (Enter = . in the REPL); none: approve the last output
  aum --json LINE     one-shot as JSON {code, text, suggestion}
  aum ui [view]       the Workbench in the browser, 127.0.0.1 only (aum_ui.py); ui --static · ui stop
  aum --sh            aumsh: AUM line -> one visible bash line -> Enter runs it (the aumsh launcher is the same)
  aum forest LINE     every possible derivation per word, a parse forest (--brief, --svg FILE); no model
  aum test stress     your stress fixtures in $AUM_STRESS_DIR, one PASS|FAIL line each
  aum <sentence>      any other line goes to an agent CLI, one turn ($AUM_AGENT, else claude -p / codex exec)

The Rust build (cargo install aum aumsh aum-am) adds:
  aum --agent NAME    in a terminal: the harness, one conversation with codex, grok (Grok Build) or claw (OpenClaw);
                      plain aum starts it with $AUM_AGENT, else codex. Lines starting with ; run locally (;s, ;n,
                      ;split N), plus clear and q; everything else goes to the agent. Env: AUM_GROK_BIN, AUM_CLAW_CWD,
                      AUM_CLAW_SESSION
  aum --repl          the plain REPL above instead of the harness
  aum desktop         AUM Desktop, the window (macOS; aum ui there too)
  aum serve [--port N]  the phone app's server
  aum upgrade         update the way it was installed: crates.io → latest release, git → latest of that branch,
                      a checkout → that checkout (--main | --tag vX.Y.Z | --path CHECKOUT override)

Stdlib only; runs on macOS python3 (3.9+) and in the container. Read-only, except the history files, local/
(aliases) and the private home (define); pr writes only through a temporary git worktree and a draft PR.
Exit codes (one-shot): 0 OK · 1 PARTIAL · 2 FAIL.
"""
import difflib, hashlib, json, os, re, shlex, shutil, subprocess, sys, time

if sys.platform == "win32":  # the console code page cannot print the separators
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

HERE = os.path.dirname(os.path.realpath(__file__))
MARK = os.path.join("notes", "aum", "spec-v4.md")


def find_root():
    """$AUM_ROOT, $CHATSH_ROOT, else aum-data/ next to this file (the exported drop-in skill), else the nearest
    directory above this file or the cwd that has notes/aum/spec-v4.md, else snapshot/ next to this file."""
    for v in ("AUM_ROOT", "CHATSH_ROOT"):
        if os.environ.get(v):
            return os.path.realpath(os.environ[v])
    if os.path.isdir(os.path.join(HERE, "aum-data")):
        return os.path.realpath(os.path.join(HERE, "aum-data"))
    for start in (HERE, os.getcwd()):
        d = os.path.realpath(start)
        while True:
            if os.path.exists(os.path.join(d, MARK)):
                return d
            up = os.path.dirname(d)
            if up == d:
                break
            d = up
    if os.path.exists(os.path.join(HERE, "snapshot", MARK)):
        return os.path.realpath(os.path.join(HERE, "snapshot"))
    return os.path.realpath(os.getcwd())


ROOT = find_root()
os.environ["CHATSH_ROOT"] = ROOT  # chatsh reads it at import
if "CHATSH_PAGE" not in os.environ and sys.stdout.isatty():
    os.environ["CHATSH_PAGE"] = str(max(8, shutil.get_terminal_size().lines - 3))  # a terminal, not a 28-char pane
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True  # __pycache__ is tracked in this repo; don't touch it
import chatsh  # noqa: E402  the chat-shell dispatch, one source of truth
import aum_define  # noqa: E402
import aum_unix  # noqa: E402
import aum_alias  # noqa: E402
import aum_ws  # noqa: E402  workspaces: projects, cd/pwd, the global view at ~
import am  # noqa: E402  the K-inspired dense core

SPEC_V4 = "spec.md"
GRAMMAR = "grammar.md"
GLOSSARY = chatsh.GLOSSARY
DICT_V1 = "dictionary.md"
DICT_V0 = "dictionary-v0.md"
DICT_LOG = "dictionary-log.md"
DICT_TARGET = 100
TASKS = "TASKS.md"
ACCEPTED = "accepted.md"  # last resolve step: <home>/accepted.md (accept WORD writes it); a legacy one in the data too
HISTFILE = os.path.expanduser(os.environ.get("AUM_HISTFILE", "~/.aum_history"))
PROMPT = "aum> "
EXIT_CODES = {"OK": 0, "PARTIAL": 1, "FAIL": 2}
W = 76  # status/HUD lines stay inside 80 columns


def read(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()
    except (FileNotFoundError, IsADirectoryError):
        return None


def field(text, name):
    m = re.search(r"^" + name + r":\s*(\S+)", text or "", re.M)
    return m.group(1) if m else None


def cut(s, n=W):
    return s if len(s) <= n else s[:n - 1] + "…"


# --- the grammar (Lisp block of grammar.md), read the way au.el reads it -------------------------

def comment_label(comment):
    if not comment:
        return None
    m = re.match(r";+\s*(his|mine|local)\b", comment)
    if m:
        return m.group(1)
    if re.match(r";+\s*(standard|RMS glossary)", comment):
        return "loanword"
    return None


def private_grammar():
    """The private grammar's text (<home>/grammar.md, a rules layer read right after the private words), or None."""
    p = aum_define.home_file(GRAMMAR)
    lines = aum_define._lines(p) if os.path.isfile(p) else None
    return None if lines is None else "\n".join(lines) + "\n"


def grammar_lines(text=False):
    """[(line_no, words, comment, entry)] for the ```lisp block. entry = {head, label} of the top-level
    entry the line belongs to (label as au-grammar-provenance: first-line comment, else the closing line's).
    TEXT: another grammar's text (the private one); default the public grammar.md."""
    text = read(GRAMMAR) if text is False else text
    if text is None:
        return None
    lines = text.splitlines()
    try:
        start = lines.index("```lisp")
        end = lines.index("```", start + 1)
    except ValueError:
        return []
    out, entries, depth, cur = [], [], 0, None
    for i in range(start + 1, end):
        l, toks, buf, comment, in_str, j = lines[i], [], "", None, False, 0
        touched = [cur] if cur else []

        def flush():
            nonlocal buf
            if buf:
                toks.append(buf)
                if cur is not None and cur["head"] is None:
                    cur["head"] = buf
            buf = ""
        while j < len(l):
            ch = l[j]
            if in_str:
                buf += ch
                if ch == "\\":
                    buf += l[j + 1:j + 2]
                    j += 1
                elif ch == '"':
                    in_str = False
                    flush()
            elif ch == '"':
                flush()
                buf, in_str = '"', True
            elif ch == ";":
                flush()
                comment = l[j:]
                break
            elif ch in "()":
                flush()
                if ch == "(":
                    depth += 1
                    if depth == 2:
                        cur = {"head": None, "first": i, "last": i, "label": None}
                        entries.append(cur)
                        touched.append(cur)
                else:
                    depth -= 1
                    if depth == 1 and cur is not None:
                        cur["last"] = i
                        cur = None
            elif ch.isspace():
                flush()
            else:
                buf += ch
            j += 1
        flush()
        out.append([i + 1, toks, comment, touched[0] if touched else None])
    by_line = {n: c for n, _, c, _ in out}
    for e in entries:
        e["label"] = comment_label(by_line.get(e["first"] + 1)) or comment_label(by_line.get(e["last"] + 1))
    return out


def grammar_entries(text=False):
    seen, out = set(), []
    for _, _, _, e in grammar_lines(text) or []:
        if e is not None and id(e) not in seen:
            seen.add(id(e))
            out.append(e)
    return out


def grammar_hits(word, private=False):
    """Lines whose code (not comment) has WORD as an atom or a string, exactly (case-sensitive). PRIVATE: the
    private grammar (<home>/grammar.md), every hit labelled 'private grammar' (resolve step 2, after your words);
    a line whose comment's first label is ;mine is a reading: 'private grammar · proposal' (the proposal step)."""
    lines = private_grammar() if private else read(GRAMMAR)
    if lines is None:
        return []
    raw = lines.splitlines()
    src = aum_define.show_path(aum_define.home_file(GRAMMAR)) if private else "grammar.md"
    hits = []
    for n, toks, comment, e in grammar_lines(lines) or []:
        if any(t == word or (len(t) > 1 and t[0] == t[-1] == '"' and t[1:-1] == word) for t in toks):
            if private:
                label = "private grammar · proposal" if comment_label(comment) == "mine" else "private grammar"
            else:
                label = comment_label(comment) or (e["label"] if e else None) or "unlabelled"
            where = f" in ({e['head']} …)" if e and e["head"] and e["head"].strip('"') != word else ""
            hits.append((f"{src}:{n}{where}", label, raw[n - 1].rstrip()))
    return hits


STATUS_RE = re.compile(r"status:?\s+(?:back to\s+)?\**([^.\n]*)", re.I)


def glossary_label(word, bold, text):
    """(label, why). The last 'Status: …' decides; else '(proposal)' near the start means mine."""
    if re.search(r"standard term", bold + " " + text[:120]):
        return "loanword", "standard term"
    statuses = STATUS_RE.findall(text)
    if statuses:
        s = statuses[-1].replace("*", "").strip()
        m = re.search(r"(?:^|\s)" + re.escape(word) + r" (defined|proposed)", s)
        key = m.group(1) if m else s.split(";")[0].strip().lower()
        if re.match(r"(proposed|hypothesis|open|reopened)", key):
            return "mine", "Status: " + s
        return "his", "Status: " + s
    if "(proposal)" in (bold + " " + text)[:100]:
        return "mine", "proposal"
    return "his", "your words"


def glossary_hits(word):
    """Public words.md entries for WORD; a core word's entries carry the core flag (resolve step 1)."""
    hits = []
    for line_no, _, bold, text in chatsh.glossary_entries():
        if word in chatsh.glossary_names(bold, keep_case=True):
            label, why = ("core", "fixed") if aum_define.is_core(word) else glossary_label(word, bold, text)
            hits.append((f"words.md:{line_no}", f"{label} ({why})", f"**{bold}** {text}"))
    if aum_define.is_core(word) and not hits:  # a core word without a words.md entry (//)
        hits.append(("aum_define.CORE", "core (fixed)", f"**{word}** core word: fixed for everyone (SKILL)"))
    return hits


# --- the primary dictionary ----------------------------------------------------------------------

def dict_source():
    """(name, rel) of the newest dictionary: v1 if present, else v0; (None, None) if neither."""
    for name, rel in (("v1", DICT_V1), ("v0", DICT_V0)):
        if os.path.exists(os.path.join(ROOT, rel)):
            return name, rel
    return None, None


TAGS = {"sh", "git", "acro", "lang", "AUM"}


def dict_rows():
    """[(word, cells, where)]: numbered table rows (entries), then the listed non-entries: 'Next survivors',
    'Dropped as plain' (v1) and 'Near misses'. Reads v0 and v1 (columns differ; the word is column 2)."""
    name, rel = dict_source()
    if rel is None:
        return None, []
    rows, section = [], None
    for l in read(rel).splitlines():
        cells = [c.strip() for c in l.strip().strip("|").split("|")] if l.startswith("|") else []
        if l.startswith("## "):
            section = "dropped" if l.startswith("## Dropped") else ("near" if l.startswith("## Near") else None)
        elif len(cells) >= 3 and cells[0].isdigit():
            rows.append((cells[1], cells, f"entry #{cells[0]}"))
        elif l.startswith("Next survivors") and ":" in l:
            rng = re.search(r"\((\d+[–-]\d+)", l)
            for w, c, t in re.findall(r"\b([A-Za-z]{3,4})(?: (\d+) ([\w+]+))?", l.split(":", 1)[1].split(". ")[0]):
                rows.append((w, ["", w, c, t, ""], f"next survivor{' (' + rng.group(1) + ')' if rng else ''}"))
        elif section == "dropped" and not l.startswith("Survived"):
            for w, it, al in re.findall(r"\b([A-Za-z]{3,4}) (\d+)/(\d+)", l):
                rows.append((w, ["", w, f"IT {it}/{al}", "", ""], "dropped as plain (not IT)"))
        elif section == "near" and l.strip():
            for w, c in re.findall(r"\b([A-Za-z]{3,4}) (\d+)\b", l):
                rows.append((w, ["", w, c, "", ""], "near miss (cut)"))
            section = None
    return name, rows


def dict_label(cells):
    tags = set()
    for c in cells[2:]:
        if c and set(c.split("+")) <= TAGS:
            tags = set(c.split("+"))
            break
    meaning = cells[-1] if len(cells) > 4 else ""
    if "AUM" in tags:
        return "mine" if "mine" in meaning else ("his" if "his" in meaning else "mine")
    return "loanword" if tags else "mine"


def dict_hits(word):
    name, rows = dict_rows()
    hits = []
    for w, cells, where in rows:
        if w == word:
            line = "| " + " | ".join(cells[1:]) + " |" if cells[0] else " ".join(x for x in cells[1:] if x)
            label = (f"{dict_label(cells)} (candidate)" if where.startswith("entry")
                     else "mine (not an entry: the list's cut)")
            hits.append((f"primary-dictionary-{name} {where}", label, line))
    return hits


def dict_count():
    name, rows = dict_rows()
    return name, sum(1 for _, _, where in rows if where.startswith("entry"))


# --- the private dictionary: <home>/dictionary.md (may be a symlink), searched before the public one ----------

def private_dict_rows():
    """[{word, tag, meaning, source, shown, n, num}] from the tables of <home>/dictionary.md, or None if it doesn't
    exist. Columns are found by header name (word, tag, meaning; optional source, #), not by position, so the
    table may carry extra columns (| # | word | IT | all | tag | meaning |)."""
    p = aum_define.home_file(DICT_V1)
    lines = aum_define._lines(p) if os.path.isfile(p) else None
    if lines is None:
        return None
    rows, cols = [], None
    for i, l in enumerate(lines, 1):
        s = l.strip()
        if not s.startswith("|"):
            cols = None
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cols is None:
            names = [c.lower() for c in cells]
            cols = {k: names.index(k) for k in ("#", "word", "tag", "meaning", "source") if k in names}
            if "word" not in cols:
                cols = {}  # a table without a word column: skipped until it ends
            continue
        if not cols or all(re.fullmatch(r":?-*:?", c) for c in cells):
            continue
        get = lambda k: cells[cols[k]] if k in cols and cols[k] < len(cells) else ""  # noqa: E731
        word = get("word").strip("`")
        if word:
            rows.append({"word": word, "tag": get("tag"), "meaning": get("meaning"), "source": get("source"),
                         "shown": [c for j, c in enumerate(cells) if j != cols.get("#")], "n": i, "num": get("#")})
    return rows


def private_dict_hits(word):
    """def WORD: private dictionary rows, labelled 'private dictionary' (resolve 2); a row whose meaning says
    'reading mine' stays listed as 'private dictionary · reading' (the proposal step, never a rule)."""
    rows = private_dict_rows() or []
    src = aum_define.show_path(aum_define.home_file(DICT_V1))
    hits = []
    for r in rows:
        if r["word"] == word:
            label = "private dictionary · reading" if "reading mine" in r["meaning"] else "private dictionary"
            where = f"{src}:{r['n']}" + (f" entry #{r['num']}" if r["num"] else "")
            hits.append((where, label, "| " + " | ".join(r["shown"]) + " |"))
    return hits


# --- TASKS.md -------------------------------------------------------------------------------------

def tasks_file():
    """(path, shown) of the board in use ($AUM_TASKS > <home>/TASKS.md > the repo's > the data's TASKS.md);
    (None, 'none here') without one: TOP / NEXT / TASKS then hand off to the agent's tracker tool."""
    path, src = aum_define.tasks_path(ROOT)
    if src == "none":
        return None, "none here (TOP · NEXT · TASKS: ask the tracker; TASKS starter)"
    if src == "data":
        return path, TASKS
    label = {"AUM_TASKS": "$AUM_TASKS", "private": "private", "repo": "repo"}[src]
    return path, f"{label} · {aum_define.show_path(path)}"  # label first: cut


def read_tasks():
    p = tasks_file()[0]
    return None if p is None else read(p)  # an absolute path: os.path.join(ROOT, abs) is abs


BOARD_WORDS = {"TOP": "TOP", "t": "TOP", "T": "TOP", "NEXT": "NEXT", "next": "NEXT", "n": "NEXT",
               "TASKS": "TASKS", "tasks": "TASKS"}  # lowercase top stays the literal top(1): load and memory


def board_fallback(line):
    """PARTIAL for TOP / NEXT / TASKS when no TASKS.md exists anywhere: the agent asks the tracker instead
    (never an empty list, never the starter list). None when there is a board or LINE is another word."""
    word = BOARD_WORDS.get(line.strip())
    if word is None or tasks_file()[0] is not None:
        return None
    return "PARTIAL", f"PARTIAL · {word} · {aum_define.BOARD_HINT}"


def ticket_fallback(line):
    """PARTIAL for a ticket reference (ABC-123, ABC-123 ->groom, groom: ABC-123): aum holds no tracker and no
    token; the agent's issue-tracker tool resolves it. A ticket-shaped word you defined resolves as that word."""
    ref = aum_define.ticket_ref(line)
    if ref is None or any(h for g, h in def_groups(ref[0]) if g not in ("grammar.md", "man")):
        return None  # the public grammar's (ticket (id "ABC-123")) example is no definition
    tid, stages = ref
    return "PARTIAL", f"PARTIAL · ticket {tid}{' ' + stages if stages else ''} · {aum_define.TRACKER_HINT}"


def top_task():
    tops = top_prio()
    if not tops:
        return None
    num = lambda t: int(re.match(r"\d+", t[0]).group())  # noqa: E731
    return max(tops, key=lambda t: ("in progress" in t[2].lower(), num(t)))[:2]


def page_more(first, rest):
    rest = [l for l in rest]
    while rest and not rest[0].strip():
        rest.pop(0)
    if not rest:
        return "\n".join(first)
    os.makedirs(os.path.dirname(chatsh.MORE_FILE) or ".", exist_ok=True)
    with open(chatsh.MORE_FILE, "w") as f:
        f.write("\n".join(rest) + "\n")
    return "\n".join(first + [f"… (+{len(rest)} lines · MORE)"])


# --- TASKS: the ranked live view, one ticket (#N), --watch, --raw (aum_tasks.live / aum_tasks.ticket) ----------

TICKET_LINE = re.compile(r"^(?:(?:TASKS|tasks|SHOW|show) )?#(\d+[A-Za-z0-9_]*)$")
TASKS_USAGE = "TASKS [#N | --watch [SECONDS] | --raw | starter]"


def tasks_board(shell):
    """(path, shown) of the board TASKS reads: in a workspace project its own board, else tasks_file()."""
    if shell is not None and getattr(shell, "project", None) is not None:
        import aum_tasks
        p = aum_tasks.find_board(shell.project.root)
        return p, (aum_define.show_path(p) if p else None)
    return tasks_file()


def tasks_fit(watch=False, as_json=False):
    """(columns, rows) for the ranked view: the terminal's size (fit it, header and pager line included) in --watch
    or when $LINES is set; else TOP PER PAGE, chatsh's page (a terminal's height already; 8 in a pipe or --json)."""
    cols, lines = shutil.get_terminal_size((W, 0))
    if not as_json and lines and (watch or os.environ.get("LINES", "").isdigit()):
        return cols, max(5, lines - 3)
    return cols, chatsh.PAGE


def tasks_ranked(path, watch=False, as_json=False):
    import aum_tasks
    text = aum_tasks.read_board(path)
    if text is None:
        return "FAIL", f"FAIL · TASKS · {aum_define.show_path(path)} missing"
    rows = aum_tasks.live(text)
    counts = [(lab, sum(1 for r in rows if r[0] == lab)) for lab in aum_tasks.TIER_LABELS]
    cols, limit = tasks_fit(watch, as_json)
    head = cut(" · ".join(["OK · TASKS", f"{len(rows)} NOT DONE"] + [f"{lab} {n}" for lab, n in counts if n]), cols)
    if not rows:
        return "OK", head + "\nnothing open"
    out = [cut(f"{lab:<7} #{tid:<4} {title}", cols) for lab, tid, title in rows]
    return "OK", page_more([head] + out[:limit], out[limit:])


def tasks_ticket(path, tid, line):
    import aum_tasks
    text = aum_tasks.read_board(path)
    if text is None:
        return "FAIL", f"FAIL · {line} · {aum_define.show_path(path)} missing"
    t = aum_tasks.ticket(text, tid)
    if t is None:
        return "FAIL", f"FAIL · {line} · no such ticket in {aum_define.show_path(path)}"
    n, body = t
    return "OK", "\n".join([f"OK · #{tid} · {aum_define.show_path(path)}:{n} · {len(body)} lines"] + body)


def tasks_watch(path, seconds, shell=None):
    """Redraw the ranked view every SECONDS until Ctrl-C (no watch(1): macOS has none). Reads the board each time."""
    if getattr(shell, "json", False) or not sys.stdout.isatty():
        return "FAIL", "FAIL · TASKS --watch · needs a terminal (aum tasks shows one screen)"
    try:
        while True:
            _, text = tasks_ranked(path, watch=True)
            sys.stdout.write("\033[H\033[2J" + text)
            sys.stdout.flush()
            time.sleep(seconds)
    except KeyboardInterrupt:
        sys.stdout.write("\n")
    return "OK", f"OK · TASKS --watch {seconds:g} · stopped"


def tasks_cmd(s, shell=None):
    """(code, text) for TASKS [--watch [S] | --raw], tasks, #N, show #N / SHOW #N / TASKS #N; None for any other
    line (TASKS starter and the dry run TASKS? stay chatsh's)."""
    toks = s.split()
    m = TICKET_LINE.match(" ".join(toks))
    if not m and (not toks or toks[0] not in ("TASKS", "tasks") or toks[1:2] == ["starter"]):
        return None
    line = " ".join(toks)
    if getattr(shell, "ws", None) is not None and shell.project is None:
        return "PARTIAL", f"PARTIAL · {line} · at ~ (workspace {shell.ws.name}): cd NAME first"
    path, _ = tasks_board(shell)
    if path is None:
        return "PARTIAL", f"PARTIAL · {'TASKS' if not m else line} · {aum_define.BOARD_HINT}"
    if m:
        return tasks_ticket(path, m.group(1), line)
    args = toks[1:]
    if not args:
        return tasks_ranked(path, as_json=getattr(shell, "json", False))
    if args == ["--raw"]:
        if shell is not None and shell.project is not None:  # a project's board: the file as aum_ws shows it
            import aum_tasks
            text = (aum_tasks.read_board(path) or "").rstrip()
            return "OK", f"OK · TASKS --raw · {aum_define.show_path(path)} · {text.count(chr(10)) + 1} lines\n" + \
                chatsh.page(text)
        code, out = chatsh.tasks_view([])
        return code, f"{code} · TASKS --raw\n{chatsh.page(out)}"
    if args[0] == "--watch" and len(args) <= 2:
        try:
            sec = float(args[1]) if len(args) == 2 else 10.0
        except ValueError:
            sec = 0
        if sec > 0:
            return tasks_watch(path, sec, shell)
    return "FAIL", f"FAIL · {line} · {TASKS_USAGE}"


def top_prio():
    """Open tasks whose heading says TOP PRIO: [(id, title, state)]."""
    out = []
    for l in (read_tasks() or "").splitlines():
        m = re.match(r"^#\s*(\d+\w*)\s+(.*)$", l)
        if not m or "TOP PRIO" not in m.group(2):
            continue
        b = re.match(r"^\[([^\]]*)\]\s*(.*)$", m.group(2))
        state, title = (b.group(1), b.group(2)) if b else ("", m.group(2))
        if re.search(r"\b(DONE|CLOSED|REJECTED|MOVED)\b", state):
            continue
        out.append((m.group(1), title.strip() or state, state))
    return out


# --- the commands --------------------------------------------------------------------------------

def summary(rest=""):
    """TOP PER PAGE: summary + the top task; the rest via MORE. 'summary --all' = the full screen."""
    code, lines = status_lines()
    if rest.strip() == "--all":
        return code, "\n".join(lines)
    if rest.strip():
        return "FAIL", f"FAIL · summary {rest.strip()} · summary [--all]"
    t = top_task()
    top = cut(f"TOP         #{t[0]} {t[1]}") if t else (
        "TOP         no open TOP PRIO task" if tasks_file()[0] else "TOP         no TASKS.md here (ask the tracker)")
    return code, page_more([lines[0], top], lines[1:])


def status_lines():
    spec, gram = read(SPEC_V4), read(GRAMMAR)
    sv, gv = field(spec, "Version"), field(gram, "Version")
    dname, dn = dict_count()
    tasks, (tasks_path, tasks_shown) = read_tasks(), tasks_file()
    tops = top_prio()
    found = [spec is not None, gram is not None, dname is not None, tasks is not None or tasks_path is None]
    code = "OK" if all(found) else ("PARTIAL" if any(found) else "FAIL")
    pgram, pdict = private_grammar(), private_dict_rows()
    summary = (f"{code} · aum · spec-v4 {sv or '?'} · grammar {gv or '?'}{' + private' if pgram is not None else ''}"
               f" · dict {dname or '?'} {dn}{f' + private {len(pdict)}' if pdict is not None else ''}"
               f" · TOP PRIO {len(tops)}")
    out = [summary]
    out.append(f"spec-v4     {sv or '?':7}{SPEC_V4}" if spec else f"spec-v4     missing ({SPEC_V4})")
    if gram is not None:
        es = grammar_entries()
        n = lambda lab: sum(1 for e in es if e["label"] == lab)  # noqa: E731
        out.append(f"grammar     {gv or '?':7}{field(gram, 'Status') or ''} · {len(es)} entries: "
                   f"{n('his')} yours · {n('mine')} proposed · {sum(1 for e in es if not e['label'])} unlabelled"
                   + (f" · {n('local')} local" if n('local') else ""))
    else:
        out.append(f"grammar     missing ({GRAMMAR})")
    if pgram is not None:
        pv = field(pgram, "Version")
        out.append(cut(f"  private   {(pv or '–'):7}{len(grammar_entries(pgram))} entries · "
                       f"{aum_define.show_path(aum_define.home_file(GRAMMAR))} (read after your words)"))
    if dname:
        out.append(f"dictionary  {dname:7}{dn} entries (candidates; definitions only by your word)")
        log = (read(DICT_LOG) or "").strip().splitlines()
        if dname == "v0" and log:
            out.append(cut("            v1 in progress: " + log[-1]))
    else:
        out.append("dictionary  none yet (primary-dictionary-v0/v1.md)")
    if pdict is not None:
        nr = sum(1 for r in pdict if "reading mine" in r["meaning"])
        out.append(cut(f"  private   {len(pdict)} entries{f' ({nr} readings)' if nr else ''} · "
                       f"{aum_define.show_path(aum_define.home_file(DICT_V1))} (before the public one)"))
    gl = chatsh.glossary_entries()
    out.append(f"glossary    {len(gl)} entries" if gl else f"glossary    missing ({GLOSSARY})")
    out.append(cut(f"tasks       {tasks_shown}" + ("" if tasks is not None or tasks_path is None else " · missing")))
    if tasks is None and tasks_path is not None:
        out.append("TOP PRIO    TASKS.md missing")
    for i, (tid, title, _) in enumerate(tops or [("", "none", "")] if tasks is not None else []):
        out.append(cut(("TOP PRIO    " if i == 0 else "            ") + (f"#{tid} " if tid else "") + title))
    out.append(cut(f"root        {ROOT}"))
    return code, out


# --- resolve steps 2 and 5: man page, last accepted reading (resolution.md; grammar (resolve …)) ------------

MAN_LINE = re.compile(r"^(.*?)\s+-+\s+(.*)$")
MAN_NAME = re.compile(r"([^\s,()]+)\s*\((\w+)\)")


def man_tool():
    """['man', '-f'] or ['whatis'] where one exists; None on Windows or without either (step 2 is skipped)."""
    if sys.platform == "win32":
        return None
    if shutil.which("man"):
        return ["man", "-f"]
    return ["whatis"] if shutil.which("whatis") else None


def man_hits(word):
    """Step 2: for 2-4-letter words, the man page's one-line summary for WORD and for git-WORD
    (git subcommands). Case-exact: 'man -f LS' finds ls(1) on Linux, which isn't LS, so it's dropped."""
    if not (2 <= len(word) <= 4 and re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", word)):
        return []
    tool = man_tool()
    if tool is None:
        return []
    hits, seen = [], set()
    for name in (word, "git-" + word):
        try:
            p = subprocess.run(tool + [name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               universal_newlines=True, timeout=5)
        except (OSError, subprocess.SubprocessError, ValueError):
            return hits
        if p.returncode != 0:
            continue
        for l in p.stdout.splitlines():
            m = MAN_LINE.match(l.strip())
            secs = [s for n, s in MAN_NAME.findall(m.group(1)) if n == name] if m else []
            if secs and l.strip() not in seen:
                seen.add(l.strip())
                hits.append((f"{' '.join(tool)} {name}", f"man ({secs[0]})", l.strip()))
    return hits


ACCEPTED_RE = re.compile(r"^\s*(?:[-*]\s+)?`?([^\s:`]+)`?:\s+(.+?)\s*$")


def accepted_entries():
    """[(where, word, reading, date)]: one 'WORD: reading (date)' per line, from a legacy accepted.md in the data
    folder, then <home>/accepted.md (written by accept WORD). The last line wins."""
    out = []
    home = aum_define.home_file(ACCEPTED)
    for path, text in ((ACCEPTED, read(ACCEPTED)), (aum_define.show_path(home), "\n".join(aum_define._lines(home) or []))):
        for n, l in enumerate((text or "").splitlines(), 1):
            m = ACCEPTED_RE.match(l)
            if m and not l.lstrip().startswith("#"):
                d = re.search(r"\(([^()]*)\)$", m.group(2))
                out.append((f"{path}:{n}", m.group(1), m.group(2), d.group(1) if d else None))
    return out


def accepted_hits(word):
    return [(where, f"accepted ({d or 'undated'})", f"{w}: {r}")
            for where, w, r, d in reversed(accepted_entries()) if w == word]


RESOLVE = (("core", "core words"), ("private", "your private words"), ("his", "public words + grammar"),
           ("man", "man page"), ("loanword", "loanword"), ("mine", "proposal"), ("accepted", "last accepted"))
STEP = {k: i + 1 for i, (k, _) in enumerate(RESOLVE)}
STEP["proposal"] = STEP["mine"]  # private proposals.md, before the public (proposal) entries (source order)


def resolve_step(hit):
    """1-7 as in RESOLVE (resolution.md); 8 for an unlabelled hit (after every step). A private hit marked
    '· proposal' or '· reading' (;mine grammar, 'reading mine' dictionary rows) sits at the proposal step."""
    if hit[1].startswith("private") and hit[1].endswith(("· proposal", "· reading")):
        return STEP["mine"]
    return STEP.get(hit[1].split(" ")[0], len(RESOLVE) + 1)


def hit_head(hit):
    """where · tier · resolve step. Tiers: core, private, public (words.md, dictionary), grammar (unlabelled),
    system (man page), proposal, accepted."""
    s = resolve_step(hit)
    where, kind = hit[0], hit[1].split(" ")[0]
    if hit[1].startswith("private"):
        tier = hit[1]
    elif where.startswith("primary-dictionary"):
        where, tier = where.replace("primary-dictionary-v1 entry", "dictionary.md").replace("primary-dictionary-v0 entry", "dictionary-v0.md"), "public"
    elif kind == "man":
        tier = "system (man page)"
    elif kind in ("accepted", "loanword"):
        tier = "accepted" if kind == "accepted" else "public"
    elif kind == "proposal":
        tier = hit[1]  # proposal (private, by, when; not a rule; accept WORD)
    elif kind == "mine":
        tier = "proposal"
    elif kind == "core":
        tier = "core (fixed for everyone)"
    elif kind == "his":
        tier = "public"
    else:
        tier = "grammar"
    return f"{where} · {tier}" + (f" · resolve {s}" if s <= len(RESOLVE) else "")


def other_cases(word):
    """Names that differ from WORD only in case (case carries meaning: shown, never merged)."""
    lw, out = word.lower(), set()
    for _, _, bold, _ in chatsh.glossary_entries():
        out |= {n for n in chatsh.glossary_names(bold, keep_case=True) if n.lower() == lw}
    for _, toks, _, _ in (grammar_lines() or []) + (grammar_lines(private_grammar()) or []):
        out |= {t.strip('"') for t in toks if t.strip('"').lower() == lw}
    out |= {w for w, _, _ in dict_rows()[1] if w.lower() == lw}
    out |= {r["word"] for r in private_dict_rows() or [] if r["word"].lower() == lw}
    out |= {w for _, w, _, _ in accepted_entries() if w.lower() == lw}
    out.discard(word)
    return sorted(out)


def def_groups(word):
    """[(group, hits)] for WORD over every tier def reads, in the resolve order (def and forest share it)."""
    return [("private", aum_define.local_hits(ROOT, word)), ("private grammar", grammar_hits(word, private=True)),
            ("proposals", aum_define.proposal_hits(word)),
            ("words.md", glossary_hits(word)),
            ("grammar.md", grammar_hits(word)), ("man", man_hits(word)),
            ("private dictionary", private_dict_hits(word)),
            ("dictionary", dict_hits(word)), ("accepted", accepted_hits(word))]


def define(rest):
    word = rest.strip()
    if not word:
        return "FAIL", "FAIL · def · needs a word: def WORD (case-sensitive)"
    groups = def_groups(word)
    n = sum(len(h) for _, h in groups)
    counts = " · ".join(f"{g} {len(h)}" for g, h in groups
                        if h or g not in ("man", "accepted", "private", "private grammar", "proposals",
                                          "private dictionary"))
    if not n:
        alt = other_cases(word)
        return "PARTIAL", (f"PARTIAL · def {word} · no hits ({counts})"
                           + (f"\nother case: {', '.join(alt)} (case carries meaning; def {alt[0]})" if alt else ""))
    # TOP PER PAGE over the resolve order: the first hit on top, the rest via MORE (source order within a step)
    hits = sorted((h for _, hs in groups for h in hs), key=resolve_step)
    first = [f"OK · def {word} · {n} hit{'s' if n > 1 else ''} ({counts})", "", hit_head(hits[0]), hits[0][2]]
    rest = []
    for h in hits[1:]:
        rest += ["", hit_head(h), h[2]]
    facets = [f for f in chatsh.describe(word) if "words.md" not in f]
    if facets:
        rest += ["", f"also: HELP {word} (chat-shell {'key' if word in chatsh.KEYMAP else 'command'})"]
    return "OK", page_more(first, rest)


def hud_line(register=None, cwd=""):
    """One line, <= 80 chars: time · register · [cwd] · TOP PRIO count · dictionary progress."""
    dname, dn = dict_count()
    t = top_task()
    head = (f"{time.strftime('%H:%M')} · reg {register or '–'}{cwd}"
            f" · dict {dname or '–'} {dn}/{DICT_TARGET} · TOP ")
    return head + (cut(f"#{t[0]} {t[1]}", 80 - len(head)) if t else "–")  # the top task, not a count


def hud_cmd(rest, shell=None):
    arg = rest.strip()
    if arg in ("on", "off"):
        if shell is None or not shell.interactive:
            return "PARTIAL", f"PARTIAL · HUD {arg} · only inside the REPL (the one-shot HUD is one line)"
        shell.hud = arg == "on"
        return "OK", f"OK · HUD {arg}"
    if arg:
        return "FAIL", f"FAIL · HUD {arg} · HUD [on|off]"
    return "OK", hud_line(shell.register if shell else None, aum_unix.hud_cwd(shell, ROOT))


def skill_lines():
    """(first screen, rest) of the SKILL text: shown by SKILL, and sent to the agent as its rules."""
    first = ["OK · SKILL · aum",
             "lookup  core > private > public > man (2-4 letters) > loanword > proposal > accepted",
             "dwim    1-3 AUM words: act on the best reversible reading, name it in one line",
             "⏎       Enter or . runs the suggested next command",
             "marks   alone: . approve · .. double · ... triple, the item just before",
             "gate    public or irreversible: confirm in words; marks never replace words",
             "words   status (git) · summary (AUM) · def WORD · NEXT · TOP · MORE · HELP"]
    more = ["",
            "case    case carries meaning; UPPERCASE marks command intent, grants no privilege",
            "d       drop: undo the last item you added (Factor drop)",
            "TOP     top per page: show one, the rest via MORE",
            "q       quit",
            "//      aside: the line is for the agent, not for aum",
            "define  WORD -> meaning: a private word in ~/.config/aum/words.md; def shows it first",
            "pr      pr WORD: share a private word as a draft PR (shows the diff, asks y/N; never <PRIVATE)",
            "tiers   core (fixed: . .. ... d q // Public case) · private (yours) · public · proposal · accepted",
            "RESTART recover handoff and current state after a break; check usage; resume next authorized action when available; no paid extra usage",
            "agent   other lines (2+ words): $AUM_AGENT / claude -p / codex exec, one turn",
            "spec    aum-data/spec.md, resolution.md, grammar.md (Lisp form)"]
    p = aum_define.home_file("SKILL.md")  # the user's own rules: after the public ones, override them on conflict
    mine = aum_define._lines(p) if os.path.isfile(p) else None
    if mine is not None:
        more += ["", f"Your rules ({aum_define.show_path(p)})"] + [l.rstrip() for l in mine]
    return first, more


def skill_cmd(rest=""):
    """SKILL: describe-mode for AUM (Emacs C-h m analogue). One screen of the active rules; rest via MORE."""
    first, more = skill_lines()
    return "OK", page_more(first, more)


def version_cmd(rest="", word="version"):
    """version: the installed skill's version, from the VERSION file next to aum.py."""
    p = os.path.join(HERE, "VERSION")
    try:
        with open(p, encoding="utf-8") as f:
            v = f.read().strip()
    except OSError:
        v = ""
    return ("OK", f"OK · {word} · {v}") if v else ("FAIL", f"FAIL · {word} · no VERSION file in {HERE}")


def am_cmd(rest):
    """am: the K-inspired dense core. am expand LINE | am prims | am cheat | am help"""
    args = rest.strip().split() if rest.strip() else []
    return am.run_command(args)


AUM_WORDS = {"summary": summary, "SUMMARY": summary, "def": define, "DEF": define, "HUD": hud_cmd, "hud": hud_cmd, "SKILL": skill_cmd, "skill": skill_cmd, "am": am_cmd, "AM": am_cmd,
             "version": version_cmd, "VERSION": lambda rest="": version_cmd(rest, "VERSION")}
AUM_HELP = {"summary": "one screen: spec-v4, grammar, dictionary, glossary, TOP PRIO tasks (first line = summary)",
            "def": "def WORD: WORD in words.md (verbatim), grammar.md, primary dictionary; labelled by tier",
            "SKILL": "describe-mode: one screen of the active AUM rules, rest via MORE",
            "version": "the installed skill version, from aum/VERSION (aum version or aum VERSION)",
            "HUD": "the one-line summary above the prompt; HUD on / HUD off (REPL)",
            "am": "K-inspired dense core: am expand LINE shows AU/M form; am prims lists primitives; am cheat shows cheat sheet",
            "C": "close: show this session's output window, then close",
            ")))": "close the whole session"}
WORKFLOW_HELP = {
    "PR": "open or update the scoped implementation PR through the agent",
    "SPEC PR": "derive and verify the owning spec; open or update the scoped PR through the agent",
    "PRD": "merge the previously identified PR through the agent; verify the result",
    ".D": "complete PRD for the already prepared PR: merge and deploy privately; verify both",
}
AUM_HELP.update(WORKFLOW_HELP)
AUM_HELP["DERIVE?"] = "simulate one AU/M derivation and propose a spec patch without applying it"
AUM_HELP["ADOPT"] = "adopt the previous simulation as a local refinement through the agent"
AUM_HELP["RESTART"] = "recover current work after a usage-window break and resume the next authorized action when available"
AUM_HELP["pr"] = ("pr [WORD...] [--yes] [--dry-run]: the named private words (none: every shareable one not yet "
                  "shared) as one commit on aum-define/<date> and a draft PR against the repo (fork if no push "
                  "access); never <PRIVATE words or proposals; shows the diff, asks y/N, Enter on the suggestion = yes")
AUM_HELP.update({"git": "git st (status; dirty: ⏎ git diff) · git diff", "find": "find NAME: first hit, ⏎ cat HIT",
                 "du": "du [DIR]: 5 biggest subdirectories, ⏎ du BIGGEST",
                 "bashrc": "prints bash functions ast, afind wrapping aum; print only, writes nothing",
                 "rm": "gated (core safety): rm, kill, mv, cp, git commit -m run only on the typed line 'confirm <line>', once; never on Enter"})
AUM_HELP.update({"head": "head [-n N] FILE [+K]: one page from line K, ⏎ the next page",
                 "tail": "tail [-n N] FILE: the last lines, ⏎ tail -f FILE = the lines added since",
                 "make": "make [TARGET]: the real make here; ⏎ the next target or the test target; FAIL = first error",
                 "cd": "cd [DIR|-]: the session cwd, inside the data root, shown in the HUD (REPL)",
                 "confirm": "confirm <line>: runs a gated line once, typed exactly as the gate showed it"})
AUM_HELP.update({"alias": "alias · alias W=VALUE · alias W: bash-style aliases, built-ins SU SU! exit, local ones in "
                          "local/aliases (gitignored); core words can't be aliased; !W runs the command W",
                 "unalias": "unalias W: remove an alias (a built-in is masked in local/aliases)",
                 "/t": "/t LEVEL: directive prefix for agent turns; without a backend it is noted"})
AUM_HELP.update({"propose": "propose WORD: reading: an agent's reading -> <home>/proposals.md (append only, labelled, "
                            "never a rule); . / Enter on the suggestion accepts it",
                 "accept": "accept WORD: the newest proposal -> your words.md with (accepted <date>), + accepted.md",
                 "reject": "reject WORD: drop WORD's proposals (d doesn't: d is the stack's drop)"})
AUM_HELP["define"] = ("WORD -> meaning or WORD: meaning: a private word in <home>/words.md ($AUM_HOME, else "
                      "$XDG_CONFIG_HOME/aum or ~/.config/aum; %APPDATA%\\aum on Windows), never the public glossary")
REGISTERS = {"A", "U", "M", "A/U", "A/M", "U/M", "A/U/M", "AA"}


NEXT_FILE = chatsh.HIST + ".next"  # the stored suggestion, next to the MORE file; 'aum .' runs it
FRAME_FILE = chatsh.HIST + ".frame"
DIRECTIVE_FILE = chatsh.HIST + ".directive"
DERIVATION_FILE = chatsh.HIST + ".derivation"
AGENT_TIMEOUT = 120  # seconds; AUM_AGENT_TIMEOUT overrides (tests)
AGENTS_ON_PATH = (("claude", ["-p"]), ("codex", ["exec"]))  # first found wins (prespec §2)
NEXT_RE = re.compile(r"^\s*NEXT:\s*`?(.+?)`?\s*$")
MEAN_RE = re.compile(r"did you mean ([^\s?]+)")
BAD_RE = re.compile(r"(\S+): (?:not found|no such spec)")


def find_agent(env=None, which=shutil.which):
    """argv prefix of the agent CLI: $AUM_AGENT (split like a shell line), else claude -p / codex exec on PATH.
    None if there is none."""
    env = os.environ if env is None else env
    if env.get("AUM_AGENT", "").strip():
        return shlex.split(env["AUM_AGENT"], posix=os.name != "nt")
    for name, args in AGENTS_ON_PATH:
        p = which(name)
        if p:
            return [p] + args
    return None


def agent_name(argv):
    """The WORD of line 1 (output style): the agent's program name, 'claude', 'codex', 'fake-agent'."""
    name = os.path.splitext(os.path.basename(argv[0]))[0]
    if name.lower().startswith("python") and len(argv) > 1:  # python3 fake_agent.py
        name = os.path.splitext(os.path.basename(argv[1]))[0]
    return name


def agent_prompt(line, context):
    """The one turn the agent gets: the line plus one context block (SKILL rules, last 5 session lines)."""
    first, more = skill_lines()
    rules = [l for l in first[1:] + more if l.strip()]
    return "\n".join([
        "You are the agent behind the AUM shell (aum), one turn, non-interactive. Answer briefly, in short lines.",
        "If one next shell line is the obvious next step, end your reply with a last line: NEXT: <line>",
        "", "AUM rules (SKILL):"] + rules + ["", "Last session lines:"] + (context or ["(none)"])
        + ["", "Line: " + line])


def call_agent(argv, prompt, timeout):
    """(returncode, stdout, stderr) of one agent turn; the prompt is the last argument. Raises TimeoutError."""
    kw = {"start_new_session": True} if os.name == "posix" else {}  # so a timeout can kill the whole group
    p = subprocess.Popen(argv + [prompt], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         encoding="utf-8", errors="replace", **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            import signal
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                p.kill()
        else:
            p.kill()
        p.communicate()
        raise TimeoutError(timeout)
    return p.returncode, out, err


def agent_next(reply):
    """The suggestion an agent proposes: its last non-empty line, if that is 'NEXT: <line>'."""
    lines = [l for l in reply.splitlines() if l.strip()]
    m = NEXT_RE.match(lines[-1]) if lines else None
    return m.group(1).strip() if m else None


def aum_near(word):
    """A typo of an aum word, case-exact ('stat' -> status, never STATUS)."""
    m = difflib.get_close_matches(word, list(AUM_WORDS), n=1, cutoff=0.75)
    return m[0] if m else None


def chatsh_exact(line):
    """A chat-shell command, alias, key or exit word, as typed (no typo matching)."""
    if chatsh.key_lookup(line):
        return True
    p = chatsh.parse(line)
    return bool(p) and (p[0] in chatsh.COMMANDS or p[0] in chatsh.EXIT_WORDS or p[0] == "QUIT")


def load_suggestion():
    try:
        with open(NEXT_FILE, encoding="utf-8") as f:
            s = f.read().strip() or None
    except OSError:
        return None
    return None if aum_unix.gated(s) else s


def store_line(p, s):
    """One line in file p, or no file for None."""
    try:
        if s:
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(s + "\n")
        elif os.path.exists(p):
            os.remove(p)
    except OSError:
        pass


def load_line(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def store_suggestion(s):
    try:
        if s:
            os.makedirs(os.path.dirname(NEXT_FILE) or ".", exist_ok=True)
            with open(NEXT_FILE, "w", encoding="utf-8") as f:
                f.write(s + "\n")
        elif os.path.exists(NEXT_FILE):
            os.remove(NEXT_FILE)
    except OSError:
        pass


def tty_ask(prompt):
    """The y/N gate's question, on a terminal only. Off a TTY there is nobody to ask: None (= no)."""
    if not sys.stdin.isatty():
        return None
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def run_hooks(shell, name):
    """Emacs run-hooks for the command loop: call every function on the hook with the shell, in order. A hook that
    raises is reported and removed from the hook, as Emacs does for pre-/post-command-hook, so one broken hook
    can't wedge the loop."""
    hook = getattr(shell, name)
    for fn in list(hook):
        try:
            fn(shell)
        except Exception as e:  # noqa: BLE001  any hook error: report, unhook, go on
            if fn in hook:
                hook.remove(fn)
            print(f"aum: error in {name} ({getattr(fn, '__name__', fn)}): {e!r}; removed from the hook",
                  file=sys.stderr, flush=True)


def hud_redisplay(shell):
    """The HUD as a post-command hook: the mode line, redrawn after every command."""
    if shell.hud:
        h = hud_line(shell.register, aum_unix.hud_cwd(shell, ROOT))
        print(f"\033[7m{h}\033[0m" if shell.color else h, flush=True)


class Shell:
    def __init__(self, interactive=True):
        self.hud, self.register, self.window, self.interactive = True, None, [], interactive
        self.color = False
        self.pre_command_hook, self.post_command_hook = [], []  # Emacs pre-/post-command-hook
        self.this_command = self.last_command = self.last_result = None  # Emacs this-command / last-command
        self.suggestion = None
        self.review_digest = None  # digest of the patch shown in this interactive session
        self.cmd_next = self.agent_next = self.deferred_next = None  # per-turn suggestion sources 3, 4
        self.agent_secs = None
        self.agent_ok = os.environ.get("AUM_AGENT_YES") == "1"  # the y/N gate, once per session
        self.ask = tty_ask
        self.transcript = []  # session lines (input and output), the agent's context
        self.persist = True  # store the suggestion for 'aum .'
        self.accepted = False
        self.frame = []
        self.unbound = False  # this turn's output binds no labels (TASKS: its TOP rows are no TOP word)
        self.directive = None
        self.ws = self.project = self.oldproject = None  # workspace mode (aum_ws): None = one scope, the cwd

    def command(self, line, write=None):
        """One turn of the command loop (Emacs command-loop): pre_command_hook, the command, its output (WRITE),
        post_command_hook. Every line goes through here, empty ones too. A pre hook may rewrite
        self.this_command (Emacs: setq this-command). EXIT skips post_command_hook: the loop ends there."""
        self.this_command = line
        run_hooks(self, "pre_command_hook")
        line = self.this_command if self.this_command is not None else ""
        self.accepted = bool(line.strip() in ("", ".") and self.suggestion)
        picked = None
        if self.accepted:  # Enter = . = accept the suggestion; already resolved: no labels, no aliases
            line = self.suggestion
        else:
            line, picked = self.resolve0(line)
        was_more = not picked and line.strip().upper() in ("MORE", "LESS")
        self.cmd_next, self.agent_next, self.unbound = None, None, False
        r = self.select(line, picked) if picked else self.run_in_scope(line)
        if r is not None:
            self.last_result = r
            self.transcript += [PROMPT + line.strip()] + r[1].splitlines()
            if not picked and line.strip() not in (".", "..", "...", "::::"):  # a selection or mark keeps the frame
                self.set_frame(aum_alias.labels(r[1]) if r[0] != "EXIT" and not self.unbound else [])
            if r[0] != "EXIT":
                self.set_suggestion(self.suggest(line, r, was_more))
        if r is not None and write is not None:
            write(r[1])
        if r is None or r[0] != "EXIT":
            run_hooks(self, "post_command_hook")
        self.last_command, self.this_command = line, None
        return r

    def run_in_scope(self, line):
        """run(LINE); in a workspace project, a per-project word (LS, RG, SHOW, status, DIFF, LOG) runs with the
        project's root as chat-shell's root and the cwd (aum_ws.scoped), so its path rules confine it there.
        With no workspace, LS / RG / SHOW / DF run in the session cwd (TASKS #1, #4)."""
        if self.ws is not None and self.project is not None and aum_ws.scoped_word(line.strip()):
            with aum_ws.scoped(self.project.root):
                return self.run(line)
        if self.ws is None and _cwd_word(line):
            with aum_ws.scoped(getattr(self, "cwd", None) or os.getcwd()):
                return self.run(line)
        return self.run(line)

    def suggest(self, line, r, was_more):
        """The next suggestion, first hit wins: did-you-mean, MORE, the command's own next step, the agent's NEXT."""
        code, text = r
        m = MEAN_RE.search(text) if code == "FAIL" else None
        if m:  # swap the misspelled word in the line (head or argument), else the suggestion alone
            bad, toks = BAD_RE.search(text), line.split()
            i = next((i for i, t in enumerate(toks) if bad and t.lower().rstrip("?") == bad.group(1).lower()), None)
            if i is None:
                return m.group(1)
            return " ".join(toks[:i] + [m.group(1)] + toks[i + 1:])
        if "lines · MORE)" in text:
            if self.agent_next:  # the agent's NEXT waits until its reply is read
                self.deferred_next = self.agent_next
            return "MORE"
        if was_more and self.deferred_next:
            n, self.deferred_next = self.deferred_next, None
            return n
        self.deferred_next = None
        return self.cmd_next or self.agent_next

    def resolve0(self, line):
        """(line, items). Step 0: a single word equal to a label of the last output picks that item (items).
        Else the alias layer rewrites the first word. '!W' skips both: the global command W."""
        s = line.strip()
        if s.startswith("!") and len(s) > 1 and not s[1].isspace():
            return s[1:], None
        if s and " " not in s:
            items = aum_alias.bind(s, self.frame)
            if items:
                return s, items
        return (aum_alias.expand(s, aum_alias.table(ROOT)) if s else line), None

    def select(self, word, items):
        """The picked item of the last output: named, and its action becomes the suggestion (nothing runs)."""
        if len(items) > 1:
            rows = [f"{lab} {item}" for _, lab, item in items]
            return self.done("PARTIAL", "\n".join([f"PARTIAL · {word} · ambiguous in the last output ({len(items)})"]
                                                  + rows + [f"!{word} runs the command"]), word)
        _, lab, item = items[0]
        if aum_unix.gated(item):
            return self.done("OK", f"OK · {word} · last output: {item}\n(gated: no suggestion; type the line, the gate asks)", word)
        self.cmd_next = item if item.split()[0] in command_words() else f"// {lab} {item}"
        return self.done("OK", f"OK · {word} · last output: {item}\n⏎ {self.cmd_next}", word)

    def set_frame(self, frame):
        self.frame = frame
        if self.persist:
            aum_alias.dump_frame(FRAME_FILE, frame)

    def think(self, s):
        """/t LEVEL: the directive prefix for the agent backend; noted when there is none."""
        level = aum_alias.parse_t(s)
        if not level:
            return self.done("FAIL", "FAIL · /t · one level: /t max (SU), /t ultra (SU!), /t high (exit)", s)
        self.directive = f"/t {level}"
        if self.persist:
            store_line(DIRECTIVE_FILE, self.directive)
        argv = find_agent()
        if not argv:
            return self.done("OK", f"OK · {self.directive} · (no backend: noted)", s)
        return self.done("OK", f"OK · {self.directive} · prefix for {agent_name(argv)} turns", s)

    def set_suggestion(self, s):
        s = None if aum_unix.gated(s) else s
        self.suggestion = s
        if self.persist:
            store_suggestion(s)

    def approve(self, mark):
        """Approve the last output, or advance an identical reviewed spec patch."""
        marks = (".", "..", "...", "::::")
        last = next((l for _, l in reversed(self.window) if l not in marks), None)
        if not last and not self.interactive:  # one-shot 'aum .': the last line in the history file
            m = re.match(r"^\S+ \S+ \S+\s+(?:aum )?(.+)$", (self.hist_tail(1) or [""])[0].rstrip("\n"))
            last = m.group(1) if m and m.group(1).strip() not in marks else None
        if not last:
            return self.done("PARTIAL", f"PARTIAL · {mark} · nothing to approve", mark, log=False)
        if last.strip().upper() == "DIFF" and mark in (".", ".."):
            try:
                with open(chatsh.REVIEW_PATCH, encoding="utf-8") as f:
                    reviewed = f.read()
            except OSError:
                return self.done("PARTIAL", f"PARTIAL · {mark} · no reviewed spec patch", mark, log=False)
            digest = hashlib.sha256(reviewed.encode("utf-8")).hexdigest()
            code, current = chatsh.diff([])
            if code != "OK" or current + "\n" != reviewed or (self.review_digest and self.review_digest != digest):
                reply = chatsh.run("DIFF")
                self.window.append(("PARTIAL", "DIFF"))
                patch = reply.partition("\n")[2]
                self.review_digest = hashlib.sha256((patch + "\n").encode("utf-8")).hexdigest()
                return "PARTIAL", "PARTIAL · DIFF · patch changed; review again\n" + patch
            action = "SPEC PR" if mark == "." else "SPEC PR then PRD"
            return self.agent(f"{mark} approves the reviewed spec patch at {os.path.abspath(chatsh.REVIEW_PATCH)} "
                              f"(SHA-256 {digest}, workspace {chatsh.ROOT}); perform {action} for that same scope. "
                              "Verify the file hash and actual scoped Git patch before any PR or merge. "
                              "If changed, show a fresh patch and wait.", unpaged=True)
        kind = {".": "approved", "..": "double approval", "...": "triple approval", "::::": "fourth-level approval"}[mark]
        return self.done("OK", f"OK · {mark} · {kind}: {last}", mark)

    def agent(self, line, unpaged=False):
        """Any non-AUM line: one non-interactive agent turn (prespec §2). Gate on the first call per session."""
        argv = find_agent()
        if not argv:
            return self.done("FAIL", "FAIL · agent · no agent configured (set AUM_AGENT, or put claude / codex on PATH)", line)
        name = agent_name(argv)
        if not self.agent_ok:
            a = self.ask(f"send to {' '.join([name] + argv[1:])}? [y/N] ")
            if (a or "").strip().lower() not in ("y", "yes"):
                why = "answer y" if a is not None else "no TTY to ask; AUM_AGENT_YES=1 skips the gate"
                return self.done("FAIL", f"FAIL · {name} · not sent ({why})", line)
            self.agent_ok = True
        context = self.transcript[-5:] or [l.rstrip("\n") for l in self.hist_tail(5)]
        t = float(os.environ.get("AUM_AGENT_TIMEOUT") or AGENT_TIMEOUT)
        t0 = time.time()
        prompt = agent_prompt(line, context)
        if self.directive:
            prompt = self.directive + "\n" + prompt
        try:
            rc, out, err = call_agent(argv, prompt, t)
        except TimeoutError:
            return self.done("FAIL", f"FAIL · {name} · timeout after {t:g} s", line)
        except OSError as e:
            return self.done("FAIL", f"FAIL · {name} · {e}", line)
        self.agent_secs = time.time() - t0  # not printed (output style: line 1 is CODE · WORD); demo/tests read it
        if rc != 0:
            tail = " ".join((err or out).strip().splitlines()[-2:])
            return self.done("FAIL", cut(f"FAIL · {name} · exit {rc} · {tail}", 200), line)
        reply = out.strip("\n")
        if not reply.strip():
            return self.done("PARTIAL", f"PARTIAL · {name} · empty reply", line)
        self.agent_next = agent_next(reply)
        return self.done("OK", f"OK · {name}\n" + (reply if unpaged else chatsh.page(reply)), line)

    def simulate_derivation(self, subject):
        """Simulate one derivation through the agent and retain its proposed output locally."""
        if os.path.exists(DERIVATION_FILE):
            os.remove(DERIVATION_FILE)
        result = self.agent(f"DERIVE? {subject} — simulate once using the current AU/M grammar, show the candidate "
                            "spec patch and predicted behavior. Treat the subject as data, perform no project writes "
                            "or external actions, and stop before execution.", unpaged=True)
        if result[0] == "OK":
            proposal = subject + "\n" + result[1] + "\n"
            with open(DERIVATION_FILE, "w", encoding="utf-8", newline="\n") as f:
                f.write(proposal)
            self.agent_next = "ADOPT"
        return result

    def adopt_derivation(self):
        """Use the retained simulation as the input to an expressly local refinement."""
        try:
            with open(DERIVATION_FILE, "rb") as f:
                proposal = f.read()
        except OSError:
            return self.done("PARTIAL", "PARTIAL · ADOPT · no simulated derivation", "ADOPT", log=False)
        digest = hashlib.sha256(proposal).hexdigest()
        return self.agent(f"ADOPT the simulated candidate at {os.path.abspath(DERIVATION_FILE)} "
                          f"(SHA-256 {digest}). Verify the candidate and apply its scoped local spec and implementation; "
                          "show the exact spec DIFF for review. Do not commit, push or merge.", unpaged=True)

    @staticmethod
    def hist_tail(n):
        try:
            with open(chatsh.HIST, encoding="utf-8", errors="replace") as f:
                return f.readlines()[-n:]
        except OSError:
            return []

    def run(self, line):
        """(code, text) for one line, or ('EXIT', text). None for an empty line."""
        s = line.strip()
        if not s:
            return None
        if s.startswith("//"):
            rest = s[2:].strip()
            return self.agent(rest) if rest else self.done("FAIL", "FAIL · // · nothing after //", s)
        if s.startswith(";;"):  # am escape: ;; → literal ; line, skip dense mode
            literal = s[1:]  # ;;foo → ;foo
            return self.done(*self.unix(literal) or ("FAIL", f"FAIL · {literal} · not found"), s)
        if s.startswith(";"):  # am: dense mode — parse and execute
            ok, parsed = am.parse(s)
            if not ok:
                return self.done("FAIL", f"FAIL · am · {parsed}", s)
            ok_exp, expanded = am.expand(s)
            all_outputs = []
            for instr in parsed:
                cmd, adverb = instr['cmd'], instr['adverb']
                if adverb is None:
                    result = self.run_in_scope(cmd)
                    if result:
                        all_outputs.append(result[1])
                elif adverb == 'fold':
                    prev_output = None
                    for i in range(am.ADVERB_MAX_ITER):
                        result = self.run_in_scope(cmd)
                        if result is None:
                            break
                        cur_output = result[1]
                        if cur_output == prev_output:
                            break
                        prev_output = cur_output
                    if prev_output is not None:
                        all_outputs.append(f"{cmd} /fold ({i+1} iterations)\n{prev_output}")
            if not all_outputs:
                return self.done("OK", f"OK · am · {s} → {expanded} (empty)", s)
            final_output = "\n".join(all_outputs)
            return "OK", f"am · {s} → {expanded}\n{final_output}"
        if s in (".", "..", "...", "::::"):  # marks; . with a suggestion never gets here (command() ran it)
            return self.approve(s)
        if aum_alias.is_alias_cmd(s):
            return self.done(*aum_alias.command(ROOT, s), s)
        if s.split()[0] == "/t":
            return self.think(s)
        if s.split()[0] == "ws" and len(s.split()) <= 2:
            return self.done(*aum_ws.ws_cmd(self, s[2:]), s)
        w = aum_ws.dispatch(self, s) if self.ws is not None else (aum_ws.pwd(self) if s in ("pwd", "PWD") else None)
        if w:  # cd / pwd / the views at ~ / a path that would leave the project
            m = re.search(r"^⏎ (.+)$", w[1], re.M)
            self.cmd_next = m.group(1).strip() if m else None
            return self.done(*w, s)
        t = tasks_cmd(s, self)  # TASKS ranked · #N / show #N one ticket · --watch · --raw (labels don't bind: TOP stays TOP)
        if t:
            self.unbound = True
            return self.done(*t, s)
        f = ticket_fallback(s) or board_fallback(s)  # the tracker's: ticket ids, TOP/NEXT/TASKS without a board
        if f:
            return self.done(*f, s)
        g = aum_unix.guard(self, s)
        if g:
            m = re.search(r"^⏎ (.+)$", g[1], re.M)
            self.cmd_next = m.group(1).strip() if m else None
            return self.done(*g, s)
        r = self.unix(s)
        if r:
            return r
        if s.split()[0] == "cat":  # lowercase cat never reaches CAT (SHOW, TASKS #17): words that aren't files = prose
            return self.agent(s)
        v = aum_define.vocab_command(ROOT, s)  # propose WORD: reading · accept WORD · reject WORD
        if v:
            m = re.search(r"^⏎ (.+)$", v[1], re.M)
            self.cmd_next = m.group(1).strip() if m else None  # after propose: . / Enter = accept WORD
            return self.done(*v, s)
        if aum_define.is_stage(s):  # spec: / ->groom / X ->impl: agent work (grammar (stage ...)), never a define
            return self.agent(s)
        d = aum_define.parse_define(s, command_words() | {"aum", "AUM"})
        if d:
            code, text = aum_define.define_local(ROOT, s, *d)
            m = re.search(r"^⏎ (.+)$", text, re.M)
            self.cmd_next = m.group(1).strip() if m else None  # ⏎ pr WORD (none inside <PRIVATE)
            return self.done(code, text, s)
        if s.split()[0] == "pr":
            return self.share(s[2:].strip())
        parts = s.split(maxsplit=1)
        if parts[0].upper() == "DERIVE?":
            return self.simulate_derivation(parts[1] if len(parts) == 2 else "DERIVE")
        if s.upper() == "ADOPT":
            return self.adopt_derivation()
        if s == "RESTART" or s.startswith(("RESTART ", "RESTART(")):
            return self.agent(s)
        if " ".join(s.upper().split()) in WORKFLOW_HELP:
            return self.agent(s)  # Git actions stay agent-mediated.
        head, _, rest = s.partition(" ")
        if head in ("AUM", "aum") and rest.strip():  # "AUM SKILL", "aum status": the prefix names the shell itself
            return self.run_in_scope(rest)
        if ":" in head and not head.startswith(":") and head.split(":")[0].rstrip("?") in AUM_WORDS:
            h, _, a = head.partition(":")  # head:arg, AU head syntax (def:b)
            head, rest = h, (a + " " + rest).strip()
        dry = head.endswith("?") and len(head) > 1
        word = head[:-1] if dry else head
        if s == ")))":
            return "EXIT", "OK · ))) · bye"
        if s == "C":
            win = [f"{c:7} {l}" for c, l in self.window] or ["(nothing ran)"]
            return "EXIT", "\n".join([f"OK · C · output window ({len(self.window)})"] + win + ["closed"])
        if s in REGISTERS:
            self.register = s
            return self.done("OK", f"OK · register {s} (HUD)", s)
        if word in AUM_WORDS:
            if dry:
                return self.done("OK", f"OK · {word}? · dry run · would run: aum {word} (reads aum-data/)"
                                 " · class: none", s, log=False)
            fn = AUM_WORDS[word]
            code, text = fn(rest, self) if fn in (hud_cmd, ui_cmd) else fn(rest)
            m = re.search(r"\(case carries meaning; (def \S+)\)", text) if fn is define else None
            self.cmd_next = m.group(1) if m else None  # suggestion source 3: the command names its next step
            if fn is define and code == "OK" and "· proposal (private" in text.split("\n", 3)[2]:
                self.cmd_next = f"accept {rest.strip()}"  # the top hit is a private proposal: . / Enter accepts it
            return self.done(code, text, s)
        if word.lower() in {"summary", "def", "hud"}:
            alt = [w for w in AUM_WORDS if w.lower() == word.lower()]
            return self.done("FAIL", f"FAIL · {word}: not found · did you mean {' or '.join(alt)}? (case is exact)", s)
        if word.upper() in ("HELP", "MAN") and not dry:
            arg = rest.strip()
            if arg in AUM_HELP or arg in AUM_WORDS:
                key = arg if arg in AUM_HELP else [k for k in AUM_HELP if k.lower() == arg.lower()][0]
                return self.done("OK", f"OK · HELP {arg}\n{arg} is an aum word in ‘aum.py’.\n\n{AUM_HELP[key]}", s)
        if not dry and not chatsh_exact(s):
            n = aum_near(word) if len(s.split()) <= 2 else None
            if n:  # a typo of an aum word: fail loudly, the fix becomes the suggestion
                return self.done("FAIL", f"FAIL · {word}: not found · did you mean {n}?", s)
            if len(s.split()) > 1 and not chatsh.is_command(s):
                return self.agent(s)  # not an AUM line: one agent turn
        reply = chatsh.run(s)  # the chat-shell dispatch (logs its own HISTORY line)
        if reply == "EXIT":
            return "EXIT", "OK · bye"
        if word.upper() in ("HELP", "MAN") and not rest.strip() and not dry:
            body, sep, pager = reply.rpartition("\n… (")
            if sep:
                reply = body + "\naum: summary def HUD C )))" + sep + pager
        code = reply.split(" ", 1)[0]
        if s.upper() == "DIFF":
            patch = reply.partition("\n")[2]
            self.review_digest = hashlib.sha256((patch + "\n").encode("utf-8")).hexdigest()
        m = re.search(r"^⏎ (.+)$", reply, re.M)
        self.cmd_next = m.group(1).strip() if m else None  # a chat-shell command names its next step (NEXT: ⏎ .)
        self.window.append((code, s))
        return code, reply

    def unix(self, s):
        """git st|diff, find, du, cat, head, tail, make, cd, bashrc in the session cwd; else None."""
        r = aum_unix.route(self, s, ROOT)
        if r is None:
            return None
        m = re.search(r"^⏎ (.+)$", r[1], re.M)
        self.cmd_next = m.group(1).strip() if m else None
        return self.done(r[0], r[1], s)

    def share(self, args):
        """pr [WORD...]: private words -> draft PR (aum_define.share). Enter on the suggestion or --yes = the y."""
        code, text = aum_define.share(ROOT, GLOSSARY, GRAMMAR, args, ask=self.ask, accepted=self.accepted)
        m = re.search(r"^⏎ (.+)$", text, re.M)
        self.cmd_next = m.group(1).strip() if m else None
        return self.done(code, text, ("pr " + args).strip())

    def done(self, code, text, line, log=True):
        self.window.append((code, line))
        if log:
            try:
                os.makedirs(os.path.dirname(chatsh.HIST) or ".", exist_ok=True)
                with open(chatsh.HIST, "a") as h:
                    h.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {code:7} aum {line}\n")
            except OSError:
                pass
        return code, text


def ui_cmd(rest="", shell=None):
    """ui [view|DIR] [--ws NAME] / ui --static / ui stop: open the Workbench in the browser (aum_ui.py). A session
    in a workspace (aum --ws NAME ui) opens the Workbench in that workspace."""
    import aum_ui
    ws = getattr(shell, "ws", None)
    if ws is not None and "--ws" not in rest.split() and rest.split()[:1] != ["stop"]:
        rest = f"{rest} --ws {ws.paths[0] if ws.adhoc else ws.name}".strip()
    return aum_ui.ui(rest)


AUM_WORDS["ui"] = ui_cmd
AUM_HELP["ui"] = "ui [view] · ui --static · ui stop: the Workbench in the browser, 127.0.0.1 only"
AUM_WORDS["test"] = lambda rest: __import__("aum_stress").run(rest.split()[1:]) if rest.split()[:1] == ["stress"] \
    else ("FAIL", "FAIL · test · usage: test stress [name]")
AUM_HELP["test"] = "test stress [name]: your fixtures in $AUM_STRESS_DIR (default ~/.local/share/aum/stress), one PASS|FAIL line each"
AUM_WORDS["forest"] = lambda rest: __import__("aum_forest").run(rest, sys.modules[__name__])
AUM_HELP["forest"] = "forest LINE [--brief] [--svg FILE]: every possible derivation per word (parse forest, org + SVG), no model"


CWD_WORDS = {"LS", "RG", "SHOW", "DF"}  # no workspace: these read the session cwd, not aum-data


def _cwd_word(line):
    """True when LINE is a chat-shell word that should run in the cwd (LS, ls, RG, SHOW, CAT, DF)."""
    s = (line or "").strip()
    if not s:
        return False
    return aum_ws.chat_head(s) in CWD_WORDS


def command_words():
    """What the first word can be: chat-shell commands and aliases (both registers), the aum words, C and )))."""
    return (set(chatsh.COMMANDS) | {c.lower() for c in chatsh.ROUTABLE} | set(chatsh.ALIASES)
            | {a.lower() for a in chatsh.ALIASES} | set(AUM_WORDS) | {"C", ")))"}
            | {word.split()[0] for word in WORKFLOW_HELP} | {"DERIVE?", "ADOPT", "RESTART", "pr", "alias", "unalias", "/t"} | set(aum_define.VOCAB_WORDS))


def term_words():
    """Glossary names (as written, one word each) and primary dictionary entries: what def and HELP take."""
    out = set()
    for _, _, bold, _ in chatsh.glossary_entries():
        out |= {n for n in chatsh.glossary_names(bold, keep_case=True) if n and not re.search(r"\s", n)}
    out |= {w for w, _, where in dict_rows()[1] if where.startswith("entry")}
    return out


def completions(line, begidx, text):
    """Tab completion, case-exact: 'd' never completes to DWIM. The first word completes over the
    commands, later words over commands + glossary terms + dictionary words; 'def:Wo' completes the word."""
    head = line[:begidx]
    m = re.match(r"^((?:def|DEF):)(.*)$", text) if not head.strip() else None
    if m:
        return sorted(m.group(1) + w for w in term_words() if w.startswith(m.group(2)))
    pool = command_words() if not head.strip() else command_words() | term_words()
    return sorted(w for w in pool if w.startswith(text))


def setup_readline():
    try:
        import readline
    except ImportError:  # native Windows: no readline, no completion, no history file
        return
    try:
        readline.read_history_file(HISTFILE)
    except (FileNotFoundError, OSError):
        pass
    readline.set_history_length(1000)
    readline.set_completer_delims(" \t\n")  # words are whole: ))) A/U def:b
    cache = []

    def complete(text, state):
        if state == 0:
            try:
                cache[:] = completions(readline.get_line_buffer(), readline.get_begidx(), text)
            except Exception:  # noqa: BLE001  a completion error must not kill the prompt
                cache[:] = []
        return cache[state] if state < len(cache) else None
    readline.set_completer(complete)
    if "libedit" in (readline.__doc__ or ""):  # macOS python3
        readline.parse_and_bind("bind ^I rl_complete")
    else:
        readline.parse_and_bind("tab: complete")
    import atexit

    def save():
        try:
            readline.write_history_file(HISTFILE)
        except OSError:
            pass
    atexit.register(save)
    return readline


def make_shell(show_hud, color):
    """The REPL's shell: the HUD is a post-command hook when it can be shown (a TTY, TERM isn't dumb)."""
    sh = Shell()
    sh.color = color
    if show_hud:
        sh.post_command_hook.append(hud_redisplay)
    return sh


def write_out(text):
    print(text, flush=True)


def show_suggestion(sh, ghost):
    """The suggestion before input: dimmed after the prompt (ghost text, a colour TTY), else a plain hint line.
    The ghost is drawn first and the prompt over it, so no escape code is inside readline's prompt."""
    if not sh.suggestion:
        return False
    if ghost:
        sys.stdout.write(f"{PROMPT}\033[2m{cut(sh.suggestion, 40)}\033[0m\r")
        sys.stdout.flush()
        return True
    print(f"[⏎ {cut(sh.suggestion, 40)}]", flush=True)  # one short line (output style)
    return False


def settle_ghost(sh, line, shown):
    """After Enter on a ghost: redraw the input line as what runs (the accepted suggestion, or the typed line
    without ghost leftovers). Only when the line fits the terminal (no wrapped rows to fix)."""
    if not shown or len(PROMPT) + max(len(line), len(sh.suggestion or "")) >= shutil.get_terminal_size().columns:
        return
    s = line.strip() if line.strip() not in ("", ".") else sh.suggestion
    sys.stdout.write(f"\033[A\r{PROMPT}{s}\033[K\n")
    sys.stdout.flush()


def select_workspace(sh, ws, project):
    """Put the shell in workspace WS (a name in workspaces.md or a directory), in PROJECT if given.
    None when fine (or no WS), else the FAIL line."""
    if not ws:
        return "FAIL · aum --project · needs a workspace (--ws NAME or $AUM_WS)" if project else None
    w, why = aum_ws.select(ws)
    if w is None:
        return f"FAIL · ws {ws} · {why}"
    sh.ws = w
    if project:
        p, why = w.find(project)
        if p is None:
            return f"FAIL · project {project} · {why}"
        sh.project, sh.cwd = p, p.root
    return None


def repl(base=None):
    tty = sys.stdin.isatty()
    show_hud = tty and sys.stdout.isatty() and os.environ.get("TERM") != "dumb"
    color = show_hud and not os.environ.get("NO_COLOR")
    sh = make_shell(show_hud, color)
    if base is not None:  # the workspace main() selected (--ws, $AUM_WS)
        sh.ws, sh.project, sh.cwd = base.ws, base.project, getattr(base, "cwd", None)
    rl = setup_readline() if tty else None
    if show_hud:
        hud_redisplay(sh)  # the first redisplay, before the first command
    while True:  # the command loop: read a line, sh.command runs the hooks around it
        shown = show_suggestion(sh, color)
        try:
            line = input(PROMPT) if tty else sys.stdin.readline()
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print("^C")
            sh.set_suggestion(None)  # ^C clears the suggestion (as Esc / Ctrl-U would): Enter stays harmless
            line = ""  # keyboard-quit: an empty command, so the hooks still run
            shown = False
        if not tty and not line:
            break
        if tty and shown:
            settle_ghost(sh, line, shown)
        if rl is not None and line.strip() in ("", ".") and sh.suggestion:
            rl.add_history(sh.suggestion)  # the accepted line, so Up recalls what ran
        r = sh.command(line, write_out)
        if r is not None and r[0] == "EXIT":
            break
    return 0


def main(argv):
    notice = aum_define.migrate(ROOT)  # the first run: aum-data/local/words.md -> the private home, once
    if notice:
        print(notice, file=sys.stderr)
    if len(argv) > 1 and argv[1] == "--sh":  # aumsh: AUM line -> visible bash -> Enter runs (aumsh.py)
        import aumsh
        return aumsh.main(argv[2:])
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    args, as_json, opts = list(argv[1:]), False, {}
    while args and args[0] in ("--json", "--ws", "--project"):
        a = args.pop(0)
        if a == "--json":
            as_json = True
        elif not args:
            print(f"FAIL · aum {a} · needs a NAME")
            return 2
        else:
            opts[a] = args.pop(0)
    sh = Shell(interactive=not args)
    err = select_workspace(sh, opts.get("--ws") or os.environ.get("AUM_WS"),
                           opts.get("--project") or os.environ.get("AUM_PROJECT"))
    if err:
        print(json.dumps({"code": "FAIL", "text": err, "suggestion": None}) if as_json else err)
        return 2
    if not args and not as_json:
        return repl(sh)
    sh.interactive, sh.json = False, as_json
    line = " ".join(args)
    if line.strip() == ".":  # aum . : the stored suggestion (or, with none, approve the last line)
        sh.suggestion = load_suggestion()
    sh.frame = aum_alias.load_frame(FRAME_FILE)
    sh.directive = load_line(DIRECTIVE_FILE)
    r = sh.command(line)
    if as_json:
        code, text = r or ("PARTIAL", "PARTIAL · aum · empty line")
        print(json.dumps({"code": code, "text": text, "suggestion": sh.suggestion if r else None,
                          "project": sh.project.name if sh.project else None}))
        return 0
    if r is None:  # aum "": nothing to run
        return 0
    code, text = r
    print(text)
    return 0 if code == "EXIT" else EXIT_CODES.get(code, 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
