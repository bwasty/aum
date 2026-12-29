#!/usr/bin/env python3
"""am: AUM Minimal — K-inspired dense core for AUM.

Each primitive is a single ASCII character that expands mechanically to an existing AU/M word.
Entry: a line starting with ';' is in dense mode. ';;' at line start = literal ';' (not dense).

Usage:
  am expand LINE   show the AU/M expansion (no execution)
  am prims         print the primitive table
  am validate      check that all expansion targets exist in their sources
  ;LINE            (via aum shell) run LINE in dense mode
"""

import os
import re

HERE = os.path.dirname(os.path.realpath(__file__))

AM_PRIMS = {
    '.': {'m': '.', 'd': None, 'src': 'grammar', 'targets': ['.']},
    ':': {'m': '::', 'd': None, 'src': 'grammar', 'targets': ['::']},
    '-': {'m': 'd', 'd': None, 'src': 'grammar', 'targets': ['d']},
    'q': {'m': 'q', 'd': None, 'src': 'grammar', 'targets': ['q']},
    '>': {'m': 'MORE', 'd': None, 'src': 'chatsh', 'targets': ['MORE']},
    '*': {'m': 'TOP', 'd': None, 'src': 'chatsh', 'targets': ['TOP']},
    'n': {'m': 'NEXT', 'd': None, 'src': 'chatsh', 'targets': ['NEXT']},
    '?': {'m': 'HELP', 'd': 'def', 'src': 'chatsh+aum', 'targets': ['HELP', 'def']},
    '!': {'m': 'SHOW', 'd': 'SHOW', 'src': 'chatsh', 'targets': ['SHOW']},
    '+': {'m': None, 'd': 'a:', 'src': 'chatsh', 'targets': ['ADD']},
    'l': {'m': 'LS', 'd': 'LS', 'src': 'chatsh', 'targets': ['LS']},
    'g': {'m': None, 'd': 'RG', 'src': 'chatsh', 'targets': ['RG']},
    's': {'m': 'STATUS', 'd': None, 'src': 'chatsh', 'targets': ['STATUS']},
    'd': {'m': 'DIFF', 'd': 'DIFF', 'src': 'chatsh', 'targets': ['DIFF']},
    '#': {'m': 'summary', 'd': None, 'src': 'aum', 'targets': ['summary']},
    '@': {'m': 'HUD', 'd': 'HUD', 'src': 'aum', 'targets': ['HUD']},
    't': {'m': 'TOP', 'd': None, 'src': 'chatsh', 'targets': ['TOP']},
    'p': {'m': 'PS', 'd': None, 'src': 'chatsh', 'targets': ['PS']},
    'f': {'m': 'DF', 'd': None, 'src': 'chatsh', 'targets': ['DF']},
}

ADVERBS = {
    '/': 'fold',      # repeat until output stops changing, max 20, final result only
    '\\': 'backtrack', # reserved: Factor-inspired backtracking, semantics not yet specified
}

ADVERB_MAX_ITER = 20  # max iterations for fold loops

ITERABLE_PRIMS = {'>',  'n'}  # primitives that accept /fold adverb (MORE, NEXT)


def is_am_line(line):
    """True if LINE is a dense am-line (starts with ';' but not ';;')."""
    s = line.lstrip()
    return s.startswith(';') and not s.startswith(';;')


def is_literal_escape(line):
    """True if LINE starts with ';;' (escape to literal ';' line)."""
    return line.lstrip().startswith(';;')


def unescape_literal(line):
    """Remove one ';' from ';;' escape at line start."""
    s = line.lstrip()
    if s.startswith(';;'):
        return s[1:]
    return line


def strip_comment(line):
    """Strip ' //' inline comment from line. Returns (code, comment) where comment is None or the text after //."""
    idx = line.find(' //')
    if idx >= 0:
        return line[:idx], line[idx+3:].strip() or None
    return line, None


