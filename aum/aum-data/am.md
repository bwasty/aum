# am: AUM Minimal

Version: 0.4.1
Status: draft

A K-inspired dense core for AUM. Each primitive is a single ASCII character that expands mechanically
to an existing AU/M word. Learnability over terseness: `am expand` always shows the long form.

## Design

1. **Entry**: A line starting with `;` is interpreted as am (dense mode). In K the semicolon separates
   statements (K's comment starts with `/`); here it switches a line into dense mode.

2. **Primitives**: Single ASCII characters. Each maps one-to-one to an AU/M word. The mapping is hand-picked
   for mnemonic value but validated at load time against grammar.md, words.md, chatsh.py, and aum.py —
   if a target word disappears, `am validate` fails loudly.

3. **Monadic/dyadic**: Like K, a primitive can have two forms. Seven of the 19 do (`?` `!` `+` `l` `g` `d` `@`):
   - **Monadic** (no argument): `;s` → `STATUS`
   - **Dyadic** (with argument): `;?foo` → `def foo`

4. **Evaluation**: Right-to-left for composition, left-to-right for data flow. A sequence of primitives
   composes as a pipeline.

5. **Case rule**: am lives below the case split. The primitives are lowercase punctuation and letters;
   they expand to AU/M words, which then follow the standard case rule (lowercase = shell, UPPERCASE = agent).

## Primitives

19 primitives derived from grammar.md, chatsh.py, and aum.py. Run `am prims` to see the current table,
`am validate` to verify all targets exist.

| Prim | Monadic | Dyadic | Source |
|------|---------|--------|--------|
| `.` | `.` | — | grammar: approve |
| `:` | `::` | — | grammar: colon-cascade |
| `-` | `d` | — | grammar: stack d (drop) |
| `q` | `q` | — | grammar: q (quit) |
| `>` | `MORE` | — | chatsh: MORE |
| `*` | `TOP` | — | chatsh: TOP |
| `n` | `NEXT` | — | chatsh: NEXT |
| `?` | `HELP` | `def X` | chatsh+aum: HELP, def |
| `!` | `SHOW` | `SHOW X` | chatsh: SHOW |
| `+` | — | `a:X` | chatsh: ADD (key a) |
| `l` | `LS` | `LS X` | chatsh: LS |
| `g` | — | `RG X` | chatsh: RG |
| `s` | `STATUS` | — | chatsh: STATUS |
| `d` | `DIFF` | `DIFF X` | chatsh: DIFF |
| `#` | `summary` | — | aum: summary |
| `@` | `HUD` | `HUD X` | aum: HUD |
| `t` | `TOP` | — | chatsh: TOP (same as `*`; `t` matches the AUM shortcut; the task view, load is lowercase `top`) |
| `p` | `PS` | — | chatsh: PS |
| `f` | `DF` | — | chatsh: DF |

## Commands

- `am` — start the REPL (every line is dense, no `;` prefix needed)
- `am expand LINE` — show the AU/M expansion of a dense line (without running it)
- `am prims` — print the primitive table with sources
- `am validate` — check that all expansion targets exist in their sources
- `am test` — run all documented examples and report pass/fail
- `;LINE` — (in aum shell) run LINE in dense mode

## REPL

Running `am` with no arguments starts a dense REPL:
- **Prompt**: `am> `
- **Every line is dense**: type `s` not `;s`
- **Escape**: prefix with `\` for plain AUM commands (`\summary`)
- **Quit**: `q`
- **History**: `~/.am_history`
- Same HUD as the aum shell

## Examples

```
;s          → STATUS          git working tree status
;?foo       → def foo         lookup "foo" in words, grammar, dictionary
;g pat      → RG pat          search workspace for "pat"
;g "foo bar" → RG foo bar     quoted multi-word argument
;!spec      → SHOW spec       show the spec
;.          → .               single approval
;-          → d               drop (undo last item)
;>          → MORE            next page
;#          → summary         AUM summary
;l          → LS              list directory
;l aum      → LS aum          list aum/
;q          → q               quit
;t          → TOP             same as ;*, like the AUM shortcut t
;p          → PS              running processes
;f          → DF              disk free
;n          → NEXT            next task
;*          → TOP             top/first item
;+item      → a:item          add item to stack
;@          → HUD             heads-up display
```

## Composition

Primitives without a dyadic form chain together. The rule:
- After a primitive **with** a dyadic form: the rest of the word (up to whitespace) is its argument
- After a primitive **without** a dyadic form: continue parsing primitives

```
;*n         → TOP NEXT        top of next items (both monadic-only)
;s>         → STATUS MORE     status then more
;l>         → LS MORE         list then more
;*>         → TOP MORE        top then more
;.-         → . d             approve then drop
```

This enables terse pipelines: `;*n` is two primitives (`*` and `n`), expanding to `TOP NEXT`.

## Adverbs

K-style adverbs modify primitives. Adverbs are **postfix**: they follow the primitive.

| Adverb | Name | Meaning |
|--------|------|---------|
| `/` | fold | repeat until fixed point, max 20 iterations, final result only |
| `\` | backtrack | **reserved** — Factor-inspired backtracking, see TASKS #16 |

### /fold

Runs the verb repeatedly until the output stops changing or max 20 iterations.
Prints only the final result. **Strict**: only iterable primitives accept `/fold`.

**Iterable primitives**: `>` (MORE), `n` (NEXT)

```
;>/         → MORE /fold (until fixed point, max 20)
;n/         → NEXT /fold (until fixed point, max 20)
```

Non-iterable primitives FAIL strictly:
```
;?foo/      → FAIL: primitive '?' cannot take adverb '/' (not iterable)
;#/         → FAIL: primitive '#' cannot take adverb '/' (not iterable)
```

### \backtrack (reserved)

The `\` adverb is reserved for Factor-inspired stack backtracking. Semantics are not yet
specified — using it FAILs with a message directing to TASKS #16.

```
;n\         → FAIL: `\` (backtrack) is reserved, semantics not yet specified
```

## Comments

Inline comments explain dense am for other agents. Everything from ` //` (space, double slash)
to end of line is a comment. Comments are stripped before parsing and shown in `am expand` output.

```
;s> // status then more   → STATUS MORE  // status then more
;# // just a summary      → summary  // just a summary
```

The ` //` syntax follows AUM's aside convention (`//` as comment) while requiring a leading space
to avoid ambiguity with paths or URLs.

## Escape

`;;` at line start is an escape for a literal `;`. Use it when your line happens to start
with `;` followed by a primitive character:

```
;;foo       → ;foo    (literal, not an am-line)
```

## Open questions (see TASKS.md)

1. ~~Composition: strict or permissive?~~ **Resolved**: strict if no LLM involved; errors report position.
2. ~~Multi-word arguments~~ **Resolved**: quoted strings (`;g "foo bar"` → `RG foo bar`). A backslash-space is not used: `\` is the reserved backtrack adverb (TASKS #16). Unquoted spaces still split tokens.
3. ~~Adverbs: useful?~~ **Resolved**: `/fold` implemented; `\backtrack` reserved (see TASKS #16).
4. ~~`;;` escape?~~ **Resolved**: implemented.
5. `\` backtrack semantics: Factor-inspired stack backtracking, not yet specified (TASKS #16).

## Cheat sheet

```
Approval   .   approve           Flow    > MORE   * TOP   n NEXT
Stack      - drop   + add        Query   ? def/HELP   ! SHOW
Shell      l LS   g RG   s STATUS        AUM     # summary   @ HUD
Git        d DIFF                        Exit    q quit
Tasks      t TOP (tasks)         Load    p PS   f DF   (top: load)

Adverb: >/ or n/ = fold (repeat until fixed point, max 20)
        \ = backtrack (reserved, TASKS #16)
Comment: // to end of line (requires leading space)
Escape: ;; at start → literal ;
```
