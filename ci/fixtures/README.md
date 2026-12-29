# Shared fixtures for `am`, `aum` and `aumsh`

These fixtures don't depend on any language. Each one is a recorded run: a command line goes in, and the
exit code and output that come back are compared to what was recorded. The Python code in `aum/` is the
**reference**: the fixtures record what it does. Any other implementation (the planned Rust binaries, TASKS #93)
passes when it gives the same results. You don't need to read the Python to use them. This file is the spec of
the format.

```
python3 -I ci/run_fixtures.py                                   # all tools against the Python reference
python3 -I ci/run_fixtures.py --tool am --impl "rs/target/release/am"
python3 -I ci/run_fixtures.py --tool am --impl "rs/target/release/am" --case 'expand.*' --skip-tag repl
```

The output has one `ok   tool/case` or `FAIL tool/case` line per case. A failing case also gets a short
unified diff. The last line is a summary: `OK · fixtures · N/N pass (am … · aum … · aumsh …)`. Exit codes:
0 all passed · 1 a case failed · 2 usage error. `ci/smoke.sh` runs it against the reference.

## Layout

```
ci/fixtures/
  README.md              this file
  data/                  the invented data root (AUM_ROOT): spec.md, grammar.md, words.md, dictionary.md
  homes/<name>/          optional trees laid over a case's directory (see "The case directory")
    board/               home/.config/aum/TASKS.md: an invented board
    private-words/       home/.config/aum/words.md: two private words
    repo/                work/notes.txt: one file for the git cases
  am/*.json              cases for am        (the first Rust target: covered completely)
  aum/*.json             cases for aum       (core words)
  aumsh/*.json           cases for aumsh     (aumsh -n LINE only)
```

All the data is invented (ferns, ocarinas, BLINK, zephyr). None of it comes from anyone's real board or
vocabulary. The shipped `aum/aum-data/` is not used either, so editing it never breaks a fixture.

## A case

Each `<tool>/<group>.json` file holds `{"tool": "...", "note": "...", "cases": [ ... ]}`. A case is an object:

| field     | required | meaning |
|-----------|----------|---------|
| `name`    | yes      | unique within the tool; `--case` globs over it (`expand.*`, `tasks.*`) |
| `argv`    | yes      | arguments added after the implementation's command prefix, passed as separate arguments with no shell in between |
| `stdin`   | no       | text sent to stdin, then stdin is closed. Default: empty (immediate EOF) |
| `env`     | no       | overrides on top of the base environment (below); a `null` value removes the variable |
| `home`    | no       | a tree from `homes/<name>/` copied over the case directory before the run |
| `git`     | no       | `"init"`: `git init` in `work/`, branch `main`. `"commit"`: also commits everything in `work/` |
| `exit`    | yes      | expected exit code |
| `stdout`  | yes      | expected stdout as a list of lines (see "Comparison") |
| `compare` | no       | `"lines"` (default) or `"json"` |
| `stderr`  | no       | expected stderr lines. **Absent = stderr must be empty** |
| `files`   | no       | `{"<path relative to the case dir>": [lines] or null}`: file contents after the run (null = must not exist) |
| `tags`    | no       | labels for `--skip-tag` (see "Tags") |
| `note`    | no       | a human comment; the runner ignores it |

Placeholders in `argv`, `env` values and expected output: `{TMP}` is the case directory, `{HOME}` = `{TMP}/home`,
`{WORK}` = `{TMP}/work`, `{DATA}` = `{TMP}/data`.

## The case directory

Every case runs in a fresh, empty directory `{TMP}` (short, under `/tmp` on POSIX). The directory is set up
in this order:

1. `ci/fixtures/data/` is copied to `{TMP}/data/`.
2. `{TMP}/home/`, `{TMP}/work/` and `{TMP}/state/` are created.
3. If the case has `home`, `homes/<name>/` is copied over `{TMP}/` (so `homes/board/home/.config/aum/TASKS.md`
   lands at `{TMP}/home/.config/aum/TASKS.md`).
4. If the case has `git`, the runner sets up the repository in `{TMP}/work/` with a fixed author and date.

The implementation runs with the working directory `{TMP}/work`. Afterwards the whole directory is deleted. A case
never sees another case's files: there is no state between cases. That includes the MORE page file and the
stored suggestion, so a two-step flow such as `summary` then `MORE` is not covered.

### Base environment

The runner does not pass the caller's environment through. A case gets exactly these variables, plus `PATH`
(and `SYSTEMROOT` on Windows):

| variable | value | what reads it |
|----------|-------|---------------|
| `HOME` | `{TMP}/home` | `~`; output paths under it are shown as `~/…` |
| `AUM_HOME` | `{TMP}/home/.config/aum` | the private home: words.md, TASKS.md, grammar.md, dictionary.md |
| `AUM_ROOT` | `{TMP}/data` | the data root (spec.md, grammar.md, words.md, dictionary.md) |
| `CHATSH_HISTORY` | `{TMP}/state/chatsh_history` | the history log; `.more`, `.next`, `.frame` files sit next to it |
| `AUM_HISTFILE`, `AM_HISTFILE` | `{TMP}/state/…` | readline history (REPLs) |
| `AUM_AGENT` | `false` | the agent CLI. Lines meant for the agent never reach a model (see agent gate) |
| `LANG`, `LC_ALL` | `C.UTF-8` | |
| `TZ` | `UTC` | |
| `TERM` | `dumb` | |
| `NO_COLOR` | `1` | |
| `GIT_CEILING_DIRECTORIES` | `{TMP}` | git never finds a repository above the case directory |
| `GIT_CONFIG_GLOBAL` | `/dev/null` | the caller's git config can't change the output |
| `GIT_CONFIG_NOSYSTEM` | `1` | |

`COLUMNS`, `LINES`, `CHATSH_PAGE`, `AUM_TASKS`, `AUM_WS` and the rest are unset unless a case sets them.
stdin and stdout are pipes, never a terminal.

## Comparison

- The runner decodes stdout and stderr as UTF-8, turns `\r\n` into `\n`, and replaces the case directory's
  path (as given and with symlinks resolved, e.g. macOS `/private/tmp`) with `{TMP}`.
- The decoded text is split into lines. `"a\nb\n"` becomes `["a", "b"]` and empty output becomes `[]`. If the
  output doesn't end with a newline, a last line `{no newline}` is added, so a missing final newline counts as
  a difference. Python's `print` always ends with `\n`, so every recorded output does too.
- `compare: lines` (the default): the line counts must match and every line must match exactly, except for
  these wildcards in expected lines:
  - `{HH:MM}` two digits, a colon, two digits (the clock in the HUD)
  - `{DATE}` `YYYY-MM-DD`
  - `{...}` any text within one line (used sparingly)
- `compare: json` (only for `aum --json`): both sides must parse as one JSON value and be equal. Key order,
  spacing and `·`-style escaping don't matter.
- The exit code must match exactly.

## Tags

| tag | what it marks | skip it when |
|-----|---------------|--------------|
| `repl` | `am` with no arguments: the REPL reading a non-terminal stdin | your binary has no REPL yet |
| `aum` | an am REPL case whose expanded line runs in the aum shell | your am can't run aum words yet |
| `git` | needs `git` on PATH; output is git's own | no git |
| `path` | aumsh passes a lowercase word through when `which(word)` finds it (ls, rm, git, find) | PATH differs |
| `difflib` | a did-you-mean / guess picked by Python's `difflib.get_close_matches` | until you port SequenceMatcher's ratio |
| `helptext` | `--help`, `-h` or usage output that is the reference's docstring, verbatim | you choose different help text (say so) |
| `introspection` | `am validate`, which checks the primitive table against the reference's own source files | |
| `agent-gate` | the refusal paths of the agent gate (nothing is ever sent) | |

## What the fixtures cover

- **am** (`am/*.json`, the first Rust target): every primitive in both its monadic and dyadic form (an
  argument either attached, `;?foo`, or spaced, `;? foo`). Also: missing-argument and unwanted-argument errors
  with their positions, composition (`;*n` → `TOP NEXT`), the `/` fold adverb and its errors, the reserved `\`,
  quoted arguments and escapes, ` //` comments, the `;;` escape, whitespace (tab, NBSP), non-ASCII arguments,
  and the subcommands `expand`, `prims`, `cheat`, `help`, `test`, `validate`, unknown subcommands, and the REPL
  on piped stdin.
- **aum** (`aum/*.json`): `version`/`VERSION`, `-h`/`--help`, `HELP` and `HELP WORD`, `summary` (with
  `--all`, a board, a private home, no data), `HUD`, `SKILL`, `def WORD` over every tier (public, proposal,
  loanword, dictionary, core, private, other case, string atoms, `def:WORD`), defining a private word
  (`WORD -> meaning`, with the file it writes), `tasks`/`TASKS`/`--raw`/`#N`/`show #N`/`TASKS #N`, missing
  tickets, `--watch` without a terminal, `$AUM_TASKS`, `CHATSH_PAGE`/`COLUMNS`/`LINES`, `TOP`/`NEXT` with and
  without a board, ticket references (`ABC-123`), `status` in a temporary git repository (untracked, clean,
  arguments, outside a repository), dense lines (`;s`, `;*n`, `;>/`, `;;literal`), `aum am …`, unknown words
  (chat-shell "not found"), typos (did you mean), the agent gate's refusals, marks, `)))`, `C`, registers,
  and `--json` with its `{code, text, suggestion, project}` shape (exit code always 0).
- **aumsh** (`aumsh/*.json`): only `aumsh -n LINE`, the AUM line → bash translation (nothing runs), and its
  usage errors. The default runner prefix for aumsh is `python3 -I -B aum/aum.py --sh`, because `aum --sh` and
  the `aumsh` launcher are the same program.

## Out of scope

These depend on things outside the program, can't be reproduced the same way everywhere, or still need a
design decision:

- The **agent turn** itself: sentences sent to `claude -p` / `codex exec`, `//` asides, `DERIVE?`, `ADOPT`,
  `RESTART`, `PR`, `SPEC PR`, `.` on a reviewed DIFF. Only the refusal paths are fixed (`agent-gate`).
- **Interactive terminals**: the aum REPL, the aumsh REPL, readline, completion, ghost suggestions, the HUD's
  redisplay, `tasks --watch` redrawing in a terminal.
- **`aum ui` / the Workbench** (an HTTP server and a browser), the phone app, `forest --svg` (SVG layout),
  `test stress` (OCR/transliteration tooling), `EL` (Emacs), `pr WORD` (GitHub and a git worktree),
  workspaces (`--ws`, `--project`, `cd`; see `ci/test_workspaces.py`).
- **Man-page lookups**: `def` also reads `man -f WORD` for words of 2–4 letters. The fixture words are 1
  letter or 5+ letters on purpose, so no case depends on the host's man pages.
- **State across invocations**: `MORE` after a paged output, `aum .` running the stored suggestion,
  label binding from the last output.

The existing `ci/test_*.py` files keep testing the Python internals and these flows.

## For an implementer (Rust or other)

- **Encoding**: all output is UTF-8. Characters you'll see: `·` U+00B7 (the separator, always with a space on
  each side), `→` U+2192, `…` U+2026, `—` U+2014, `⏎` U+23CE, `–` U+2013, `‘’`. Every line ends with `\n`,
  including the last.
