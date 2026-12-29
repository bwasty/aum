"""Smoke tests for the Rust-only M3 CLI features (no user files or models)."""
import os
from pathlib import Path
import pty
import select
import subprocess
import tempfile
import termios
import time

REPO = Path(__file__).resolve().parents[1]
BIN = REPO / "rs" / "target" / "release"


def run(env, *args, tool="aum", cwd=None):
    return subprocess.run([BIN / tool, *args], env=env, cwd=cwd,
                          text=True, capture_output=True, timeout=10)


def check_pty(env, tool, keys, expected, recalled):
    master, slave = pty.openpty()
    original = termios.tcgetattr(slave)
    proc = subprocess.Popen([BIN / tool], stdin=slave, stdout=slave,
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


def main():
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
        check_pty(env, "aum", b"summ\t\r", b"OK \xc2\xb7 aum", b"summary")
        check_pty(env, "am", b"\\vers\t\r", b"OK \xc2\xb7 version", b"\\version")
        check_pty(env, "aumsh", b"git st\r", b"git status --short --branch", b"git st")
    print("OK · native Rust smoke · stack, forest, gate, workspaces, three PTY editors")


if __name__ == "__main__":
    main()