def tokenize(line):
    """Split an am-line into tokens: primitives, adverbs, and arguments.
    
    Returns [(type, value, pos), ...] where type is 'prim', 'adverb', or 'arg'.
    pos is the character position for error reporting.
    
    Rules:
    - ' //' to end of line is a comment (stripped before parsing)
    - Punctuation primitives are always recognized
    - Letter primitives are recognized at word boundaries (start of line or after whitespace)
    - After a primitive: '/' or '\\' is an adverb (postfix modifier)
    - After a primitive WITH a dyadic form: the rest of the word is its argument
    - After a primitive with NO dyadic form: continue parsing primitives
    - Quoted strings preserve their contents literally
    """
    s = line.lstrip()
    if s.startswith(';'):
        s = s[1:]
    s, _ = strip_comment(s)  # strip comment before tokenizing
    tokens = []
    i = 0
    expect_arg = False
    last_was_prim = False
    
    while i < len(s):
        ch = s[i]
        
        if ch.isspace():
            i += 1
            last_was_prim = False
            continue
        
        if ch in ADVERBS and last_was_prim:
            tokens.append(('adverb', ch, i))
            i += 1
            last_was_prim = False
            continue
        
        if ch == '"':
            j = i + 1
            while j < len(s) and s[j] != '"':
                if s[j] == '\\' and j + 1 < len(s):
                    j += 2
                else:
                    j += 1
            arg = s[i + 1:j].replace('\\"', '"').replace('\\\\', '\\')
            tokens.append(('arg', arg, i))
            i = j + 1
            expect_arg = False
            last_was_prim = False
            continue
        
        if expect_arg:
            j = i
            while j < len(s) and not s[j].isspace():
                if s[j] in AM_PRIMS and not s[j].isalpha():
                    break
                if s[j] in ADVERBS:
                    break
                j += 1
            if j > i:
                tokens.append(('arg', s[i:j], i))
            i = j
            expect_arg = False
            last_was_prim = False
            continue
        
        if ch in ADVERBS:
            tokens.append(('adverb', ch, i))
            i += 1
            last_was_prim = False
            continue
        
        is_punct_prim = ch in AM_PRIMS and not ch.isalpha()
        is_letter_prim = ch in AM_PRIMS and ch.isalpha()
        
        if is_punct_prim or is_letter_prim:
            tokens.append(('prim', ch, i))
            prim_info = AM_PRIMS[ch]
            has_dyadic = prim_info['d'] is not None
            i += 1
            last_was_prim = True
            
            if i < len(s) and s[i] in ADVERBS:
                continue
            
            if i < len(s) and not s[i].isspace():
                if has_dyadic:
                    j = i
                    while j < len(s) and not s[j].isspace():
                        if s[j] in AM_PRIMS and not s[j].isalpha():
                            break
                        if s[j] in ADVERBS:
                            break
                        j += 1
                    if j > i:
                        tokens.append(('arg', s[i:j], i))
                        i = j
                        last_was_prim = False
            elif has_dyadic:
                expect_arg = True
        else:
            j = i
            while j < len(s) and not s[j].isspace():
                if s[j] in AM_PRIMS and not s[j].isalpha():
                    break
                if s[j] in ADVERBS:
                    break
                j += 1
            if j > i:
                tokens.append(('arg', s[i:j], i))
            i = j
            expect_arg = False
            last_was_prim = False
    
    return tokens


