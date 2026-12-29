#!/usr/bin/env python3
"""aumsh: AUM line -> one visible bash line -> Enter runs it.

  aumsh                 REPL: each line prints '→ <bash>'; Enter or '.' runs it, 'd' drops it, q quits
  aumsh -n LINE         translate only: print '→ <bash>' (or the FAIL line) and exit
  aum --sh              the same REPL

Translation, first hit wins, deterministic (no model anywhere in this path):
  aliases (the aum_alias table) -> the Unix words (git st, find NAME, du [DIR])
  -> a lowercase word on PATH or a bash builtin: passed through as typed -> chat-shell words (LS, RG, TOP, s, ...)
  -> aum words without a bash form: FAIL, use aum -> unknown: 'command not found' + one guess (never silent).
Gated lines (rm, kill, mv, cp, git commit) never run on Enter: type 'confirm <bash>' exactly.
Exit codes of -n: 0 translated · 1 not translatable · 2 usage.
"""
import difflib, os, shlex, shutil, subprocess, sys

import aum_alias, aum_unix, chatsh

ROOT = os.path.realpath(os.environ.get("AUM_ROOT") or os.environ.get("CHATSH_ROOT") or os.getcwd())
BUILTINS = ("cd", "echo", "export", "pwd", "printf", "test", "true", "false", "type", "unset", "source", ".", "set")
# chat-shell commands (canonical heads, chatsh.parse) -> bash; args are appended, shell-quoted
CHATSH_BASH = {"LS": "ls -p {args}", "RG": "rg -n -i {args} .", "TOP": "uptime; free -m 2>/dev/null || vm_stat | head -6", "TIME": "date",
               "STATUS": "git status --short --branch", "TAG": "git tag -l", "DF": "df -h; du -sh", "WC": "wc -lw {args}",
               "SHOW": "cat {args}", "HISTORY": "tail -n {n} " + shlex.quote(chatsh.HIST)}
AUM_ONLY = ("def", "DEF", "summary", "SUMMARY", "HUD", "hud", "SKILL", "skill", "MORE", "HELP", "NEXT", "DIFF", "SPEC",
            "LOG", "DAY", "PS", "EL", "UNDO", "TASKS", "pr", "DERIVE?", "ADOPT", "RESTART", "C", ")))")


def vocabulary():
    return sorted(set(CHATSH_BASH) | {k.lower() for k in CHATSH_BASH} | set(chatsh.ALIASES) | set(chatsh.KEYMAP)
                  | set(aum_alias.table(ROOT)) | {"git", "find", "du", "cd", "d", "q", "confirm"})


def guess(word):
    m = difflib.get_close_matches(word, vocabulary(), n=1, cutoff=0.0)
    return m[0] if m else "HELP"


def translate(line, cwd=None, which=shutil.which):
    """{'bash': str, 'gated': bool} or {'fail': str}. Pure: nothing runs."""
    cwd = cwd or os.getcwd()
    s = aum_alias.expand(line.strip(), aum_alias.table(ROOT)) if line.strip() else ""
    t = s.split()
    if not t:
        return {"fail": "FAIL · aumsh · empty line"}
    if t[0] == "/t":
        return {"fail": f"FAIL · {line.strip()} · agent directive (aum), no bash form"}
    w = t[0]
    if w == "git" and t[1:2] == ["st"]:
        b = "git status --short --branch" + "".join(" " + shlex.quote(a) for a in t[2:])
    elif w == "find" and len(t) == 2:
        b = "find . -name .git -prune -o -name " + shlex.quote(t[1]) + " -print"
    elif w == "du" and len(t) <= 2:
        b = "du -sk " + shlex.quote(t[1] if len(t) == 2 else ".") + "/*/ | sort -rn | head -5"
    elif w in AUM_ONLY:
        return {"fail": f"FAIL · {w} · aum word, no bash form (run it in aum)"}
    elif w in BUILTINS or (w == w.lower() and which(w)):
        b = s  # bash already: passed through as typed
    else:
        kl, p = chatsh.key_lookup(s), chatsh.parse(s)
        head, args = (kl[1], kl[2]) if kl else (p[0], p[1])
        tpl = CHATSH_BASH.get(head)
        if tpl is None:
            return {"fail": f"FAIL · aumsh: {w}: command not found · guess: {guess(w)}"}
        n = args[0] if args and args[0].isdigit() else "20"
        b = tpl.format(args=" ".join(shlex.quote(a) for a in args), n=n).replace("  ", " ").strip()
    return {"bash": b, "gated": bool(aum_unix.gated(b))}


def show(r):
    if "fail" in r:
        return r["fail"]
    return "→ " + r["bash"] + (f"   [gated: type: confirm {r['bash']}]" if r["gated"] else "")


def repl(inp=sys.stdin, out=sys.stdout):
    pending, cwd = None, os.getcwd()
    tty = inp.isatty()
    while True:
        if tty:
            out.write("aumsh> "); out.flush()
        line = inp.readline()
        if not line:
            return 0
        s = line.strip()
        if s in ("q", "Q", ")))"):
            out.write("OK · bye\n"); return 0
        if s == "d":
            out.write(f"- {pending['bash']}\n" if pending else "PARTIAL · d · nothing pending\n"); pending = None; continue
        confirm = s.startswith(aum_unix.CONFIRM + " ")
        if s in ("", ".") or confirm:
            if not pending:
                out.write("PARTIAL · aumsh · nothing pending\n"); continue
            if pending["gated"] and not (confirm and s[len(aum_unix.CONFIRM) + 1:].strip() == pending["bash"]):
                out.write(f"FAIL · gated · type: confirm {pending['bash']}\n"); continue
            b, pending = pending["bash"], None
            if b.split()[0] == "cd" and len(b.split()) <= 2:  # cd changes this shell, not a child
                d = os.path.expanduser(b.split()[1] if len(b.split()) == 2 else "~")
                try:
                    os.chdir(os.path.join(cwd, d)); cwd = os.getcwd(); out.write(f"OK · cd {cwd}\n")
                except OSError as e:
                    out.write(f"FAIL · cd · {e.strerror}\n")
                continue
            r = subprocess.run(["bash", "-c", b], cwd=cwd, capture_output=True, text=True)
            body = (r.stdout + r.stderr).rstrip("\n")
            out.write(("OK" if r.returncode == 0 else f"FAIL {r.returncode}") + f" · {b}\n" + (body + "\n" if body else ""))
            continue
        r = translate(s, cwd)
        pending = None if "fail" in r else r
        out.write(show(r) + "\n")


def main(argv):
    if argv[:1] == ["-n"]:
        if len(argv) < 2:
            print("usage: aumsh -n LINE"); return 2
        r = translate(" ".join(argv[1:]))
        print(show(r)); return 1 if "fail" in r else 0
    if argv:
        print(__doc__.strip()); return 2
    return repl()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
