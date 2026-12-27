# AUM vocabularies (spec)

Two vocabularies, private and public, plus a core flag (no separate "global" vocabulary). Derived from Factor's vocabulary system. Factor groups words into vocabularies under roots (`core`, `basis`, `extra`, `work`), imports them with `USING:` (the search order), and hides internals between `<PRIVATE` and `PRIVATE>`.

| Factor | AUM |
|---|---|
| `core` root | **core** flag: public words fixed for everyone, can't be shadowed (`CORE` in `aum_define.py`) |
| `basis` / `extra` roots | **public**: the shared vocabulary in the repo, changed by PR |
| `work` root | **private**: `~/.config/aum/`, one per person, shared by all agents and the CLI |
| `USING:` search order | resolution order (below) |
| `<PRIVATE … PRIVATE>` | private words that `pr` never exports |
| `IN:` current vocabulary | the vocabulary `WORD -> meaning` writes to (always private) |

## Resolution order (first hit wins)

1. core words (a private define of a core word fails)
2. private `words.md`, then private `grammar.md` (a rules layer, labelled `private grammar`), then private
   `dictionary.md` (labelled `private dictionary`, before the public `dictionary.md`)
3. public `words.md` + `grammar.md` rules
4. man page (2–4-letter Linux/git words)
5. loanword (`dictionary.md`, tag `acro`)
6. proposal (private `proposals.md`, then entries marked `(proposal)` or `Status: proposed`, private `words.md` first, then public; private `grammar.md` lines whose first label is `;mine`, `private grammar · proposal`; private `dictionary.md` rows saying `reading mine`, `private dictionary · reading`), always shown as a proposal
7. last accepted reading (private `accepted.md`)

A plain sentence from the user beats all of these.

## Who writes what

- **Human:** private `words.md`, by `WORD -> meaning` or a direct edit. The public files change only through merged PRs.
- **Agent:** private `proposals.md` (append and label, never rewrite an entry: `propose WORD: reading`) and `accepted.md` (on the user's approval mark). An agent never edits a meaning in `words.md`. When it applies an approval, it copies the user's mark and date next to the entry.
- **Approval:** `accept WORD` (or `.` / Enter right after `propose` or a `def` whose top hit is a proposal) moves the newest proposal into `words.md` with `(accepted <date>)` and appends `WORD: reading (date)` to `accepted.md`. `reject WORD` drops the proposals for WORD. `d` is the stack's drop and does not reject.

## Upstream

`pr [WORD…]`: selected private words → one commit on `aum-define/<date>` → a draft PR against the public vocabulary.
- Excludes `<PRIVATE … PRIVATE>` and anything in `proposals.md`.
- No WORD: every shareable private word not sent yet. `pr --dry-run` shows the diff and sends nothing.
- Shows the diff and asks y/N (Enter on `⏎ pr` counts as yes; the diff is then printed after).
- The private entry stays; `shared.md` in the private home records what was sent, so an unchanged entry is not sent twice.
- Merge = acceptance. After the merge, the private entry can be removed or kept; the private one still wins locally.

## Location

`$AUM_HOME`, else `$XDG_CONFIG_HOME/aum`, else `~/.config/aum`. On Windows: `%APPDATA%\aum`.
Migration: on the first run, an existing `aum-data/local/words.md` is moved there, with a one-line notice (on stderr). `$AUM_LOCAL` still points at one words.md file directly (tests).

```
<home>/
  words.md       your words, verbatim (WORD -> meaning, or by hand; <PRIVATE … PRIVATE> inside)
  proposals.md   agents' readings, labelled, append only (propose WORD: reading)
  accepted.md    one WORD: reading (date) per line (accept WORD)
  shared.md      what pr sent, so it is not sent twice
  grammar.md     optional: your rules, a ```lisp block, read right after words.md (def: private grammar)
  dictionary.md  optional: your dictionary, a table found by header names (word, tag, meaning; source, #),
                 extra columns allowed; def: private dictionary, before the public dictionary.md
  TASKS.md       optional: your task list for TASKS, NEXT, summary's TOP PRIO and the HUD ($AUM_TASKS wins;
                 then this one, then TASKS.md in the current repo; none: TOP/NEXT/TASKS ask the tracker)
  SKILL.md       optional: your agent rules, shown by SKILL after the public ones; they override them,
                 except core words and the Public rule
  workspaces.md  optional: one line per workspace, - **NAME**: PATH[, PATH…][ · board: jira KEY]; PATH/* =
                 every git repo inside; aum --ws NAME / aum ui --ws NAME / $AUM_WS (README: Workspaces)
```

**One source of truth.** Any of these files may be a symlink (`words.md -> ~/notes/glossary.md`). Every write
(define, accept, reject, propose, pr's `shared.md`, the migration) goes through to the link's target, atomically
(a temp file in the target's folder, then a rename onto the target); the link itself is never replaced.

**Whole-file private.** A `words.md` whose first non-empty line starts with `<PRIVATE` and that has no `PRIVATE>`
is private as a whole: every entry, later defines too, is `private (never shared)` and `pr` refuses all of them.
A `PRIVATE>` as the last line is the ordinary block (a define after it is shareable).

**Proposals in your words.** An entry in your `words.md` marked `(proposal)` or `Status: proposed` (the last
`Status:` decides, as in the public `words.md`) resolves at step 6, labelled a proposal, never a rule; `pr` refuses it.
