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

## More

- [Package README](aum/README.md): files, options, exit codes
- [Core spec](aum/aum-data/spec.md) and [how words are resolved](aum/aum-data/resolution.md)
- [Releases](https://github.com/bwasty/aum/releases)

Updating replaces the files in `aum-data/`. If you edited `words.md` there, save a copy first. Words you defined with
`WORD -> meaning` are in `aum-data/local/` and stay.

## License

[0BSD](LICENSE): use, change and share it for anything, no attribution needed.
