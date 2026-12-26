#!/usr/bin/env python3
"""am: AUM Minimal — K-inspired dense core for AUM.

Each primitive is a single ASCII character that expands mechanically to an existing AU/M word.
Entry: a line starting with ';' is in dense mode.

Usage:
  am expand LINE   show the AU/M expansion (no execution)
  am prims         print the primitive table
  ;LINE            (via aum shell) run LINE in dense mode
"""

import os
import re

HERE = os.path.dirname(os.path.realpath(__file__))

AM_PRIMS = {
    '.': {'m': '.', 'd': None, 'src': 'grammar: approve'},
    ':': {'m': '::', 'd': None, 'src': 'grammar: colon-cascade'},
    '-': {'m': 'd', 'd': None, 'src': 'grammar: stack d (drop)'},
    'q': {'m': 'q', 'd': None, 'src': 'grammar: q (quit)'},
    '>': {'m': 'MORE', 'd': None, 'src': 'words: MORE'},
    '*': {'m': 'TOP', 'd': None, 'src': 'words: TOP PER PAGE'},
    'n': {'m': 'NEXT', 'd': None, 'src': 'chatsh: NEXT'},
    '?': {'m': 'HELP', 'd': 'def', 'src': 'aum: def, chatsh: HELP'},
    '!': {'m': 'SHOW', 'd': 'SHOW', 'src': 'chatsh: SHOW'},
    '+': {'m': None, 'd': 'a:', 'src': 'chatsh: ADD (key a)'},
    '~': {'m': 'UNDO', 'd': None, 'src': 'chatsh: UNDO'},
    'l': {'m': 'LS', 'd': 'LS', 'src': 'chatsh: LS'},
    'g': {'m': None, 'd': 'RG', 'src': 'chatsh: RG'},
    's': {'m': 'STATUS', 'd': None, 'src': 'chatsh: STATUS'},
    'd': {'m': 'DIFF', 'd': 'DIFF', 'src': 'chatsh: DIFF'},
    '#': {'m': 'summary', 'd': None, 'src': 'aum: summary'},
    '@': {'m': 'HUD', 'd': 'HUD', 'src': 'aum: HUD'},
    'h': {'m': 'HELP', 'd': 'HELP', 'src': 'chatsh: HELP'},
    't': {'m': 'TIME', 'd': None, 'src': 'chatsh: TIME'},
    'p': {'m': 'PS', 'd': None, 'src': 'chatsh: PS'},
    'f': {'m': 'DF', 'd': None, 'src': 'chatsh: DF'},
}


def is_am_line(line):
    """True if LINE is a dense am-line (starts with ';')."""
    return line.lstrip().startswith(';')


def tokenize(line):
    """Split an am-line into tokens: primitives and arguments.
    
    Returns [(type, value), ...] where type is 'prim' or 'arg'.
    Handles quoted strings and backslash escapes.
    """
    s = line.lstrip()
    if s.startswith(';'):
        s = s[1:]
    tokens = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch in AM_PRIMS:
            tokens.append(('prim', ch))
            i += 1
        elif ch == '"':
            j = i + 1
            while j < len(s) and s[j] != '"':
                if s[j] == '\\' and j + 1 < len(s):
                    j += 2
                else:
                    j += 1
            arg = s[i + 1:j].replace('\\"', '"').replace('\\\\', '\\')
            tokens.append(('arg', arg))
            i = j + 1
        elif ch == '\\' and i + 1 < len(s):
            tokens.append(('arg', s[i + 1]))
            i += 2
        else:
            j = i
            while j < len(s) and not s[j].isspace() and s[j] not in AM_PRIMS and s[j] != '"':
                if s[j] == '\\' and j + 1 < len(s):
                    j += 2
                else:
                    j += 1
            arg = s[i:j].replace('\\ ', ' ')
            tokens.append(('arg', arg))
            i = j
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
    
    return True, ' '.join(parts)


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
Approval   .   single approve    Flow    > MORE   * TOP   n NEXT
Stack      - drop   + add   ~ undo       Query   ? def/HELP   ! SHOW
Shell      l LS   g RG   s STATUS        AUM     # summary   @ HUD
Git        d DIFF                        Exit    q quit
Time/load  t TIME   p PS   f DF          Help    h HELP

Entry: ;LINE runs LINE in dense mode
Expand: am expand LINE shows the AU/M form without running it
"""


def run_command(args):
    """Run an am subcommand: expand, prims, cheat.
    
    Returns (code, text) like aum commands.
    """
    if not args:
        return "FAIL", "FAIL · am · needs a subcommand: am expand LINE | am prims | am cheat"
    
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
    
    if cmd == 'help':
        return "OK", f"OK · am help\n{__doc__.strip()}"
    
    return "FAIL", f"FAIL · am {cmd} · unknown subcommand (expand | prims | cheat | help)"


if __name__ == "__main__":
    import sys
    code, text = run_command(sys.argv[1:])
    print(text)
    sys.exit(0 if code == "OK" else 2)
