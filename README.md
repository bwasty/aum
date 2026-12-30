# AUM

**Talk to your coding agent the way you'd use a shell: a few keystrokes, and it does what you mean.**

Website: **[bwasty.github.io/aum](https://bwasty.github.io/aum/)** · [phone app demo](https://bwasty.github.io/aum/app/)

```
you:    t
agent:  TOP · 3 open · next: fix flaky upload test
you:    n
agent:  OK · upload test: retry on 503, 12/12 green · ⏎ pr
you:    .
agent:  OK · draft PR #41
you:    push it to main
agent:  Public: please confirm in words.
```

Three keystrokes and one sentence: check the list, take the next item, approve the result. The one step that matters, a push to a shared branch, still needs you to say it.

Ideas go on the board first, and move on when you say so:

```
you:    spec: dark mode toggle in settings
agent:  OK · FER #12 on the board · 3 SP
you:    ->groom
agent:  1/3 · Persist the choice per user or per device?
you:    1 per user
        …
agent:  OK · #12 Ready for Dev · spec + 3 tickets · 5 SP
you:    ->impl // expecting: pr link
agent:  OK · #12 on a branch · tests 18/18 · draft PR #42
you:    ->show // expecting: screenshot
agent:  SHOW · [screenshot] · the toggle switches the theme
```

`spec:` only writes the ticket. `->groom` asks you one question at a time until the spec and tickets are clear; `->impl` and `->show` carry it on, and `// expecting:` says what you want to see at the end. Every stage works both ways: `->groom` takes the current item, `groom: #12` names one. Chained on one line, `spec: dark mode toggle ->groom ->impl ->show` goes from idea to demo in a single prompt (grooming still asks its questions). Merging is yours.

### Works with your issue tracker

Tasks in Jira, Linear or GitHub Issues instead of a TASKS.md? Nothing to set up. A ticket id (`ABC-123`, `ABC-123 ->groom`,
`groom: ABC-123`) and `TOP` / `NEXT` without a TASKS.md come back as PARTIAL with a hint, and your agent asks the tracker
through the tool it already has. aum itself never talks to the tracker and holds no token; writes to a ticket
(create, transition, comment, assign) are visible to your colleagues, so the agent asks you in words first.

### Your task list at a glance

```
$ aum tasks                  # every open ticket in TASKS.md, most urgent first
OK · TASKS · 6 NOT DONE · DOING 1 · TOP 1 · NEXT 1 · WAITING 1 · NEW 1 · LATER 1
DOING   #12   Dark mode toggle in settings
TOP     #14   TOP PRIO Flaky upload test
NEXT    #15   Export as CSV
WAITING #13   Rate-limit the upload
NEW     #17   Onboarding tour
LATER   #11   Offline mode
$ aum '#13'                  # one ticket, verbatim (also: show #13)
```

The tier comes from the words in a ticket's state (`# 13 [waiting: review, next after the release] …`, or a
`State:` line under a `### #13` heading); the earliest one wins, so that ticket is WAITING, not NEXT. The keyword
list is in [words.md](aum/aum-data/words.md). `aum tasks --watch` keeps the list on screen and redraws it every 10 s
until Ctrl-C (no `watch` needed, macOS has none); `aum tasks --raw` prints the whole file. In an AI chat, `TASKS` is the same word.

## Why AUM

