"""Smoke tests for the Rust-only M3 CLI features (no user files or models)."""
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import struct
import sys
import subprocess
import tempfile
import termios
import time

REPO = Path(__file__).resolve().parents[1]
BIN = REPO / "rs" / "target" / "release"


def run(env, *args, tool="aum", cwd=None):
    return subprocess.run([BIN / tool, *args], env=env, cwd=cwd,
                          text=True, capture_output=True, timeout=10)


def check_pty(env, tool, keys, expected, recalled, *args):
    master, slave = pty.openpty()
    original = termios.tcgetattr(slave)
    proc = subprocess.Popen([BIN / tool, *args], stdin=slave, stdout=slave,
                            stderr=slave, env=env)
    data = b""

    def wait_for(needle):
        nonlocal data
        deadline = time.monotonic() + 5
        while needle not in data and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                data += os.read(master, 65536)
        assert needle in data, (tool, needle, data)

    try:
        wait_for((tool + "> ").encode())
        os.write(master, keys)
        wait_for(expected)
        # Wait for the next prompt before recalling, not the command's output.
        time.sleep(0.25)
        data = b""
        os.write(master, b"\x1b[A")
        wait_for(recalled)
        os.write(master, b"\x03")
        wait_for(b"^C")
        time.sleep(0.2)
        os.write(master, b"q\r")
        assert proc.wait(timeout=5) == 0
        after = termios.tcgetattr(slave)
        mask = termios.ICANON | termios.ECHO | termios.ISIG
        assert after[3] & mask == original[3] & mask
        assert after[0] == original[0]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
        os.close(slave)


def check_harness(env, home, project):
    """Drive the TUI against a deterministic Codex protocol stub."""
    (home / "TASKS.md").write_text("# 999 [open] Global board probe\n")
    (project / ".git").touch()
    launch_dir = project / "nested"
    launch_dir.mkdir()
    stub = home / "codex"
    stub.write_text("""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

def send(message):
    print(json.dumps(message), flush=True)

for line in sys.stdin:
    call = json.loads(line)
    method = call.get("method")
    key = call.get("id")
    if method == "initialize":
        send({"id": key, "result": {}})
    elif method == "thread/start":
        assert Path(call["params"]["cwd"]) == Path.cwd()
        send({"id": key, "result": {"thread": {"id": "test"}, "model": "stub-model"}})
    elif method == "turn/start":
        assert call["params"]["threadId"] == "test"
        send({"id": key, "result": {}})
        send({"method": "turn/started", "params": {"turn": {"id": "turn-1"}}})
        send({"id": 41, "method": "item/commandExecution/requestApproval",
              "params": {"command": "echo AUM_APPROVAL_PROBE", "availableDecisions": ["accept", "cancel"]}})
    elif key == 41:
        assert call["result"]["decision"] == "cancel"
        send({"method": "item/completed", "params": {"item":
              {"id": "reply", "type": "agentMessage", "text": "AUM_DECLINED"}}})
        send({"method": "turn/completed", "params": {"turn": {"id": "turn-1"}}})
""")
    stub.chmod(0o700)
    env = dict(env, PATH=os.pathsep.join([str(home), env["PATH"]]),
               AUM_AGENT="codex", XDG_STATE_HOME=str(home / "state"), TERM="xterm-256color")
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 120, 0, 0))
    original = termios.tcgetattr(slave)
    proc = subprocess.Popen([BIN / "aum"], cwd=launch_dir, stdin=slave, stdout=slave,
                            stderr=slave, env=env)
    data = b""

    def wait_for(needle):
        nonlocal data
        deadline = time.monotonic() + 10
        while needle not in data and time.monotonic() < deadline and proc.poll() is None:
            if select.select([master], [], [], 0.1)[0]:
                data += os.read(master, 65536)
        assert needle in data, (needle, data[-4000:])

    try:
        wait_for(b"Conversation")
        wait_for(b"#1")
        assert b"#999" not in data
        os.write(master, b";s\r")
        wait_for(b"STATUS")
        os.write(master, b"Please test the approval.\r")
        wait_for(b"Approval")
        wait_for(b"AUM_APPROVAL_PROBE")
        os.write(master, b"clear\rn\r")
        wait_for(b"AUM_DECLINED")
        os.write(master, b"q\r")
        assert proc.wait(timeout=5) == 0
        assert termios.tcgetattr(slave) == original
        log, = (home / "state/aum/sessions").glob("*.jsonl")
        records = [json.loads(line) for line in log.read_text().splitlines()]
        assert [row["type"] for row in records[:3]] == ["session", "aum", "prompt"]
        assert [row["data"] for row in records if row["type"] == "prompt"] == [
            "Please test the approval."
        ]
        assert [row["type"] for row in records if row["type"] in ("clear", "approval")] == [
            "clear", "approval"
        ]
        assert [row["data"]["id"] for row in records if row["type"] == "approval"] == [41]
        assert log.stat().st_mode & 0o777 == 0o600
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
        os.close(slave)


