# Tasks

AUM's own development tasks. One heading per task: `# <id> [state] title`.
Kept at the repo root, outside `aum/`, so it doesn't ship in the release zip.

# 1 [DONE 2026-12-29] `LS`/`ls` list `aum-data/`, not the current directory
Found 2026-12-25, run from a clone of this repo (spec 1.0.0). `LS`, `ls` and `LS .` all print the `aum-data/` files
(TASKS.md, dictionary.md, …). `ls aum` fails with "ls: cannot access 'aum'" although `./aum` exists, so paths seem to
resolve against the data root instead of the cwd. Expected: list the cwd, and take paths relative to it.
Done 2026-12-29: with no workspace, `LS`/`ls`, `RG`, `SHOW`/`CAT` and `DF` run in the session cwd (REPL `cd` included). Paths stay inside that folder.

# 2 [DONE 2026-12-29] Uppercase words with an argument fall through to the agent
`CAT README.md`, `HEAD README.md`, `TAIL README.md`, `FIND aum.py`, `GIT ST` and `CD aum` all end in
"FAIL · agent · none (set AUM_AGENT, or claude / codex on PATH)", while the lowercase forms work (`cat`, `head`,
`tail`, `find`, `git st`). Expected: case-insensitive, like `LS`/`ls` and `help`/`HELP`.
Revised 2026-12-26: falling through to the agent is by design, since UPPERCASE is the LLM register (see spec item 1).
Expected is NOT case-insensitive. Remaining bug: the message should say plainly that no agent is configured and how to
set one (AUM_AGENT).
Done 2026-12-29: `FAIL · agent · no agent configured (set AUM_AGENT, or put claude / codex on PATH)`.

