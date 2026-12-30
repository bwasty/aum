# AUM grammar: surface syntax + rules

Version: 1.5.1
Status: starter

## Surface syntax (EBNF, W3C notation)

What can be written. This part is formal: a message either matches it or it doesn't. Literals are case-sensitive: `"d"` is not `"D"`.

```ebnf
message ::= mark | line+                     /* a mark counts only as the whole message */
mark    ::= "." | ".." | "..." | "^" | "d" | "n" | "s" | "t" | "q"
line    ::= head? text comment? #xA
head    ::= word ": "                        /* prelim: stance: scientific-mode: ... */
comment ::= "//" text                        /* aside, not content */
cascade ::= ":" ":"+ word                    /* ":::" settling, then the word counts */
fields  ::= field (":" field)+               /* proposal: verb:term:value */
field   ::= word ("." word)*                 /* proposal: "." = space inside a field */
chain   ::= (head text)? ("->" word)+ expect? /* spec: x ->groom ->impl ->show; head = verb: target */
expect  ::= "// expecting: " text            /* the artefact that ends the stage */
ticket  ::= [A-Z][A-Z0-9]{1,9} "-" [0-9]+    /* ABC-123: an issue-tracker id, never a defined word */
cd      ::= "cd" (" " place)?                /* in a workspace; no place = ~ */
place   ::= "~" | ".." | "-" | "~/"? word    /* a project: its folder name, or a unique prefix */
pwd     ::= "pwd"                            /* ~ or ~/project, then the real path */
wsline  ::= "- **" word "**: " path (", " path)* (" · board: " word (" " word)*)? /* workspaces.md */
path    ::= [^,#xA]+ ("/*")?                 /* a trailing slash-star: every git repo inside */
word    ::= [A-Za-z0-9_/-]+                  /* UPPER and lower are different words */
text    ::= [^#xA]*
```

## Rules (Lisp form)

What it means and when it counts. This part is structured and machine-readable (`aum def` and `aum summary` read it), but it is not a formal semantics: an agent applies the rules and names its reading when one is ambiguous.

