# AUM word resolution

How a word is read. Grammar form: `(resolve first-hit …)` in `grammar.md`. The two vocabularies and where their files live: `vocabularies.md`.

## Order: first hit wins

1. **Core words**: `.` `..` `...` `d` `q` `//`, `Public`/`public` and `case` (the `CORE` set in `aum_define.py`). Fixed for everyone: a private define, proposal or alias of one fails.
2. **Your private words**: `words.md` in your private home (`$AUM_HOME`, else `$XDG_CONFIG_HOME/aum` or `~/.config/aum`; `%APPDATA%\aum` on Windows), verbatim, then your private `grammar.md` (a ```lisp block, labelled `private grammar`), then your private `dictionary.md` (its table, labelled `private dictionary`, before the public one). Words inside `<PRIVATE … PRIVATE>` (or a whole file opened by `<PRIVATE` on its first line) resolve the same way; `pr` never shares them. A private entry marked `(proposal)` or `Status: proposed` resolves at step 6 instead.
3. **Public words + grammar**: the public `words.md` (entries without `(proposal)`), plus the rules in `grammar.md`.
4. **Man page**: for 2–4-letter Linux/git command words (`man -f WORD`, `man -f git-WORD`). Skipped where `man` doesn't exist (e.g. Windows).
5. **Loanword**: an existing term used verbatim (`dictionary.md` rows tagged `acro`: DWIM, GIGO, BIBO).
6. **Proposal**: an agent's reading in your private `proposals.md` (newest first), then a private `words.md` entry or a public entry marked `(proposal)` / `Status: proposed`, a private `grammar.md` line whose first label is `;mine` (`private grammar · proposal`) and a private `dictionary.md` row saying `reading mine` (`private dictionary · reading`). Always shown as a proposal, never as a rule. `accept WORD` moves it into your `words.md`, `reject WORD` drops it.
7. **Last accepted reading**: `accepted.md` in your private home, one `WORD: reading (date)` per line; the last line wins.

After these, `aum def` also lists plain dictionary rows (standard meanings) for reference.

## Tracker fallback

Two things are the issue tracker's, not the vocabulary's (grammar `(ticket …)`, `(no-board …)`):

- **Ticket ids**: a message whose first word is `[A-Z][A-Z0-9]{1,9}-[0-9]+` (`ABC-123`), alone or with a stage
  (`ABC-123 ->groom`, `groom: ABC-123`), returns `PARTIAL · ticket ABC-123 · ask the tracker …` and is never defined
  as a word. A ticket-shaped word you did define (say `UTF-8`) resolves as that word.
- **No board**: `TOP`, `NEXT` and `TASKS` read the first TASKS.md that exists: `$AUM_TASKS`, your private home, the
  current repo (cwd up to the git root), the data folder. With none, they return `PARTIAL · … · no TASKS.md here`;
  the starter list (`aum-data/TASKS.starter.md`) shows only with `TASKS starter`.
- **Workspaces** (`aum --ws NAME`, grammar `(workspace …)`): inside a project these words read that project's
  TASKS.md (any case; aum, `### #N`, checkbox or heading format) and nothing else; at `~` they read every project's,
  and a project without one shows `—`, or `via tracker` when the workspace line has `· board: …`.
- **Case**: `TOP` and `t` are the task view, lowercase `top` is load and memory (top(1)), whatever the last output.
  Lowercase `cat FILE` is cat (read-only, the scope only; one case-insensitive match allowed, `.md` optional);
  `CAT` is the higher register and may read a spec (SHOW).
  `LS` / `ls`, `RG` and `SHOW` read the current folder (or the workspace project), not `aum-data/`.
  `SHOW spec` shows `aum-data/spec.md`; `SHOW FILE` shows a file in the current folder.

aum never talks to a tracker and holds no token: the agent answers with its own tracker tool (SKILL.md).

Overrides: a plain sentence from the user beats every rule here. An agent's reading never becomes a rule without the user's word.

## Execution

- 1–3 AUM words → **DWIM**: the most plausible reversible reading, named in one line, no counter-question.
- Public or irreversible → "Public: please confirm in words." Marks (`.` `..` `...`) never replace this.
- Output → **TOP PER PAGE**: top hit first, the rest with `MORE`.
- `d` drops the last item (Factor `drop`) and undoes its effect.
