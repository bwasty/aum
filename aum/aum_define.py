"""Definitions: your private vocabulary, and `pr` to share words from it (vocabularies.md).

  WORD -> meaning     store a private word in <home>/words.md (home: $AUM_HOME, else ~/.config/aum)
  WORD: meaning       the same (WORD must not be a command word)
  pr                  private words -> one commit on aum-define/<date> -> draft PR against the repo
                      (asks y/N; Enter on the suggestion '⏎ pr' or 'pr --yes' counts as yes)

The public glossary and grammar are never written here: they change only through the PR (merge = acceptance).
`pr` works in a temporary git worktree, so the checkout's working tree is never touched.
Stdlib only, Python 3.9+, Windows-safe (argv lists, no shell).
"""
import datetime, difflib, json, os, re, shlex, shutil, subprocess, tempfile

LEGACY = os.path.join("local", "words.md")  # before the private home: next to the data; moved on the first run
LOCAL_HEAD = "# Your private words (aum; every agent and the CLI read them; `pr WORD` shares one)\n"
ARROW_RE = re.compile(r"^([^\s:]+?)\s*->\s*(\S.*)$")
COLON_RE = re.compile(r"^([^\s:]+):\s+(\S.*)$")
ENTRY_RE = re.compile(r'^- \*\*(.+?)\*\* \((?:local|private), ([^,]+), verbatim "((?:[^"\\]|\\.)*)"\): (.*)$')
HAND_RE = re.compile(r"^- \*\*(.+?)\*\*:?\s+(\S.*)$")  # an entry typed by hand, glossary style: - **WORD**: meaning
PRIVATE_OPEN, PRIVATE_CLOSE = "<PRIVATE", "PRIVATE>"  # Factor: words between them are never exported (pr)
PUSH_OK = {"ADMIN", "MAINTAIN", "WRITE"}
FORK_REMOTE = "aum-fork"


# --- define: the local file ---------------------------------------------------------------------

STAGES = ("spec", "groom", "impl", "show", "review", "test")  # work stages: verb: target = X ->verb (grammar (stage ...))
STAGE_HEAD_RE = re.compile(r"^([A-Za-z]+):\s")
STAGE_PIPE_RE = re.compile(r"->\s*([A-Za-z]+)\b(.*)$")


def is_stage(line):
    """True for a stage line: 'spec: idea' / 'Spec: idea' (a UI's capital first letter doesn't count), '->groom',
    'X ->impl ->show', with an optional '// expecting: ...'. These are agent work, never a definition."""
    s = line.strip()
    m = STAGE_HEAD_RE.match(s)
    if m and m.group(1).lower() in STAGES:
        return True
    m = STAGE_PIPE_RE.search(s)
    if m and m.group(1).lower() in STAGES:
        rest = m.group(2).strip()
        return rest == "" or rest.startswith(("->", "//"))
    return False


TICKET_RE = re.compile(r"^[A-Z][A-Z0-9]{1,9}-[0-9]+$")  # an issue-tracker id: ABC-123 (grammar (ticket ...))
TRACKER_HINT = "ask the tracker (agent: use your issue-tracker tool, e.g. Jira/Linear/GitHub Issues)"
BOARD_HINT = "no TASKS.md here (agent: ask the tracker for my open tickets, most important first)"


def is_ticket(word):
    """True for a ticket id word, ABC-123 (a trailing ':' allowed: 'ABC-123: ...')."""
    return bool(TICKET_RE.match(word[:-1] if word.endswith(":") else word))


def ticket_ref(line):
    """(id, stages) for a ticket reference, else None: the first word is a ticket id ('ABC-123', 'ABC-123 ->groom',
    'ABC-123 what now'), or a stage head names one ('groom: ABC-123 ->impl'). stages: '->groom ->impl' or ''.
    aum never resolves it: the agent's tracker tool does (SKILL.md)."""
    s = line.strip()
    words = s.split()
    if not words:
        return None
    pipes = lambda t: " ".join("->" + v.lower() for v in re.findall(r"->\s*([A-Za-z]+)\b", t)  # noqa: E731
                               if v.lower() in STAGES)
    if is_ticket(words[0]):
        return words[0].rstrip(":"), pipes(s)
    m = STAGE_HEAD_RE.match(s)
    target = s[m.end():].split() if m and m.group(1).lower() in STAGES else []
    if target and is_ticket(target[0].rstrip(",.")):
        return target[0].rstrip(",.:"), ("->" + m.group(1).lower() + " " + pipes(s[m.end():])).strip()
    return None