One top-level form per rule. Add your own forms; `;his` after a form marks it as yours (the glossary owner's), `;mine` as an agent's proposal.
`aum summary` counts the top-level forms; `aum def WORD` finds WORD in them (case-exact).

```lisp
(aum
 (name "ASCII Ursprache")

 ;; ---- first sight: the five ideas everything else hangs on ----

 (case is-register                          ; lowercase = the literal tool, UPPERCASE = the LLM layer
  (shell  real-terminal)                    ; e.g. `top` runs top(1) if a terminal is in context
  (SHELL  virtual-llm-shell)                ; otherwise the agent plays the shell
  (SHELL ultimate-abstraction)              ; every session starts at SHELL and descends
  (UPPERCASE dwim-register)                 ; words that may not exist yet: the LLM works out the meaning
  (first-letter-capital ignored)            ; "Spec:" from a phone keyboard = "spec:"
  (UPPERCASE grants-no-privilege))

 (TOP                                       ; the one view to start from
  (top    (if terminal) top-1)              ; process table
  (TOP    (else) tasks-view)                ; implicit TASKS list, one item per page
  (t TOP)                                   ; shortcut
  (MORE next-page))

 (STATUS                                    ; where the current folder stands
  (status git-working-tree)
  (s STATUS))                               ; shortcut

 (NEXT                                      ; working pointers into TASKS
  (n NEXT)                                  ; take the next open item, no question asked
  (^ PICK)                                  ; pick the item above: keep it, make it current
  (stronger-than "." )                      ; "." approves, "^" selects
  (d drop-last-item reversible))

 (TASKS                                     ; the board ranked, one line per open ticket (words.md: TASKS)
  (tiers DOING TOP NEXT WAITING NEW LATER)  ; from the [STATE], else State:, else the title
  (earliest-keyword wins)                   ; "WAITING: next visit" = WAITING
  ("TOP PRIO" TOP)                          ; in the heading, unless DOING
  ("#N" ticket-verbatim) (show "#N")        ; SHOW <spec> stays the spec view
  (--watch seconds) (--raw whole-file))

 (approve
  ("." 1) (".." 2) ("..." 3)               ; single / double / triple approval
  (of preceding-item)
  (whole-message only)                      ; "done." is a sentence, not a mark
  (never-replaces words))

 (outside
  (public-or-irreversible (needs words)))   ; marks never replace words

 ;; ---- writing ----

 (// comment)                               ; rest of the line is an aside, not content
 (heads                                     ; "Word:" at line start sets the mode of what follows
  (prelim: provisional-assessment)          ; how it looks now; revised later, never edited
  (stance: standing-position)               ; holds until replaced
  (scientific-mode: claims-labelled))       ;proposal: evidence level named per claim
 (colon                                     ;proposal: meaning still open
  (":" field-separator)                     ; verb:term:value, like PATH or /etc/passwd
  ("." space-inside-field))                 ; current.sprint = "current sprint"

 ;; ---- working verbs ----

 (refine X new-part)                        ; X updated by new-part, original kept (append-only)
 (derive X)                                 ; work X out from what is already defined, label it as derived
 (SPEC
  (source md) (views pdf ascii)             ; one source, generated views
  (VERSION each-spec)                       ; the global spec holds the only hand-set number
  (DIFF before-stop)                        ; show what changed before any loop stops
  (respec re-derive-from-source))
 (stage                                     ; one principle for every work step
  (head "verb: target")                     ; groom: #12  names the item
  (pipe "->verb")                           ; ->groom  takes the current item, like a Unix pipe
  (same "X ->verb" "verb: X")               ; postfix and prefix mean the same
  (chain "spec: x ->groom ->impl ->show")   ; stages compose on one line
  (expecting artefact)                      ; each stage ends at its artefact, then stops
  (open-set any-verb-with-an-artefact)      ; review, test, ... follow the same pattern
  (stops-before merge public))
 (stages
  (spec  (expecting FER-ticket-on-board))   ; nothing else: no branch, no code
  (groom (expecting spec tickets estimates)) ; one question at a time, short numbered answers
  (impl  (expecting mr-pr-link))            ; on a branch, with tests
  (show  (expecting dev-server screenshot pdf-open))
  (board New Ready-for-Dev In-Development Done))
 (ticket (id "ABC-123") (resolve tracker-via-agent) (writes need-words)) ; aum holds no tracker: PARTIAL, the agent's tool answers
 (no-board (TOP NEXT TASKS) (resolve tracker-via-agent)) ; no TASKS.md anywhere: open tickets, most important first
 (workspace                                 ; <home>/workspaces.md, one line each; aum --ws NAME, ui --ws, $AUM_WS
  (projects (PATH/* each-git-repo-inside) (PATH one-project))
  (root "~" global-view)                    ; TOP: each project's top · NEXT: one item, then cd · TASKS: open/done
  (home "~/NAME" project-root confined)     ; LS cat RG s TASKS TOP NEXT DIFF LOG: that project only
  (cd NAME "~" ".." "-") (pwd place real-path)
  (board-suffix tracker-hint)               ; "· board: jira KEY": no TASKS.md = via tracker
  (none current-folder))                    ; no workspace: as before
 (cat                                       ; case is register
  (cat  real-cat read-only confined (match exact case-insensitive-one ".md"-optional))
  (CAT  higher-register))
 ("// expecting:" artefact)                 ; the result that ends the stage
 (LOOP
  (loop   until-done-or-cap)                ; lowercase: a literal repeat
  (LOOP   agent-iterates)                   ; UPPERCASE: the agent keeps going, SPEC DIFF at the end
  (cap time))
 (MONITOR rate (like "watch -n <s>"))       ; manual only, refreshes at the given rate
 (/estimate story-points (1 2 3 5 8 13))    ; Scrum sense: relative effort, not hours
 (STATUS-BAR                                ; meta: ask any LLM env to keep a status line
  (lines max 5) (edit-in-place) (on-each-reply))

 ;; ---- reading ----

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
  (core fixed)
  (private-words verbatim private-grammar private-dictionary
   (marked-proposal mine reading-mine as proposal))
  (public-words verbatim grammar)
  (man-page (words 2-4))
  (loanword verbatim)
  (proposal labelled (private public))
  (last-accepted optional)
  (override user-plain-sentence))

 (RESTART
  (recover handoff and current-state)
  (check usage-window)
  (resume next-authorized-action)
  (full-window pause))

 (q quit))
```
