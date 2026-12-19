# AUM grammar, Lisp form

Version: 1.0.0
Status: starter

One top-level form per rule. Add your own forms; `;his` after a form marks it as yours (the glossary owner's), `;mine` as an agent's proposal.
`aum summary` counts the top-level forms; `aum def WORD` finds WORD in them (case-exact).

```lisp
(aum
 (name "ASCII Ursprache")
 (outside
  (public-or-irreversible (needs words)))   ; marks never replace words

 (case carries-meaning
  (preserve verbatim)
  (UPPER lower separate-entries)
  (UPPERCASE grants-no-privilege))

 (approve
  ("." 1) (".." 2) ("..." 3)               ; single / double / triple approval
  (of preceding-item)
  (whole-message only)                      ; "done." is a sentence, not a mark
  (never-replaces words))

 (colon-cascade
  (settle 2 reads)                          ; ":::" = two readings settling
  (length settling-time)
  (then word))                              ; the word after the cascade counts

 (DWIM
  (words 1-3)
  (reading most-plausible reversible)
  (name one-line)
  (no counter-question)
  (bounds public-or-irreversible needs-words))

 (top-per-page
  (show 1)
  (rest MORE))

 (stack
  (items user-words-linear)
  (d (drop (x --)))                         ; Factor drop
  (d undo-last-item reversible))

 (loanwords verbatim
  (GIGO garbage-in garbage-out)
  (BIBO bias-in bias-out)
  (DWIM do-what-i-mean))

 (standard-only
  (WIP work-in-progress)
  (LGTM looks-good-to-me))

 (primary-dictionary
  (words 3-4 letters)
  (case both UPPER lower))

 (resolve first-hit
  (user-glossary verbatim)
  (man-page (words 2-4))
  (loanword verbatim)
  (proposal labelled)
  (last-accepted optional)
  (override user-plain-sentence))

 (RESTART
  (recover handoff and current-state)
  (check usage-window)
  (resume next-authorized-action)
  (full-window pause))

 (q quit))
```