# 3 [DONE 2026-12-29] `CAT README.md` resolves to SHOW and fails
"FAIL · SHOW / readme: no such spec". Uppercase CAT seems to map to SHOW (spec lookup) instead of the file. Related to #2.
Revised 2026-12-26: reading `CAT README.md` as SHOW is a legitimate higher-register reading. It only failed because
SHOW looks in the wrong place (#4).
Done 2026-12-29: `SHOW`/`CAT` read a file in the current folder when the name is not a shipped spec.

# 4 [DONE 2026-12-29] `CAT spec` fails: notes/spec.txt missing
"FAIL · SHOW / notes/spec.txt missing (render loop)". The spec is at `aum-data/spec.md`; SHOW looks in the wrong place.
Done 2026-12-29: `SHOW spec` / `CAT spec` show `aum-data/spec.md` (and the other shipped `aum-data/*.md` names). Legacy `notes/*.txt` still works when those files exist.

# 5 [open] `pwd`, `DU`, `ST` not found
`pwd`/`PWD`, `DU` and `ST` give "not found", although lowercase `du` and `git st` work. Decide: add `pwd`, make `DU`
case-insensitive (#2), and either define `st` → `git st` or leave it out.
Note 2026-12-29: `pwd`/`PWD` already work (workspaces, 1.4.0). `DU` and `ST` are still "not found"; that part stays open.

# 6 [DONE 2026-12-29] `HEAD:arg` one-word form from `help` doesn't work
`help` says "HEAD:arg = one word", but `HEAD:README.md` gives "HEAD: not found". Either implement it or fix the help line.
Done 2026-12-29: the colon form already works for real commands (`def:DWIM`, `SHOW:spec`). `help` now says `SHOW:spec = one word`.

# 7 [note] Works as expected (2026-12-25)
`cat`, `head` (suggests `head README.md +11`), `tail`, `find` (suggests `cat` on the hit), `du` (sorted, suggests next
dir), `DF`, `git st` / `git status`, `MORE`, `help`, `summary`, `def`.

# 8 [DONE 2026-12-27] `TOP` means two different things depending on the last output
Found 2026-12-25. Right after `summary` (whose output has a `TOP no open TOP PRIO task` line), `TOP` bound to that
label: "OK · TOP · last output: PRIO none". Later, with no such line in the last output, both `TOP` and `top` gave
load and memory ("OK · TOP / 0.02 0.07 0.04 / Mem: 16002 total · 974 used · …", from `chatsh.py`). So the same word
switches between the TOP PRIO task and Unix `top` with no visible cue, and uppercase vs lowercase makes no difference.
`help` lists "TOP  top per page: show one, the rest via MORE", which matches neither. Expected: `TOP` always shows the
TOP PRIO task (as in `summary`), lowercase `top` stays load and memory (man-page tier), and `help` says so.
Revised 2026-12-26: `TOP` (UPPERCASE, LLM register) may depend on context. Remaining bug: lowercase `top` must always
be Unix `top` (load and memory), and `help` should describe both registers.
Done 2026-12-27 (1.4.0): `TOP`/`t` = the board's top open task, `top` = load and memory; `HELP` lists both.

# 9 [idea] Hebrew transliteration as an AUM layer beyond PIE
Seen 2026-12-26 on worship-song subtitles. One line shows five layers: Hebrew script `אני כל כך אוהב אותך`, a Cyrillic
transliteration `АНИ КОЛЬ КАХ ОhЭВ ОТХА`, a Russian gloss `(я так люблю Тебя)`, a Latin transliteration
`ANI KOL KACH OHEV OTCHA` and an English gloss `(so much, love You)`. This is the same stacking as AUM: a dense
source form, a romanized ASCII form and a meaning line. But Hebrew is Semitic, so it takes the idea past the
Proto-Indo-European (PIE) realm AUM has assumed so far (AUM as the computable counterpart of Vedic Sanskrit, formal
and natural at once).
Why it fits:
- Roots. Hebrew builds words from consonant roots (א-ה-ב, '-h-b, love → `ohev`) poured into fixed patterns, much like
  Sanskrit dhātus. That maps cleanly onto short AUM words plus modifiers.
- Abjad. The script writes consonants and leaves vowels optional, like terse AUM words (`DF`, `DU`, `ST`).
- Lossy alphabets. The Cyrillic line has to borrow Latin `h` (`ОhЭВ`) because Cyrillic has no /h/, which is the same
  pressure ASCII puts on AUM.
Direction (Benjamin, 2026-12-26): the main inspiration is IAST, i.e. learning Sanskrit with only lower ASCII at minimum
but without any precision loss. IAST itself needs diacritics (ā, ṭ, ś); the lossless lower-ASCII schemes are
Harvard-Kyoto, ITRANS and SLP1 (one ASCII character per phoneme, fully reversible). Hebrew's counterpart is
Michigan-Claremont, an ASCII-only scheme for the Hebrew Bible. Transformations are automatic where trivially derivable
(e.g. pointed script ↔ scheme), otherwise LLM in the loop (e.g. restoring vowels in unpointed Hebrew such as the
subtitle above).
Common pattern: every non-Latin (or diacritic-heavy) tradition grew its own lossless ASCII scheme. Benjamin's
language timeline, with the scheme for each:
- Latin (length diacritics, ā): macrons; ASCII by doubling, Velthuis-style (`aa`).
- Koine Greek: Beta Code (TLG), pure ASCII for polytonic Greek.
- Classical and Modern Hebrew: Michigan-Claremont; unpointed modern text needs vowel restoration (LLM).
- Sanskrit: Harvard-Kyoto, SLP1 (also ITRANS, Velthuis); IAST as the precise, diacritic reference.
- Hindi, Bengali: same Brahmic machinery, ITRANS or ASCII forms of ISO 15919.
- Japanese: wāpuro romaji (keyboard kana input, `ou` for ō) vs Hepburn with macrons.
Still open: pick or define AUM's scheme per language, and where the rule lives (grammar.md form vs spec.md note).
Other non-PIE languages to check: Arabic, Chinese radicals.

# 10 [open] For Alethe: externalize and anonymize UPPERCASE-register knowledge into AUM
Added 2026-12-26. Once prompted with a good example, an agent answered `TOP` with a clean markdown block, and since then
the UPPERCASE register (`LS`, `CAT`, ...) mostly just worked by analogy. That knowledge lives only in the agent's
context, so new sessions, summaries or other models can drift. Goal: move it into this repo so every agent starts from
the same anchors.
- Collect the UPPERCASE words answered well (start with `TOP` and its markdown block), plus any inferred conventions.
- Anonymize: no private names, paths, repos, task contents or personal data; use neutral placeholder examples.
- Propose them for `aum/aum-data/words.md` as `(proposal)` entries, each with one short canonical example of the
  output shape.
- Note anything that is really a rule, not a word, for `spec.md` / `grammar.md`.
Rules: case is register (spec item 1): lowercase = the literal shell command or closest analog, UPPERCASE = LLM
register. Agent readings stay proposals until Benjamin confirms. Nothing from private agent workspaces goes public as is.
Consequence to check: the Python shell may only need the lowercase layer, leaving UPPERCASE to the agent.

# 11 [open] Evaluate a public/private repo split
Added 2026-12-26. AUM has grown three layers: the agent protocol (spec, skill), the Python shell, and the language
project ("ASCII Ursprache": IAST-style lossless ASCII across scripts, #9). Consider the same split as particle-fluids:
a private `aum-dev` for development, TASKS.md, research and vision notes and raw agent material before anonymizing,
and this public repo for the spec, skill, releases and site. #10 would then be the publish step from dev to public:
anonymized and confirmed first. If adopted, move #9 and #10 (and this entry) to the dev repo.

# 12 [DONE 2026-12-29] am: multi-word arguments
Added 2026-12-26. How to handle multi-word arguments in am dense mode? Options:
- Quoted strings: `;g "foo bar"` → `RG foo bar`
- Backslash escape: `;g foo\ bar` → `RG foo bar`
- Current: each space-separated token is processed independently
Decide and document in `am.md`. The current tokenizer supports quotes and backslash escapes but hasn't been tested.
Done 2026-12-29: quotes are the form (`;g "foo bar"` → `RG foo bar`, covered by `am test`). Backslash-space is not used: `\` is the reserved backtrack adverb (#16). Unquoted spaces still split tokens. Documented in `am.md`.

# 13 [done] am: composition semantics
Added 2026-12-26. Should am composition (like K's right-to-left evaluation) be strict or permissive?
Example: `;?*` could mean "lookup the name of the top item" (strict, requires stack/context) or just expand to
`def TOP` (permissive, plain string substitution). Currently permissive. K-like strict composition would need
a type system (stack items, strings, commands) and runtime state.
Resolved 2026-12-26: **strict if no LLM is involved**. Errors now report position: `FAIL at position N: ...`.
Invalid arguments to dyadic primitives and orphan adverbs fail early. Permissive expansion remains for the
string-substitution layer since the LLM reading is downstream.

# 14 [done] am: adverbs (fold, backtrack)
Added 2026-12-26. K has adverbs (`/` fold, `\` scan, `'` each) that modify primitives. Would they be useful for AUM?
Example: `;?/words` = "fold def over words" = define each word in a list. This is scope creep for the initial version
but could add power for scripting. Record interest or not here.
Resolved 2026-12-26: **`/` fold implemented, `\` backtrack reserved**.
- `/` fold: runs the verb repeatedly until output stops changing or max 20 iterations, prints final result only.
  Only iterable primitives accept it (`>` MORE, `n` NEXT). Non-iterable primitives FAIL strictly.
- `\` backtrack: reserved for Factor-inspired stack backtracking. Semantics not yet specified — FAILs strictly
  with message referencing TASKS #16. Owner has been using `\` for "some kind of underspecified backtracking".
- Scan (`\` showing each step) removed in favor of backtrack semantics.

# 15 [done] am: escape for literal semicolon
Added 2026-12-26. Should `;;` be an escape for a literal `;` at the start of a line? Currently not implemented.
Edge case: a user wants to start a message with `;` without entering dense mode. `;;foo` could expand to `;foo`.
Resolved 2026-12-26: **implemented**. `;;` at line start unescapes to `;`. `is_am_line(';;\foo')` returns False;
`unescape(';;\foo')` returns `;\foo`. Useful when the user's line happens to start with semicolon + primitive char.

# 16 [open] am: backtrack adverb semantics
Added 2026-12-26. The `\` adverb is reserved for Factor-inspired backtracking in the stack aspect of AUM.
Owner's description: "some kind of underspecified backtracking" that has been used without clearly thought-through
semantics. Currently FAILs strictly with a message directing here.

**Candidate definition** (status: awaiting owner decision):
- `\` bare = reject the last reading and take the next candidate in AUM's fixed resolve order / DWIM ranking
  (Prolog/amb-style backtracking to the last choice point, deterministic because the order is fixed)
- `\N` = back N steps and restore prior state (regex backreference flavour)
- No candidates left = strict FAIL

**Roots** (as owner weighed them):
- **Factor** (likely): `\ word` pushes a word without executing; backtrack vocab amb/fail
- **Prolog** (very interesting): an AUM inspiration not yet visible in practice; unification and choice points
- **Regex backreferences** (plausible): `\1`, `\2` etc. referring back to captured groups

To specify before implementing:
- How does `\` interact with AUM's resolve order (dictionary tier → words.md → grammar.md)?
- What constitutes a "choice point" in AUM's execution model?
- How does state restoration work with the stack registers (A, U, M)?
- Edge cases: backtrack at top level, backtrack through side effects

# 17 [DONE 2026-12-27] Lowercase `cat FILE` maps to SHOW instead of real cat
Added 2026-12-27 (v1.3.1). `aum cat tasks.md` run in the repo root gives:
```
FAIL · SHOW
tasks: no such spec
```
Expected per the spec's case rule: lowercase `cat` is the actual bash `cat` (or the closest analog), so it should print the file; `CAT` is the higher register. Also, `tasks.md` vs `TASKS.md`: on a case-sensitive FS real cat would fail too, so decide whether the closest analog may match case-insensitively when exactly one file matches. Lowercase sibling of #3.
Done 2026-12-27 (1.4.0): lowercase `cat` is cat (read-only, confined); exact name first, else one case-insensitive match (`.md` optional) noted `(matched TASKS.md)`, two matches FAIL with both; `CAT` stays the higher register.

# 18 [DONE 2026-12-29] Approve the local harness backend allowlist
Approved backends are Codex, Grok Build and Claude Code. Codex already uses the
[local app-server over stdio](https://learn.chatgpt.com/docs/app-server)
in [PR #29](https://github.com/bwasty/aum/pull/29). See #19 and #20 for the remaining adapters.

Agents can implement, review and test these adapters locally without another design approval. Each adapter launches its
official CLI as a child process. The CLI owns sign-in, credentials, billing, sandboxing and permission decisions. AUM
shows approval requests and returns the user's answer to the originating session. Surface authentication and quota
failures, and ask before switching backends or using paid extra usage. Keep the scope to user-driven local sessions.

For each adapter, test prompt streaming, approval responses and interruption against a protocol stub. When the CLI is
available and signed in, run one small read-only live turn. Run the existing shared fixtures, Rust tests and Clippy.

# 19 [open] Add the Grok Build adapter over ACP
Use the official [`grok agent stdio` interface](https://docs.grok.com/build/agents-window/integrations/jetbrains)
and expose it as `aum --agent grok`. Put shared ACP handling behind the existing backend interface and use the Grok Build
CLI's login. Done when a local prompt streams its reply and the harness can show and answer a native tool permission
request, interrupt the turn and record the transcript. Follow #18.

# 20 [later] Add the Claude Code adapter once the harness is stable
Expose Claude Code as `aum --agent claude` using the unmodified
[Claude Code CLI in print mode](https://code.claude.com/docs/en/headless)
with stream JSON and its documented permission-host interface. Use the user's existing CLI sign-in for local testing.
Done when the adapter handles streamed replies, an inline tool permission request, interruption and the session
transcript. Follow #18 and check [Anthropic's integration terms](https://code.claude.com/docs/en/legal-and-compliance)
before advertising subscription support in a public integration.

# 21 [review 2026-12-29] FDE prototypes (#35 MCP, #36 evals, #37 desk)
From Sage's list (claw mailbox 2026-12-29-1925): 1 MCP server (TypeScript), 2 eval harness, 3 desk (Tauri). Merged by Benjamin 18:37-18:41 without CI (CI covers Rust only; the token can't edit workflows). Alethe's review: all three build and test (MCP 25/25, evals 33/33 + 61/61 mock, desk TS 21/21; desk's Tauri build untested, needs macOS). Consolidation in PR `prototypes-consolidate`: MCP on the Rust `aum` binary (no Python), evals gain `claude-cli`/`codex-cli` providers (subscription login, no API keys), Rust `--json` now returns `EXIT` for `)))` like aum.py (fixture json.exit).

# 22 [open] MCP approvals must reach the human
`aum_approve` currently accepts a confirmation string from the model and executes nothing. Route approvals through MCP elicitation (or rely on the client's tool-permission prompt) so `.`/`..`/`...` and "confirm in words" come from the person. Then make approved actions actually run.

# 23 [decided 2026-12-29] One Tauri window, opened by `aum ui`
Benjamin: "for now i want one tauri window triggered by aum ui that is most fitting to the xAI job requirements" (#23 desk vs aum ui: "dunno, don't care"). So: `desk/` (Tauri 2 + TypeScript, Rust core via aul) becomes the `aum ui` window; PR #34 (Wry/Tao) stays open as reference, unmerged. Work: #24.

# 24 [open] `aum ui` = the desk window as an agent workbench (FDE fit)
Fit to the SpaceXSI Forward Deployed Engineer listing: agents and tool-calling, approvals, evals, tracing, MCP, TypeScript, production quality.
1. `aum ui` launches the desk app (binary on PATH or a `ui` feature); Linux/container: "not built with ui".
2. Harness pane: the #97 session engine (Codex app-server over stdio) in the window: streamed replies, inline tool calls with approve/decline (`.` `..` `...` buttons), interrupt, sessions as JSONL.
3. Trace pane: per turn latency, tokens, tool calls, approvals; export a run as JSON.
4. Evals pane: run `evals/` cases with `claude-cli`/`codex-cli`, show pass rate, safety violations, p50/p95.
5. MCP: the window lists the `mcp/` server's tools and can call them.
Brew follow-up (Claw #93): ship the macOS `aum-desk` binary alongside `aum` in the formula, or provide a cask with the desk binary on PATH. The Linux formula can keep shipping the CLI alone.
Keep the existing palette, history, stage view. Tauri build on the Mac only. Done when Benjamin runs `aum ui`, has one agent turn with an approval, sees its trace, and runs a small eval from the window.

# 25 [done 2026-12-29] The window hosts the phone app (`aum serve`)
Benjamin: PWA for all phones, APK retired for now; "the window takes over the hosting and serves /app/ over Tailscale ... let's just resolve that immediately". Rust `aum serve [--port N]`: the Workbench's host contract (GET /app/ embedded PWA files, POST /command = `aum --json LINE`, probe page, 127.0.0.1 only, Host/Origin checks, AUM_UI_ALLOW_HOST). `aum ui` on macOS starts it in the background unless port 8765 already answers. The Python Workbench stays for the Python release. Not ported: the Workbench's own desktop page (DIFF/review UI) and `--ws` workspaces.

