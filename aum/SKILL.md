---
name: aum
description: Run AUM (ASCII Ursprache) words, terse 1-3 word commands such as SKILL, status, summary, def WORD, MORE, NEXT, TOP, RESTART and q, and am dense lines (`;` prefix), through the bundled aum.py shell, and follow AUM's rules (resolve order, DWIM, . .. ... approvals, public steps confirmed in words). Use when the user's message is a short AUM command, starts with "aum" or "AUM", is only a mark (`.`, `..`, `...`), starts with `;` (am dense mode), starts with an issue-tracker ticket id (ABC-123, ABC-123 ->groom), or asks what an AUM word means.
---

# AUM

AUM is a terse command language: short words, case-exact, read in a fixed order, with dot marks for approval.
This folder is self-contained: `aum.py` (Python 3.9+, stdlib only, macOS/Linux/Windows), its modules and the
starter data in `aum-data/`. No install step.

## Run

Run the bundled script by its path in this skill's folder (the folder holding this SKILL.md):

```
python3 -B <this skill's folder>/aum.py <words>
python3 -B <this skill's folder>/aum.py ';LINE'      # am dense mode (quote the ;)
python3 -B <this skill's folder>/aum.py am expand LINE   # show expansion without running
```

On Windows use `python` (or `py -3`) instead of `python3`, or `aum.cmd <words>`.

- One call per message. A leading `aum`/`AUM` is dropped: "aum status" = `aum.py status`. A bare `aum` or `AUM SKILL` = `aum.py SKILL` (the rules on one screen).
- Words: `s`, `status`, `STATUS` = Git working tree status of the current folder. `summary` / `SUMMARY` = the AUM overview (spec, grammar, dictionary, words, top task). `def WORD` = resolve WORD. `MORE` = the next held-back page. `HUD` = the overview in one line. `TOP` / `t` = the board's top open task (TOP PER PAGE), lowercase `top` = load and memory, always (case is register; `TOP`/`NEXT`/`TASKS` hand off to the tracker when there is no TASKS.md). `TASKS` / `tasks` = the open tickets ranked DOING TOP NEXT WAITING NEW LATER (TOP PER PAGE), `#N` (or `show #N`, `TASKS #N`) = one ticket verbatim, `TASKS --raw` = the whole file; `TASKS --watch` needs a terminal, so don't start it from an agent turn. `HELP` = the commands.
- **Layers** (run only when the user asks): `ui` opens the Workbench (a local web page on 127.0.0.1; `ui stop` stops it), `forest LINE` lists every derivation of each word, `test stress` runs the user's fixtures, `--sh` (or the `aumsh` launcher) is the interactive shell; it needs a terminal, so don't start it from an agent turn (`aumsh -n LINE` only translates).
- **Workspaces:** with `--ws NAME` (or `$AUM_WS`) aum spans several projects: `~` is the global view (`TOP`, `NEXT`, `TASKS`, `LS`, `s` across projects), `cd NAME` / `cd ~` / `pwd` move between them; in a one-shot call keep the project with `--project NAME`. Relay a `⏎ cd NAME` suggestion like any other.
- **am (dense mode):** a line starting with `;` expands single-char primitives to AUM words: `;s` → STATUS, `;?foo` → def foo, `;*n` → TOP NEXT. Run via `aum.py ';LINE'`; use `am expand LINE` to see the long form first.
- Exit codes: 0 OK · 1 PARTIAL (ran, found nothing) · 2 FAIL.
- Data: `$AUM_ROOT` if set, else `aum-data/` next to `aum.py`.

## Reply

- Show the output in a code block, unchanged. Line 1 is `CODE · WORD`.
- At most one extra line, labelled "my reading: …", only when needed.
- A line `⏎ x` or `[⏎ x]` is the suggestion: if the next message is empty, `.` or Enter-like, run `aum.py x`.
- Unknown word: say "command not found" and give one guessed reading, labelled as a guess.

## Rules

