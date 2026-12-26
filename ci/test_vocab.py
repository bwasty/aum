"""Tests for the two vocabularies (aum-data/vocabularies.md): the private home, proposals, <PRIVATE, pr, core.

Run from the repo root: python3 -I ci/test_vocab.py. Stdlib only. Every test gets its own temp HOME and AUM_HOME
and a temp copy of aum-data, so the real ~/.config/aum is never read or written. pr never reaches GitHub: it is
tested with --dry-run and with a fake gh against a local bare git remote.
"""
import os, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUM = os.path.join(REPO, "aum", "aum.py")
sys.path.insert(0, os.path.join(REPO, "aum"))
sys.dont_write_bytecode = True
CLEAR = ("AUM_ROOT", "CHATSH_ROOT", "CHATSH_HISTORY", "AUM_LOCAL", "AUM_HOME", "XDG_CONFIG_HOME", "AUM_HISTFILE",
         "AUM_AGENT", "AUM_GH", "AUM_SPEC_REPO", "APPDATA")


class Vocab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aum-vocab-test-")
        self.home = os.path.join(self.tmp, "aumhome")
        self.root = os.path.join(self.tmp, "data")
        shutil.copytree(os.path.join(REPO, "aum", "aum-data"), self.root)
        self.env = {k: v for k, v in os.environ.items() if k not in CLEAR}
        self.env.update(HOME=os.path.join(self.tmp, "userhome"), AUM_HOME=self.home, AUM_ROOT=self.root,
                        CHATSH_HISTORY=os.path.join(self.tmp, "hist"), AUM_HISTFILE=os.path.join(self.tmp, "rl"))
        os.makedirs(self.env["HOME"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def aum(self, *line, stdin=None):
        p = subprocess.run([sys.executable, "-I", AUM] + list(line), env=self.env, cwd=self.tmp, input=stdin,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def private(self, name="words.md"):
        try:
            with open(os.path.join(self.home, name), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    # ticket 1: the private home

    def test_define_writes_to_aum_home(self):
        rc, out, _ = self.aum("SHIP -> merge, then deploy")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · define SHIP · private +1"), out)
        self.assertIn('- **SHIP** (private, ', self.private())
        self.assertFalse(os.path.exists(os.path.join(self.root, "local", "words.md")))
        rc, out, _ = self.aum("def", "SHIP")
        self.assertEqual(rc, 0, out)
        self.assertIn("private (yours; pr shares it)", out)

    def test_home_order(self):
        import aum_define as d
        self.assertEqual(d.aum_home({"AUM_HOME": self.home, "XDG_CONFIG_HOME": "/x"}), os.path.abspath(self.home))
        if os.name != "nt":
            self.assertEqual(d.aum_home({"XDG_CONFIG_HOME": "/x"}), os.path.join("/x", "aum"))
            self.assertTrue(d.aum_home({}).endswith(os.path.join(".config", "aum")))

    def test_migration_from_aum_data_local(self):
        os.makedirs(os.path.join(self.root, "local"))
        old = os.path.join(self.root, "local", "words.md")
        with open(old, "w", encoding="utf-8") as f:
            f.write('# Local additions\n\n- **OLD** (local, 2026-12-01 10:00, verbatim "OLD -> kept"): kept\n')
        rc, out, err = self.aum("def", "OLD")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("moved your words", err)
        self.assertFalse(os.path.exists(old))
        self.assertIn("**OLD**", self.private())
        rc, out, err = self.aum("def", "OLD")  # once only
        self.assertEqual(err.strip(), "")

    def test_no_migration_over_existing_home(self):
        os.makedirs(os.path.join(self.root, "local"))
        os.makedirs(self.home)
        for p, w in ((os.path.join(self.root, "local", "words.md"), "OLD"), (os.path.join(self.home, "words.md"), "NEW")):
            with open(p, "w", encoding="utf-8") as f:
                f.write(f'- **{w}** (local, 2026-12-01 10:00, verbatim "{w} -> x"): x\n')
        _, _, err = self.aum("def", "NEW")
        self.assertEqual(err.strip(), "")
        self.assertTrue(os.path.exists(os.path.join(self.root, "local", "words.md")))


    # ticket 2: proposals, accept, reject

    def test_propose_accept(self):
        rc, out, _ = self.aum("propose ZAP: delete the scratch branch")
        self.assertEqual(rc, 0, out)
        self.assertIn("proposal +1 (not a rule)", out)
        self.assertIn("- **ZAP** (proposal, ", self.private("proposals.md"))
        self.assertIsNone(self.private("words.md"))
        rc, out, _ = self.aum("def", "ZAP")
        self.assertEqual(rc, 0, out)
        self.assertIn("· proposal (private", out.splitlines()[2])
        self.assertIn("not a rule", out)
        rc, out, _ = self.aum("accept", "ZAP")
        self.assertEqual(rc, 0, out)
        self.assertIn("(accepted ", self.private("words.md"))
        self.assertRegex(self.private("accepted.md"), r"\nZAP: delete the scratch branch \(\d{4}-\d\d-\d\d\)\n")
        self.assertNotIn("**ZAP**", self.private("proposals.md"))
        rc, out, _ = self.aum("def", "ZAP")
        self.assertIn("private (yours", out.splitlines()[2])

    def test_dot_after_propose_accepts(self):
        self.aum("propose ZAP: delete the scratch branch")
        rc, out, _ = self.aum(".")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · accept ZAP"), out)

    def test_reject(self):
        self.aum("propose ZAP: one")
        self.aum("propose ZAP: two")
        self.aum("propose KEEP: three")
        rc, out, _ = self.aum("reject", "ZAP")
        self.assertEqual(rc, 0, out)
        self.assertIn("proposals -2", out)
        text = self.private("proposals.md")
        self.assertNotIn("**ZAP**", text)
        self.assertIn("**KEEP**", text)
        self.assertIsNone(self.private("words.md"))
        rc, out, _ = self.aum("accept", "ZAP")
        self.assertEqual(rc, 1, out)

    # ticket 3: <PRIVATE ... PRIVATE>

    def write_private(self, text):
        os.makedirs(self.home, exist_ok=True)
        with open(os.path.join(self.home, "words.md"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_private_block(self):
        self.write_private("# mine\n\nhand note, not an entry\n- **OPEN**: shared by hand\n<PRIVATE\n"
                           "- **BOSS**: my manager's name\nPRIVATE>\n")
        rc, out, _ = self.aum("def", "BOSS")
        self.assertEqual(rc, 0, out)
        self.assertIn("· private (never shared)", out.splitlines()[2])
        rc, out, _ = self.aum("def", "OPEN")
        self.assertIn("· private (yours; pr shares it)", out.splitlines()[2])
        rc, out, _ = self.aum("BOSS -> the team lead")  # a redefine stays inside the block
        self.assertEqual(rc, 0, out)
        self.assertIn("never shared", out)
        text = self.private()
        self.assertIn("hand note, not an entry", text)
        self.assertIn("- **OPEN**: shared by hand", text)
        self.assertLess(text.index("<PRIVATE"), text.index("**BOSS** (private"))
        self.assertLess(text.index("**BOSS** (private"), text.index("PRIVATE>"))
        self.assertNotIn("my manager", text)

    def test_pr_nothing_shareable(self):
        self.write_private("<PRIVATE\n- **BOSS**: my manager's name\nPRIVATE>\n")
        rc, out, _ = self.aum("pr")
        self.assertEqual(rc, 1, out)
        self.assertIn("no shareable private words", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
