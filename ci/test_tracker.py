"""Tests for the issue-tracker fallback (1.3.1): ticket ids hand off to the agent's tracker tool, and TOP / NEXT /
TASKS without any TASKS.md say so instead of showing an empty or the starter list.

Run from the repo root: python3 -I ci/test_tracker.py. Stdlib only. Every test gets its own temp HOME, AUM_HOME, a
copy of aum-data and a cwd that is its own repo (a .git folder), so no real TASKS.md or ~/.config/aum is read.
"""
import os, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUM = os.path.join(REPO, "aum", "aum.py")
sys.path.insert(0, os.path.join(REPO, "aum"))
sys.dont_write_bytecode = True
SAFE_HOME = tempfile.mkdtemp(prefix="aum-tracker-safe-")
os.environ["AUM_HOME"] = SAFE_HOME  # in-process calls too: never the real ~/.config/aum
import aum_define as d  # noqa: E402

CLEAR = ("AUM_ROOT", "CHATSH_ROOT", "CHATSH_HISTORY", "AUM_LOCAL", "AUM_HOME", "XDG_CONFIG_HOME", "AUM_HISTFILE",
         "AUM_AGENT", "AUM_GH", "AUM_SPEC_REPO", "APPDATA", "AUM_TASKS", "AUM_AGENT_YES")
HINT = "ask the tracker (agent: use your issue-tracker tool, e.g. Jira/Linear/GitHub Issues)"
BOARD = "no TASKS.md here (agent: ask the tracker for my open tickets, most important first)"