- **Idea to demo.** `spec:` puts a feature request on the board; `->groom` interviews you until it's clear; `->impl` and `->show` take it to a PR and to something you can look at (a dev server, a screenshot, an opened PDF). One prompt or three, your choice.
- **Short.** `.` approves, `n` takes the next task, `^` picks the item above, `d` undoes the last one, `MORE` pages. Works from a phone keyboard as well as from a terminal.
- **Your words, your meanings.** `SHIP -> merge, then deploy` defines a word. When the agent meets a word you haven't defined, it writes down its reading as a proposal and says so in one line. A proposal only becomes a rule when you accept it. The vocabulary grows out of how you already talk.
- **Safe by construction.** Marks never replace words: anything public or irreversible needs a confirmation in words, every time. A few core words (`.` `..` `...` `d` `q` `//`) mean the same for everyone and can't be redefined.
- **Built on what engineers already know.** Lowercase runs the real tool (`top`, `status`, `cat`); UPPERCASE asks the agent to play it. Short Linux and git words resolve through their man pages. `d` is Factor's `drop`. The syntax is EBNF; the rules are Lisp.
- **Plain files.** Every definition is a line of Markdown you can read, diff and share by pull request. No hidden memory.
- **Portable.** One folder: a skill for Claude Code and Codex, and a command-line tool. Python 3.9+, nothing else.

## The name

**AU** is *ASCII Ursprache*. *Ursprache* is German for "original language": 19th-century linguists such as August Schleicher used it for the reconstructed root of the Indo-European languages, today called Proto-Indo-European. AUM borrows the idea, not the claim: a small root language, written in plain ASCII, from which your own words grow.

