# AUM word resolution

How a word is read. Grammar form: `(resolve first-hit …)` in `grammar.md`.

## Order: first hit wins

1. **User glossary, verbatim**: `words.md` (entries without `(proposal)`), plus the rules in `grammar.md`.
2. **Man page**: for 2–4-letter Linux/git command words (`man -f WORD`, `man -f git-WORD`). Skipped where `man` doesn't exist (e.g. Windows).
3. **Loanword**: an existing term used verbatim (`dictionary.md` rows tagged `acro`: DWIM, GIGO, BIBO).
4. **Proposal**: a glossary entry marked `(proposal)`, always shown as a proposal, never as a rule.
5. **Last accepted reading**: `accepted.md`, optional, one `WORD: reading (date)` per line; the last line wins.

After these, `aum def` also lists plain dictionary rows (standard meanings) for reference.

Overrides: a plain sentence from the user beats every rule here. An agent's reading never becomes a rule without the user's word.

## Execution

- 1–3 AUM words → **DWIM**: the most plausible reversible reading, named in one line, no counter-question.
- Public or irreversible → "Public: please confirm in words." Marks (`.` `..` `...`) never replace this.
- Output → **TOP PER PAGE**: top hit first, the rest with `MORE`.
- `d` drops the last item (Factor `drop`) and undoes its effect.
