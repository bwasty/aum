"""forest LINE: every strictly possible derivation of each word, as a parse forest.

Generate-and-test, generation part only: the grammar enumerates, nothing is chosen and no model is called.
Per word, every branch that holds (order = the resolve order, then the rest):
  step0   a label of the last output       alias   the alias layer rewrites it
  command a chat-shell command / key / aum word            tier    each def hit: local, glossary, grammar,
  case    another case form (case carries meaning)                 man, dictionary, accepted
  typo    a close neighbour in the vocabulary (difflib)    void    nothing holds: void-function (the LLM call site)
Render: org outline (--brief: one line per word with branch kinds) (heading per word, :PROPERTIES: with the branch count) or SVG (--svg FILE).
Judge hook: prune(forest, keep) may only drop branches; it can never add one (checked). Not wired to any model.
"""
import difflib, html, re

KINDS = ("step0", "alias", "command", "tier", "case", "typo", "void")


def branches(word, A, frame=None):
    """[(kind, source, reading)] for WORD. A = the aum module (its resolvers)."""
    out = []
    for key, label, item in frame or []:
        if key == word:
            out.append(("step0", f"last output label {label}", item))
    exp = A.aum_alias.expand(word, A.aum_alias.table(A.ROOT))
    if exp != word:
        out.append(("alias", "alias table", f"{word} → {exp}"))
    kl, p = A.chatsh.key_lookup(word), A.chatsh.parse(word)
    if word in A.AUM_WORDS:
        out.append(("command", "aum word", A.AUM_HELP.get(word, word)))
    elif kl:
        out.append(("command", "chat-shell key", f"{word} → {kl[1]}"))
    elif p and (p[0] in A.chatsh.COMMANDS or p[0] in A.chatsh.EXIT_WORDS):
        key = [k for k, c in A.chatsh.KEYMAP.items() if c == p[0]]
        how = f" (key {key[0]} only)" if A.chatsh.COMMANDS.get(p[0], {}).get("key_only") and key else ""
        out.append(("command", "chat-shell command" + how, p[0] if p[0] == word else f"{word} → {p[0]}"))
    groups = A.def_groups(word) if hasattr(A, "def_groups") else [  # def_groups: aum's own resolve order, if it has one
        ("", A.aum_define.local_hits(A.ROOT, word, A.GLOSSARY)), ("", A.glossary_hits(word)), ("", A.grammar_hits(word)),
        ("", A.man_hits(word)), ("", A.dict_hits(word)), ("", A.accepted_hits(word))]
    for _, hs in groups:
        for src, label, text in hs:
            out.append(("tier", f"{src} · {label}", " ".join(str(text).split())))
    for c in A.other_cases(word):
        out.append(("case", "case form", f"{c} (a different word: case carries meaning)"))
    vocab = sorted(set(A.command_words()) | set(A.term_words()) | {n for _, _, b, _ in A.chatsh.glossary_entries()
                                                                    for n in A.chatsh.glossary_names(b, keep_case=True)})
    for n in difflib.get_close_matches(word, [v for v in vocab if v != word], n=3, cutoff=0.75):
        out.append(("typo", "vocabulary neighbour", f"{word} ≈ {n}"))
    if not out:
        out.append(("void", "no rule holds", "void-function (judge / LLM call site)"))
    return out


def forest(line, A, frame=None):
    return [(w, branches(w, A, frame)) for w in line.split()]


def prune(f, keep):
    """The judge hook: KEEP(word, branch) -> bool. Drops branches only; adding one raises."""
    out = [(w, [b for b in bs if keep(w, b)]) for w, bs in f]
    for (w, bs), (_, kept) in zip(f, out):
        if any(b not in bs for b in kept):
            raise ValueError(f"judge added a branch to {w}: a judge may only prune")
    return out


def org(line, f):
    out = [f"#+TITLE: forest · {line}", f"#+PROPERTY: words {len(f)} · branches {sum(len(bs) for _, bs in f)}"]
    for w, bs in f:
        out += [f"* {w}", ":PROPERTIES:", f":BRANCHES: {len(bs)}",
                f":KINDS: {' '.join(k for k in KINDS if any(b[0] == k for b in bs))}", ":END:"]
        out += [f"** {k} · {src}\n   {reading}" for k, src, reading in bs]
    return "\n".join(out)


def svg(line, f):
    """A left-to-right tree: line -> words -> branches. Deterministic, no external fonts or scripts."""
    rows, y, edges = [], 0, []
    words = []
    for w, bs in f:
        top = y
        for k, src, reading in bs:
            rows.append((y, f"{k} · {src}: {reading}"[:110], k)); y += 1
        words.append((w, (top + y - 1) / 2, top, y - 1))
    h = max(y, 1) * 22 + 20
    esc = lambda s: html.escape(s, quote=True)  # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 {h}" width="1100" height="{h}" '
           'font-family="monospace" font-size="12">',
           f'<text x="8" y="{(max(y, 1) * 22) / 2 + 14}">{esc(line)}</text>']
    color = {"void": "#b00", "typo": "#a60", "case": "#06a", "step0": "#070"}
    for w, mid, a, b in words:
        wy = mid * 22 + 14
        out.append(f'<path d="M150 {(max(y, 1) * 22) / 2 + 10} L200 {wy - 4}" stroke="#888" fill="none"/>')
        out.append(f'<text x="205" y="{wy}" font-weight="bold">{esc(w)}</text>')
        for r in range(a, b + 1):
            ry, text, k = rows[r]
            out.append(f'<path d="M{215 + 8 * len(w)} {wy - 4} L330 {ry * 22 + 10}" stroke="#bbb" fill="none"/>')
            out.append(f'<text x="335" y="{ry * 22 + 14}" fill="{color.get(k, "#000")}">{esc(text)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def brief(f):
    return "\n".join(f"{w:<10} {len(bs):>2} · " + " ".join(f"{k}{'×' + str(c) if c > 1 else ''}" for k in KINDS
                                                       for c in [sum(1 for b in bs if b[0] == k)] if c) for w, bs in f)


def run(rest, A):
    """forest LINE [--brief] [--svg FILE]: the org outline (--brief: one line per word); --svg also writes the tree."""
    short = " --brief" in " " + rest
    rest = re.sub(r"(^|\s)--brief(?=\s|$)", " ", rest)
    m = re.search(r"\s--svg\s+(\S+)\s*$", " " + rest)
    path = m.group(1) if m else None
    line = re.sub(r"\s*--svg\s+\S+\s*$", "", rest).strip()
    if not line:
        return "FAIL", "FAIL · forest · needs a line: forest WORDS [--svg FILE]"
    f = forest(line, A, A.aum_alias.load_frame(A.FRAME_FILE))
    n, voids = sum(len(bs) for _, bs in f), sum(1 for _, bs in f if bs[0][0] == "void")
    head = f"OK · forest · {len(f)} word{'s' * (len(f) != 1)} · {n} branches · {voids} void"
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(svg(line, f) + "\n")
        head += f" · svg {path}"
    return "OK", head + "\n" + (brief(f) if short else org(line, f))