**AU/M** reads like `PL/pgSQL` or APL's fold. In APL, `+/` reduces a list to one value; `AU/M` is the language reduced to **M**, the register that answers with silence: record, don't reply. That is also why `\` (APL's scan) is reserved in `am`, AUM's dense mode, and `/` is its fold.

**AUM** together is the Sanskrit syllable *Om* (A-U-M), whose last sound fades into silence: the same shape as the language, from short words down to nothing to say.

## Install

macOS / Linux, for Claude Code:

```sh
mkdir -p ~/.claude/skills
curl -fsSL -o /tmp/aum-skill.zip https://github.com/bwasty/aum/releases/latest/download/aum-skill.zip
unzip -q /tmp/aum-skill.zip -d ~/.claude/skills
```

For Codex, use `~/.codex/skills` instead. On Windows, download
[aum-skill.zip](https://github.com/bwasty/aum/releases/latest/download/aum-skill.zip) and extract the `aum` folder into
`$HOME\.claude\skills` or `$HOME\.codex\skills`.

Then start a new chat and type `aum`.

To use it in the terminal as well, link the launcher into a folder on your `PATH`, for example:

```sh
mkdir -p ~/.local/bin
ln -s ~/.claude/skills/aum/aum ~/.local/bin/aum
ln -s ~/.claude/skills/aum/aumsh ~/.local/bin/aumsh   # the shell, optional
```

### From crates.io

Native Rust binaries (requires [Rust](https://www.rust-lang.org)): the CLI and harness `aum`, the shell `aumsh`, the dense mode `am`, and `aum serve` for the phone app.

```sh
cargo install aum aumsh aum-am
```

### From source (latest main)

```sh
cargo install --locked --git https://github.com/bwasty/aum.git aum aumsh aum-am                # latest main
cargo install --locked --git https://github.com/bwasty/aum.git --tag v1.5.1 aum aumsh aum-am   # a tagged release
```

Maintainers: the crates embed copies of `aum/aum-data/`, `app/` and the aumsh help; after editing those, run `python3 -I ci/sync_rust_assets.py --write` (CI checks it). Release: bump `VERSION` on main (a PR), then push the tag (`git tag -a vX.Y.Z -m vX.Y.Z && git push origin vX.Y.Z`). The release workflow checks that the versions agree, builds the skill zip and GitHub release, and publishes the crates when the repo secret `CARGO_REGISTRY_TOKEN` is set (else by hand: `cd rs && cargo publish --workspace`).

Update later with `aum upgrade`: it follows how you installed (crates.io → the latest release, `--git` → the latest commit of that branch, a local checkout → that checkout). Override with `--main`, `--tag v1.5.1` or `--path ~/code/bwasty/aum`.

If you also linked the Python launcher (`~/.local/bin/aum` from the skill install), remove or rename it: it comes first on PATH and shadows the Rust `aum`.

On macOS, `aum ui` and `aum desktop` both open AUM Desktop. Build it from [desk/](desk/README.md) and put the `aum-desktop` binary next to `aum` or on PATH.

The Cargo package `aum-am` installs the binary `am`; the other two packages and
binaries are both named `aum` and `aumsh`. Install latest main globally.
Test an unmerged branch in an isolated root instead of replacing that install:

```sh
cargo install --root /tmp/aum-rs-test --git https://github.com/bwasty/aum.git --branch rust-m3 aum aumsh aum-am
/tmp/aum-rs-test/bin/am expand ';*n'
/tmp/aum-rs-test/bin/am
/tmp/aum-rs-test/bin/aumsh
```

M3 implements all shared fixtures, the dense parser, native REPLs, terminal
completion and history recall (macOS/Linux), native task and workspace views,
read-oriented chat-shell/Unix commands, Factor stack/undo, aliases, a
derivation forest, and the explicitly gated agent CLI. Rust never falls back
to Python. The Python skill remains the behavioral reference.

The terminal editor uses system `stty` when standard input and output are
TTYs, restoring terminal settings after each line. On systems without
`stty`, it falls back to standard line input (not Python).

This is still a partial behavioral port beyond the shared fixtures. In
particular, the Workbench server, vocabulary proposal/accept/share workflow,
spec-patch approval and derivation adoption workflows, Emacs evaluator,
full workspace edge-case parity and several Unix command refinements remain
to be ported. Commands involving external actions require explicit user
approval and are not silently delegated to another implementation.

### Terminal harness

Bare `aum` opens the harness in your project and uses the installed Codex CLI.
To use [Grok Build](https://docs.grok.com/build/overview), install its CLI and
sign in with `grok login`, then run `aum --agent grok`. On macOS, `aum ui`
offers both backends in the Agent pane. AUM launches Grok with
`grok --no-auto-update agent stdio` over the Agent Client Protocol (ACP).

Backends: `aum` (Codex, default), `aum --agent grok` (Grok Build), `aum --agent claw` (your OpenClaw Gateway via `openclaw acp`; `AUM_CLAW_SESSION=<key>` joins an existing session). `AUM_AGENT` sets the default. Gateway in Docker: `export AUM_CLAW_CWD=/home/node/.openclaw/workspace` (the Gateway checks the folder on its own host). CLIs outside PATH: `AUM_GROK_BIN`, `AUM_CLAW_BIN`.

Type to the agent; start a line with `;` to run an AUM command locally without a model (`;s`, `;n`, `;def x`). The selected CLI
streams replies and handles its own permissions. Enter `y` or `.` for a
one-time approval, or `n` to decline. Use Ctrl-C to interrupt, Ctrl-O to show or hide
tool output (F2 also works), Shift+↑/↓ or the mouse wheel to scroll (also `C-v` / `M-v`, PgUp/PgDn),
and `q` then Enter to quit. Resize the tasks pane by dragging its border, with `C-x {` / `C-x }`, or `;split 40`. Enter `clear` to clear the
conversation pane while keeping the agent session and transcript.

Session transcripts land in
`${XDG_STATE_HOME:-~/.local/state}/aum/sessions/`. Use `aum --repl` to launch the
line editor. `aumsh` remains the shell.

## Try it

```
$ aum status
OK · STATUS
## main
 M README.md

$ aum "SHIP -> merge, then deploy"
OK · define SHIP · private +1 · 1 shareable
⏎ pr SHIP

$ aum def SHIP
OK · def SHIP · 1 hit (private 1 · words.md 0 · grammar.md 0 · dictionary 0)

