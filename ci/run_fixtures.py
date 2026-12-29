#!/usr/bin/env python3
"""run_fixtures: run the shared, language-independent fixtures (ci/fixtures/) against one implementation.

  python3 -I ci/run_fixtures.py                                   all tools, the Python reference
  python3 -I ci/run_fixtures.py --tool am --impl "rs/target/release/am"
  python3 -I ci/run_fixtures.py --tool aum --case 'tasks.*'       a glob over case names
  python3 -I ci/run_fixtures.py --skip-tag repl                   leave out cases with that tag
  python3 -I ci/run_fixtures.py --tool am --update                rewrite the expectations from the run (reference only)

One line per case (ok / FAIL, then a minimal diff), a summary line last. Exit 0 all pass · 1 a case failed · 2 usage.
The format is documented in ci/fixtures/README.md; this file is only one runner of it. Stdlib only, Python 3.9+.
"""
import argparse, difflib, fnmatch, json, os, re, shlex, shutil, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(REPO, "ci", "fixtures")
TOOLS = ("am", "aum", "aumsh")
REFERENCE = {"am": [sys.executable, "-I", "-B", os.path.join(REPO, "aum", "am.py")],
             "aum": [sys.executable, "-I", "-B", os.path.join(REPO, "aum", "aum.py")],
             "aumsh": [sys.executable, "-I", "-B", os.path.join(REPO, "aum", "aum.py"), "--sh"]}
TIMEOUT = 30
# A short case directory: output lines are cut at 76 columns, and a cut path can't be normalised to {TMP}.
SHORT_TMP = "/tmp" if os.name != "nt" and os.path.isdir("/tmp") and os.access("/tmp", os.W_OK) else None
WILD = {"{HH:MM}": r"\d\d:\d\d", "{DATE}": r"\d{4}-\d\d-\d\d", "{...}": r".*?"}
IGNORE_STDERR = False  # --ignore-stderr
KEYS = {"name", "argv", "stdin", "env", "home", "git", "exit", "stdout", "compare", "stderr", "files", "tags", "note"}


def load(tool):
    """[(path, doc, case)] for every case of TOOL, in file order (files sorted by name)."""
    d = os.path.join(FIX, tool)
    out, seen = [], set()
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not fn.endswith(".json"):
            continue
        p = os.path.join(d, fn)
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
        for c in doc["cases"]:
            bad = set(c) - KEYS
            if bad or "name" not in c or "argv" not in c or c["name"] in seen:
                raise SystemExit(f"FAIL · fixtures · {p}: bad case {c.get('name')!r} "
                                 f"({'duplicate name' if c.get('name') in seen else sorted(bad) or 'needs name, argv'})")
            seen.add(c["name"])
            out.append((p, doc, c))
    return out


def subst(s, tmp):
    for k, v in (("{HOME}", os.path.join(tmp, "home")), ("{WORK}", os.path.join(tmp, "work")),
                 ("{DATA}", os.path.join(tmp, "data")), ("{TMP}", tmp)):
        s = s.replace(k, v)
    return s


