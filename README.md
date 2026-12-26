# AUM

A terse command language for working with coding agents. You type short words like `status`, `MORE` or `def LGTM`,
approve with `.`, and define your own words. Anything public or irreversible still needs a confirmation in words.

AUM is one folder that works as a skill in Claude Code and Codex, and as a command-line tool. It needs Python 3.9+
and nothing else.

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
```

## Try it

```
$ aum status
OK · STATUS
## main
 M README.md

$ aum "SHIP -> merge, then deploy"
OK · define SHIP · local +1 · 1 unshared
⏎ pr

$ aum def SHIP
OK · def SHIP · 1 hit (local 1 · words.md 0 · grammar.md 0 · dictionary 0)

local/words.md:3 · local (not shared yet; pr shares it)
**SHIP** merge, then deploy
```

`aum SKILL` shows the rules on one screen, `aum HELP` the commands.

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
```

- **You define:** `aum "SHIP -> merge, then deploy"` adds SHIP to `words.md`. You can also edit the file by hand.
- **An agent proposes:** when an agent meets a word you haven't defined, it writes its reading to `proposals.md` and says so in one line. A proposal is never treated as a rule.
- **You approve:** `.` on a proposal moves it to `words.md`, and `accepted.md` records when. `d` drops it.
- **Keep it private:** words between `<PRIVATE` and `PRIVATE>` in `words.md` never leave your machine, not even with `pr`. Use this for names, work terms, anything personal.

### Sharing a word

```
$ aum pr SHIP
```

`pr` copies the chosen words from your private `words.md` into a draft pull request against the public vocabulary. Before anything is sent it shows the diff and asks y/N, and it refuses words inside `<PRIVATE … PRIVATE>`. Proposals can't be shared directly: approve them first, so only words you confirmed can go public. Once the PR is merged, the word is public for everyone.

> **Status: planned.** This describes the design in [vocabularies.md](aum/aum-data/vocabularies.md). Until it is implemented, `WORD -> meaning` still writes to `aum-data/local/words.md` and `pr` shares all local words.

## More

- [Package README](aum/README.md): files, options, exit codes
- [Core spec](aum/aum-data/spec.md), [how words are resolved](aum/aum-data/resolution.md) and [vocabularies](aum/aum-data/vocabularies.md)
- [Releases](https://github.com/bwasty/aum/releases)

Updating replaces the files in `aum-data/`. If you edited `words.md` there, save a copy first. Words you defined with
`WORD -> meaning` are in `aum-data/local/` and stay.

## License

[0BSD](LICENSE): use, change and share it for anything, no attribution needed.