def expand(line):
    """Expand an am-line to its AU/M form. Strict: malformed lines FAIL with position.
    
    Returns (ok, result) where ok is True on success, False on error.
    result is the expanded AU/M line or an error message with position.
    Comments ( // to end of line) are preserved as trailing comments in output.
    """
    # Extract comment before parsing
    code_part = line.lstrip()
    if code_part.startswith(';'):
        code_part = code_part[1:]
    code_part, comment = strip_comment(code_part)
    
    tokens = tokenize(line)
    if not tokens:
        return False, "FAIL at position 0: empty am-line"
    
    parts = []
    i = 0
    while i < len(tokens):
        typ, val, pos = tokens[i]
        
        if typ == 'prim':
            prim = AM_PRIMS[val]
            adverb = None
            i += 1
            
            if i < len(tokens) and tokens[i][0] == 'arg':
                if prim['d'] is None:
                    return False, f"FAIL at position {pos}: primitive '{val}' has no dyadic form (cannot take argument)"
                arg = tokens[i][1]
                if prim['d'].endswith(':'):
                    cmd = prim['d'] + arg
                else:
                    cmd = prim['d'] + ' ' + arg
                i += 1
            else:
                if prim['m'] is None:
                    return False, f"FAIL at position {pos}: primitive '{val}' has no monadic form (argument required)"
                cmd = prim['m']
            
            if i < len(tokens) and tokens[i][0] == 'adverb':
                adverb = tokens[i][1]
                adv_pos = tokens[i][2]
                i += 1
                if adverb == '\\':
                    return False, f"FAIL at position {adv_pos}: `\\` (backtrack) is reserved, semantics not yet specified, see TASKS #16"
                if val not in ITERABLE_PRIMS:
                    return False, f"FAIL at position {adv_pos}: primitive '{val}' cannot take adverb '{adverb}' (not iterable; only {', '.join(sorted(ITERABLE_PRIMS))} accept /fold)"
            
            if adverb:
                parts.append(f"{cmd} /fold (until fixed point, max {ADVERB_MAX_ITER})")
            else:
                parts.append(cmd)
        
        elif typ == 'adverb':
            return False, f"FAIL at position {pos}: adverb '{val}' must follow a primitive"
        
        elif typ == 'arg':
            return False, f"FAIL at position {pos}: unexpected argument '{val}' (no preceding primitive)"
        
        else:
            return False, f"FAIL at position {pos}: unknown token type '{typ}'"
    
    result = ' '.join(parts)
    result = ' '.join(result.split())
    if comment:
        result = f"{result}  // {comment}"
    return True, result


def parse(line):
    """Parse an am-line into execution instructions.
    
    Returns (ok, result) where:
    - On success: ok=True, result is a list of dicts with keys:
      - 'cmd': the AU/M command to run
      - 'adverb': None or 'fold'
    - On error: ok=False, result is the error message.
    """
    tokens = tokenize(line)
    if not tokens:
        return False, "FAIL at position 0: empty am-line"
    
    instructions = []
    i = 0
    while i < len(tokens):
        typ, val, pos = tokens[i]
        
        if typ == 'prim':
            prim = AM_PRIMS[val]
            adverb = None
            i += 1
            
            if i < len(tokens) and tokens[i][0] == 'arg':
                if prim['d'] is None:
                    return False, f"FAIL at position {pos}: primitive '{val}' has no dyadic form (cannot take argument)"
                arg = tokens[i][1]
                if prim['d'].endswith(':'):
                    cmd = prim['d'] + arg
                else:
                    cmd = prim['d'] + ' ' + arg
                i += 1
            else:
                if prim['m'] is None:
                    return False, f"FAIL at position {pos}: primitive '{val}' has no monadic form (argument required)"
                cmd = prim['m']
            
            if i < len(tokens) and tokens[i][0] == 'adverb':
                adv_char = tokens[i][1]
                adv_pos = tokens[i][2]
                i += 1
                if adv_char == '\\':
                    return False, f"FAIL at position {adv_pos}: `\\` (backtrack) is reserved, semantics not yet specified, see TASKS #16"
                if val not in ITERABLE_PRIMS:
                    return False, f"FAIL at position {adv_pos}: primitive '{val}' cannot take adverb '{adv_char}' (not iterable; only {', '.join(sorted(ITERABLE_PRIMS))} accept /fold)"
                adverb = 'fold'
            
            instructions.append({'cmd': cmd, 'adverb': adverb, 'prim': val})
        
        elif typ == 'adverb':
            return False, f"FAIL at position {pos}: adverb '{val}' must follow a primitive"
        
        elif typ == 'arg':
            return False, f"FAIL at position {pos}: unexpected argument '{val}' (no preceding primitive)"
        
        else:
            return False, f"FAIL at position {pos}: unknown token type '{typ}'"
    
    return True, instructions


