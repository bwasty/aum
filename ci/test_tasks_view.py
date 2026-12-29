"""Tests for the TASKS live view (1.5.0): `aum tasks` ranks the open tickets (DOING TOP NEXT WAITING NEW LATER),
`aum #N` / `show #N` / `TASKS #N` print one ticket verbatim, `aum tasks --watch` redraws until Ctrl-C, `aum tasks --raw` is
the whole file (the old TASKS).

Run from the repo root: python3 -I ci/test_tasks_view.py. Stdlib only. Every test gets its own temp HOME, AUM_HOME,
a copy of aum-data and a cwd that is its own repo; the board is a fixture file named by $AUM_TASKS.
"""
import os, shutil, signal, subprocess, sys, tempfile, time, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUM = os.path.join(REPO, "aum", "aum.py")
sys.path.insert(0, os.path.join(REPO, "aum"))
sys.dont_write_bytecode = True
import aum_tasks as t  # noqa: E402

CLEAR = ("AUM_ROOT", "CHATSH_ROOT", "CHATSH_HISTORY", "CHATSH_PAGE", "AUM_LOCAL", "AUM_HOME", "XDG_CONFIG_HOME",
         "AUM_HISTFILE", "AUM_AGENT", "AUM_GH", "AUM_SPEC_REPO", "APPDATA", "AUM_TASKS", "AUM_AGENT_YES", "AUM_WS",
         "AUM_PROJECT", "COLUMNS", "LINES")

BOARD = """# Tasks

Both heading formats, mixed. The example below is no ticket:

```
# 99 [open] an example inside a fence
```

# 1 [DONE 2026-01-02] closed by its state
# 2 ✅ closed by the check mark
# 3 [WAITING: next visit] Dentist
# 4 [BACKLOG] [MAYBE] Learn the cello
# 5 Plain ticket, no state
# 6 [open] TOP PRIO the urgent one
# 7 [IN PROGRESS] TOP PRIO the one being done
# 8 [DROPPED] gone
# 9 [ready] Paint the fence

Ticket 9's body.

```
# 98 [open] a fenced line inside ticket 9
```

## Notes for 9
- Status: done (this sub-section's status is not ticket 9's)

### #20 New-format ticket in progress
- State: in progress since Monday

### #21 New-format closed one
- **Status:** done. Shipped.

### #22 Closed by its suffix (done 2026-01-03)

### #23 Waiting on review
- State: waiting for review, next after the release

### #24 No state line at all

## Done section
"""

ORDER = [("DOING", "20"), ("DOING", "7"), ("TOP", "6"), ("NEXT", "9"), ("WAITING", "23"), ("WAITING", "3"),
         ("NEW", "24"), ("NEW", "5"), ("LATER", "4")]