class Tracker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aum-tracker-test-")
        self.home = os.path.join(self.tmp, "aumhome")
        self.root = os.path.join(self.tmp, "data")
        self.cwd = os.path.join(self.tmp, "work")
        shutil.copytree(os.path.join(REPO, "aum", "aum-data"), self.root)
        os.makedirs(os.path.join(self.cwd, ".git"))
        self.env = {k: v for k, v in os.environ.items() if k not in CLEAR}
        self.env.update(HOME=os.path.join(self.tmp, "userhome"), AUM_HOME=self.home, AUM_ROOT=self.root,
                        CHATSH_HISTORY=os.path.join(self.tmp, "hist"), AUM_HISTFILE=os.path.join(self.tmp, "rl"),
                        AUM_AGENT="false")
        os.makedirs(self.env["HOME"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def aum(self, *line, cwd=None):
        p = subprocess.run([sys.executable, "-I", AUM] + list(line), env=self.env, cwd=cwd or self.cwd,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    # ticket 1: ticket ids are the tracker's

    def test_ticket_id_is_partial_with_hint(self):
        for line in ("ABC-123", "AB-1", "X9Z-42", "ABC-123 what is open here"):
            rc, out, _ = self.aum(line)
            self.assertEqual(rc, 1, out)
            self.assertEqual(out.splitlines()[0], f"PARTIAL · ticket {line.split()[0]} · {HINT}")
            self.assertNotIn("not found", out)

    def test_ticket_with_stage(self):
        for line, want in (("ABC-123 ->groom", "ABC-123 ->groom"), ("groom: ABC-123", "ABC-123 ->groom"),
                           ("Groom: ABC-123 ->impl", "ABC-123 ->groom ->impl"), ("ABC-123 ->impl ->show",
                                                                                "ABC-123 ->impl ->show")):
            self.assertTrue(d.is_stage(line), line)
            self.assertIsNone(d.parse_define(line), line)
            rc, out, _ = self.aum(line)
            self.assertEqual(rc, 1, out)
            self.assertEqual(out.strip(), f"PARTIAL · ticket {want} · {HINT}")

    def test_ticket_never_defined(self):
        for line in ("ABC-123 -> fix the login", "ABC-123: fix the login"):
            self.assertIsNone(d.parse_define(line), line)
            rc, out, _ = self.aum(line)
            self.assertEqual(rc, 1, out)
            self.assertIn(f"· {HINT}", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "words.md")))

    def test_ticket_ref_shapes(self):
        self.assertEqual(d.ticket_ref("ABC-123"), ("ABC-123", ""))
        self.assertEqual(d.ticket_ref("review: ABC-123, please"), ("ABC-123", "->review"))
        for line in ("T-1", "abc-123", "Abc-123", "A-1", "ABCDEFGHIJK-1", "ABC-12a", "HEAD:arg", "DIFF:0.5.5",
                     "def:DWIM", "spec: a new idea", "->groom", "ABC_123", "groom: #12"):
            self.assertIsNone(d.ticket_ref(line), line)

    def test_defined_ticket_shaped_word_resolves(self):
        self.write(os.path.join(self.home, "words.md"), "# mine\n\n- **UTF-8**: the encoding\n")
        rc, out, _ = self.aum("UTF-8")
        self.assertNotIn("ticket", out)
        rc, out, _ = self.aum("def", "UTF-8")
        self.assertEqual(rc, 0, out)

    def test_head_arg_and_stages_unchanged(self):
        rc, out, _ = self.aum("HEAD:arg")
        self.assertTrue(out.startswith("FAIL · HEAD\nHEAD: not found"), out)
        rc, out, _ = self.aum("def:DWIM")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · def DWIM"), out)
        rc, out, _ = self.aum("T-1")
        self.assertTrue(out.startswith("FAIL · T-1"), out)
        rc, out, _ = self.aum("spec: a new idea")  # a stage without a ticket still goes to the agent
        self.assertNotIn("ticket", out)
        self.assertIn("false", out.splitlines()[0])

    # ticket 2: TOP / NEXT / TASKS without a board

    def test_no_board_is_partial(self):
        for line, word in (("TOP", "TOP"), ("t", "TOP"), ("NEXT", "NEXT"), ("n", "NEXT"), ("TASKS", "TASKS")):
            rc, out, _ = self.aum(line)
            self.assertEqual(rc, 1, out)
            self.assertEqual(out.strip(), f"PARTIAL · {word} · {BOARD}")
        rc, out, _ = self.aum("top")  # lowercase: the literal top(1), load and memory
        self.assertNotIn("TASKS.md", out)
        rc, out, _ = self.aum("summary", "--all")
        self.assertEqual(rc, 0, out)
        self.assertIn("tasks       none here (", out)
        self.assertNotIn("Example: try", out)
        rc, out, _ = self.aum("summary")
        self.assertIn("TOP         no TASKS.md here (ask the tracker)", out)

    def test_starter_only_on_request(self):
        self.assertFalse(os.path.exists(os.path.join(REPO, "aum", "aum-data", "TASKS.md")))
        rc, out, _ = self.aum("TASKS", "starter")
        self.assertEqual(rc, 0, out)
        self.assertIn("starter list (no board", out.splitlines()[1])
        self.assertIn("Example: try", out)

    def test_legacy_starter_in_data_is_no_board(self):
        self.write(os.path.join(self.root, "TASKS.md"), "# Tasks\n\nYour own task list (optional). One heading per "
                   "task: `# <id> [state] title`.\n\n# 1 [open] Example: try `aum def DWIM`, then delete this task\n")
        rc, out, _ = self.aum("TASKS")
        self.assertEqual(rc, 1, out)
        self.assertIn(BOARD, out)

    def test_board_in_repo_unchanged(self):
        self.write(os.path.join(self.cwd, "TASKS.md"), "# 4 [NEXT] TOP PRIO repo thing\n")
        sub = os.path.join(self.cwd, "src", "deep")
        os.makedirs(sub)
        rc, out, _ = self.aum("NEXT", cwd=sub)
        self.assertEqual(rc, 0, out)
        self.assertIn("#4 · next · TOP PRIO repo thing", out)
        rc, out, _ = self.aum("TASKS", cwd=sub)  # 1.5.0: ranked, TOP PRIO in the heading = TOP
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[1], "TOP     #4    TOP PRIO repo thing")
        rc, out, _ = self.aum("TASKS", "--raw", cwd=sub)  # the whole file, as TASKS was before
        self.assertEqual(rc, 0, out)
        self.assertIn("# 4 [NEXT] TOP PRIO repo thing", out)
        rc, out, _ = self.aum("TOP", cwd=sub)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("tracker", out)
        rc, out, _ = self.aum("summary", "--all", cwd=sub)
        self.assertIn("tasks       repo · ", out)
        self.assertIn("#4 TOP PRIO repo thing", out)

    def test_board_in_data_and_home(self):
        self.write(os.path.join(self.root, "TASKS.md"), "# 2 [NEXT] the workspace board\n")
        rc, out, _ = self.aum("NEXT")
        self.assertIn("#2 · next · the workspace board", out)
        self.write(os.path.join(self.home, "TASKS.md"), "# 3 [RUNNING] the private board\n")
        rc, out, _ = self.aum("NEXT")
        self.assertIn("#3 · running · the private board", out)

    def test_hints_in_one_place(self):
        import chatsh
        self.assertEqual(chatsh.NO_BOARD, d.BOARD_HINT)
        self.assertEqual(d.TRACKER_HINT, HINT)


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SAFE_HOME, ignore_errors=True)
