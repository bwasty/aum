"""aum test stress [name]: run every fixture dir under $AUM_STRESS_DIR that has a `check` file.
One line each: PASS|FAIL · name · reason. No model anywhere. Fixtures stay outside the repo (private).

check file, `key: value` lines:
  kind: ocr        image: FILE   want: w1 w2 ...   absent: phrase     (OCR via rapidocr in $AUM_OCR_PYTHON)
  kind: translit   file: FILE    (sections [deva] [iast-sandhi] [iast-perf]; # lines are comments)
"""
import difflib, os, re, subprocess

import aum_translit as tl

ALLOWED = {("ir", "y"): "sandhi y↔ir", ("y", "ir"): "sandhi y↔ir"}  # residual variants that keep a pass


def read_check(d):
    c = {}
    for line in open(os.path.join(d, "check"), encoding="utf-8"):
        k, sep, v = line.partition(":")
        if sep and not line.startswith("#"):
            c[k.strip()] = v.strip()
    return c


def ocr_python(d):
    d = os.path.realpath(d)  # fixtures reached via the XDG symlink still find the venv above the real dir
    p = os.environ.get("AUM_OCR_PYTHON")
    while not p and d != os.path.dirname(d):
        cand = os.path.join(d, ".venv-stt", "bin", "python")
        p = cand if os.path.isfile(cand) else None
        d = os.path.dirname(d)
    return p


def check_ocr(d, c):
    py = ocr_python(d)
    if not py:
        return False, "no OCR python (set AUM_OCR_PYTHON to a python with rapidocr)"
    r = subprocess.run([py, "-I", "-c", "import sys; from rapidocr import RapidOCR; print('\\n'.join(RapidOCR()(sys.argv[1]).txts))",
                        os.path.join(d, c["image"])], capture_output=True, text=True, timeout=300)
    if r.returncode:
        return False, "OCR failed: " + (r.stderr.strip().splitlines() or ["?"])[-1]
    text = r.stdout.lower()
    words, want = set(re.findall(r"[a-z]+", text)), c.get("want", "").split()
    hits, missing = [w for w in want if w in words], [w for w in want if w not in words]
    marker = c.get("absent", "").lower()
    present = bool(marker) and marker in " ".join(text.split())
    why = f"vocab hits {len(hits)}/{len(want)} ({' '.join(hits)})" + (f", missing {' '.join(missing)}" if missing else "")
    why += f" · marker \"{marker}\" " + ("PRESENT: same title, other work not detected" if present else "absent: title collision detected")
    return not missing and not present, why


def sections(path):
    s, cur = {}, None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        m = re.match(r"^\[([\w-]+)\]", line)
        if m:
            cur = m.group(1); s[cur] = []
        elif cur and line.strip() and not line.startswith("#"):
            s[cur].append(line)
    return {k: "\n".join(v) for k, v in s.items()}


STAGES = (("lowercase", lambda t: t.lower()), ("anusvāra ṃ→m at word end", lambda t: re.sub(r"ṃ(?![\w'])", "m", t)),
          ("verse number", lambda t: re.sub(r"[0-9]", "", t)), ("compound spacing", lambda t: re.sub(r"[\s-]+", "", t)))


def ndiff(a, b):
    return [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]


def variants(a, b):
    """(classes named, unexplained residual) for A vs B through the normalization stages."""
    size = lambda x, y: sum(max(i2 - i1, j2 - j1) for _, i1, i2, j1, j2 in ndiff(x, y))  # differing characters
    named, before = [], size(a, b)
    for name, f in STAGES:
        a, b = f(a), f(b)
        after = size(a, b)
        if after < before and name != "lowercase":
            named.append(name)
        before = after
    rest = []
    for tag, i1, i2, j1, j2 in ndiff(a, b):
        cls = ALLOWED.get((a[i1:i2], b[j1:j2]))
        if cls and cls not in named:
            named.append(cls)
        elif not cls:
            rest.append(f"{a[i1:i2] or '∅'}↔{b[j1:j2] or '∅'}")
    return named, rest


def check_translit(d, c):
    s = sections(os.path.join(d, c["file"]))
    miss = [k for k in ("deva", "iast-sandhi", "iast-perf") if k not in s]
    if miss:
        return False, "missing section " + " ".join(miss)
    deva = tl.translit(s["deva"])
    n1, r1 = variants(deva, s["iast-sandhi"])
    n2, r2 = variants(s["iast-perf"], s["iast-sandhi"])
    ok = not r1 and not r2
    why = ("deva≡iast-sandhi" if not r1 else "deva≠iast-sandhi: " + ", ".join(r1)) + (f" ({', '.join(n1)})" if n1 else "")
    why += " · iast-perf vs sandhi: " + (", ".join(n2) or "identical") + (" · unexplained: " + ", ".join(r2) if r2 else "")
    return ok, why


KINDS = {"ocr": check_ocr, "translit": check_translit}


def default_dir():
    """XDG default, so no env var is needed once the fixtures (or a symlink) live there."""
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "aum", "stress")


def run(args):
    root = os.environ.get("AUM_STRESS_DIR") or default_dir()
    if not os.path.isdir(root):
        return "FAIL", f"FAIL · test stress · set AUM_STRESS_DIR to the fixtures dir (kept outside the repo; default {root})"
    names = sorted(n for n in os.listdir(root) if os.path.isfile(os.path.join(root, n, "check")))
    if args:
        names = [n for n in names if n in args] or args
    lines, failed = [], 0
    for n in names:
        d = os.path.join(root, n)
        if not os.path.isfile(os.path.join(d, "check")):
            lines.append(f"FAIL · {n} · no such fixture (or no check file)"); failed += 1; continue
        c = read_check(d)
        fn = KINDS.get(c.get("kind"))
        try:
            ok, why = fn(d, c) if fn else (False, f"unknown kind: {c.get('kind')}")
        except Exception as e:  # a broken fixture is a FAIL line, never a traceback
            ok, why = False, f"{type(e).__name__}: {e}"
        failed += not ok
        lines.append(f"{'PASS' if ok else 'FAIL'} · {n} · {why}")
    if not lines:
        return "PARTIAL", "PARTIAL · test stress · no fixture with a check file"
    code = "OK" if not failed else ("PARTIAL" if failed < len(lines) else "FAIL")
    return code, f"{code} · test stress · {len(lines) - failed}/{len(lines)} pass\n" + "\n".join(lines)