- **Positions in am errors** (`FAIL at position N`) count **code points**, not bytes, from the start of the
  line after leading whitespace and the one `;` are removed (`;?é/` → position 2). In Rust, use
  `chars().enumerate()`, not `char_indices()`.
- **Whitespace in am** is Python's `str.isspace()`: Unicode White_Space plus U+001C–U+001F. NBSP (U+00A0)
  counts as a space (case `expand.s_nbsp_gt`). Rust's `char::is_whitespace` matches except for U+001C–U+001F.
- **"Letter" in am** is `str.isalpha()`. Every primitive is ASCII, so this only decides how a primitive
  character is treated. Treat ASCII letters as letters.
- **argv joining**: `am expand ;l src` and `am expand ";l src"` are the same line, and so are
  `aumsh -n git st` and `aumsh -n "git st"`. Arguments are joined with single spaces.
- **am exit codes**: 0 OK, 2 FAIL (am has no 1). The am REPL exits 0.
- **aum exit codes**: 0 OK · 1 PARTIAL · 2 FAIL, and `)))`/`C` (EXIT) exit 0. `--json` always exits 0, with
  the code in the JSON. aumsh `-n`: 0 translated · 1 not translatable · 2 usage.
- **Terminal size off a terminal**: status, summary and HUD lines are cut at 76 code points. The tasks view
  uses `COLUMNS` as its width (default 76). Its height is `LINES` − 3 (at least 5) when `LINES` is set; otherwise
  it's the page height (TOP PER PAGE) `CHATSH_PAGE`, default 8. A cut line ends in `…` and is exactly the width
  long.