~/.config/aum/words.md:3 · private (yours; pr shares it) · resolve 2
**SHIP** merge, then deploy
```

`aum SKILL` shows the rules on one screen, `aum HELP` the commands.

### More layers

```
$ aum ui                    # the Workbench: a local web page (composer, diff, review), 127.0.0.1 only
$ aumsh                     # the shell: each AUM line becomes one visible bash line, Enter runs it
$ aumsh -n 'git st'
→ git status --short --branch
$ aum forest DWIM --brief   # every possible derivation of each word, no model
$ aum test stress           # your own fixtures in $AUM_STRESS_DIR
```

`aum --sh` is the same shell as `aumsh`. Gated lines (rm, kill, mv, cp, git commit) never run on Enter: type `confirm <line>`.

**Phone app.** The Workbench serves the app at `/app/`; the [web demo](https://bwasty.github.io/aum/app/) runs offline. For live mode on your phone, publish the Workbench in your tailnet on its own https port, so whatever already serves 443 stays untouched:

```sh
AUM_UI_ALLOW_HOST=<your-mac>.<tailnet>.ts.net:8443 aum ui
tailscale serve --bg --https=8443 8765
```

Then open `https://<your-mac>.<tailnet>.ts.net:8443/app/` on the phone (iPhone: Share → Add to Home Screen). `AUM_UI_ALLOW_HOST` admits exactly that host:port; the server itself still binds 127.0.0.1.

With the Rust build the host is `aum serve` (same contract, same port, same `AUM_UI_ALLOW_HOST`), and `aum ui` starts it in the background when it opens the window, so one command gives you the desktop window and the phone host:

```sh
AUM_UI_ALLOW_HOST=<your-mac>.<tailnet>.ts.net:8443 aum ui     # or: aum serve [--port N]
tailscale serve --bg --https=8443 8765
```

## Workspaces

Start aum with a context, several projects at once: your private repos, an agent's workspace, a work folder. One line
per workspace in `~/.config/aum/workspaces.md`:

```
- **code**: ~/code/*
- **work**: ~/work/api, ~/work/web · board: jira ABC
- **notes**: ~/notes
- **mixed**: ~/code/*, board=~/assistant/workspace   (NAME=PATH names one project; a folder with its own TASKS.md is one project)
```

`PATH/*` makes every git repo directly inside it a project; a plain PATH is one project (a folder with git repos in
it but none of its own counts as `PATH/*`). The optional `· board: jira KEY` says where the tasks live when a project
has no TASKS.md.

```
$ aum --ws code              # the REPL in a workspace; aum ui --ws code, or AUM_WS=code, does the same
aum> TOP                     # at ~: each project's top open task
OK · TOP · ~ · code · 3 projects
api · #12 rate-limit the upload
site · —
tools · #3 TOP PRIO release script
aum> NEXT                    # the one task to do next, across the workspace
OK · NEXT · api · #12 rate-limit the upload
⏎ cd api
aum> cd api                  # Enter takes the suggestion; cd ~ or cd .. goes back
aum> pwd
OK · pwd · ~/api
```

At `~`, `TASKS` counts open/done per project, `LS` lists the projects and `s` shows each one's git status. Inside a
project (`cd NAME`, a unique prefix is enough) `LS`, `cat`, `RG`, `s`, `TASKS`, `TOP`, `NEXT`, `DIFF` and `LOG` work on
that project only and never leave its folder. TASKS.md may be aum's `# 12 [open] title`, `### #12 title`, a
`- [ ]` checklist or plain headings. One-shot: `aum --ws code --project api TOP`. `aum ui DIR` on a folder of repos is
a workspace without a file. Without a workspace aum works as before, in the current folder. Case still counts:
`TOP` (or `t`) is the task view, `top` is load and memory.

## Your words: two vocabularies

AUM reads every word from two vocabularies. Yours comes first:

| vocabulary | where | who writes it | how it changes |
|---|---|---|---|
| **private** | `~/.config/aum/` (yours, every agent shares it) | you; agents only propose | `WORD -> meaning` writes your words. Agent readings go to a separate proposals file. |
| **public** | `aum-data/words.md`, `grammar.md`, `dictionary.md` | everyone, via pull request | only by a merged PR. Updates replace these files, so don't edit them in place. |

