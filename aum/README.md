# AUM skill

AUM (ASCII Ursprache) is a terse command language for talking to coding agents: short, case-exact words
(`def`, `MORE`, `summary`, `q`), dot marks for approval (`.` `..` `...`), and a fixed order for reading a word.
1–3 words run as intent (DWIM); anything public or irreversible still needs a confirmation in words.

This folder is one drop-in Agent Skill (works in Codex and Claude Code):

- `SKILL.md`: the skill
- `LICENSE`: 0BSD
- `aum.py` with `chatsh.py`, `aum_define.py`, `aum_unix.py`, `aum_alias.py`: the AUM shell, Python 3.9+, stdlib only
- `aum` / `aum.cmd`: launchers (POSIX shell / Windows)
- `aum-data/`: the public vocabulary: `spec.md`, `grammar.md` (Lisp form), `words.md` (shared words),
  `resolution.md`, `vocabularies.md`, `dictionary.md`, `TASKS.md`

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
`TASKS.md` (your task list; `$AUM_TASKS` overrides) and `SKILL.md` (your agent rules); any of its files may be a
symlink to a file you already keep (writes go through to the target), and a `words.md` that starts with
`<PRIVATE` and never closes it is private as a whole. `$AUM_ROOT` points the shell at another data folder.

**Optional global install** (symlink into your PATH):

```sh
ln -s ~/.claude/skills/aum/aum ~/.local/bin/aum
ln -s ~/.claude/skills/aum/am  ~/.local/bin/am
```

## Try it

```
python3 aum/aum.py SKILL       # the rules on one screen
python3 aum/aum.py summary     # the data folder at a glance
python3 aum/aum.py def DWIM    # resolve a word; MORE = next hit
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

## Dev-only commands

`aum ui`, `aum forest` and `aum test stress` live in the private dev repo, not in this release.

## License

0BSD: use, change and share it for anything, no attribution needed. See `LICENSE`.
