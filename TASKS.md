# Tasks

AUM's own development tasks. One heading per task: `# <id> [state] title`.
Kept at the repo root, outside `aum/`, so it doesn't ship in the release zip.

# 1 [open] `LS`/`ls` list `aum-data/`, not the current directory
Found 2026-12-25, run from a clone of this repo (spec 1.0.0). `LS`, `ls` and `LS .` all print the `aum-data/` files
(TASKS.md, dictionary.md, …). `ls aum` fails with "ls: cannot access 'aum'" although `./aum` exists, so paths seem to
resolve against the data root instead of the cwd. Expected: list the cwd, and take paths relative to it.

# 2 [open] Uppercase words with an argument fall through to the agent
`CAT README.md`, `HEAD README.md`, `TAIL README.md`, `FIND aum.py`, `GIT ST` and `CD aum` all end in
"FAIL · agent · none (set AUM_AGENT, or claude / codex on PATH)", while the lowercase forms work (`cat`, `head`,
`tail`, `find`, `git st`). Expected: case-insensitive, like `LS`/`ls` and `help`/`HELP`.

# 3 [open] `CAT README.md` resolves to SHOW and fails
"FAIL · SHOW / readme: no such spec". Uppercase CAT seems to map to SHOW (spec lookup) instead of the file. Related to #2.

# 4 [open] `CAT spec` fails: notes/spec.txt missing
"FAIL · SHOW / notes/spec.txt missing (render loop)". The spec is at `aum-data/spec.md`; SHOW looks in the wrong place.

# 5 [open] `pwd`, `DU`, `ST` not found
`pwd`/`PWD`, `DU` and `ST` give "not found", although lowercase `du` and `git st` work. Decide: add `pwd`, make `DU`
case-insensitive (#2), and either define `st` → `git st` or leave it out.

# 6 [open] `HEAD:arg` one-word form from `help` doesn't work
`help` says "HEAD:arg = one word", but `HEAD:README.md` gives "HEAD: not found". Either implement it or fix the help line.

# 7 [note] Works as expected (2026-12-25)
`cat`, `head` (suggests `head README.md +11`), `tail`, `find` (suggests `cat` on the hit), `du` (sorted, suggests next
dir), `DF`, `git st` / `git status`, `MORE`, `help`, `summary`, `def`.

# 8 [open] `TOP` means two different things depending on the last output
Found 2026-12-25. Right after `summary` (whose output has a `TOP no open TOP PRIO task` line), `TOP` bound to that
label: "OK · TOP · last output: PRIO none". Later, with no such line in the last output, both `TOP` and `top` gave
load and memory ("OK · TOP / 0.02 0.07 0.04 / Mem: 16002 total · 974 used · …", from `chatsh.py`). So the same word
switches between the TOP PRIO task and Unix `top` with no visible cue, and uppercase vs lowercase makes no difference.
`help` lists "TOP  top per page: show one, the rest via MORE", which matches neither. Expected: `TOP` always shows the
TOP PRIO task (as in `summary`), lowercase `top` stays load and memory (man-page tier), and `help` says so.
