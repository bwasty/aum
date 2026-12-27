"""aum ui: open the Workbench in the browser.

  aum ui [view]                    start workbench.py on 127.0.0.1 if needed, open http://127.0.0.1:8765/#view
  aum ui --ws NAME [view]          the same in a workspace (workspaces.md in the private home; aum_ws.py)
  aum ui DIR [view]                DIR as the scope; a DIR holding several git repos is an ad-hoc workspace
  aum ui --static [view]           open workbench.html as a file (previews only, no server)
  aum ui stop                      stop the server aum ui started

Stdlib only, Python 3.9+, macOS/Windows/Linux. The server binds 127.0.0.1 only (workbench.py's own bind).
The launch directory is the Workbench scope. A different directory restarts the server.
State: $AUM_STATE (default ~/.aum_state)/ui.json (pid, port, flags) and ui.log (the server's output).
$AUM_UI_PORT overrides the port (default 8765). $AUM_BROWSER=echo (or none) prints the URL without opening it.
Returns (code, text) in the AUM output style.
"""
import difflib, http.client, json, os, signal, subprocess, sys, time, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE / "workbench.html"
SERVER = HERE / "workbench.py"
VIEWS = ("diff", "composer", "review", "live")  # workbench.html's routes
NEEDS = {}  # a view that needs a server mode turns it on (none in this edition)
FLAGS = ()
USAGE = "ui [view] [--ws NAME | DIR] · ui --static [view] · ui stop"


def state_dir():
    return Path(os.path.expanduser(os.environ.get("AUM_STATE", "~/.aum_state")))


def port():
    return int(os.environ.get("AUM_UI_PORT", "8765"))


def load():
    try:
        return json.loads((state_dir() / "ui.json").read_text())
    except (OSError, ValueError):
        return None


def probe(p, timeout=1.0):
    """True if a Workbench answers GET / on 127.0.0.1:p (http.client: no proxy, no pid tricks; works on Windows)."""
    try:
        c = http.client.HTTPConnection("127.0.0.1", p, timeout=timeout)
        c.request("GET", "/")
        r = c.getresponse()
        ok = r.status == 200 and b" Workbench</title>" in r.read(4096)  # any edition's title: "<name> Workbench"
        c.close()
        return ok
    except (OSError, http.client.HTTPException):
        return False


def open_url(url):
    if os.environ.get("AUM_BROWSER", "").lower() in ("echo", "none"):
        return "printed"
    return "opened" if webbrowser.open(url) else "printed"


def kill(pid):
    try:
        os.kill(pid, signal.SIGTERM)  # Windows: TerminateProcess
    except (OSError, ValueError):
        pass


def stop():
    s = load()
    if not s or not probe(s["port"]):
        (state_dir() / "ui.json").unlink(missing_ok=True)  # a stale record
        return "PARTIAL", "PARTIAL · ui stop\nnothing running"
    kill(s["pid"])
    for _ in range(50):
        if not probe(s["port"], 0.2):
            break
        time.sleep(0.1)
    else:
        return "FAIL", f"FAIL · ui stop · {s['pid']} pid still answers on {s['port']}"
    (state_dir() / "ui.json").unlink(missing_ok=True)
    return "OK", f"OK · ui stop\n{s['pid']} pid · {s['port']} port · stopped"


def start(p, flags, root, ws=None):
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    log = d / "ui.log"
    kw = {}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    with open(log, "w") as out:
        proc = subprocess.Popen([sys.executable, "-B", str(SERVER), "--port", str(p), "--root", str(root), *flags,
                                 *(["--ws", ws] if ws else [])], cwd=str(HERE),
                                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **kw)
    for _ in range(100):
        if probe(p, 0.2):
            (d / "ui.json").write_text(json.dumps({"pid": proc.pid, "port": p, "flags": flags, "root": str(root),
                                                   "ws": ws}))
            return proc.pid, None
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    else:
        kill(proc.pid)
    lines = [l for l in log.read_text(errors="replace").splitlines() if l.strip()]
    return None, (lines[-1] if lines else f"no answer on 127.0.0.1:{p}")


def ui(rest=""):
    words = rest.split()
    if words[:1] == ["stop"]:
        return stop() if len(words) == 1 else ("FAIL", f"FAIL · ui stop · takes no arguments · {USAGE}")
    ws = None
    if "--ws" in words:
        i = words.index("--ws")
        if i + 1 >= len(words):
            return "FAIL", f"FAIL · ui --ws · needs a NAME · {USAGE}"
        ws = words[i + 1]
        words = words[:i] + words[i + 2:]
    static = "--static" in words
    flags = [w for w in FLAGS if w in words]
    other = [w for w in words if w not in FLAGS and w != "--static"]
    scope = None
    dirs = [w for w in other if w not in VIEWS and os.path.isdir(os.path.expanduser(w))]
    if dirs:  # ui DIR: that folder is the scope; one with several git repos is an ad-hoc workspace
        scope = Path(os.path.expanduser(dirs[0])).resolve()
        other = [w for w in other if w != dirs[0]]
    import aum_ws
    if ws is None and scope is not None and aum_ws.is_multi(str(scope)):
        ws = str(scope)
    if ws is not None:
        w, why = aum_ws.select(ws)
        if w is None:
            return "FAIL", f"FAIL · ui · {why}"
        ws = w.paths[0] if w.adhoc else w.name
    bad = [w for w in other if w.startswith("-")]
    if bad or len(other) > 1:
        return "FAIL", f"FAIL · ui · unknown argument {(bad or other[1:])[0]} · {USAGE}"
    view = other[0] if other else "composer"
    if view and view not in VIEWS:
        near = difflib.get_close_matches(view, VIEWS + ("stop",), n=1, cutoff=0.5)
        return "FAIL", (f"FAIL · ui · unknown view {view} · "
                        + (f"did you mean {near[0]}?" if near else "views: " + " ".join(VIEWS)))
    frag = "#" + view if view else ""
    if static:
        url = PAGE.as_uri() + frag
        return "OK", f"OK · ui\n{url}\nstatic · {open_url(url)}"
    if NEEDS.get(view) and NEEDS[view] not in flags:
        flags.append(NEEDS[view])
    flags = [f for f in FLAGS if f in flags]
    root = scope or Path.cwd().resolve()
    p, s, how = port(), load(), "running"
    if s and probe(s["port"]) and (s.get("root") != str(root) or s.get("ws") != ws
                                   or not set(flags) <= set(s.get("flags", []))):
        flags = [f for f in FLAGS if f in set(flags) | set(s.get("flags", []))]
        code, message = stop()  # restart for the requested scope and union of modes
        if code == "FAIL":
            return code, message
        s = None
    if s and probe(s["port"]):
        pid, p, flags = s["pid"], s["port"], s.get("flags", [])
    else:
        pid, why = start(p, flags, root, ws)
        if pid is None:
            return "FAIL", f"FAIL · ui · server did not start: {why}"
        how = "started"
    url = f"http://127.0.0.1:{p}/{frag}"
    mode = (" · " + " ".join(flags) if flags else "") + (f" · ws {Path(ws).name if os.path.isabs(ws) else ws}" if ws else "")
    return "OK", f"OK · ui\n{url}\n{pid} pid · {how}{mode} · {open_url(url)}"
