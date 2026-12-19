---
name: aum
description: Run AUM (ASCII Ursprache) words, terse 1-3 word commands such as SKILL, status, summary, def WORD, MORE, NEXT, TOP, RESTART and q, through the bundled aum.py shell, and follow AUM's rules (resolve order, DWIM, . .. ... approvals, public steps confirmed in words). Use when the user's message is a short AUM command, starts with "aum" or "AUM", is only a mark (`.`, `..`, `...`), or asks what an AUM word means.
---

# AUM

AUM is a terse command language: short words, case-exact, read in a fixed order, with dot marks for approval.
This folder is self-contained: `aum.py` (Python 3.9+, stdlib only, macOS/Linux/Windows), its modules and the
starter data in `aum-data/`. No install step.

## Run

Run the bundled script by its path in this skill's folder (the folder holding this SKILL.md):

```
python3 -B <this skill's folder>/aum.py <words>
```

On Windows use `python` (or `py -3`) instead of `python3`, or `aum.cmd <words>`.

- One call per message. A leading `aum`/`AUM` is dropped: "aum status" = `aum.py status`. A bare `aum` or `AUM SKILL` = `aum.py SKILL` (the rules on one screen).
- Words: `s`, `status`, `STATUS` = Git working tree status of the current folder. `summary` / `SUMMARY` = the AUM overview (spec, grammar, dictionary, words, top task). `def WORD` = resolve WORD. `MORE` = the next held-back page. `HUD` = the overview in one line. `TOP` = load and memory. `HELP` = the commands.
- Exit codes: 0 OK · 1 PARTIAL (ran, found nothing) · 2 FAIL.
- Data: `$AUM_ROOT` if set, else `aum-data/` next to `aum.py`.

## Reply

- Show the output in a code block, unchanged. Line 1 is `CODE · WORD`.
- At most one extra line, labelled "my reading: …", only when needed.
- A line `⏎ x` or `[⏎ x]` is the suggestion: if the next message is empty, `.` or Enter-like, run `aum.py x`.
- Unknown word: say "command not found" and give one guessed reading, labelled as a guess.

## Rules

- **Resolve order, first hit wins:** the user's words (`aum-data/words.md`, verbatim) > man page (2–4-letter words) > loanword > proposal (labelled) > last accepted reading. A plain sentence from the user beats every rule. `def` labels each hit with its tier: `local` (this machine), `user` (`words.md`), `core` (grammar, fixed), `public` (dictionary), `system` (man page), `proposal`, `accepted`.
- **Case carries meaning.** Keep it verbatim. Capitalising a word marks command intent; it grants no privilege.
- **DWIM:** a message of 1–3 AUM words is executed as intent: the most plausible reversible reading, named in one line, no counter-question.
- **Marks:** `.` / `..` / `...` as the whole message = single / double / triple approval of the item just before. A sentence ending in "." is not a mark.
- **Public or irreversible** (publish, push to a shared branch, release, mail, post, payment, deletion): stop and ask "Public: please confirm in words." Marks, UPPERCASE and DWIM never replace words.
- **`d`:** Factor `drop`: undo the last item, reversibly, and name what was undone in one line.
- **Definitions:** `WORD -> meaning` stores a local addition in `aum-data/local/words.md`; `def WORD` shows it first, labelled `local`. Never write your own reading into `words.md` as the user's definition; mark it `(proposal)` or report it.
- When a usage limit is reached, stop and say so.
- `RESTART` is a global continuity command. After a break, recover the current handoff and task state, identify completed work and the next authorized action, and check the relevant usage window. Resume when available; leave limited helpers paused and avoid paid extra usage. In a model-backed session handle it directly.
