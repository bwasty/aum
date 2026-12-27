#!/usr/bin/env python3
"""Serve the read-only chat-shell workbench on loopback."""
import argparse
from html import escape
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ALIASES = {"review", "view", "re", "r"}
MAX_DIFF = 2_000_000
MAX_REVIEW = 40_000
FAVORITES = {"ls", "rg", "log", "show"}


def git(repo, *args, check=True):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", str(repo), *args],
        capture_output=True, text=True, errors="replace", timeout=15, env=env,
    )
    if check and result.returncode:
        raise ValueError(result.stderr.strip() or "Git could not read this revision.")
    return result


def commit(repo, ref):
    return git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").stdout.strip()


def review(root, args):
    if not 1 <= len(args) <= 2:
        raise ValueError("Use r <repo> [file | revision | A..B].")
    repo = (root / args[0]).resolve()
    if not repo.is_relative_to(root) or not repo.is_dir() or not (repo / ".git").exists():
        raise ValueError(f"Choose a Git repository inside {root}.")
    if Path(git(repo, "rev-parse", "--show-toplevel").stdout.strip()).resolve() != repo:
        raise ValueError("Choose the repository root.")
    target = args[1] if len(args) == 2 else ""
    switches = ["--no-ext-diff", "--no-textconv", "--no-color", "--no-renames",
                "--src-prefix=a/", "--dst-prefix=b/", "--submodule=short"]
    paths = []
    if ".." in target and not (repo / target).exists():
        match = re.fullmatch(r"(.+?)(\.{2,3})([^.].*)", target)
        if not match:
            raise ValueError("Use two revisions, for example HEAD~1..HEAD.")
        left, operator, right = match.groups()
        start, end = commit(repo, left), commit(repo, right)
        if operator == "...":
            start = git(repo, "merge-base", start, end).stdout.strip()
        command = ["diff", *switches, start, end, "--"]
    elif target and (git(repo, "ls-files", "--error-unmatch", "--", ":(literal)" + target, check=False).returncode == 0
                     or (repo / target).exists()):
        if not (repo / target).resolve().is_relative_to(repo):
            raise ValueError("Choose a path inside the repository.")
        paths = [":(literal)" + target]
        command = ["diff", *switches, "HEAD", "--", *paths]
    elif target:
        command = ["show", "--format=", *switches, commit(repo, target), "--"]
    else:
        command = ["diff", *switches, "HEAD", "--"]
    patch = git(repo, *command).stdout
    if len(patch) > MAX_DIFF:
        raise ValueError("Diff is too large for the workbench. Select a file or smaller range.")
    return {
        "status": "OK" if patch else "PARTIAL", "heading": "Repository review",
        "context": f"{repo.relative_to(root)} · {target or 'tracked changes against HEAD'}",
        "patch": patch, "message": "No changes in this selection.", "kind": "patch",
    }


def shell_result(workspace, line):
    with tempfile.TemporaryDirectory(prefix="chatsh-workbench-") as directory:
        env = dict(os.environ, CHATSH_ROOT=str(workspace),
                   CHATSH_HISTORY=str(Path(directory) / "history"), CHATSH_PAGE="100000",
                   CHATSH_SPEC_REPO=str(workspace))
        result = subprocess.run([sys.executable, "-I", str(HERE / "chatsh.py"), "--route", line],
                                env=env, cwd=workspace, capture_output=True,
                                text=True, timeout=65, check=False)
    if result.returncode == 3:
        raise ValueError("Use the short command form. HELP lists the arguments.")
    if result.returncode:
        raise ValueError("Chat shell could not run the command.")
    status, _, body = result.stdout.partition("\n")
    return status.split(" · ")[0], body.strip()


def aum_line(root, workspace, state, line, ws=None, session=None):
    """any other composer line runs as one aum one-shot (aum.py --json). aum's Shell computes the suggestion
    (did-you-mean, MORE, the command's next step), so the UI never re-implements it. State (history, MORE pages)
    lives in the server's scratch dir. No agent turns: no TTY and no AUM_AGENT_YES, so aum's y/N gate refuses."""
    if line.split()[0] == "ui":
        raise ValueError("ui: the Workbench is already open here. Use aum ui in a terminal.")
    env = {k: v for k, v in os.environ.items() if k != "AUM_AGENT_YES"}
    env.update(CHATSH_HISTORY=str(Path(state) / "history"), AUM_HISTFILE=str(Path(state) / "aum_history"))
    env.pop("CHATSH_PAGE", None)  # aum pages as it does off a terminal; the rest is a MORE away
    if workspace is not None:
        env["AUM_ROOT"] = str(workspace)
    for key in ("AUM_WS", "AUM_PROJECT"):
        env.pop(key, None)
    if ws:  # aum ui --ws NAME: every line runs in that workspace, in the project the last cd chose
        env["AUM_WS"] = ws
        if session is not None and session.get("project"):
            env["AUM_PROJECT"] = session["project"]
    result = subprocess.run([sys.executable, "-I", "-B", str(HERE / "aum.py"), "--json", line],
                            env=env, cwd=root, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=65, check=False)
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError) as error:
        raise ValueError("aum returned no result.") from error
    first, _, body = data["text"].partition("\n")
    status = data["code"] if data["code"] in ("OK", "PARTIAL", "FAIL") else "OK"  # EXIT: the shell's own bye
    context = "aum"
    if ws and session is not None:  # the server keeps the session's project (one user): cd sticks
        session["project"] = data.get("project")
        context = f"aum · ~/{session['project']}" if session["project"] else "aum · ~"
    return {"status": status, "kind": "text", "heading": first, "context": context,
            "message": body.strip(), "suggestion": data.get("suggestion") or None}


