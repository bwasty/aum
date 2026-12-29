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
SAFE_HOME = tempfile.mkdtemp(prefix="aum-vocab-safe-")
os.environ["AUM_HOME"] = SAFE_HOME  # in-process calls too: never the real ~/.config/aum
CLEAR = ("AUM_ROOT", "CHATSH_ROOT", "CHATSH_HISTORY", "AUM_LOCAL", "AUM_HOME", "XDG_CONFIG_HOME", "AUM_HISTFILE",
         "AUM_AGENT", "AUM_GH", "AUM_SPEC_REPO", "APPDATA", "AUM_TASKS")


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
        os.makedirs(os.path.join(self.tmp, ".git"))  # the cwd is its own repo: no TASKS.md found above it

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
        self.assertTrue(out.rstrip().endswith("⏎ pr ZAP --dry-run"), out)  # a second . only shows the diff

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

    # ticket 4: pr WORD..., the diff first, never <PRIVATE or proposals

    def test_pr_dry_run_selection(self):
        self.write_private("- **OPEN**: shared by hand\n<PRIVATE\n- **BOSS**: my manager's name\nPRIVATE>\n")
        self.aum("SHIP -> merge, then deploy")
        self.aum("propose ZAP: delete the scratch branch")
        rc, out, _ = self.aum("pr", "SHIP", "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · pr --dry-run · SHIP →"), out)
        self.assertIn("+- **SHIP** (local addition, ", out)
        self.assertIn('+ (SHIP "merge, then deploy") ;local', out)
        self.assertNotIn("OPEN", out)
        rc, out, _ = self.aum("pr", "--dry-run")  # no words: every shareable one
        self.assertIn("OPEN, SHIP", out.splitlines()[0])
        self.assertNotIn("BOSS", out)
        self.assertNotIn("ZAP", out)
        for word, why in (("BOSS", "never shared"), ("ZAP", "a proposal"), ("NOPE", "not in your private words")):
            rc, out, _ = self.aum("pr", word, "--dry-run")
            self.assertEqual(rc, 2, out)
            self.assertIn(why, out)
            self.assertIn("nothing sent", out)

    def test_pr_diff_before_prompt_no_tty(self):
        self.aum("SHIP -> merge, then deploy")
        self.env.update(AUM_SPEC_REPO=self.tmp, AUM_GH=sys.executable + " -c pass")  # stops before any push
        rc, out, _ = self.aum("pr", "SHIP", stdin="")
        self.assertEqual(rc, 2, out)
        self.assertIn("not pushed (no TTY to ask)", out)
        self.assertIn("+- **SHIP**", out)
        self.assertIn("⏎ pr SHIP --yes", out)

    def test_pr_with_fake_gh(self):
        """The whole pr path against a local bare remote; gh is a stub, nothing reaches GitHub."""
        import datetime, aum_define as d
        repo, remote, tools = (os.path.join(self.tmp, n) for n in ("repo", "remote.git", "tools"))
        os.makedirs(tools)
        shutil.copytree(self.root, os.path.join(repo, "aum-data"))
        gitenv = dict(self.env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                      GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        git = lambda *a, cwd=repo: subprocess.run(["git"] + list(a), cwd=cwd, env=gitenv, check=True,  # noqa: E731
                                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        git("init", "-q", "--bare", remote, cwd=self.tmp)
        git("init", "-q")
        git("checkout", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        git("remote", "add", "origin", remote)
        git("push", "-q", "origin", "main")
        fake = os.path.join(tools, "fake_gh.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write("import json, sys\na = sys.argv[1:]\n"
                    "if a[:2] == ['repo', 'view']: print(json.dumps({'nameWithOwner': 't/aum', "
                    "'viewerPermission': 'ADMIN', 'defaultBranchRef': {'name': 'main'}}))\n"
                    "elif a[:2] == ['pr', 'list']: print('[]')\n"
                    "elif a[:2] == ['pr', 'create']: print('https://github.invalid/t/aum/pull/7')\n"
                    "else: sys.exit(3)\n")
        self.write_private("<PRIVATE\n- **BOSS**: my manager's name\nPRIVATE>\n")
        saved = dict(os.environ)
        try:
            os.environ.clear()
            os.environ.update(gitenv)
            env = dict(gitenv, AUM_SPEC_REPO=repo, AUM_GH=f"{sys.executable} -I {fake}")
            root = os.path.join(repo, "aum-data")
            now = datetime.datetime(2026, 12, 26, 21, 0)
            d.define_local(root, "SHIP -> merge, then deploy", "SHIP", "merge, then deploy", now)
            d.define_local(root, "OTHER -> not this one", "OTHER", "not this one", now)
            code, text = d.share(root, "words.md", "grammar.md", "SHIP --yes", now=now, env=env)
            self.assertEqual(code, "OK", text)
            self.assertIn("draft PR #7 opened", text)
            show = git("show", "aum-define/2026-12-26:aum-data/words.md", cwd=remote).stdout
            self.assertIn("**SHIP** (local addition", show)
            self.assertNotIn("OTHER", show)
            self.assertNotIn("BOSS", show)
            self.assertIn("**SHIP** (private", self.private())  # kept: yours still wins locally
            self.assertIn("**SHIP** (shared 2026-12-26 21:00, https://github.invalid/t/aum/pull/7)",
                          self.private("shared.md"))
            code, text = d.share(root, "words.md", "grammar.md", "SHIP --yes", now=now, env=env)
            self.assertEqual(code, "FAIL", text)
            self.assertIn("already shared", text)
            code, text = d.share(root, "words.md", "grammar.md", "--dry-run", now=now, env=env)
            self.assertTrue(text.startswith("OK · pr --dry-run · OTHER →"), text)
        finally:
            os.environ.clear()
            os.environ.update(saved)

    # ticket 5: core

    def test_stage_lines_are_not_defines(self):
        import aum_define as d
        for line in ("spec: dark mode toggle", "Spec: dark mode toggle", "SPEC: x", "groom: #12", "->groom",
                     "->impl // expecting: pr link", "#12 ->impl ->show", "spec: x ->groom ->impl ->show"):
            self.assertTrue(d.is_stage(line), line)
            self.assertIsNone(d.parse_define(line), line)
        for line in ("SHIP -> merge, then deploy", "GOAL: what the sprint is for", "x -> impl the thing later"):
            self.assertFalse(d.is_stage(line), line)
            self.assertIsNotNone(d.parse_define(line), line)
        self.env["AUM_AGENT"] = "false"
        code, out, err = self.aum("Spec: dark mode toggle")
        self.assertNotIn("define", out)
        words = os.path.join(self.home, "words.md")
        self.assertFalse(os.path.exists(words) and "Spec" in self.private())

    def test_core_define_fails(self):
        import aum_define
        self.assertEqual(aum_define.define_local(self.root, "// -> x", "//", "x")[0], "FAIL")  # typed, // is the aside
        for line in (". -> ok", "d -> delete", "q: query", "case -> ignore case", "Public: x"):
            rc, out, _ = self.aum(line)
            self.assertEqual(rc, 2, (line, out))
            self.assertIn("core word: fixed for everyone, can't be redefined, not even privately", out)
        rc, out, _ = self.aum("propose d: delete")
        self.assertEqual(rc, 2, out)
        self.assertIsNone(self.private("words.md"))
        self.assertIsNone(self.private("proposals.md"))

    def test_core_first_in_def(self):
        self.write_private("- **q**: query (typed by hand)\n")
        rc, out, _ = self.aum("def", "q")
        self.assertEqual(rc, 0, out)
        self.assertIn("· core (fixed for everyone) · resolve 1", out.splitlines()[2])
        rc, out, _ = self.aum("def", "//")
        self.assertEqual(rc, 0, out)
        self.assertIn("· core (fixed for everyone) · resolve 1", out.splitlines()[2])

    def test_core_is_one_set(self):
        import aum_define, aum_alias
        self.assertEqual(set(aum_define.CORE_WORDS), set(aum_define.CORE))
        self.assertIn("core word", aum_alias.bad_name("case") or "")

    # 1.2.1 ticket 1: proposals inside the private words.md

    def test_private_words_proposals(self):
        self.write_private("- **IDEA** (proposal): a maybe word\n"
                           "- **HYPO**: a reading. Status: proposed (local).\n"
                           "- **BACK**: was proposed. Status: proposed. Status: defined\n"
                           "- **GIT**: git status of open branches\n"
                           "- **WORD**: a plain private word\n")
        for word in ("IDEA", "HYPO"):
            rc, out, _ = self.aum("def", word)
            self.assertEqual(rc, 0, out)
            head = out.splitlines()[2]
            self.assertIn("· proposal (in your words.md; not a rule) · resolve 6", head)
            rc, out, _ = self.aum("pr", word, "--dry-run")
            self.assertEqual(rc, 2, out)
            self.assertIn("a proposal", out)
        for word in ("BACK", "GIT", "WORD"):
            rc, out, _ = self.aum("def", word)
            self.assertIn("· private (yours; pr shares it) · resolve 2", out.splitlines()[2], word)
        rc, out, _ = self.aum("pr", "--dry-run")
        self.assertNotIn("IDEA", out.splitlines()[0])
        self.assertNotIn("HYPO", out.splitlines()[0])
        self.assertIn("WORD", out.splitlines()[0])
        rc, out, _ = self.aum("NEW -> (proposal) not sure yet")
        self.assertIn("marked as a proposal", out)

    # 1.2.1 ticket 2: the private grammar

    def write_home(self, name, text):
        os.makedirs(self.home, exist_ok=True)
        with open(os.path.join(self.home, name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_private_grammar(self):
        rc, out, _ = self.aum("summary")
        self.assertNotIn("+ private", out.splitlines()[0])  # missing file: no change
        self.write_home("grammar.md", "# my grammar\n\nVersion: 0.1\n\n```lisp\n(grammar\n"
                                      ' (ZORK "my private rule")\n (DWIM "my reading of dwim"))\n```\n')
        rc, out, _ = self.aum("def", "ZORK")
        self.assertEqual(rc, 0, out)
        self.assertIn("private grammar 1", out.splitlines()[0])
        self.assertIn("grammar.md:7 · private grammar · resolve 2", out.splitlines()[2])
        rc, out, _ = self.aum("def", "DWIM")  # before the public words.md and grammar
        self.assertIn("· private grammar · resolve 2", out.splitlines()[2])
        self.write_private("- **DWIM**: my own word\n")
        rc, out, _ = self.aum("def", "DWIM")  # private words come first
        self.assertIn("· private (yours", out.splitlines()[2])
        rc, out, _ = self.aum("summary", "--all")
        self.assertRegex(out.splitlines()[0], r"grammar \d+\.\d+\.\d+ \+ private ·")
        self.assertIn("2 entries", out)

    # 1.2.2 ticket 1: the private dictionary, columns by header name

    PDICT = ("# my dictionary\n\n| # | word | IT | all | tag | meaning |\n|--:|------|---:|----:|-----|---------|\n"
             "| 1 | ZORK | 5 | 5 | AUM | my private word (his) |\n"
             "| 2 | DWIM | 3 | 4 | AUM | do what I mean, privately (glossary; reading mine) |\n\n"
             "| meaning | source | word |\n|---|---|---|\n| no number column | chat | FROB |\n")

    def test_private_dictionary(self):
        rc, out, _ = self.aum("summary")
        self.assertNotIn("+ private", out.splitlines()[0])  # missing file: no change
        self.write_home("dictionary.md", self.PDICT)
        rc, out, _ = self.aum("summary")
        self.assertRegex(out.splitlines()[0], r"· dict v1 \d+ \+ private 3 ·")
        rc, out, _ = self.aum("def", "ZORK")
        self.assertEqual(rc, 0, out)
        self.assertIn("private dictionary 1", out.splitlines()[0])
        self.assertIn("dictionary.md:5 entry #1 · private dictionary · resolve 2", out.splitlines()[2])
        self.assertEqual("| ZORK | 5 | 5 | AUM | my private word (his) |", out.splitlines()[3])
        rc, out, _ = self.aum("def", "FROB")  # columns by name, not position; no # column
        self.assertIn("dictionary.md:10 · private dictionary · resolve 2", out)
        rc, out, _ = self.aum("def", "DWIM")  # 'reading mine': listed, labelled, at the proposal step
        self.assertEqual(rc, 0, out)
        rc, more, _ = self.aum("MORE")
        self.assertIn("entry #2 · private dictionary · reading · resolve 6", out + more)
        self.assertNotIn("reading · resolve 6", out.splitlines()[2])  # the public words.md entry ranks first

    def test_private_dictionary_symlink(self):
        target = os.path.join(self.tmp, "big-dictionary.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write(self.PDICT)
        self.link("dictionary.md", target)
        rc, out, _ = self.aum("summary")
        self.assertIn("+ private 3", out.splitlines()[0])
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), self.PDICT)  # read only

    # 1.2.2 ticket 2: ;mine lines of the private grammar are proposals

    def test_private_grammar_mine(self):
        self.write_home("grammar.md", "# my grammar\n\n```lisp\n(grammar\n"
                                      ' (ZORK "a reading")   ;mine: by analogy\n'
                                      ' (HOP -> WATCHER) ;his "," 16:47, reading mine\n'
                                      ' (FROB "no label"))\n```\n')
        rc, out, _ = self.aum("def", "ZORK")
        self.assertIn("grammar.md:5 · private grammar · proposal · resolve 6", out.splitlines()[2])
        rc, out, _ = self.aum("def", "WATCHER")
        self.assertIn("grammar.md:6 in (HOP …) · private grammar · resolve 2", out.splitlines()[2])
        rc, out, _ = self.aum("def", "FROB")
        self.assertIn("grammar.md:7 · private grammar · resolve 2", out.splitlines()[2])

    # 1.2.1 ticket 3: the private task list, $AUM_TASKS first

    def test_private_tasks(self):
        rc, out, _ = self.aum("summary", "--all")
        self.assertIn("tasks       none here (", out)  # the starter list is no board (1.3.1)
        self.write_home("TASKS.md", "# Mine\n\n# 7 [NEXT] TOP PRIO the private thing\n")
        rc, out, _ = self.aum("summary", "--all")
        self.assertIn("TOP PRIO 1", out.splitlines()[0])
        self.assertIn("#7 TOP PRIO the private thing", out)
        self.assertIn("tasks       private · ", out)
        rc, out, _ = self.aum("summary")
        self.assertIn("TOP         #7 TOP PRIO the private thing", out)
        rc, out, _ = self.aum("NEXT")
        self.assertIn("#7 · next · TOP PRIO the private thing", out)
        rc, out, _ = self.aum("TASKS", "--raw")
        self.assertEqual(rc, 0, out)
        self.assertIn("aumhome/TASKS.md · 3 lines", out)
        rc, out, _ = self.aum("TASKS")
        self.assertIn("TOP     #7    TOP PRIO the private thing", out)
        rc, out, _ = self.aum("HUD")
        self.assertIn("TOP #7 TOP PRIO the private thing", out)
        other = os.path.join(self.tmp, "elsewhere.md")
        with open(other, "w", encoding="utf-8") as f:
            f.write("# 9 [RUNNING] TOP PRIO from AUM_TASKS\n")
        self.env["AUM_TASKS"] = other
        rc, out, _ = self.aum("summary", "--all")
        self.assertIn("#9 TOP PRIO from AUM_TASKS", out)
        self.assertNotIn("#7", out)
        self.assertIn("tasks       $AUM_TASKS · ", out)
        rc, out, _ = self.aum("NEXT")
        self.assertIn("#9 · running", out)

    # 1.2.1 ticket 5: symlinks in the home are written through, never replaced

    def link(self, name, target):
        os.makedirs(self.home, exist_ok=True)
        try:
            os.symlink(target, os.path.join(self.home, name))
        except (OSError, NotImplementedError, AttributeError) as e:  # Windows without the privilege
            self.skipTest(f"no symlinks here: {e}")
        return os.path.join(self.home, name)

    def test_symlink_write_through(self):
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(elsewhere)
        target = os.path.join(elsewhere, "glossary.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("# my big glossary\n\n- **OLD**: kept as it is\n")
        words = self.link("words.md", target)
        rc, out, _ = self.aum("SHIP -> merge, then deploy")
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.islink(words))
        with open(target, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- **OLD**: kept as it is", text)
        self.assertIn("- **SHIP** (private, ", text)
        self.assertEqual([n for n in os.listdir(elsewhere) if n != "glossary.md"], [])  # no temp file left
        self.aum("SHIP -> merge, deploy, announce")  # a replace goes through too
        self.assertTrue(os.path.islink(words))
        with open(target, encoding="utf-8") as f:
            self.assertIn("merge, deploy, announce", f.read())
        # proposals, accepted, shared: dangling links get their targets created, the links stay
        links = {n: self.link(n, os.path.join(elsewhere, n)) for n in ("proposals.md", "accepted.md")}
        self.aum("propose ZAP: delete the scratch branch")
        self.aum("propose KEEP: one")
        self.assertEqual(self.aum("accept", "ZAP")[0], 0)
        self.assertEqual(self.aum("reject", "KEEP")[0], 0)
        for n, p in links.items():
            self.assertTrue(os.path.islink(p), n)
            self.assertTrue(os.path.isfile(os.path.join(elsewhere, n)), n)
        with open(os.path.join(elsewhere, "accepted.md"), encoding="utf-8") as f:
            self.assertIn("ZAP: delete the scratch branch", f.read())
        with open(target, encoding="utf-8") as f:
            self.assertIn("**ZAP** (private", f.read())

    def test_symlink_migration(self):
        os.makedirs(os.path.join(self.root, "local"))
        with open(os.path.join(self.root, "local", "words.md"), "w", encoding="utf-8") as f:
            f.write('- **OLD** (local, 2026-12-01 10:00, verbatim "OLD -> kept"): kept\n')
        target = os.path.join(self.tmp, "elsewhere", "words.md")
        words = self.link("words.md", target)  # dangling: its folder doesn't even exist yet
        rc, out, err = self.aum("def", "OLD")
        self.assertEqual(rc, 0, out)
        self.assertIn("moved your words", err)
        self.assertTrue(os.path.islink(words))
        with open(target, encoding="utf-8") as f:
            self.assertIn("**OLD**", f.read())

    def test_plain_write_atomic(self):
        import aum_define as d
        p = os.path.join(self.tmp, "plain", "x.md")
        d._write_lines(p, ["a", "b"])
        self.assertFalse(os.path.islink(p))
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), "a\nb\n")
        self.assertEqual(os.listdir(os.path.dirname(p)), ["x.md"])

    # 1.2.1 ticket 6: whole-file <PRIVATE

    def test_whole_file_private(self):
        for head in ("<PRIVATE", "\n<PRIVATE my whole glossary, never shared"):
            self.write_private(head + "\n# my glossary\n\n- **BOSS**: my manager\n- **TEAM**: the team\n")
            for word in ("BOSS", "TEAM"):
                rc, out, _ = self.aum("def", word)
                self.assertEqual(rc, 0, out)
                self.assertIn("· private (never shared) · resolve 2", out.splitlines()[2], (head, word))
                rc, out, _ = self.aum("pr", word, "--dry-run")
                self.assertEqual(rc, 2, out)
                self.assertIn("never shared", out)
            rc, out, _ = self.aum("SHIP -> merge, then deploy")  # appended at the end: still inside
            self.assertIn("never shared", out)
            rc, out, _ = self.aum("pr", "--dry-run")
            self.assertEqual(rc, 1, out)
            self.assertIn("no shareable private words", out)
        self.write_private("<PRIVATE\n- **BOSS**: my manager\nPRIVATE>\n")  # closed at the end: as before
        rc, out, _ = self.aum("def", "BOSS")
        self.assertIn("· private (never shared)", out.splitlines()[2])
        rc, out, _ = self.aum("SHIP -> merge, then deploy")
        self.assertIn("shareable", out)
        self.assertNotIn("never shared", out)
        self.write_private("# mine\n<PRIVATE later on the line\n- **OPEN**: shared\n")  # not the first line
        rc, out, _ = self.aum("def", "OPEN")
        self.assertIn("· private (yours; pr shares it)", out.splitlines()[2])

    # 1.2.1 ticket 4: the private agent rules

    def test_private_skill(self):
        rc, out, _ = self.aum("SKILL")
        self.aum("MORE")
        self.assertNotIn("Your rules", out)
        self.write_home("SKILL.md", "# my rules\n\n- answer in German\n")
        rc, out, _ = self.aum("SKILL")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · SKILL · aum"), out)
        rc, more, _ = self.aum("MORE")
        self.assertEqual(rc, 0, more)
        self.assertIn("spec    aum-data/spec.md", more)
        self.assertRegex(more, r"\nYour rules \(\S*aumhome/SKILL.md\)\n# my rules\n\n- answer in German")
        self.assertLess(more.index("spec    aum-data"), more.index("Your rules"))
        with open(os.path.join(REPO, "aum", "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("`$AUM_HOME/SKILL.md`) exists, read it after this file", f.read())


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SAFE_HOME, ignore_errors=True)