def validate_prims():
    """Validate that all AM_PRIMS targets exist in their declared sources.
    
    Returns (ok, messages) where ok is True if all valid, messages is a list of findings.
    """
    messages = []
    all_ok = True
    
    grammar_path = os.path.join(HERE, 'aum-data', 'grammar.md')
    words_path = os.path.join(HERE, 'aum-data', 'words.md')
    chatsh_path = os.path.join(HERE, 'chatsh.py')
    aum_path = os.path.join(HERE, 'aum.py')
    
    grammar_text = open(grammar_path, encoding='utf-8').read() if os.path.exists(grammar_path) else ''
    words_text = open(words_path, encoding='utf-8').read() if os.path.exists(words_path) else ''
    chatsh_text = open(chatsh_path, encoding='utf-8').read() if os.path.exists(chatsh_path) else ''
    aum_text = open(aum_path, encoding='utf-8').read() if os.path.exists(aum_path) else ''
    
    chatsh_commands = set(re.findall(r'"([A-Z]+)":\s*\{', chatsh_text))
    chatsh_keys = set(re.findall(r'define_key\(KEYMAP,\s*"(\w)"', chatsh_text))
    aum_words = set(re.findall(r'"(\w+)":\s*(?:summary|define|hud_cmd|skill_cmd|am_cmd)', aum_text))
    
    for ch, p in sorted(AM_PRIMS.items()):
        src = p['src']
        targets = p['targets']
        
        for target in targets:
            found = False
            
            if 'grammar' in src:
                if target in grammar_text or f'"{target}"' in grammar_text or f"({target}" in grammar_text:
                    found = True
            
            if 'words' in src:
                if f'**{target}**' in words_text or f'`{target}`' in words_text:
                    found = True
            
            if 'chatsh' in src:
                if target.upper() in chatsh_commands or target.lower() in chatsh_keys:
                    found = True
                if target == 'ADD' and 'a' in chatsh_keys:
                    found = True
            
            if 'aum' in src:
                if target.lower() in aum_words or target in aum_words:
                    found = True
            
            if found:
                messages.append(f"OK   '{ch}' → {target} (found in {src})")
            else:
                messages.append(f"FAIL '{ch}' → {target} (NOT found in {src})")
                all_ok = False
    
    return all_ok, messages


def prims_table():
    """Return the primitive table as a formatted string."""
    lines = ["| Prim | Monadic | Dyadic | Source |",
             "|------|---------|--------|--------|"]
    for ch, p in sorted(AM_PRIMS.items(), key=lambda x: (x[1]['src'], x[0])):
        m = p['m'] if p['m'] else '—'
        d = p['d'] + ' X' if p['d'] else '—'
        lines.append(f"| `{ch}` | `{m}` | `{d}` | {p['src']} |")
    lines.append("")
    lines.append("**Adverbs** (postfix after primitive):")
    lines.append("| Adverb | Name | Meaning |")
    lines.append("|--------|------|---------|")
    lines.append("| `/` | fold | repeat until fixed point (max 20) |")
    lines.append("| `\\` | backtrack | **reserved** (TASKS #16) |")
    return '\n'.join(lines)


