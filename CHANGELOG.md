# Changelog

Each entry: what changed, and how to try it. Newest first.

## Unreleased

- **Codex-style conversation** (#71): your messages sit in a shaded band with `›`, the agent's start with `•`, local `;` output with `;`, tool output with `▸`; no more `you` / `claw` labels. Try: `aum`, type a sentence.
- **`aum --repl` removed** (#70): in a terminal, plain `aum` is the harness; `;` lines give the AUM words, and `aumsh` / `am` keep their own REPLs. Also: the Homebrew formula template and its renderer (`packaging/homebrew/`, `ci/render_formula.py`) for the release flow. Try: `aum --help`.
- **Colour in the harness** (#69): `you` cyan, the agent green, `aum` magenta, errors red, tool output and frames dim, approvals yellow; only the terminal's 16 colours, so your theme decides the shades. `NO_COLOR` or `AUM_COLOR=0` turns it off. Try: `aum` in a folder, then `;s` and a sentence.
- **Release = one tag push** (#68): pushing `vX.Y.Z` now also checks VERSION/Cargo agree and publishes the crates to crates.io (needs the `CARGO_REGISTRY_TOKEN` repo secret once; skipped without it, and skips versions already published per crate). Try: the next release.
- **`aum upgrade` follows the install** (#67): installed from crates.io → the latest release; via `--git` → the latest commit of that branch (main if none); from a checkout → that checkout. `--main` forces latest main. Try: `aum upgrade` and read its first line.

## 1.5.1 (2026-12-30)

Everything below up to v1.5.0 ships as 1.5.1 on crates.io and as the `v1.5.1` tag. Why a patch number: crates.io 1.5.0 (30.12. 17:00) was built from main after the v1.5.0 tag, so the two 1.5.0s differed; 1.5.1 also carries #65 (`--help`, claw folder). Licence from 1.5.1: FSL-1.1-MIT (crates.io 1.5.0 already was).

- **Version 1.5.1** (#66): one number again for tag, skill zip and crates. Try: `cargo install aum aumsh aum-am`, then `aum --version`.

Update first: `aum upgrade` (or, once, `cargo install --locked --force --git https://github.com/bwasty/aum.git aum aumsh aum-am`).

- **`--help` lists the harness; claw finds its folder** (#65): `aum --help` now shows `--agent`, `--repl`, `desktop`, `serve` and `upgrade`; `aum --agent claw` no longer needs `AUM_CLAW_CWD` when the Gateway runs in Docker (it retries with the Gateway's workspace and says so). Try: `aum --help`, then `aum --agent claw` in any folder.
- **On crates.io** (#64): `aum`, `aumsh`, `aum-am` (and the core `aum-aul`) are published; the landing page installs from crates.io, the README keeps `--git` for latest main. "ASCII Ursprache" is gone from the landing hero and the skill README. Try: `cargo install aum aumsh aum-am`.
- **Licence: FSL-1.1-MIT** (#62): from this version on, AUM is under the Functional Source License: free to use, change and share for anything except a competing commercial product; each version becomes MIT two years after its release. Versions up to v1.5.0 stay 0BSD. Try: read LICENSE.md.
- **Modifier bar** (#59): `. ; ? ! :` next to the AUM Desktop input (hideable): `.` approves the pending tool call once, `;` runs AUM locally, `?` previews what would be sent, `!` at the start asks the agent to use its shell, `!` at the end is an explicit go, `:` marks follow TASKS #108. Try: type a request, click `?`.
- **Landing page** (#61): harness backends (Codex, Grok Build, OpenClaw), `;` = local, `aum upgrade`, AUM Desktop as it is now. Try: bwasty.github.io/aum.
- **One-conversation desktop** (#58): `aum ui` has one input (sentences to the agent, `;` lines local), a Sessions sidebar (past conversations, read-only), Auto/Ask approval mode per agent, Approve (`.`) / Decline (Esc), Trace/Evals/MCP under Tools, Board on the right. Try: rebuild the desktop, run `aum ui`, open a past session from the sidebar.
- **AUM Desktop**: the macOS window and binary are now named AUM Desktop and `aum-desktop`. Try: rebuild from [desk/](desk/README.md), then run `aum desktop` or `aum ui`. The old `aum-desk` binary still works for this release.
- **Only `;` runs locally in the harness** (#56): everything you type goes to the agent (including `.`, `confirm`, `push it`); `;s`, `;n`, `;def x` run in aum without a model; `clear`, `q`, `;split` stay. Try: answer an agent question with `confirm`.
- **`.` answers the agent** (#55): in the harness, `.` `..` `...` `::` as the whole message now go to the agent once a conversation is running (they approve its last proposal), instead of aum's "nothing to approve". Try: let the agent suggest something, then type `.`.
- **Claw and Grok start fixes** (#54): `AUM_CLAW_CWD` (Docker Gateway: `export AUM_CLAW_CWD=/home/node/.openclaw/workspace`), `AUM_GROK_BIN` / `AUM_CLAW_BIN` for CLIs outside PATH; ACP errors now show their details. Try: set AUM_CLAW_CWD, then `aum --agent claw`.
- **Alethe light** (#53): `aum --agent claw` talks to your OpenClaw Gateway (Alethe, same workspace and memory) through `openclaw acp`, a fresh session per run; `AUM_CLAW_SESSION=agent:main:main aum --agent claw` joins the main chat instead. Also in the `aum ui` picker. Try: `aum --agent claw` in a folder.
- **`aum upgrade`** (#51): reinstall aum, aumsh, am in one command. Try: `aum upgrade`.
- **Laptop keys in the terminal harness** (#50): Shift+↑/↓ and the mouse wheel scroll, Ctrl-O shows/hides tool output; the footer says so. Try: `aum` in a folder, ask something that runs a command, press Ctrl-O.
- **Resizable tasks pane** (#49): drag the border, `C-x {` / `C-x }`, or `;split 40`; remembered. Try: drag the line between Conversation and Tasks.
- **crates.io ready** (#48): nothing visible; `cargo publish --workspace` will work (not published yet).
- **Evals measure something** (#47): strict scoring, cases checked against `aum`, a result table in `evals/results/`. Try: read the table there.
- **Grok** (#46): `aum --agent grok` in the terminal, and Codex/Grok in `aum ui`. Try: `aum --agent grok` in a folder (Grok Build must be signed in).
- **TypeScript in CI** (#45): MCP, evals and desk are checked on every PR. Nothing to try.
- **Install docs** (#44): `cargo install --git … --tag v1.5.0` on the landing page, in the README and in the release notes.

## v1.5.0 (2026-12-29)

Skill release: `aum tasks` board, LS/RG/SHOW in the current folder, EXIT parity. See the GitHub release notes.