def command(root, workspace, line, state=None, ws=None, session=None):
    words = shlex.split(line)
    if not words:
        raise ValueError("Enter DIFF or r <repo>.")
    head, separator, argument = words[0].partition(":")
    if separator:
        words[1:1] = [argument]
    if head.casefold() in ALIASES:
        return review(root, words[1:])
    if head.casefold() in FAVORITES and not ws:  # in a workspace LS/RG/... are aum's (the project's scope)
        status, body = shell_result(root, line)
        return {"status": status, "kind": "text", "heading": f"{status} · {head.upper()}",
                "context": str(root), "message": body}
    if state is not None:
        return aum_line(root, workspace, state, line, ws, session)
    raise ValueError("Try DIFF, r, LS, RG, LOG, or SHOW.")


# The aum app (PWA, phone live mode): GET /app/ serves the app's page, engine and PWA files from app/,
# same origin as POST /command. Flat names only, one fixed folder, a fixed type list (no traversal, no listing).
APP_DIRS = (HERE / "app",)
APP_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
             ".webmanifest": "application/manifest+json", ".png": "image/png"}
APP_CSP = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self'; "
           "manifest-src 'self'; worker-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
           "frame-ancestors 'none'")


def app_file(name):
    """(path, content type) for GET /app/<name>, or None. '' is index.html."""
    name = name or "index.html"
    suffix = Path(name).suffix
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*\.[a-z]+", name) or suffix not in APP_TYPES:
        return None
    for folder in APP_DIRS:
        path = (folder / name).resolve()
        if path.parent == folder.resolve() and path.is_file():
            return path, APP_TYPES[suffix]
    return None


def origin_ok(origin, host, loopback, allow):
    """POST /command: no Origin (native client) or the loopback page; a browser on an AUM_UI_ALLOW_HOST name only
    as https://<that name>, and only when the Host header is that same name (the PWA served from /app/)."""
    return origin is None or origin == f"http://{loopback}" or (host in allow and origin == f"https://{host}")


def allowed_hosts(value):
    """Extra Host headers POST /command accepts (the phone app over `tailscale serve`); off when empty."""
    return tuple(h for h in (part.strip() for part in value.split(",")) if h and not any(c.isspace() for c in h))


class Workbench(BaseHTTPRequestHandler):
    def respond(self, status, content_type, body, csp=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", csp or
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/app":
            self.send_response(301)
            self.send_header("Location", "/app/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path.startswith("/app/"):
            found = app_file(path[len("/app/"):])
            if found is None:
                self.send_error(404)
            else:
                self.respond(200, found[1], found[0].read_bytes(), APP_CSP)
            return
        if path != "/":
            self.send_error(404)
            return
        page = (HERE / "workbench.html").read_bytes()
        scope = escape(str(self.server.repo_root), quote=True)
        page = page.replace(b'data-scope=""', f'data-scope="{scope}"'.encode(), 1)
        self.respond(200, "text/html; charset=utf-8", page)

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        # AUM_UI_ALLOW_HOST (comma list, default empty) also accepts these Host headers, for the phone app
        # behind `tailscale serve`: a native client (no Origin), or the PWA from /app/ on that same https name.
        # Any other browser Origin (github.io, another tailnet name, http://) stays refused.
        allow = getattr(self.server, "allow_hosts", ())
        if (self.path != "/command" or self.headers.get("Host") not in (host, *allow)
                or not origin_ok(self.headers.get("Origin"), self.headers.get("Host"), host, allow)
                or self.headers.get_content_type() != "application/json"):
            self.send_error(403)
            return
        line, action = None, "command"
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("Enter a command under 4 KB.")
            payload = json.loads(self.rfile.read(length))
            line = payload.get("line") if isinstance(payload, dict) else None
            if not isinstance(line, str):
                raise ValueError("Enter a command.")
            if payload.get("scope", str(self.server.repo_root)) != str(self.server.repo_root):
                raise ValueError("The Workbench scope changed. Reload this page before running commands.")
            action = payload.get("action", "command")
            if action == "command":
                with self.server.session_lock:
                    result = command(self.server.repo_root, self.server.workspace, line, self.server.aum_state,
                                     self.server.ws, self.server.session)
            else:
                raise ValueError("Unknown request.")
        except (ValueError, UnicodeError, subprocess.SubprocessError) as error:
            word = (line.split()[0].partition(":")[0] if action == "command" and isinstance(line, str)
                    and line.split() else action if isinstance(action, str) else "command")
            result = {"status": "FAIL", "heading": f"FAIL · {word}", "message": str(error)}
        result.setdefault("suggestion", None)
        self.respond(200, "application/json; charset=utf-8", json.dumps(result, ensure_ascii=False).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="Repository scope (default: the current directory)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--ws", help="Workspace: a NAME in workspaces.md or a directory of git repos")
    options = parser.parse_args()
    root = (options.root or Path.cwd()).expanduser().resolve()
    if not root.is_dir():
        parser.error(f"repository scope does not exist: {root}")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # aum ui stop: leave through the cleanup below
    with ThreadingHTTPServer(("127.0.0.1", options.port), Workbench) as server, \
            tempfile.TemporaryDirectory(prefix="workbench-aum-") as aum_state:
        server.aum_state = aum_state  # the composer's aum history, MORE pages and suggestion
        server.repo_root = root
        server.workspace = None
        server.ws = options.ws
        server.session = {"project": None}  # the Workbench session's cwd in the workspace (cd NAME / cd ~)
        server.session_lock = threading.Lock()
        server.allow_hosts = allowed_hosts(os.environ.get("AUM_UI_ALLOW_HOST", ""))
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