def base_env(tmp):
    """The whole environment of a case: nothing else leaks in from the caller except PATH (and SYSTEMROOT)."""
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT") if k in os.environ}
    env.update(HOME=os.path.join(tmp, "home"), AUM_HOME=os.path.join(tmp, "home", ".config", "aum"),
               AUM_ROOT=os.path.join(tmp, "data"), CHATSH_HISTORY=os.path.join(tmp, "state", "chatsh_history"),
               AUM_HISTFILE=os.path.join(tmp, "state", "aum_history"), AM_HISTFILE=os.path.join(tmp, "state", "am_history"),
               AUM_AGENT="false", LANG="C.UTF-8", LC_ALL="C.UTF-8", TZ="UTC", TERM="dumb", NO_COLOR="1",
               GIT_CEILING_DIRECTORIES=tmp, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def setup(case, tmp, env):
    """The case directory: data/ (the shared data root), home/, work/, state/, then the fixture home on top."""
    shutil.copytree(os.path.join(FIX, "data"), os.path.join(tmp, "data"))
    for d in ("home", "work", "state"):
        os.makedirs(os.path.join(tmp, d), exist_ok=True)
    if case.get("home"):
        src = os.path.join(FIX, "homes", case["home"])
        if not os.path.isdir(src):
            raise SystemExit(f"FAIL · fixtures · no such home: {case['home']}")
        shutil.copytree(src, tmp, dirs_exist_ok=True)
    if case.get("git"):
        work = os.path.join(tmp, "work")
        genv = dict(env, GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                    GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                    GIT_AUTHOR_DATE="2026-01-01T00:00:00Z", GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
        steps = [["git", "init", "-q"], ["git", "symbolic-ref", "HEAD", "refs/heads/main"]]
        if case["git"] == "commit":
            steps += [["git", "add", "-A"], ["git", "commit", "-q", "-m", "fixture"]]
        elif case["git"] != "init":
            raise SystemExit(f"FAIL · fixtures · git must be init or commit: {case['name']}")
        for s in steps:
            subprocess.run(s, cwd=work, env=genv, check=True, stdout=subprocess.DEVNULL)


def normalise(text, tmp):
    text = text.replace("\r\n", "\n")
    for p in sorted({os.path.realpath(tmp), tmp}, key=len, reverse=True):
        text = text.replace(p, "{TMP}")
    return text


def lines_of(text):
    """Expected-format lines of a stream: '' -> [], 'a\\nb\\n' -> ['a', 'b']; a missing last newline is kept
    visible as a final line '{no newline}'."""
    if not text:
        return []
    ls = text.split("\n")
    if ls[-1] == "":
        return ls[:-1]
    return ls + ["{no newline}"]


def line_re(want):
    parts = re.split("(" + "|".join(re.escape(w) for w in WILD) + ")", want)
    return re.compile("".join(WILD.get(p, re.escape(p)) for p in parts) + r"\Z", re.S)


def same_json(want, got):
    """compare: json. Both sides parsed as one JSON value each: key order, spacing and escapes are free."""
    try:
        return json.loads("\n".join(want)) == json.loads("\n".join(got))
    except ValueError:
        return False


def same(want, got):
    return len(want) == len(got) and all(w == g or line_re(w).match(g) for w, g in zip(want, got))


def diff(label, want, got):
    d = list(difflib.unified_diff(want, got, f"{label} expected", f"{label} actual", n=1, lineterm=""))
    return ["    " + l for l in d[:40]] + (["    …"] if len(d) > 40 else [])


def run_case(prefix, case):
    """(ok, report lines, actual) for one case; actual = {exit, stdout, stderr, files} as expected-format values."""
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="aumfx-", dir=SHORT_TMP))
    try:
        env = base_env(tmp)
        for k, v in (case.get("env") or {}).items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = subst(v, tmp)
        setup(case, tmp, env)
        argv = prefix + [subst(a, tmp) for a in case["argv"]]
        try:
            p = subprocess.run(argv, cwd=os.path.join(tmp, "work"), env=env, input=case.get("stdin", "").encode("utf-8"),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return False, [f"    timeout after {TIMEOUT} s"], None
        except OSError as e:
            return False, [f"    cannot run {argv[0]}: {e}"], None
        out = normalise(p.stdout.decode("utf-8", "replace"), tmp)
        err = normalise(p.stderr.decode("utf-8", "replace"), tmp)
        actual = {"exit": p.returncode, "stdout": lines_of(out), "stderr": lines_of(err), "files": {}}
        for rel in case.get("files") or {}:
            try:
                with open(os.path.join(tmp, rel), encoding="utf-8", newline="") as f:
                    actual["files"][rel] = lines_of(normalise(f.read(), tmp))
            except OSError:
                actual["files"][rel] = None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    report = []
    if p.returncode != case.get("exit", 0):
        report.append(f"    exit: expected {case.get('exit', 0)}, actual {p.returncode}")
    check = same_json if case.get("compare") == "json" else same
    if case.get("compare") not in (None, "lines", "json"):
        report.append(f"    compare must be lines or json, not {case['compare']!r}")
    elif not check(case.get("stdout", []), actual["stdout"]):
        report += diff("stdout", case.get("stdout", []), actual["stdout"])
    if not IGNORE_STDERR and not same(case.get("stderr", []), actual["stderr"]):  # absent: must be empty
        report += diff("stderr", case.get("stderr", []), actual["stderr"])
    for rel, want in (case.get("files") or {}).items():
        got = actual["files"][rel]
        if want is None and got is not None:
            report.append(f"    file {rel}: expected absent, it exists")
        elif want is not None and got is None:
            report.append(f"    file {rel}: missing")
        elif want is not None and not same(want, got):
            report += diff(f"file {rel}", want, got)
    return not report, report, actual


def update(case, actual):
    """Take ACTUAL as the new expectation; lines that still match their wildcard pattern are kept as written."""
    def keep(want, got):
        return want if want is not None and same(want, got) else got
    case["exit"] = actual["exit"]
    if case.get("compare") == "json" and same_json(case.get("stdout", []), actual["stdout"]):
        pass
    else:
        case["stdout"] = keep(case.get("stdout"), actual["stdout"])
    if "stderr" in case:
        case["stderr"] = keep(case["stderr"], actual["stderr"])
    for rel in case.get("files") or {}:
        case["files"][rel] = keep(case["files"][rel], actual["files"][rel])


def main(argv):
    ap = argparse.ArgumentParser(prog="run_fixtures.py", description=__doc__.split("\n")[0])
    ap.add_argument("--tool", choices=TOOLS, help="one tool (needed with --impl); default all three")
    ap.add_argument("--impl", help='command prefix, e.g. "rs/target/release/am" (default: the Python reference, python3 -I -B aum/<tool>.py)')
    ap.add_argument("--case", default="*", help="glob over case names (default *)")
    ap.add_argument("--skip-tag", action="append", default=[], help="leave out cases with this tag (repeatable)")
    ap.add_argument("--ignore-stderr", action="store_true", help="don't compare stderr (default: as expected, absent = empty)")
    ap.add_argument("--update", action="store_true", help="rewrite expectations from this run (Python reference only)")
    a = ap.parse_args(argv)
    global IGNORE_STDERR
    IGNORE_STDERR = a.ignore_stderr
    if a.impl and not a.tool:
        ap.error("--impl needs --tool")
    if a.update and a.impl:
        ap.error("--update records the Python reference only (no --impl)")
    prefix = None
    if a.impl:  # tokens that name an existing file relative to the caller's cwd become absolute (cases run elsewhere)
        prefix = [os.path.abspath(t) if os.sep in t and os.path.exists(t) else t for t in shlex.split(a.impl)]
    total, failed, counts, dirty = 0, [], {}, {}
    for tool in ([a.tool] if a.tool else TOOLS):
        pre = prefix or REFERENCE[tool]
        for path, doc, case in load(tool):
            if not fnmatch.fnmatchcase(case["name"], a.case) or set(case.get("tags", [])) & set(a.skip_tag):
                continue
            total += 1
            counts[tool] = counts.get(tool, 0) + 1
            ok, report, actual = run_case(pre, case)
            label = f"{tool}/{case['name']}"
            if a.update and actual is not None and not ok:
                update(case, actual)
                dirty[path] = doc
                print(f"upd  {label}")
                continue
            print(f"{'ok  ' if ok else 'FAIL'} {label}")
            for l in report:
                print(l)
            if not ok:
                failed.append(label)
    for path, doc in dirty.items():
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    per = " · ".join(f"{t} {n}" for t, n in counts.items())
    if not total:
        print(f"FAIL · fixtures · no case matches {a.case!r}")
        return 1
    if failed:
        print(f"FAIL · fixtures · {len(failed)}/{total} failed ({per})")
        return 1
    print(f"OK · fixtures · {total}/{total} pass ({per})" + (f" · {len(dirty)} file(s) updated" if dirty else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
