#!/usr/bin/env python3
"""am: AUM Minimal — K-inspired dense core for AUM.

Each primitive is a single ASCII character that expands mechanically to an existing AU/M word.
Entry: a line starting with ';' is in dense mode.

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
    't': {'m': 'TIME', 'd': None, 'src': 'chatsh', 'targets': ['TIME']},
    'p': {'m': 'PS', 'd': None, 'src': 'chatsh', 'targets': ['PS']},
    'f': {'m': 'DF', 'd': None, 'src': 'chatsh', 'targets': ['DF']},
}


def is_am_line(line):
    """True if LINE is a dense am-line (starts with ';')."""
    return line.lstrip().startswith(';')


def tokenize(line):
    """Split an am-line into tokens: primitives and arguments.
    
    Returns [(type, value), ...] where type is 'prim' or 'arg'.
    
    Rules:
    - Punctuation primitives are always recognized
    - Letter primitives are recognized at word boundaries (start of line or after whitespace)
    - After a primitive WITH a dyadic form: the rest of the word (up to whitespace or punct prim) is its argument
    - After a primitive with NO dyadic form: continue parsing (next char could be another primitive)
    - After whitespace following a dyadic primitive: the next word is its argument
    - Quoted strings preserve their contents literally
    """
    s = line.lstrip()
    if s.startswith(';'):
        s = s[1:]
    tokens = []
    i = 0
    expect_arg = False  # True after whitespace following a dyadic primitive
    
    while i < len(s):
        ch = s[i]
        
        if ch.isspace():
            i += 1
            continue
        
        if ch == '"':
            j = i + 1
            while j < len(s) and s[j] != '"':
                if s[j] == '\\' and j + 1 < len(s):
                    j += 2
                else:
                    j += 1
            arg = s[i + 1:j].replace('\\"', '"').replace('\\\\', '\\')
            tokens.append(('arg', arg))
            i = j + 1
            expect_arg = False
            continue
        
        if expect_arg:
            j = i
            while j < len(s) and not s[j].isspace():
                if s[j] in AM_PRIMS and not s[j].isalpha():
                    break
                j += 1
            if j > i:
                tokens.append(('arg', s[i:j]))
            i = j
            expect_arg = False
            continue
        
        is_punct_prim = ch in AM_PRIMS and not ch.isalpha()
        is_letter_prim = ch in AM_PRIMS and ch.isalpha()
        
        if is_punct_prim or is_letter_prim:
            tokens.append(('prim', ch))
            prim_info = AM_PRIMS[ch]
            has_dyadic = prim_info['d'] is not None
            i += 1
            
            if i < len(s) and not s[i].isspace():
                if has_dyadic:
                    j = i
                    while j < len(s) and not s[j].isspace():
                        if s[j] in AM_PRIMS and not s[j].isalpha():
                            break
                        j += 1
                    if j > i:
                        tokens.append(('arg', s[i:j]))
                        i = j
                # else: no dyadic form, continue parsing (next char checked in next iteration)
            elif has_dyadic:
                expect_arg = True
        else:
            j = i
            while j < len(s) and not s[j].isspace():
                if s[j] in AM_PRIMS and not s[j].isalpha():
                    break
                j += 1
            if j > i:
                tokens.append(('arg', s[i:j]))
            i = j
            expect_arg = False
    
    return tokens


def expand(line):
    """Expand an am-line to its AU/M form.
    
    Returns (ok, result) where ok is True on success, False on error.
    result is the expanded AU/M line or an error message.
    """
    tokens = tokenize(line)
    if not tokens:
        return False, "empty am-line"
    
    parts = []
    i = 0
    while i < len(tokens):
        typ, val = tokens[i]
        if typ == 'prim':
            prim = AM_PRIMS[val]
            if i + 1 < len(tokens) and tokens[i + 1][0] == 'arg':
                if prim['d'] is None:
                    return False, f"primitive '{val}' has no dyadic form (no argument allowed)"
                arg = tokens[i + 1][1]
                if prim['d'].endswith(':'):
                    parts.append(prim['d'] + arg)
                else:
                    parts.append(prim['d'] + ' ' + arg)
                i += 2
            else:
                if prim['m'] is None:
                    return False, f"primitive '{val}' has no monadic form (argument required)"
                parts.append(prim['m'])
                i += 1
        else:
            return False, f"unexpected argument '{val}' (no primitive)"
    
    result = ' '.join(parts)
    result = ' '.join(result.split())
    return True, result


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
    return '\n'.join(lines)


def cheat_sheet():
    """Return a compact cheat sheet."""
    return """am cheat sheet
─────────────
Approval   .   approve           Flow    > MORE   * TOP   n NEXT
Stack      - drop   + add        Query   ? def/HELP   ! SHOW
Shell      l LS   g RG   s STATUS        AUM     # summary   @ HUD
Git        d DIFF                        Exit    q quit
Time/load  t TIME   p PS   f DF

REPL: am (no args) starts dense mode, every line is am, \\cmd escapes to AUM
One-shot: am expand LINE | am prims | am cheat | am validate | am test
"""


EXAMPLES = [
    # Basic primitives
    (';s', 'STATUS'),
    (';?foo', 'def foo'),
    (';g pat', 'RG pat'),
    (';!spec', 'SHOW spec'),
    (';.', '.'),
    (';-', 'd'),
    (';>', 'MORE'),
    (';#', 'summary'),
    (';l', 'LS'),
    (';l aum', 'LS aum'),
    (';q', 'q'),
    (';t', 'TIME'),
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
    
    return all_ok, messages


def run_command(args):
    """Run an am subcommand: expand, prims, cheat, validate, test.
    
    Returns (code, text) like aum commands.
    """
    if not args:
        return None, None  # signal to start REPL
    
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
    
    Escape: lines starting with \\ are passed to aum as plain AUM commands.
    q quits.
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
