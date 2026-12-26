# AUM vocabularies (spec)

Status: design, planned (not implemented yet).

Two vocabularies, private and public, plus a core flag (Benjamin 2026-12-26: option 1, no separate "global"). Derived from Factor's vocabulary system. Factor groups words into vocabularies under roots (`core`, `basis`, `extra`, `work`), imports them with `USING:` (the search order), and hides internals between `<PRIVATE` and `PRIVATE>`.

| Factor | AUM |
|---|---|
| `core` root | **core** flag: public words fixed for everyone, can't be shadowed |
| `basis` / `extra` roots | **public**: the shared vocabulary in the repo, changed by PR |
| `work` root | **private**: `~/.config/aum/`, one per person, shared by all agents and the CLI |
| `USING:` search order | resolution order (below) |
| `<PRIVATE … PRIVATE>` | private words that `pr` never exports |
| `IN:` current vocabulary | the vocabulary `WORD -> meaning` writes to (always private) |

## Resolution order (first hit wins)

1. core words (a private define of a core word fails)
2. private `words.md`
3. public `words.md` + `grammar.md` rules
4. man page (2–4-letter Linux/git words)
5. loanword (`dictionary.md`, tag `acro`)
6. proposal (private `proposals.md`, then public entries marked `(proposal)`), always shown as a proposal
7. last accepted reading (`accepted.md`)

A plain sentence from the user beats all of these.

## Who writes what

- **Human:** private `words.md`, by `WORD -> meaning` or a direct edit. The public files change only through merged PRs.
- **Agent:** private `proposals.md` (append and label, never rewrite an entry) and `accepted.md` (on the user's approval mark). An agent never edits a meaning in `words.md`. When it applies an approval, it copies the user's mark and date next to the entry.

## Upstream

`pr [WORD…]`: selected private words → one commit on `aum-define/<date>` → a draft PR against the public vocabulary.
- Excludes `<PRIVATE … PRIVATE>` and anything in `proposals.md`.
- Shows the diff and asks y/N (Enter on `⏎ pr` counts as yes).
- Merge = acceptance. After the merge, the private entry can be removed or kept; the private one still wins locally.

## Location

`$AUM_HOME`, else `$XDG_CONFIG_HOME/aum`, else `~/.config/aum`. On Windows: `%APPDATA%\aum`.
Migration: on the first run, an existing `aum-data/local/words.md` is moved there, with a one-line notice.