def check_grok_harness(env, home, project):
    """Check the official CLI invocation and ACP wire messages without a login."""
    stub = home / "grok"
    stub.write_text("""#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

assert sys.argv[1:] == ["--no-auto-update", "agent", "stdio"]
assert "XAI_API_KEY" not in os.environ

def receive():
    message = json.loads(sys.stdin.readline())
    assert message["jsonrpc"] == "2.0"
    return message

def send(**message):
    print(json.dumps(dict(jsonrpc="2.0", **message)), flush=True)

def request(method):
    message = receive()
    assert message["method"] == method, message
    return message

call = request("initialize")
assert call["params"]["protocolVersion"] == 1
send(id=call["id"], result={"protocolVersion": 1, "authMethods": [{"id": "cached_token"}]})
call = request("authenticate")
assert call["params"]["methodId"] == "cached_token"
send(id=call["id"], result={})
call = request("session/new")
assert Path(call["params"]["cwd"]) == Path.cwd()
send(id=call["id"], result={"sessionId": "stub-session"})

for index, expected in enumerate(("approve-this", "decline-this", None)):
    call = request("session/prompt")
    assert call["params"]["sessionId"] == "stub-session"
    for chunk in ("AUM_", "STREAM"):
        send(method="session/update", params={"sessionId": "stub-session",
             "update": {"sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": chunk}}})
    permission_id = index + 10
    send(id=permission_id, method="session/request_permission", params={
        "sessionId": "stub-session", "toolCall": {"title": f"TOOL_PROBE_{index}"},
        "options": [
            {"optionId": "never-auto", "kind": "allow_always", "name": "Always"},
            {"optionId": "approve-this", "kind": "allow_once", "name": "Once"},
            {"optionId": "decline-this", "kind": "reject_once", "name": "Decline"},
        ],
    })
    if expected is None:
        cancel = request("session/cancel")
        assert "id" not in cancel and cancel["params"]["sessionId"] == "stub-session"
    reply = receive()
    assert reply["id"] == permission_id, reply
    assert reply["result"]["outcome"] == (
        {"outcome": "selected", "optionId": expected} if expected else {"outcome": "cancelled"})
    send(id=call["id"], result={"stopReason": "end_turn" if expected else "cancelled"})
sys.stdin.read()
""")
    stub.chmod(0o700)
    state = home / "grok-state"
    env = dict(env, PATH=os.pathsep.join([str(home), env["PATH"]]),
               XDG_STATE_HOME=str(state), TERM="xterm-256color", XAI_API_KEY="fixture-value")
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 120, 0, 0))
    proc = subprocess.Popen([BIN / "aum", "--agent", "grok"], cwd=project, stdin=slave,
                            stdout=slave, stderr=slave, env=env)
    data = b""

    def wait_for(needle):
        nonlocal data
        deadline = time.monotonic() + 10
        while needle not in data and time.monotonic() < deadline and proc.poll() is None:
            if select.select([master], [], [], 0.1)[0]:
                data += os.read(master, 65536)
        assert needle in data, (needle, data[-4000:])

    try:
        wait_for(b"Conversation")
        for index, keys in enumerate((b"y\r", b"n\r", b"\x03")):
            data = b""
            os.write(master, f"Test Grok prompt {index}\r".encode())
            wait_for(f"TOOL_PROBE_{index}".encode())
            if index == 0:
                wait_for(b"STREAM")
            data = b""
            os.write(master, keys)
            wait_for(b"Prompt")
        os.write(master, b"q\r")
        assert proc.wait(timeout=5) == 0
        log, = (state / "aum/sessions").glob("*.jsonl")
        records = [json.loads(line) for line in log.read_text().splitlines()]
        assert records[0]["data"] == {"backend": "grok", "cwd": str(project.resolve())}
        assert [row["data"]["result"]["outcome"] for row in records if row["type"] == "approval"] == [
            {"outcome": "selected", "optionId": "approve-this"},
            {"outcome": "selected", "optionId": "decline-this"},
            {"outcome": "cancelled"},
        ]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
        os.close(slave)