def parse_define(line, reserved=()):
    """(word, meaning) for 'WORD -> meaning' or 'WORD: meaning', else None. The colon form needs a space after the
    colon (so 'def:b' and 'HEAD:arg' stay commands) and a WORD that is not a command word (a core word is let
    through, so its define fails loudly)."""
    s = line.strip()
    if is_stage(s) or (s.split() and is_ticket(s.split()[0])):  # a ticket id is the tracker's, never a word
        return None
    m = ARROW_RE.match(s)
    if m and not m.group(1).startswith("-"):
        return m.group(1), m.group(2).strip()
    m = COLON_RE.match(s)
    if m and (m.group(1) in CORE or (m.group(1) not in reserved and m.group(1).rstrip("?") not in reserved)):
        return m.group(1), m.group(2).strip()
    return None


def aum_home(env=None):
    """The private vocabulary's folder: $AUM_HOME, else %APPDATA%\\aum on Windows, else $XDG_CONFIG_HOME/aum,
    else ~/.config/aum. One per person, shared by every agent and the CLI."""
    env = os.environ if env is None else env
    if env.get("AUM_HOME"):
        return os.path.abspath(os.path.expanduser(env["AUM_HOME"]))
    if os.name == "nt" and env.get("APPDATA"):
        return os.path.join(env["APPDATA"], "aum")
    if env.get("XDG_CONFIG_HOME"):
        return os.path.join(env["XDG_CONFIG_HOME"], "aum")
    return os.path.join(os.path.expanduser("~"), ".config", "aum")


def home_file(name):
    return os.path.join(aum_home(), name)


STARTER = "TASKS.starter.md"  # the example list in aum-data: shown only by 'TASKS starter', never as your board
STARTER_TEXT = "Your own task list (optional). One heading per task:"  # a pre-1.3.1 aum-data/TASKS.md left by a copy-over


def is_starter(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return STARTER_TEXT in f.read(400)
    except OSError:
        return False


def repo_tasks(cwd=None):
    """TASKS.md in the current repo: the cwd, then each folder up to the git root; outside a repo the cwd only."""
    d = os.path.realpath(cwd or os.getcwd())
    chain, top = [], None
    while True:
        chain.append(d)
        if os.path.exists(os.path.join(d, ".git")):
            top = d
            break
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    for c in (chain if top else chain[:1]):
        p = os.path.join(c, "TASKS.md")
        if os.path.isfile(p):
            return p
    return None


def tasks_path(root, env=None, cwd=None):
    """(path, source) of the board TASKS / NEXT / TOP / summary read, first that exists: $AUM_TASKS (a file path),
    <home>/TASKS.md, TASKS.md in the current repo (repo_tasks), TASKS.md in the data folder (not the starter).
    source: 'AUM_TASKS', 'private', 'repo' or 'data'; (None, 'none') when there is none: the agent asks the
    tracker (BOARD_HINT). The starter list never stands in for a board."""
    env = os.environ if env is None else env
    if env.get("AUM_TASKS"):
        p = os.path.abspath(os.path.expanduser(env["AUM_TASKS"]))
        if os.path.isfile(p):
            return p, "AUM_TASKS"
    p = home_file("TASKS.md")
    if os.path.isfile(p):
        return p, "private"
    p, data = repo_tasks(cwd), os.path.join(root, "TASKS.md")
    if p:
        return p, ("data" if os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.realpath(data))
                   else "repo")
    p = data
    if os.path.isfile(p) and not is_starter(p):
        return p, "data"
    return None, "none"


def local_path(root):
    """The private words.md ($AUM_LOCAL overrides the file itself)."""
    return os.environ.get("AUM_LOCAL") or home_file("words.md")


def show_path(p):
    """A path for output: the home directory as ~, '/' as separator."""
    h = os.path.expanduser("~")
    if h and h != "~" and (p == h or p.startswith(h + os.sep)):
        p = "~" + p[len(h):]
    return p.replace(os.sep, "/")


