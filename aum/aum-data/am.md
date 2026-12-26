# am: AUM Minimal

Version: 0.1.0
Status: draft

A K-inspired dense core for AUM. Each primitive is a single ASCII character that expands mechanically
to an existing AU/M word. Learnability over terseness: `am expand` always shows the long form.

## Design

1. **Entry**: A line starting with `;` is interpreted as am (dense mode). The semicolon is K's traditional
   comment character, here repurposed as a mode switch.

2. **Primitives**: Single ASCII characters. Each maps one-to-one to an AU/M word from grammar.md, words.md,
   or chatsh.py. The mapping is generated, not hand-maintained.

3. **Monadic/dyadic**: Like K, most primitives have two forms:
   - **Monadic** (no argument): `;s` → `STATUS`
   - **Dyadic** (with argument): `;?foo` → `def foo`

4. **Evaluation**: Right-to-left for composition, left-to-right for data flow. A sequence of primitives
   composes as a pipeline: `;*n` = "top of next" = `TOP` of `NEXT` items.

5. **Case rule**: am lives below the case split. The primitives are lowercase punctuation and letters;
   they expand to AU/M words, which then follow the standard case rule (lowercase = shell, UPPERCASE = agent).

## Primitives

Derived from grammar.md, words.md, and chatsh.py. The `am prims` command shows the current table.

| Prim | Monadic | Dyadic | Source |
|------|---------|--------|--------|
| `.` | `.` | — | grammar: approve |
| `:` | `::` | — | grammar: colon-cascade |
| `-` | `d` | — | grammar: stack d (drop) |
| `q` | `q` | — | grammar: q (quit) |
| `>` | `MORE` | — | words: MORE |
| `*` | `TOP` | — | words: TOP PER PAGE |
| `n` | `NEXT` | — | chatsh: NEXT |
| `?` | `HELP` | `def X` | aum: def, chatsh: HELP |
| `!` | `SHOW` | `SHOW X` | chatsh: SHOW |
| `+` | — | `a:X` | chatsh: ADD (key a) |
| `~` | `UNDO` | — | chatsh: UNDO |
| `l` | `LS` | `LS X` | chatsh: LS |
| `g` | — | `RG X` | chatsh: RG |
| `s` | `STATUS` | — | chatsh: STATUS |
| `d` | `DIFF` | `DIFF X` | chatsh: DIFF |
| `#` | `summary` | — | aum: summary |
| `@` | `HUD` | `HUD X` | aum: HUD |
| `h` | `HELP` | `HELP X` | chatsh: HELP |
| `t` | `TIME` | — | chatsh: TIME |
| `p` | `PS` | — | chatsh: PS |
| `f` | `DF` | — | chatsh: DF |

## Commands

- `am expand LINE` — show the AU/M expansion of a dense line (without running it)
- `am prims` — print the primitive table with sources
- `;LINE` — run LINE in dense mode (expand, then execute)

## Examples

```
;s          → STATUS          git working tree status
;?foo       → def foo         lookup "foo" in words, grammar, dictionary
;g pat      → RG pat          search workspace for "pat"
;!spec      → SHOW spec       show the spec
;.          → .               single approval
;-          → d               drop (undo last item)
;>          → MORE            next page
;*n         → TOP NEXT        top of NEXT items (composition)
;q          → q               quit
;#          → summary         AUM summary
;l          → LS              list directory
;l aum      → LS aum          list aum/
```

## Composition

Primitives juxtapose right-to-left, like K: `;?*` means "def of top" (lookup the top item's name).
Arguments bind left-to-right: `;?foo` = `def foo`, not `foo def`.

When a primitive needs an argument and none follows, it uses the previous result or the stack top.
This enables pipelines: `;l>` = `LS` then `MORE`.

## Open questions (see TASKS.md)

1. Should composition be strict (error on type mismatch) or permissive (string coercion)?
2. How to handle multi-word arguments: `;g "foo bar"` or `;g foo\ bar`?
3. Adverbs (`/` fold, `\` scan, `'` each) — useful for AUM, or scope creep?
4. Should `;;` be an escape (literal `;` at start of line)?

## Cheat sheet

```
Approval   .   single approve    Flow    > MORE   * TOP   n NEXT
Stack      - drop   + add   ~ undo       Query   ? def/HELP   ! SHOW
Shell      l LS   g RG   s STATUS        AUM     # summary   @ HUD
Git        d DIFF                        Exit    q quit
Time/load  t TIME   p PS   f DF          Help    h HELP
```