def cheat_sheet():
    """Return a compact cheat sheet."""
    return """am cheat sheet
─────────────
Approval   .   approve           Flow    > MORE   * TOP   n NEXT
Stack      - drop   + add        Query   ? def/HELP   ! SHOW
Shell      l LS   g RG   s STATUS        AUM     # summary   @ HUD
Git        d DIFF                        Exit    q quit
Tasks      t TOP (tasks)         Load    p PS   f DF   (top: load)

Adverb: >/ or n/ = fold (repeat until fixed point, max 20)
        \\ = backtrack (reserved, TASKS #16)
Comment: // to end of line     Escape: ;; at start = literal ;
REPL: am (no args) = dense mode, \\cmd = plain AUM, q = quit
"""


EXAMPLES = [
    # Basic primitives
    (';s', 'STATUS'),
    (';?foo', 'def foo'),
    (';g pat', 'RG pat'),
    (';g "foo bar"', 'RG foo bar'),
    (';!spec', 'SHOW spec'),
    (';.', '.'),
    (';-', 'd'),
    (';>', 'MORE'),
    (';#', 'summary'),
    (';l', 'LS'),
    (';l aum', 'LS aum'),
    (';q', 'q'),
    (';t', 'TOP'),
    (';p', 'PS'),
    (';f', 'DF'),
    (';n', 'NEXT'),
    (';*', 'TOP'),
    (';+item', 'a:item'),
    (';@', 'HUD'),
    # Composition: primitives without dyadic forms chain
    (';*n', 'TOP NEXT'),
    (';s>', 'STATUS MORE'),
    (';sn', 'STATUS NEXT'),
    (';l>', 'LS MORE'),
    (';*>', 'TOP MORE'),
    (';.-', '. d'),
    # /fold adverb (iterable prims only: >, n)
    (';>/', f'MORE /fold (until fixed point, max {ADVERB_MAX_ITER})'),
    (';n/', f'NEXT /fold (until fixed point, max {ADVERB_MAX_ITER})'),
    # Comments: ' //' to end of line
    (';s> // status then more', 'STATUS MORE  // status then more'),
    (';# // just a summary', 'summary  // just a summary'),
]


def test_examples():
    """Test all documented examples. Returns (ok, messages)."""
    messages = []
    all_ok = True
    
    for dense, expected in EXAMPLES:
        ok, result = expand(dense)
        if ok and result == expected:
            messages.append(f"OK   {dense} → {result}")
        else:
            messages.append(f"FAIL {dense} → expected '{expected}', got '{result if ok else 'ERROR: ' + result}'")
            all_ok = False
    
    if not is_am_line(';;foo'):
        messages.append("OK   ;;foo is NOT an am-line (literal escape)")
    else:
        messages.append("FAIL ;;foo should NOT be an am-line")
        all_ok = False
    
    if is_am_line(';foo'):
        messages.append("OK   ;foo IS an am-line")
    else:
        messages.append("FAIL ;foo should be an am-line")
        all_ok = False
    
    if unescape_literal(';;foo') == ';foo':
        messages.append("OK   ;;foo unescapes to ;foo")
    else:
        messages.append(f"FAIL ;;foo should unescape to ;foo, got '{unescape_literal(';;foo')}'")
        all_ok = False
    
    # Backtrack adverb must FAIL
    ok, result = expand(';n\\')
    if not ok and 'backtrack' in result and 'TASKS #16' in result:
        messages.append("OK   ;n\\ FAILs (backtrack reserved)")
    else:
        messages.append(f"FAIL ;n\\ should FAIL with backtrack message, got '{result}'")
        all_ok = False
    
    # Non-iterable with /fold must FAIL
    ok, result = expand(';?foo/')
    if not ok and 'not iterable' in result:
        messages.append("OK   ;?foo/ FAILs (? not iterable)")
    else:
        messages.append(f"FAIL ;?foo/ should FAIL (? not iterable), got '{result}'")
        all_ok = False
    
    return all_ok, messages


