# AUM core spec

Version: 1.0.0
Status: starter

AUM (ASCII Ursprache) is a terse command language for talking to coding agents and to the `aum` shell.

1. **Words.** A message of 1–3 words is a command. Case is exact: `MORE` and `more` are different words.
   Capitalising a word marks command intent ("unquoting"); it grants no privilege. Case is register: lowercase `cat`
   means the actual shell command (or its closest analog); UPPERCASE `CAT` is a higher register that may live entirely
   in the agent's own reading.
2. **Resolve order**, first hit wins: your words (`words.md`, verbatim) > man page (2–4-letter words) >
   loanword > proposal (labelled) > last accepted reading (`accepted.md`, optional). A plain sentence beats every rule.
   An agent runs the bundled script first; it reads a word in its own register only when the script returns no hit.
3. **DWIM.** 1–3 AUM words run as intent: the most plausible reversible reading, named in one line, no counter-question.
4. **Marks.** `.` / `..` / `...` as the whole message = single / double / triple approval of the item just before.
5. **Public or irreversible** steps (publish, push to a shared branch, release, mail, payment, deletion) need a
   confirmation in words: "Public: please confirm in words." Marks, UPPERCASE and DWIM never replace it.
6. **TOP PER PAGE.** Output shows the top item; `MORE` shows the next one. Enter (or `.`) on a `⏎ x` line runs `x`.
7. **Exit codes.** 0 OK · 1 PARTIAL (ran, found nothing) · 2 FAIL.