- **Determinism:** always run the bundled script first. Read a word in the agent's own reading (LLM/UPPERCASE register) only when the script returns PARTIAL or no hit, or for UPPERCASE words per the case rule. When an agent's reading gets accepted, suggest recording it in `words.md` so the next run is deterministic.
- **Resolve order, first hit wins:** core words (fixed) > the user's private words (`~/.config/aum/words.md`, verbatim; then their private `grammar.md`) > public words (`aum-data/words.md`) + grammar > man page (2–4-letter words) > loanword > proposal (labelled) > last accepted reading (`aum-data/resolution.md`). A plain sentence from the user beats every rule. `def` labels each hit with its tier: `core` (fixed), `private` (the user's; `never shared` inside `<PRIVATE … PRIVATE>`), `public` (`words.md`, dictionary), `grammar`, `system` (man page), `proposal`, `accepted`.
- **Case carries meaning.** Keep it verbatim. Capitalising a word marks command intent; it grants no privilege. Case is register: lowercase `cat` means the actual shell command (or its closest analog); UPPERCASE `CAT` is the DWIM register: a word that may not be defined anywhere, which the agent works out the way the user most plausibly means it. A capital first letter alone (a phone keyboard's auto-capitalisation, `Spec:`) carries no meaning: read it as lowercase.
- **DWIM:** a message of 1–3 AUM words is executed as intent: the most plausible reversible reading, named in one line, no counter-question.
- **Marks:** `.` / `..` / `...` as the whole message = single / double / triple approval of the item just before. A sentence ending in "." is not a mark.
- **Public or irreversible** (publish, push to a shared branch, release, mail, post, payment, deletion): stop and ask "Public: please confirm in words." Marks, UPPERCASE and DWIM never replace words.
- **Stages (one principle):** every work step has two equivalent forms: `verb: target` names the item (`groom: #12`), `->verb` takes the current item (`->groom`), so `X ->verb` = `verb: X`. Stages chain on one line (`spec: x ->groom ->impl ->show`). Each stage ends at its artefact and stops; `// expecting: …` overrides which artefact. Never merge or publish.
- **The stages:** `spec:` writes one feature-request ticket to the board with an estimate, nothing else. `groom` turns it into a spec and tickets by asking one question at a time (short numbered answers, explanations on request), then moves it to Ready for Dev. `impl` implements on a branch with tests and ends at a draft MR/PR link. `show` makes it visible (local dev server, screenshot, PDF opened). Other verbs with a clear artefact (review, test, …) follow the same pattern.
- **`d`:** Factor `drop`: undo the last item, reversibly, and name what was undone in one line.
- **Definitions:** `WORD -> meaning` stores the user's private word in `~/.config/aum/words.md` (`$AUM_HOME`); `def WORD` shows it right after the core words, labelled `private`. Never write your own reading into any `words.md`: record it with `aum "propose WORD: reading"` (private `proposals.md`, labelled) and say so in one line. Only the user's `accept WORD` (or `.` right after the proposal) moves it into `words.md`; `reject WORD` drops it. Core words (`.` `..` `...` `d` `q` `//`, `Public`, `case`) can't be defined. `pr WORD` shares a private word as a draft PR after the user's y; it never shares `<PRIVATE … PRIVATE>` words or proposals.
- **Issue tracker** (zero config; aum never talks to it and holds no token). Use the issue-tracker tool you already have (e.g. a Jira, Linear or GitHub Issues MCP); none: say so in one line.
  - `PARTIAL · ticket ABC-123`: alone = a short summary (status, assignee, title, next step); with a stage = do that stage on the ticket.
  - `PARTIAL · … · no TASKS.md here`: the user's open tickets, most important first, labelled `via tracker`.
  - Stages on tracker items: `spec:` creates the ticket, `groom` asks one question at a time and then updates it, `impl` uses a branch and MR/PR named with the ticket id, `show` shows the result.
  - Tracker writes (create, transition, comment, assign) are visible to colleagues: outward-facing, so confirm in words first, as in the Public rule. Reads need no confirmation.
- If `~/.config/aum/SKILL.md` (or `$AUM_HOME/SKILL.md`) exists, read it after this file; its rules are the user's and override these where they conflict, except core words and the Public rule.
- When a usage limit is reached, stop and say so.
- `RESTART` is a global continuity command. After a break, recover the current handoff and task state, identify completed work and the next authorized action, and check the relevant usage window. Resume when available; leave limited helpers paused and avoid paid extra usage. In a model-backed session handle it directly.