- **Width is counted in code points** (`len()` in Python), not in display columns. The reference doesn't
  account for wide characters, and the fixtures expect the same.
- **Paging writes a file**: an output with `… (+N lines · MORE)` also writes the held-back lines to
  `$CHATSH_HISTORY.more`. One-shot commands append a log line to `$CHATSH_HISTORY`. The fixtures check neither,
  but the next `MORE` depends on the `.more` file.
- **The am REPL quirk**: off a terminal, `am` with no arguments still prints one HUD line
  (`{HH:MM} · reg – · …`) before the first prompt. The reference does this, so the fixtures record it.
- **Lenient am parsing**, as recorded: an unterminated quote runs to the end of the line (`;g "abc` →
  `RG abc`). A quote inside an attached argument is literal (`;g"q"` → `RG "q"`). A `/` inside an unquoted
  argument is the fold adverb (`;g a/b` fails, `;g "a/b"` works).
- **Environment variables the reference reads**: `AUM_ROOT`/`CHATSH_ROOT` (data root), `AUM_HOME` (else
  `$XDG_CONFIG_HOME/aum`, `%APPDATA%\aum`, `~/.config/aum`), `AUM_TASKS`, `AUM_LOCAL`, `AUM_ALIASES`,
  `CHATSH_HISTORY`, `CHATSH_PAGE`, `COLUMNS`, `LINES`, `AUM_HISTFILE`, `AM_HISTFILE`, `AUM_AGENT`,
  `AUM_AGENT_YES`, `AUM_AGENT_TIMEOUT`, `AUM_WS`, `AUM_PROJECT`, `NO_COLOR`, `TERM`.
- **Version**: `aum version` prints `OK · version · ` followed by the contents of `aum/VERSION`
  (`aum skill 1.5.0`). A port should print the same text for the same release.

## Changing behaviour

The Python reference is the source of truth. To change behaviour, change the Python first. Then re-record and
review the diff like code:

```
python3 -I ci/run_fixtures.py --tool am --update     # rewrites the failing cases' exit/stdout from the reference
git diff ci/fixtures/
```

`--update` keeps expected lines that still match their wildcards. It only records the Python reference.
To add a case, add an object with `name` and `argv` (and `exit: 0`, `stdout: []`), run `--update`, then read
what it recorded before committing.
