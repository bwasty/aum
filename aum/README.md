# AUM skill

AUM (ASCII Ursprache) is a terse command language for talking to coding agents: short, case-exact words
(`def`, `MORE`, `summary`, `q`), dot marks for approval (`.` `..` `...`), and a fixed order for reading a word.
1–3 words run as intent (DWIM); anything public or irreversible still needs a confirmation in words.

This folder is one drop-in Agent Skill (works in Codex and Claude Code):

- `SKILL.md`: the skill
- `LICENSE.md`: FSL-1.1-MIT
- `aum.py` with `chatsh.py`, `aum_define.py`, `aum_unix.py`, `aum_alias.py`, `aum_ws.py` (workspaces, cd/pwd),
  `aum_tasks.py` (TASKS.md in four formats): the aum CLI, Python 3.9+, stdlib only
- `aum` / `aum.cmd`: launchers (POSIX shell / Windows)
- `aum_ui.py`, `workbench.py`, `workbench.html`: the Workbench (`aum ui`), a local web page on 127.0.0.1
- `aumsh` / `aumsh.py`: aumsh, the shell (an AUM line becomes one visible bash line; Enter runs it)
- `aum_forest.py`: `aum forest`, every possible derivation of each word (parse forest, org or SVG)
- `aum_stress.py`, `aum_translit.py`: `aum test stress`, your own fixtures (translit; OCR needs rapidocr)
- `app/`: the phone app (PWA), served by the Workbench at `/app/`
- `aum-data/`: the public vocabulary: `spec.md`, `grammar.md` (Lisp form), `words.md` (shared words),
  `resolution.md`, `vocabularies.md`, `dictionary.md`, `TASKS.starter.md` (an example; `TASKS starter`)

## Install (copy the folder)

| Agent | Project | User (all projects) |
|-------|---------|---------------------|
| Codex | `cp -r aum .codex/skills/` | `cp -r aum ~/.codex/skills/` |
| Claude Code | `cp -r aum .claude/skills/` | `cp -r aum ~/.claude/skills/` |

Windows (PowerShell): `Copy-Item -Recurse aum $HOME\.claude\skills\` (or `$HOME\.codex\skills\`).

Then type `aum` (or `AUM SKILL`) to the agent. Your own words go in your private vocabulary,
`~/.config/aum/words.md` (`$AUM_HOME`, else `$XDG_CONFIG_HOME/aum`; `%APPDATA%\aum` on Windows):
`aum "WORD -> meaning"` writes it, `aum pr WORD` shares it as a draft PR. Agents write only
`proposals.md` there (`propose WORD: reading`); `accept WORD` / `reject WORD` decide. See
[vocabularies.md](aum-data/vocabularies.md). The private home may also hold `grammar.md` (your rules),
`dictionary.md` (your dictionary table, searched before the public one),
`TASKS.md` (your task list; `$AUM_TASKS` overrides; else the current repo's TASKS.md; none: ticket ids and
TOP/NEXT/TASKS return PARTIAL and the agent asks your issue tracker) and `SKILL.md` (your agent rules); any of its files may be a
symlink to a file you already keep (writes go through to the target), and a `words.md` that starts with
`<PRIVATE` and never closes it is private as a whole. `$AUM_ROOT` points the CLI at another data folder.

**Optional global install** (symlink into your PATH):

```sh
ln -s ~/.claude/skills/aum/aum ~/.local/bin/aum
ln -s ~/.claude/skills/aum/am  ~/.local/bin/am
ln -s ~/.claude/skills/aum/aumsh ~/.local/bin/aumsh
```

## Try it

```
python3 aum/aum.py SKILL       # the rules on one screen
python3 aum/aum.py summary     # the data folder at a glance
python3 aum/aum.py def DWIM    # resolve a word; MORE = next hit
python3 aum/aum.py TASKS       # open tickets ranked; '#12' one ticket; --watch, --raw
python3 aum/aum.py             # interactive shell: HUD line, Tab completion, q quits
```

Exit codes: 0 OK · 1 PARTIAL · 2 FAIL.

## Try am (dense mode)

```
am            # REPL: every line is dense (no ; prefix), q quits, \cmd escapes to AUM
am prims      # list all primitives
am cheat      # cheat sheet
```

Example session: `s` → STATUS, `?DWIM` → def DWIM, `*n` → TOP NEXT.

## The layers

```
aum ui                         # the Workbench: composer, diff and review views, http://127.0.0.1:8765/
aum ui --static                # the page as a file (previews only); aum ui stop stops the server
aumsh                          # the shell: '→ <bash>' per line, Enter or . runs it, d drops, q quits
aumsh -n 'git st'              # translate only (aum --sh is the same shell)
aum forest DWIM s --brief      # every derivation per word; --svg FILE writes the tree
aum test stress                # fixtures in $AUM_STRESS_DIR (default ~/.local/share/aum/stress)
```

The Workbench binds 127.0.0.1 only; `$AUM_UI_PORT` changes the port, `$AUM_BROWSER=none` prints the URL
instead of opening it. Gated lines (rm, kill, mv, cp, git commit) never run on Enter in aumsh: type
`confirm <bash>`. `test stress` fixtures are folders with a `check` file (`kind: translit` runs on the stdlib;
`kind: ocr` needs a Python with `rapidocr` in `$AUM_OCR_PYTHON`).

**Phone app, live mode.** The Workbench serves the app at `/app/`. To reach it from your phone over
Tailscale, give it its own https port so whatever already serves 443 on that machine stays untouched:

```sh
AUM_UI_ALLOW_HOST=<your-mac>.<tailnet>.ts.net:8443 aum ui
tailscale serve --bg --https=8443 8765
```

Then open `https://<your-mac>.<tailnet>.ts.net:8443/app/` (iPhone: Safari → Share → Add to Home Screen).
`tailscale serve` (not `funnel`) keeps it inside your tailnet; `AUM_UI_ALLOW_HOST` admits that one
host:port, and any other browser Origin is refused. `tailscale serve --https=8443 off` removes it again.

## License

FSL-1.1-MIT: free to use, change and share for anything except a competing commercial product; each version becomes MIT two years after its release. See `LICENSE.md`.