def run_command(args):
    """Run an am subcommand: expand, prims, cheat, validate, test.
    
    Returns (code, text) like aum commands.
    """
    if not args:
        return None, None
    
    cmd = args[0].lower()
    rest = ' '.join(args[1:]) if len(args) > 1 else ''
    
    if cmd == 'expand':
        if not rest:
            return "FAIL", "FAIL · am expand · needs a dense line: am expand ;s"
        line = rest if rest.startswith(';') else ';' + rest
        ok, result = expand(line)
        if ok:
            return "OK", f"OK · am expand\n{line}\n→ {result}"
        return "FAIL", f"FAIL · am expand · {result}"
    
    if cmd == 'prims':
        return "OK", f"OK · am prims\n{prims_table()}"
    
    if cmd == 'cheat':
        return "OK", f"OK · am cheat\n{cheat_sheet()}"
    
    if cmd == 'validate':
        ok, messages = validate_prims()
        code = "OK" if ok else "FAIL"
        return code, f"{code} · am validate\n" + '\n'.join(messages)
    
    if cmd == 'test':
        ok, messages = test_examples()
        code = "OK" if ok else "FAIL"
        return code, f"{code} · am test · {sum(1 for m in messages if m.startswith('OK'))}/{len(messages)} passed\n" + '\n'.join(messages)
    
    if cmd == 'help':
        return "OK", f"OK · am help\n{__doc__.strip()}"
    
    return "FAIL", f"FAIL · am {cmd} · unknown subcommand (expand | prims | cheat | validate | test | help)"


PROMPT = "am> "
HISTFILE = os.path.expanduser(os.environ.get("AM_HISTFILE", "~/.am_history"))


def setup_readline():
    """Set up readline for history and completion."""
    try:
        import readline
    except ImportError:
        return None
    try:
        readline.read_history_file(HISTFILE)
    except (FileNotFoundError, OSError):
        pass
    readline.set_history_length(1000)
    
    def complete(text, state):
        if state == 0:
            matches = [p for p in AM_PRIMS if p.startswith(text)]
            return matches[0] if matches else None
        return None
    readline.set_completer(complete)
    if "libedit" in (readline.__doc__ or ""):
        readline.parse_and_bind("bind ^I rl_complete")
    else:
        readline.parse_and_bind("tab: complete")
    
    import atexit
    def save():
        try:
            readline.write_history_file(HISTFILE)
        except OSError:
            pass
    atexit.register(save)
    return readline


def repl():
    """Interactive am REPL. Every line is dense mode (no ; prefix needed).
    
    Escapes:
    - Lines starting with \\ are passed to aum as plain AUM commands.
    - q quits.
    """
    import sys
    sys.path.insert(0, HERE)
    try:
        import aum
    except ImportError:
        print("FAIL · am REPL requires aum.py in the same directory", file=sys.stderr)
        return 2
    
    tty = sys.stdin.isatty()
    shell = aum.make_shell(show_hud=tty and sys.stdout.isatty(), color=tty and not os.environ.get("NO_COLOR"))
    setup_readline()
    
    if shell.hud:
        aum.hud_redisplay(shell)
    
    while True:
        try:
            line = input(PROMPT) if tty else sys.stdin.readline()
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print("^C")
            continue
        
        if not tty and not line:
            break
        
        line = line.rstrip('\n')
        s = line.strip()
        
        if not s:
            continue
        
        if s == 'q':
            break
        
        if s.startswith('\\'):
            result = shell.command(s[1:], print)
        else:
            ok, expanded = expand(';' + s)
            if not ok:
                print(f"FAIL · am · {expanded}")
                continue
            print(f"→ {expanded}")
            result = shell.command(expanded, print)
        
        if result and result[0] == 'EXIT':
            break
    
    return 0


def main(argv):
    """Main entry point. REPL if no args, else run subcommand."""
    if len(argv) <= 1:
        return repl()
    
    code, text = run_command(argv[1:])
    if code is None:
        return repl()
    print(text)
    return 0 if code == "OK" else 2


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv))