A few public words are marked **core** and can't be redefined, not even privately: `.` `..` `...` `d` `q` `//`, the Public rule, and case.

### Private: what goes where

```
~/.config/aum/
  words.md       your definitions, verbatim        written by you (or `WORD -> meaning`)
  proposals.md   an agent's readings of your words  written by agents, always labelled
  accepted.md    proposals you approved, with date  written by agents when you approve
  shared.md      what pr already sent               written by pr
  grammar.md     optional: your own rules (Lisp)    read right after your words
  TASKS.md       optional: your task list           TASKS, NEXT and summary read it ($AUM_TASKS wins, then
                                                    this one, then the repo's TASKS.md; none: the tracker)
  workspaces.md  optional: your workspaces          aum --ws NAME, aum ui --ws NAME (see Workspaces)
  SKILL.md       optional: your agent rules         shown after the public rules; yours win on conflict
```

Any of these can be a symlink to a file you already keep (`words.md -> ~/notes/glossary.md`): aum writes through
to the target and never replaces the link, so there is one source of truth.

The folder is `$AUM_HOME` if set, else `$XDG_CONFIG_HOME/aum`, else `~/.config/aum` (`%APPDATA%\aum` on Windows).

- **You define:** `aum "SHIP -> merge, then deploy"` adds SHIP to `words.md`. You can also edit the file by hand.
- **An agent proposes:** when an agent meets a word you haven't defined, it runs `aum "propose WORD: reading"`, which appends to `proposals.md`, and says so in one line. A proposal is never treated as a rule.
- **You approve:** `aum accept WORD` (or `.` right after the proposal is shown) moves it to `words.md`, and `accepted.md` records when. `aum reject WORD` drops it.
- **Keep it private:** words between `<PRIVATE` and `PRIVATE>` in `words.md` never leave your machine, not even with `pr`. Use this for names, work terms, anything personal. A file that starts with `<PRIVATE` and never closes it is private as a whole.

### Sharing a word

```
$ aum pr SHIP
```

`pr` copies the chosen words from your private `words.md` into a draft pull request against the public vocabulary (`pr` alone: every shareable word not sent yet). Before anything is sent it shows the diff and asks y/N (`pr SHIP --dry-run` only shows it), and it refuses words inside `<PRIVATE … PRIVATE>`. Proposals can't be shared directly: approve them first, so only words you confirmed can go public. Your private entry stays; once the PR is merged, the word is public for everyone.

## More

- [Package README](aum/README.md): files, options, exit codes
- [Core spec](aum/aum-data/spec.md), [how words are resolved](aum/aum-data/resolution.md) and [vocabularies](aum/aum-data/vocabularies.md)
- [Releases](https://github.com/bwasty/aum/releases)
- [Shared test fixtures](ci/fixtures/README.md): language-independent cases (input → exit code and output) that any
  implementation of `am`, `aum` and `aumsh` runs with `python3 -I ci/run_fixtures.py --tool am --impl "<command>"`
- [AUM desk](desk/README.md): prototype Tauri 2 desktop app (TypeScript + Vite frontend, reuses the Rust `aul` library)
- [Evaluation harness](evals/README.md): prototype TypeScript harness for testing LLM interpretation of AUM commands

Updating replaces the files in `aum-data/`. If you edited `words.md` there, save a copy first. Words you defined with
`WORD -> meaning` are in your private home (`~/.config/aum/`) and stay. An older `aum-data/local/words.md` is moved
there on the first run.

## License

[FSL-1.1-MIT](LICENSE.md) (Functional Source License): free to use, change and share for anything except a competing commercial product; each version becomes MIT two years after its release. Versions up to v1.5.0 were released under 0BSD.
