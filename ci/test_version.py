"""Tests for the version word: `aum version` / `aum VERSION` print the installed skill's aum/VERSION file.

Run from the repo root: python3 -I ci/test_version.py. Stdlib only. Every test gets a temp HOME, AUM_HOME and a
copy of the aum/ folder, so no real ~/.config/aum is read and the VERSION file can be changed safely.
"""
import os, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLEAR = ("AUM_ROOT", "CHATSH_ROOT", "CHATSH_HISTORY", "AUM_LOCAL", "AUM_HOME", "XDG_CONFIG_HOME", "AUM_HISTFILE",
         "AUM_AGENT", "AUM_GH", "AUM_SPEC_REPO", "APPDATA", "AUM_TASKS", "AUM_AGENT_YES", "AUM_WS")


class Version(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aum-version-test-")
        self.skill = os.path.join(self.tmp, "skill", "aum")
        shutil.copytree(os.path.join(REPO, "aum"), self.skill, ignore=shutil.ignore_patterns("__pycache__"))
        self.cwd = os.path.join(self.tmp, "work")
        os.makedirs(self.cwd)
        self.env = {k: v for k, v in os.environ.items() if k not in CLEAR}
        self.env.update(HOME=os.path.join(self.tmp, "userhome"), AUM_HOME=os.path.join(self.tmp, "aumhome"),
                        CHATSH_HISTORY=os.path.join(self.tmp, "hist"), AUM_HISTFILE=os.path.join(self.tmp, "rl"),
                        AUM_AGENT="false")
        os.makedirs(self.env["HOME"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def aum(self, *line):
        p = subprocess.run([sys.executable, "-I", os.path.join(self.skill, "aum.py")] + list(line), env=self.env,
                           cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def test_version_prints_the_version_file(self):
        with open(os.path.join(REPO, "aum", "VERSION"), encoding="utf-8") as f:
            want = f.read().strip()
        for word in ("version", "VERSION"):
            rc, out, err = self.aum(word)
            self.assertEqual(rc, 0, out + err)
            self.assertEqual(out.splitlines()[0], f"OK · {word} · {want}")

    def test_version_reads_the_installed_copy(self):
        with open(os.path.join(self.skill, "VERSION"), "w", encoding="utf-8") as f:
            f.write("aum skill 9.8.7\n")
        rc, out, _ = self.aum("version")
        self.assertEqual((rc, out.splitlines()[0]), (0, "OK · version · aum skill 9.8.7"))

    def test_missing_version_file_fails(self):
        os.remove(os.path.join(self.skill, "VERSION"))
        rc, out, _ = self.aum("version")
        self.assertEqual(rc, 2, out)
        self.assertTrue(out.startswith("FAIL · version · "), out)

    def test_help_lists_version(self):
        rc, out, _ = self.aum("HELP", "version")
        self.assertEqual(rc, 0, out)
        self.assertIn("VERSION", out)


if __name__ == "__main__":
    unittest.main()
