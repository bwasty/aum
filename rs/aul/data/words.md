# AUM words (the public vocabulary)

Shared words, verbatim; they change only through a merged PR. Resolve step 3: after the core words and your private
words (`~/.config/aum/words.md`, see `vocabularies.md`). `.` `..` `...` `d` `q`, `Public` and `case` are core: fixed.
One entry per line: `- **TERM**: definition.` Alternative names go in one bold span, split by ` / `.
An entry that contains `(proposal)` is an agent's reading, not yet confirmed: it resolves at step 6.
An entry with `Status: proposed` resolves as a proposal too; `standard term` marks a loanword.
Case carries meaning: `MORE` and `more` are different entries.

- **`.`**: single approval of the immediately preceding item. Only when the mark is the whole message.
- **`..`**: double approval of the immediately preceding item. Only when the mark is the whole message.
- **`...`**: triple approval of the immediately preceding item. Only when the mark is the whole message.
- **Public / public**: anything public or irreversible (release, push to a shared main, mail, post, payment, deletion) needs a confirmation in words: "Public: please confirm in words." No mark, register or UPPERCASE replaces it.
- **case**: case carries meaning. Preserve it verbatim, never normalise it; UPPER and lower are separate entries. lowercase = the literal tool; UPPERCASE = the DWIM register, for words that may not exist yet and that the agent works out. A capital first letter alone (auto-capitalisation) carries no meaning. UPPERCASE grants no privilege.
- **`:` cascade**: a run of `:` marks the time two competing readings take to settle. Length = settling time. The word after the cascade is the one that counts.
- **DWIM**: a message of 1–3 AUM words is executed as intent: the most plausible reversible reading, named in one line, no counter-question. Public or irreversible steps still need words.
- **TOP PER PAGE**: one top item per displayed page; the rest only on request, with `MORE`.
- **MORE**: show the next item that TOP PER PAGE held back.
- **TASKS / tasks**: the board's open tickets ranked DOING > TOP > NEXT > WAITING > NEW > LATER, the highest id first within a tier; `#N` = that ticket verbatim, `--watch [S]` = redraw until Ctrl-C, `--raw` = the whole file. The tier comes from keywords in the heading's `[STATE]`, else its `State:` line, else the title; the earliest keyword wins ("WAITING: next visit" is WAITING). DOING: in progress, doing, in development, running, wip · TOP: top prio, urgent, due, today (TOP PRIO anywhere in the heading = TOP unless DOING) · NEXT: next, ready, groomed, approved, authorized, open · WAITING: waiting, review, blocked, on hold, queued, staged, demo · LATER: backlog, maybe, idea, postponed, parked, tabled, off, later, dormant, someday · none: NEW. Closed, not listed: DONE, CLOSED, REJECTED, MOVED, DROPPED, WONTFIX, CANCELLED, ✅.
- **d**: Factor `drop ( x -- )`. The stack is the user's words in order; `d` pops the top item and undoes exactly that item's effect, reversibly, named in one line.
- **WIP**: work in progress. Standard meaning only.
- **LGTM**: looks good to me. Standard meaning only.
- **q**: quit.
- **ACK**: (proposal) as a whole message: received, nothing else implied.