def migrate(root):
    """First run: move <root>/local/words.md to the private words.md, once (only if that doesn't exist yet).
    The one notice line, or None."""
    if os.environ.get("AUM_LOCAL"):
        return None
    old, new = os.path.join(root, LEGACY), local_path(root)
    if not os.path.isfile(old) or os.path.exists(new):
        return None
    try:
        dest = write_target(new)  # a dangling symlink: the words go to its target, the link stays
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        shutil.move(old, dest)
    except OSError as e:
        return f"aum · not moved {show_path(old)} → {show_path(new)} · {e}"
    try:
        os.rmdir(os.path.dirname(old))  # only when empty (local/aliases stays)
    except OSError:
        pass
    return f"aum · moved your words {show_path(old)} → {show_path(new)} (private vocabulary)"


def _esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _unesc(s):
    return re.sub(r"\\(.)", r"\1", s)


def read_local(root):
    """[{word, when, line, meaning, n, private}] in file order (n = 1-based line number). private: inside a
    <PRIVATE ... PRIVATE> block (each marker on a line of its own). Whole-file private: the first non-empty line
    starts with <PRIVATE (it may go on: '<PRIVATE my glossary') and no PRIVATE> closes it, so every entry, a
    later define too, is private; a PRIVATE> as the last line is the same block as before. Hand-typed entries
    have when/line None."""
    try:
        with open(local_path(root), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    first = next((i for i, l in enumerate(lines) if l.strip()), None)
    out, inside = [], False
    for i, l in enumerate(lines):
        s = l.strip()
        if s == PRIVATE_OPEN or (i == first and s.startswith(PRIVATE_OPEN)):
            inside = True
            continue
        if s == PRIVATE_CLOSE:
            inside = False
            continue
        m = ENTRY_RE.match(l)
        if m:
            out.append({"word": m.group(1), "when": m.group(2), "line": _unesc(m.group(3)),
                        "meaning": m.group(4), "n": i + 1, "private": inside})
            continue
        m = HAND_RE.match(l)
        if m:
            out.append({"word": m.group(1).strip("`"), "when": None, "line": None, "meaning": m.group(2),
                        "n": i + 1, "private": inside})
    return out


def entry_line(e):
    return f'- **{e["word"]}** (private, {e["when"]}, verbatim "{_esc(e["line"])}"): {e["meaning"]}'


def set_entry(root, word, new_line):
    """Put NEW_LINE in place of WORD's first entry (later duplicates go), else append it. Every other line, hand
    edits and <PRIVATE blocks too, stays as it is. True if WORD was there."""
    p = local_path(root)
    lines = _lines(p)
    if lines is None:
        lines = [LOCAL_HEAD.rstrip("\n"), ""]
    at = [e["n"] - 1 for e in read_local(root) if e["word"] == word]
    if at:
        lines[at[0]] = new_line
        lines = [l for i, l in enumerate(lines) if i not in at[1:]]
    else:
        lines.append(new_line)
    _write_lines(p, lines)
    return bool(at)


# core: public words fixed for everyone (Factor's core root). The one set every safeguard reads: define, propose,
# accept, alias, def (resolve step 1). Marks, drop, quit, aside, the Public rule and case (vocabularies.md).
CORE = frozenset({".", "..", "...", "d", "q", "//", "Public", "public", "case"})
CORE_WORDS = tuple(sorted(CORE))  # the old name, for callers outside this repo


def is_core(word):
    return word in CORE


def core_fail(verb, word):
    return "FAIL", (f"FAIL · {verb} {word} · core word: fixed for everyone, can't be redefined, not even privately"
                    " (pick another word)")


def define_local(root, line, word, meaning, now=None):
    """Store WORD locally; a second define of the same WORD (case-exact) replaces the first. (code, text).
    Core words (CORE: marks, drop, quit, aside, Public, case) are fixed: a define of one fails, nothing is written."""
    if is_core(word):
        return core_fail("define", word)
    now = now or datetime.datetime.now()
    new = {"word": word, "when": now.strftime("%Y-%m-%d %H:%M"), "line": line.strip(), "meaning": meaning}
    try:
        old = set_entry(root, word, entry_line(new))
    except OSError as e:
        return "FAIL", f"FAIL · define {word} · {e}"
    entries = read_local(root)
    hidden = any(e["private"] for e in entries if e["word"] == word)
    delta = "private ~1 (replaced)" if old else "private +1"
    if hidden:
        return "OK", f"OK · define {word} · {delta} · inside <PRIVATE (never shared)"
    if is_proposal(new):
        return "OK", f"OK · define {word} · {delta} · marked as a proposal (not a rule, not shared)"
    n = sum(1 for e in entries if not e["private"] and not is_proposal(e))
    return "OK", f"OK · define {word} · {delta} · {n} shareable\n⏎ pr {word}"


PRIVATE_STATUS_RE = re.compile(r"Status:\s+(?:back to\s+)?\**([^.\n]*)")


def is_proposal(e):
    """A private entry that is a proposal, read like a public words.md entry: the last 'Status: ...' decides
    (proposed, hypothesis, open, reopened = a proposal); without one, '(proposal)' near the start. Stricter than
    the public reading in one point: only 'Status:' with a capital S and a colon counts, so a meaning that merely
    mentions a status ('git status of open branches') stays a word."""
    text = e["meaning"]
    statuses = PRIVATE_STATUS_RE.findall(text)
    if statuses:
        s = statuses[-1].replace("*", "").strip()
        m = re.search(r"(?:^|\s)" + re.escape(e["word"]) + r" (defined|proposed)", s)
        key = m.group(1) if m else s.split(";")[0].strip().lower()
        return bool(re.match(r"(proposed|hypothesis|open|reopened)", key))
    return "(proposal)" in (e["word"] + " " + text)[:100]


def local_label(e):
    if is_proposal(e):
        return "proposal (in your words.md; not a rule)"  # not '(private': . / Enter must not suggest accept
    return "private (never shared)" if e["private"] else "private (yours; pr shares it)"


def local_hits(root, word):
    """def WORD: private entries, as (where, label, text) hits; shown before every other source but core. An entry
    marked as a proposal ('(proposal)', 'Status: proposed') resolves at the proposal step instead (never a rule)."""
    rel = show_path(local_path(root))
    return [(f"{rel}:{e['n']}", local_label(e), f"**{e['word']}** {e['meaning']}")
            for e in read_local(root) if e["word"] == word]


# --- proposals and accepted readings: <home>/proposals.md, <home>/accepted.md --------------------------------

PROPOSALS_HEAD = ("# Proposals: an agent's readings of your words (never rules; `accept WORD` moves one to words.md, "
                  "`reject WORD` drops it)\n")
ACCEPTED_HEAD = "# Accepted readings: one `WORD: reading (date)` per line; the last line wins\n"
PROPOSAL_RE = re.compile(r"^- \*\*(.+?)\*\* \(proposal, ([^,()]+), ([^()]+?)\): (.*)$")
PROPOSE_RE = re.compile(r"^(\S+?):\s+(\S.*)$")
VOCAB_WORDS = ("propose", "accept", "reject")


def _lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return None


def write_target(path):
    """Where a write into the home goes: a symlinked file (words.md -> your big glossary) is written through to
    its target, so the link stays a link and the target stays the one source of truth. Not a link (or Windows
    without links): the path itself."""
    return os.path.realpath(path) if os.path.islink(path) else path


def _write_lines(path, lines):
    """Write LINES atomically: a temp file in the target's own folder, then os.replace onto the target (never onto
    a symlink). The target keeps its permission bits."""
    real = write_target(path)
    folder = os.path.dirname(os.path.abspath(real))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".aum-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(l + "\n" for l in lines))
        try:
            if os.path.exists(real):
                shutil.copymode(real, tmp)
            else:  # a new file: the mode open() would have given it, not mkstemp's 0600
                mask = os.umask(0)
                os.umask(mask)
                os.chmod(tmp, 0o666 & ~mask)
        except OSError:
            pass
        os.replace(tmp, real)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _append_line(path, head, line):
    """Append one line; a new file starts with HEAD and a blank line."""
    lines = _lines(path)
    if lines is None:
        lines = [head.rstrip("\n"), ""]
    _write_lines(path, lines + [line])


def read_proposals():
    """[{word, when, by, reading, n}] from <home>/proposals.md, in file order."""
    out = []
    for i, l in enumerate(_lines(home_file("proposals.md")) or []):
        m = PROPOSAL_RE.match(l)
        if m:
            out.append({"word": m.group(1), "when": m.group(2), "by": m.group(3).strip(), "reading": m.group(4),
                        "n": i + 1})
    return out


def proposal_hits(word):
    """def WORD, resolve step 'proposal': private proposals, the newest first; always labelled, never a rule."""
    rel = show_path(home_file("proposals.md"))
    return [(f"{rel}:{p['n']}", f"proposal (private, {p['by']} {p['when']}; not a rule; accept {word})",
             f"**{p['word']}** {p['reading']}") for p in reversed(read_proposals()) if p["word"] == word]


def propose(word, reading, now=None, by=None):
    """An agent's reading of WORD -> <home>/proposals.md (append only, labelled). (code, text)."""
    if is_core(word):
        return core_fail("propose", word)
    now = now or datetime.datetime.now()
    by = (by or os.environ.get("AUM_PROPOSER") or "agent").replace("(", "").replace(")", "").replace(",", "")
    p = home_file("proposals.md")
    try:
        _append_line(p, PROPOSALS_HEAD, f"- **{word}** (proposal, {now.strftime('%Y-%m-%d %H:%M')}, {by}): {reading}")
    except OSError as e:
        return "FAIL", f"FAIL · propose {word} · {e}"
    n = sum(1 for e in read_proposals() if e["word"] == word)
    return "OK", (f"OK · propose {word} · proposal +1 (not a rule) · {n} for {word} · {show_path(p)}\n"
                   f"⏎ accept {word}")


def _drop_proposals(word):
    p = home_file("proposals.md")
    lines = _lines(p) or []
    ms = [PROPOSAL_RE.match(l) for l in lines]
    keep = [l for l, m in zip(lines, ms) if not (m and m.group(1) == word)]
    if len(keep) != len(lines):
        _write_lines(p, keep)
    return len(lines) - len(keep)


def accept(root, word, now=None):
    """accept WORD: the newest proposal for WORD -> words.md ("(accepted <date>)"), one line in accepted.md, and
    WORD's proposals are dropped. (code, text)."""
    now = now or datetime.datetime.now()
    ps = [p for p in read_proposals() if p["word"] == word]
    if not ps:
        return "PARTIAL", f"PARTIAL · accept {word} · no proposal for {word} (propose {word}: reading)"
    reading, day = ps[-1]["reading"], now.strftime("%Y-%m-%d")
    code, text = define_local(root, f"accept {word}", word, f"{reading} (accepted {day})", now)
    if code != "OK":
        return code, text.replace("define", "accept", 1)
    try:
        _append_line(home_file("accepted.md"), ACCEPTED_HEAD, f"{word}: {reading} ({day})")
        n = _drop_proposals(word)
    except OSError as e:
        return "FAIL", f"FAIL · accept {word} · {e}"
    return "OK", (f"OK · accept {word} · words.md +1 · accepted.md +1 · proposals -{n}\n"
                   f"**{word}** {reading} (accepted {day})\n⏎ pr {word} --dry-run")  # never . . from a proposal to a PR


def reject(word):
    """reject WORD: drop WORD's proposals. (code, text)."""
    try:
        n = _drop_proposals(word)
    except OSError as e:
        return "FAIL", f"FAIL · reject {word} · {e}"
    if not n:
        return "PARTIAL", f"PARTIAL · reject {word} · no proposal for {word}"
    return "OK", f"OK · reject {word} · proposals -{n}"


def vocab_command(root, line):
    """propose WORD: reading · accept WORD · reject WORD. (code, text), or None if LINE is none of these."""
    head, _, rest = line.strip().partition(" ")
    rest = rest.strip()
    if head not in VOCAB_WORDS:
        return None
    if head == "propose":
        m = PROPOSE_RE.match(rest)
        if not m:
            return "FAIL", "FAIL · propose · propose WORD: reading"
        return propose(m.group(1), m.group(2).strip())
    if not rest or " " in rest:
        return "FAIL", f"FAIL · {head} · {head} WORD (one word, case-exact)"
    return accept(root, rest) if head == "accept" else reject(rest)


# --- pr: one commit on aum-define/<date>, one draft PR per day -------------------------------------

class Fail(Exception):
    pass


def _run(argv, cwd=None, check=True, env=None):
    try:
        p = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           encoding="utf-8", errors="replace", env=env)
    except OSError as e:
        raise Fail(f"{os.path.basename(argv[0])}: {e}")
    if check and p.returncode != 0:
        tail = " ".join((p.stderr or p.stdout).strip().splitlines()[-1:])
        raise Fail(f"{os.path.basename(argv[0])} {argv[1] if len(argv) > 1 else ''} exit {p.returncode} · {tail}")
    return p


