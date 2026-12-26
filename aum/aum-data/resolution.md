# AUM word resolution

How a word is read. Grammar form: `(resolve first-hit …)` in `grammar.md`. The two vocabularies and where their files live: `vocabularies.md`.

## Order: first hit wins

1. **Core words**: `.` `..` `...` `d` `q` `//`, `Public`/`public` and `case` (the `CORE` set in `aum_define.py`). Fixed for everyone: a private define, proposal or alias of one fails.
2. **Your private words**: `words.md` in your private home (`$AUM_HOME`, else `$XDG_CONFIG_HOME/aum` or `~/.config/aum`; `%APPDATA%\aum` on Windows), verbatim. Words inside `<PRIVATE … PRIVATE>` resolve the same way; `pr` never shares them.
3. **Public words + grammar**: the public `words.md` (entries without `(proposal)`), plus the rules in `grammar.md`.
4. **Man page**: for 2–4-letter Linux/git command words (`man -f WORD`, `man -f git-WORD`). Skipped where `man` doesn't exist (e.g. Windows).
5. **Loanword**: an existing term used verbatim (`dictionary.md` rows tagged `acro`: DWIM, GIGO, BIBO).
6. **Proposal**: an agent's reading in your private `proposals.md` (newest first), then a public entry marked `(proposal)`. Always shown as a proposal, never as a rule. `accept WORD` moves it into your `words.md`, `reject WORD` drops it.
7. **Last accepted reading**: `accepted.md` in your private home, one `WORD: reading (date)` per line; the last line wins.

After these, `aum def` also lists plain dictionary rows (standard meanings) for reference.

Overrides: a plain sentence from the user beats every rule here. An agent's reading never becomes a rule without the user's word.

## Execution

- 1–3 AUM words → **DWIM**: the most plausible reversible reading, named in one line, no counter-question.
- Public or irreversible → "Public: please confirm in words." Marks (`.` `..` `...`) never replace this.
- Output → **TOP PER PAGE**: top hit first, the rest with `MORE`.
- `d` drops the last item (Factor `drop`) and undoes its effect.