def main():
    # crates.io packages carry copies of the specs, the phone app and the aumsh help: they must match the sources
    subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("sync_rust_assets.py"))], check=True)
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        env = dict(os.environ, HOME=d, AUM_ROOT=str(REPO / "ci/fixtures/data"),
                   AUM_HOME=d, AUM_HISTFILE=str(home / "history"),
                   AM_HISTFILE=str(home / "am-history"), CHATSH_HISTORY=str(home / "chat"),
                   AUM_AGENT="false", AUM_ALIASES=str(home / "aliases"))
        for key in ("AUM_WS", "AUM_PROJECT", "AUM_TASKS", "AUM_AGENT_YES", "AUM_LOCAL"):
            env.pop(key, None)
        assert run(env, "a:first").returncode == 0
        assert run(env, "a:second").returncode == 0
        assert "- second" in run(env, "d").stdout
        assert "Undo · + second" in run(env, "UNDO").stdout
        assert "command" in run(env, "forest", "summary", "--brief").stdout
        assert run(env, "some", "agent", "prompt").returncode == 2
        assert run(env, "alias", "MYVERSION=version").returncode == 0
        assert "OK · version" in run(env, "MYVERSION").stdout
        assert run(env, "alias", "X=rm file").returncode == 2
        assert run(env, "unalias", "MYVERSION").returncode == 0

        project = home / "alpha"
        project.mkdir()
        (project / "TASKS.md").write_text("# 1 [open] TOP PRIO a test\n")
        (home / "workspaces.md").write_text(f"- **test**: {project}\n")
        assert "alpha · #1 TOP PRIO a test" in run(env, "--ws", "test", "TOP").stdout
        assert "OK · TOP · ~/alpha" in run(env, "--ws", "test", "--project", "alpha", "TOP").stdout
        assert "outside the project" in run(env, "--ws", "test", "--project", "alpha", "cat", "../chat").stdout
        check_pty(env, "aum", b"summ\t\r", b"OK \xc2\xb7 aum", b"summary", "--repl")
        check_pty(env, "am", b"\\vers\t\r", b"OK \xc2\xb7 version", b"\\version")
        check_pty(env, "aumsh", b"git st\r", b"git status --short --branch", b"git st")
        top = home / "top"
        top.write_text("#!/bin/sh\n[ -t 0 ] && [ -t 1 ] && [ -t 2 ] && echo TOP_HAS_TTY\n")
        top.chmod(0o700)
        shell_env = dict(env, PATH=os.pathsep.join([str(home), env["PATH"]]))
        check_pty(shell_env, "aumsh", b"top\r\r", b"TOP_HAS_TTY", b"top")
        if sys.platform != "darwin":
            ui = run(env, "ui")
            assert ui.returncode != 0
            assert "not built with ui" in ui.stderr
        check_harness(env, home, project)
        check_grok_harness(env, home, project)
    print("OK · native Rust smoke · stack, forest, gate, workspaces, PTY editors, Codex and Grok harnesses")


if __name__ == "__main__":
    main()