class Ranking(unittest.TestCase):
    """aum_tasks.live / tier / closed / ticket, in process."""

    def test_order_and_labels(self):
        self.assertEqual([(lab, i) for lab, i, _ in t.live(BOARD)], ORDER)

    def test_titles(self):
        rows = {i: title for _, i, title in t.live(BOARD)}
        self.assertEqual(rows["4"], "Learn the cello")
        self.assertEqual(rows["6"], "TOP PRIO the urgent one")
        self.assertEqual(rows["20"], "New-format ticket in progress")

    def test_earliest_keyword_wins(self):
        self.assertEqual(t.tier("[WAITING: next visit] Dentist")[1], "WAITING")
        self.assertEqual(t.tier("[next, then waiting] x")[1], "NEXT")
        self.assertEqual(t.tier("Title", "waiting for review, next after the release")[1], "WAITING")
        self.assertEqual(t.tier("[later] next steps")[1], "LATER")  # the [STATE] decides, the title is last resort
        self.assertEqual(t.tier("[PROTOTYPE] already started")[1], "NEW")  # 'ready' is a word, not 'already'
        self.assertEqual(t.tier("Next steps")[1], "NEXT")

    def test_top_prio_is_top(self):
        self.assertEqual(t.tier("[open] TOP PRIO x")[1], "TOP")
        self.assertEqual(t.tier("[backlog] TOP PRIO x")[1], "TOP")
        self.assertEqual(t.tier("[in progress] TOP PRIO x")[1], "DOING")

    def test_closed(self):
        for head, state in (("[DONE] x", ""), ("✅ x", ""), ("[dropped] x", ""), ("x (done 2026-01-02)", ""),
                            ("DONE x", ""), ("x", "Done. Shipped."), ("[closed, moved to #5] x", "")):
            self.assertTrue(t.closed(head, state), head + " / " + state)
        for head, state in (("Moved files cleanup", ""), ("x (see the moved files)", ""), ("x", "open. Done: step 1"),
                            ("[WAITING: not before Monday, and only when the notes are done] x", "")):
            self.assertFalse(t.closed(head, state), head + " / " + state)

    def test_top_skips_checkmark_and_reads_top_prio_state(self):
        _, items = t.parse("# TASKS\n\n# 1 ✅ [DONE 2026-01-02] old\n\n# 2 plain\n\n# 3 [TOP PRIO, due today] urgent\n")
        ranked = t.ranked(items)
        self.assertEqual([i.id for i in ranked], ["3", "2"])

    def test_ticket_verbatim(self):
        n, lines = t.ticket(BOARD, "#9")
        self.assertEqual(lines[0], "# 9 [ready] Paint the fence")
        self.assertIn("# 98 [open] a fenced line inside ticket 9", lines)  # fenced: part of the body, no ticket
        self.assertEqual(lines[-1], "- Status: done (this sub-section's status is not ticket 9's)")
        self.assertEqual(BOARD.splitlines()[n - 1], lines[0])
        n, lines = t.ticket(BOARD, "23")
        self.assertEqual(lines, ["### #23 Waiting on review", "- State: waiting for review, next after the release"])
        self.assertEqual(t.ticket(BOARD, "24")[1], ["### #24 No state line at all"])  # ends at '## Done section'
        self.assertIsNone(t.ticket(BOARD, "99"))
        self.assertIsNone(t.ticket(BOARD, "404"))


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aum-tasks-view-test-")
        self.root = os.path.join(self.tmp, "data")
        self.cwd = os.path.join(self.tmp, "work")
        shutil.copytree(os.path.join(REPO, "aum", "aum-data"), self.root)
        os.makedirs(os.path.join(self.cwd, ".git"))
        self.board = os.path.join(self.tmp, "board.md")
        with open(self.board, "w", encoding="utf-8") as f:
            f.write(BOARD)
        self.env = {k: v for k, v in os.environ.items() if k not in CLEAR}
        self.env.update(HOME=os.path.join(self.tmp, "userhome"), AUM_HOME=os.path.join(self.tmp, "aumhome"),
                        AUM_ROOT=self.root, CHATSH_HISTORY=os.path.join(self.tmp, "hist"),
                        AUM_HISTFILE=os.path.join(self.tmp, "rl"), AUM_AGENT="false", AUM_TASKS=self.board)
        os.makedirs(self.env["HOME"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def aum(self, *line, **env):
        e = dict(self.env, **env)
        p = subprocess.run([sys.executable, "-I", AUM] + list(line), env=e, cwd=self.cwd, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def test_ranked_view(self):
        for word in ("TASKS", "tasks"):
            rc, out, err = self.aum(word, LINES="40", COLUMNS="100")
            self.assertEqual(rc, 0, out + err)
            lines = out.splitlines()
            self.assertEqual(lines[0], "OK · TASKS · 9 NOT DONE · DOING 2 · TOP 1 · NEXT 1 · WAITING 2 · NEW 2 · LATER 1")
            self.assertEqual(lines[1], "DOING   #20   New-format ticket in progress")
            self.assertEqual(lines[5], "WAITING #23   Waiting on review")
            self.assertEqual([(l.split()[0], l.split()[1]) for l in lines[1:]], [(a, "#" + b) for a, b in ORDER])

    def test_fits_the_terminal_then_more(self):
        rc, out, _ = self.aum("TASKS", LINES="8", COLUMNS="30")
        lines = out.splitlines()
        self.assertEqual(len(lines), 1 + 5 + 1, out)  # header, LINES-3 rows, the pager line
        self.assertEqual(lines[-1], "… (+4 lines · MORE)")
        self.assertTrue(all(len(l) <= 30 for l in lines), out)
        self.assertEqual(lines[1], "DOING   #20   New-format tick…")
        rc, out, _ = self.aum("MORE")
        self.assertEqual([l.split()[1] for l in out.splitlines()[1:]], ["#3", "#24", "#5", "#4"], out)

    def test_pipe_pages_top_per_page(self):
        rc, out, _ = self.aum("TASKS", CHATSH_PAGE="3")  # no terminal, no $LINES: chatsh's page
        lines = out.splitlines()
        self.assertEqual(len(lines), 5, out)
        self.assertEqual(lines[-1], "… (+6 lines · MORE)")
        rc, out, _ = self.aum("--json", "TASKS", CHATSH_PAGE="3")
        self.assertIn('"code": "OK"', out)
        self.assertIn("9 NOT DONE", out)
        self.assertIn('"suggestion": "MORE"', out)

    def test_ticket(self):
        for line in (("#9",), ("show", "#9"), ("SHOW", "#9"), ("TASKS", "#9"), ("tasks", "#9")):
            rc, out, err = self.aum(*line)
            self.assertEqual(rc, 0, out + err)
            lines = out.splitlines()
            self.assertRegex(lines[0], r"^OK · #9 · .*board\.md:17 · 10 lines$")
            self.assertEqual(lines[1:], t.ticket(BOARD, "9")[1])

    def test_missing_ticket_fails(self):
        for line in (("#404",), ("show", "#404"), ("#99",)):
            rc, out, _ = self.aum(*line)
            self.assertEqual(rc, 2, out)
            self.assertTrue(out.startswith(f"FAIL · {' '.join(line)} · no such ticket"), out)

    def test_show_spec_unchanged(self):
        rc, out, _ = self.aum("SHOW")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.splitlines()[1].startswith("SHOW <spec|"), out)
        rc, out, _ = self.aum("SHOW", "nosuchspec")
        self.assertEqual(rc, 2, out)
        self.assertIn("no such spec", out)

    def test_raw_is_the_old_tasks(self):
        rc, out, _ = self.aum("TASKS", "--raw")
        self.assertEqual(rc, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "OK · TASKS --raw")
        self.assertRegex(lines[1], r"board\.md · 41 lines$")
        self.assertEqual(lines[2], "# Tasks")
        rc, out, _ = self.aum("TASKS", "starter")  # the example list stays chatsh's
        self.assertEqual(rc, 0, out)
        self.assertIn("starter list", out)

    def test_top_and_next_unchanged_after_tasks(self):
        rc, before, _ = self.aum("TOP")
        rc, nxt, _ = self.aum("NEXT")
        self.aum("TASKS", LINES="40")  # its 'TOP     #6' row binds no label: TOP stays the TOP word
        rc, after, _ = self.aum("TOP")
        self.assertEqual(after, before)
        self.assertTrue(after.startswith("OK · TOP\n"), after)
        self.assertEqual(self.aum("NEXT")[1], nxt)

    def test_no_board(self):
        self.env.pop("AUM_TASKS")
        for line, word in ((("TASKS",), "TASKS"), (("TASKS", "--raw"), "TASKS"), (("#3",), "#3")):
            rc, out, _ = self.aum(*line)
            self.assertEqual(rc, 1, out)
            self.assertTrue(out.startswith(f"PARTIAL · {word} · no TASKS.md here"), out)

    def test_bad_args(self):
        for line in (("TASKS", "--bogus"), ("TASKS", "--watch", "x"), ("TASKS", "--watch", "0"), ("TASKS", "--raw", "x")):
            rc, out, _ = self.aum(*line)
            self.assertEqual(rc, 2, out)
            self.assertIn("TASKS [#N | --watch [SECONDS] | --raw | starter]", out)

    def test_watch_needs_a_terminal(self):
        rc, out, _ = self.aum("TASKS", "--watch")
        self.assertEqual(rc, 2, out)
        self.assertEqual(out.strip(), "FAIL · TASKS --watch · needs a terminal (aum tasks shows one screen)")

    @unittest.skipIf(sys.platform == "win32", "no pty on Windows")
    def test_watch_redraws_until_ctrl_c(self):
        import pty
        master, slave = pty.openpty()
        env = dict(self.env, LINES="12", COLUMNS="60")
        p = subprocess.Popen([sys.executable, "-I", AUM, "TASKS", "--watch", "0.2"], env=env, cwd=self.cwd,
                             stdin=subprocess.DEVNULL, stdout=slave, stderr=subprocess.DEVNULL)
        os.close(slave)
        buf, deadline = b"", time.time() + 15
        try:
            while buf.count(b"\x1b[H\x1b[2J") < 2 and time.time() < deadline:
                buf += os.read(master, 4096)
            with open(self.board, "a", encoding="utf-8") as f:
                f.write("# 50 [urgent] Appeared while watching\n")
            while b"#50" not in buf and time.time() < deadline:
                buf += os.read(master, 4096)
            p.send_signal(signal.SIGINT)
            rc = p.wait(timeout=10)
            try:
                while True:
                    chunk = os.read(master, 4096)
                    if not chunk:
                        break
                    buf += chunk
            except OSError:
                pass  # Linux: EIO once the child closed its end
        finally:
            if p.poll() is None:
                p.kill()
            os.close(master)
        text = buf.decode("utf-8", "replace")
        self.assertEqual(rc, 0, text)
        self.assertIn("OK · TASKS · 9 NOT DONE", text)
        self.assertIn("TOP     #50   Appeared while watching", text)  # the board is read on every redraw
        self.assertIn("OK · TASKS --watch 0.2 · stopped", text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main(verbosity=1)