def gh_argv(env=None):
    env = os.environ if env is None else env
    if env.get("AUM_GH", "").strip():
        return shlex.split(env["AUM_GH"], posix=os.name != "nt")
    p = shutil.which("gh")
    return [p] if p else None


def repo_top(root, env=None):
    env = os.environ if env is None else env
    if env.get("AUM_SPEC_REPO"):
        return os.path.realpath(env["AUM_SPEC_REPO"])
    p = _run(["git", "-C", root, "rev-parse", "--show-toplevel"], check=False)
    return os.path.realpath(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else None


def lisp_atom(word):
    return word if re.match(r"^[^\s()\";'`,]+$", word) else f'"{_esc(word)}"'


def add_grammar(text, entries):
    """Insert '(WORD "meaning") ;local <when>' lines into the ```lisp block, inside the top-level form (before the
    line that closes it), so readers see them as entries. No block: the text is returned unchanged, 0 added."""
    lines = text.split("\n")
    try:
        start = lines.index("```lisp")
        end = lines.index("```", start + 1)
    except ValueError:
        return text, 0
    depth, close = 0, None
    for i in range(start + 1, end):
        in_str, j, l = False, 0, lines[i]
        while j < len(l):
            ch = l[j]
            if in_str:
                if ch == "\\":
                    j += 1
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == ";":
                break
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and close is None:
                    close = i
            j += 1
    at = close if close is not None else end
    new = [f' ({lisp_atom(e["word"])} "{_esc(e["meaning"])}") ;local' + (f' {e["when"]}' if e["when"] else "")
           for e in entries]
    return "\n".join(lines[:at] + new + lines[at:]), len(new)


def glossary_line(e):
    meaning = e["meaning"].rstrip().rstrip(".")
    if e["line"] is None:  # typed into words.md by hand
        return f'- **{e["word"]}** (local addition, from a private words.md): {meaning}. Status: proposed (local).'
    return (f'- **{e["word"]}** (local addition, {e["when"]}, verbatim "{_esc(e["line"])}"): {meaning}. '
            "Status: proposed (local).")


def _append(path, new_lines):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text and not text.endswith("\n"):
        text += "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "".join(l + "\n" for l in new_lines))


SHARED_HEAD = "# Shared: private words already sent by pr (one line each); pr skips an entry that is here unchanged\n"
SHARED_RE = re.compile(r"^- \*\*(.+?)\*\* \(shared ([^,]+), (\S*)\): (.*)$")


def shared_keys():
    """{(word, meaning)} already sent by pr (<home>/shared.md)."""
    out = set()
    for l in _lines(home_file("shared.md")) or []:
        m = SHARED_RE.match(l)
        if m:
            out.add((m.group(1), m.group(4)))
    return out


def pick(root, names):
    """(entries, refused) for pr: NAMES (case-exact), or with none every shareable private word not yet shared.
    Never: words inside <PRIVATE, proposals (proposals.md or a '(proposal)' entry), words that aren't yours."""
    mine, done = read_local(root), shared_keys()
    is_prop = is_proposal
    if not names:
        return [e for e in mine if not e["private"] and not is_prop(e) and (e["word"], e["meaning"]) not in done], []
    entries, refused = [], []
    for w in dict.fromkeys(names):
        e = next((e for e in mine if e["word"] == w), None)
        if e is None:
            prop = any(p["word"] == w for p in read_proposals())
            refused.append(f"{w} ({'a proposal: accept ' + w + ' first' if prop else 'not in your private words'})")
        elif e["private"]:
            refused.append(f"{w} (inside <PRIVATE: never shared)")
        elif is_prop(e):
            refused.append(f"{w} (a proposal: accept it first)")
        elif (e["word"], e["meaning"]) in done:
            refused.append(f"{w} (already shared, unchanged)")
        else:
            entries.append(e)
    return entries, refused


def pr_diff(root, glossary_rel, grammar_rel, entries):
    """The unified diff pr would commit, against the public files next to the data (the PR's base may differ)."""
    out = []
    for rel, change in ((glossary_rel, lambda t: t + ("" if not t or t.endswith("\n") else "\n")
                         + "".join(glossary_line(e) + "\n" for e in entries)),
                        (grammar_rel, lambda t: add_grammar(t, entries)[0])):
        try:
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        out += [l.rstrip("\n") for l in difflib.unified_diff(text.splitlines(True), change(text).splitlines(True),
                                                             f"a/{rel}", f"b/{rel}", n=1)]
    return out


def share(root, glossary_rel, grammar_rel, args="", ask=None, accepted=False, now=None, env=None):
    """pr [WORD...] [--yes] [--dry-run]: the named private words (none named: every shareable one) -> one commit on
    aum-define/<date> (a temp worktree) -> push -> draft PR. Shows the diff before it asks. (code, text)."""
    env = os.environ if env is None else env
    now = now or datetime.datetime.now()
    toks = args.split()
    names = [t for t in toks if not t.startswith("--")]
    entries, refused = pick(root, names)
    if refused:
        return "FAIL", f"FAIL · pr · {'; '.join(refused)} · nothing sent"
    if not entries:
        return "PARTIAL", "PARTIAL · pr · no shareable private words (WORD -> meaning adds one)"
    words = ", ".join(e["word"] for e in entries)
    diff = pr_diff(root, glossary_rel, grammar_rel, entries)
    branch = f"aum-define/{now.strftime('%Y-%m-%d')}"
    if "--dry-run" in toks:
        return "OK", "\n".join([f"OK · pr --dry-run · {words} → {branch} · nothing sent"] + diff)
    top = repo_top(root, env)
    if not top:
        return "FAIL", "FAIL · pr · not in a git repo · run inside a clone of the skill repo"
    gh = gh_argv(env)
    if not gh:
        return "FAIL", "FAIL · pr · gh not found (GitHub CLI; AUM_GH overrides)"
    gloss = os.path.relpath(os.path.realpath(os.path.join(root, glossary_rel)), top)
    gram = os.path.relpath(os.path.realpath(os.path.join(root, grammar_rel)), top)
    if gloss.startswith(".."):
        return "FAIL", "FAIL · pr · the glossary is outside the repo (set AUM_SPEC_REPO)"
    again = " ".join(["pr"] + names + ["--yes"])
    if not (accepted or "--yes" in toks):
        a = ask("\n".join(diff + [f"pr: {words} → {branch} · push + draft PR? [y/N] "])) if ask else None
        if (a or "").strip().lower() not in ("y", "yes"):
            if a is None:
                return "FAIL", "\n".join([f"FAIL · pr · not pushed (no TTY to ask) · {words}"] + diff + [f"⏎ {again}"])
            return "FAIL", f"FAIL · pr · not pushed (answer y) · {words}"
    try:
        code, text = _share(root, top, gh, gloss, gram, entries, branch, now, env)
    except Fail as e:
        return "FAIL", f"FAIL · pr · {e}"
    return code, "\n".join([text] + (diff if accepted else []))  # Enter on ⏎ pr: the diff is shown after


def _share(root, top, gh, gloss, gram, entries, branch, now, env):
    info = json.loads(_run(gh + ["repo", "view", "--json", "nameWithOwner,viewerPermission,defaultBranchRef"],
                           cwd=top).stdout or "{}")
    upstream = info.get("nameWithOwner")
    if not upstream:
        raise Fail("gh repo view: no repo")
    base = (info.get("defaultBranchRef") or {}).get("name") or "main"
    remote, head, forked = env.get("AUM_PR_REMOTE", "origin"), branch, False
    if info.get("viewerPermission") not in PUSH_OK:  # no push access: push to a fork
        remotes = _run(["git", "-C", top, "remote"]).stdout.split()
        if FORK_REMOTE not in remotes:
            _run(gh + ["repo", "fork", "--remote", "--remote-name", FORK_REMOTE], cwd=top)
        login = json.loads(_run(gh + ["api", "user"], cwd=top).stdout or "{}").get("login")
        if not login:
            raise Fail("gh api user: no login")
        remote, head, forked = FORK_REMOTE, f"{login}:{branch}", True
    _run(["git", "-C", top, "fetch", "-q", "origin", base])
    start = _run(["git", "-C", top, "rev-parse", "FETCH_HEAD"]).stdout.strip()
    if _run(["git", "-C", top, "fetch", "-q", remote, branch], check=False).returncode == 0:
        start = _run(["git", "-C", top, "rev-parse", "FETCH_HEAD"]).stdout.strip()  # today's branch: add to it
    wt = tempfile.mkdtemp(prefix="aum-define-")
    try:
        _run(["git", "-C", top, "worktree", "add", "-q", "--detach", wt, start])
        g = os.path.join(wt, gloss)
        if not os.path.exists(g):
            raise Fail(f"{gloss.replace(os.sep, '/')} not on {base}")
        with open(g, encoding="utf-8") as f:
            have = set(f.read().splitlines())
        entries = [e for e in entries if glossary_line(e) not in have]  # already on today's branch: not twice
        if not entries:
            raise Fail("already on " + branch + " (nothing new)")
        _append(g, [glossary_line(e) for e in entries])
        files, n_gram = [gloss], 0
        gp = os.path.join(wt, gram)
        if not gram.startswith("..") and os.path.exists(gp):
            with open(gp, encoding="utf-8") as f:
                text, n_gram = add_grammar(f.read(), entries)
            if n_gram:
                with open(gp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                files.append(gram)
        _run(["git", "-C", wt, "add", "--"] + files)
        msg = f"aum define: {', '.join(e['word'] for e in entries)} (local additions)"
        _run(["git", "-C", wt, "commit", "-q", "-m", msg])
        sha = _run(["git", "-C", wt, "rev-parse", "HEAD"]).stdout.strip()
        _run(["git", "-C", wt, "push", "-q", remote, f"HEAD:refs/heads/{branch}"])
        seen = _run(["git", "-C", top, "ls-remote", remote, f"refs/heads/{branch}"]).stdout.split()
        if not seen or seen[0] != sha:
            raise Fail(f"push not visible on {remote} (ls-remote)")
    finally:
        _run(["git", "-C", top, "worktree", "remove", "--force", wt], check=False)
        shutil.rmtree(wt, ignore_errors=True)
    prs = json.loads(_run(gh + ["pr", "list", "--repo", upstream, "--head", branch, "--state", "open",
                                "--json", "number,url"], cwd=top).stdout or "[]")
    if prs:
        num, url, verb = prs[0].get("number"), prs[0].get("url", ""), "updated"
    else:
        body = "\n".join(["Private words shared from `aum` (define -> `pr`).", ""]
                         + [f"- `{e['line'] or e['word']}` ({e['when'] or 'typed into words.md'})" for e in entries]
                         + ["", "Glossary entries are `Status: proposed (local)`; grammar lines are labelled `;local`.",
                            "Merging is acceptance; later defines today add commits to this PR."])
        out = _run(gh + ["pr", "create", "--repo", upstream, "--draft", "--base", base, "--head", head,
                         "--title", f"aum define {branch.split('/')[-1]}: local additions", "--body", body],
                   cwd=top).stdout.strip()
        url = out.splitlines()[-1].strip() if out else ""
        m = re.search(r"/pull/(\d+)", url)
        num, verb = (int(m.group(1)) if m else None), "opened"
        if not url:
            raise Fail("gh pr create: no PR url")
    for e in entries:  # the PR exists: your words stay (yours still win locally); shared.md stops a resend
        _append_line(home_file("shared.md"), SHARED_HEAD,
                     f"- **{e['word']}** (shared {now.strftime('%Y-%m-%d %H:%M')}, {url}): {e['meaning']}")
    lines = [f"OK · pr · {branch} · {sha[:7]} · draft PR #{num} {verb}",
             f"glossary +{len(entries)} · grammar +{n_gram} · {', '.join(e['word'] for e in entries)}"
             + (" · fork" if forked else ""),
             url]
    return "OK", "\n".join(lines)
