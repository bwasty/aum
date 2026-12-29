"""Tests for workspaces (1.4.0): workspaces.md, cd/pwd, the global view at ~, per-project scope and confinement,
the TASKS adapters, TOP vs top, lowercase cat, backward compatibility and the Workbench keeping its project.

Run from the repo root: python3 -I ci/test_workspaces.py. Stdlib only. Every test gets a temp HOME and AUM_HOME, a
copy of aum-data and temp git repos, so no real TASKS.md, workspaces.md or ~/.config/aum is read.
"""
import http.client, json, os, shutil, socket, subprocess, sys, tempfile, time, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUM = os.path.join(REPO, "aum", "aum.py")
sys.path.insert(0, os.path.join(REPO, "aum"))
sys.dont_write_bytecode = True
SAFE_HOME = tempfile.mkdtemp(prefix="aum-ws-safe-")
os.environ["AUM_HOME"] = SAFE_HOME  # in-process calls too: never the real ~/.config/aum
import aum_tasks  # noqa: E402
import aum_ws  # noqa: E402

CLEAR = ("AUM_ROOT", "CHATSH_ROOT", "CHATSH_HISTORY", "AUM_LOCAL", "AUM_HOME", "XDG_CONFIG_HOME", "AUM_HISTFILE",
         "AUM_AGENT", "AUM_GH", "AUM_SPEC_REPO", "APPDATA", "AUM_TASKS", "AUM_AGENT_YES", "AUM_WS", "AUM_PROJECT",
         "AUM_UI_PORT", "AUM_STATE", "AUM_BROWSER", "AUM_UI_ALLOW_HOST", "CHATSH_PAGE")

AUM_BOARD = "# Tasks\n\n# 1 [open] alpha one\n# 2 [DONE 2026-01-01] alpha two\n# 3 [open] TOP PRIO alpha three\n"
HEAD_BOARD = "# Board\n\n### #7 [DONE] beta seven\n### #8 beta eight\nState: blocked\n### #9 beta nine\n"
BOX_BOARD = "# list\n\n- [x] gamma done\n- [ ] gamma open\n- [ ] gamma later\n"


def git_init(d):
    os.makedirs(d, exist_ok=True)
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q", d], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        os.makedirs(os.path.join(d, ".git"))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="aum-ws-test-"))
        self.home = os.path.join(self.tmp, "aumhome")
        self.root = os.path.join(self.tmp, "data")
        self.code = os.path.join(self.tmp, "code")
        self.cwd = os.path.join(self.tmp, "work")
        shutil.copytree(os.path.join(REPO, "aum", "aum-data"), self.root)
        for name, fname, text in (("alpha", "TASKS.md", AUM_BOARD), ("beta", "tasks.md", HEAD_BOARD),
                                  ("gamma", "Tasks.md", BOX_BOARD), ("delta", None, None)):
            git_init(os.path.join(self.code, name))
            if fname:
                self.write(os.path.join(self.code, name, fname), text)
        self.write(os.path.join(self.code, "alpha", "README.md"), "alpha readme\n")
        os.makedirs(os.path.join(self.code, "not-a-repo"))
        self.write(os.path.join(self.code, "secret.txt"), "outside every project\n")
        self.write(os.path.join(self.home, "workspaces.md"),
                   "# Workspaces\n\n"
                   f"- **code**: {self.code}/*\n"
                   f"- **mixed**: {os.path.join(self.code, 'delta')}, {os.path.join(self.code, 'alpha')}"
                   " · board: jira ABC\n"
                   "- **rel**: ../code\n")
        os.makedirs(self.cwd)
        self.env = {k: v for k, v in os.environ.items() if k not in CLEAR}
        self.env.update(HOME=os.path.join(self.tmp, "userhome"), AUM_HOME=self.home, AUM_ROOT=self.root,
                        CHATSH_HISTORY=os.path.join(self.tmp, "hist"), AUM_HISTFILE=os.path.join(self.tmp, "rl"),
                        AUM_AGENT="false")
        os.makedirs(self.env["HOME"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def aum(self, *line, cwd=None, stdin=None, env=None):
        p = subprocess.run([sys.executable, "-I", AUM] + list(line), env=dict(self.env, **(env or {})),
                           cwd=cwd or self.cwd, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=60)
        return p.returncode, p.stdout, p.stderr


class Workspaces(Base):
    # ticket 1: workspaces.md, --ws, AUM_WS, ws

    def test_ws_lists_workspaces(self):
        rc, out, _ = self.aum("ws")
        self.assertEqual(rc, 0, out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("OK · ws · 3 workspaces · "), out)
        self.assertIn("  code · 4 projects", lines)
        self.assertIn("  mixed · 2 projects · board: jira", lines)
        self.assertIn("  rel · 4 projects", lines)  # relative to the file, a folder of repos = PATH/*
        rc, out, _ = self.aum("--ws", "code", "ws")
        self.assertIn("* code · 4 projects", out.splitlines())

    def test_ws_unknown_and_missing_file(self):
        rc, out, _ = self.aum("--ws", "nope", "TOP")
        self.assertEqual(rc, 2, out)
        self.assertTrue(out.startswith("FAIL · ws nope · no workspace nope"), out)
        rc, out, _ = self.aum("TOP", env={"AUM_WS": "nope"})
        self.assertEqual(rc, 2, out)
        os.remove(os.path.join(self.home, "workspaces.md"))
        rc, out, _ = self.aum("ws")
        self.assertEqual(rc, 1, out)
        self.assertTrue(out.startswith("PARTIAL · ws · no "), out)
        self.assertIn("- **NAME**: PATH", out)

    def test_board_folder_with_nested_repo_is_one_project(self):
        d = os.path.join(self.tmp, "assistant")
        os.makedirs(os.path.join(d, "inner"))
        git_init(os.path.join(d, "inner"))
        self.write(os.path.join(d, "TASKS.md"), "# 1 [open] board item\n")
        self.write(os.path.join(self.home, "workspaces.md"), f"- **mix**: {d}\n")
        code, out, err = self.aum("--ws", "mix", "TOP")
        self.assertIn("assistant · #1 board item", out)
        self.assertNotIn("inner", out)
        self.write(os.path.join(self.home, "workspaces.md"), f"- **mix**: board={d}\n")
        code, out, err = self.aum("--ws", "mix", "TOP")
        self.assertIn("board · #1 board item", out)

    def test_parse_line(self):
        w = aum_ws.parse_line("- **work**: ~/a, b/* · board: jira ABC DEF", "/base")
        self.assertEqual(w.name, "work")
        self.assertEqual(w.paths, [os.path.expanduser("~/a"), os.path.join("/base", "b/*")])
        self.assertEqual(w.board, {"kind": "jira", "args": ["ABC", "DEF"]})
        self.assertIsNone(aum_ws.parse_line("just prose", "/base"))

    # ticket 4: the global view at ~

    def test_global_top(self):
        rc, out, _ = self.aum("--ws", "code", "TOP")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines(), ["OK · TOP · ~ · code · 4 projects", "alpha · #3 TOP PRIO alpha three",
                                            "beta · #9 beta nine", "delta · —", "gamma · #2 gamma open"])
        rc, out2, _ = self.aum("--ws", "code", "t")
        self.assertEqual(out2, out)

    def test_global_top_via_tracker(self):
        rc, out, _ = self.aum("--ws", "mixed", "TOP")
        self.assertEqual(rc, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[1:3], ["delta · via tracker", "alpha · #3 TOP PRIO alpha three"])
        self.assertTrue(lines[3].startswith("via tracker (jira ABC): ask the tracker (agent:"), out)

    def test_global_next_suggests_cd(self):
        rc, out, _ = self.aum("--ws", "code", "NEXT")
        self.assertEqual(out.splitlines(), ["OK · NEXT · alpha · #3 TOP PRIO alpha three", "⏎ cd alpha"])
        rc, out, _ = self.aum("--json", "--ws", "code", "n")
        data = json.loads(out)
        self.assertEqual(data["suggestion"], "cd alpha")
        self.assertIsNone(data["project"])

    def test_global_tasks_and_ls(self):
        rc, out, _ = self.aum("--ws", "code", "TASKS")
        self.assertEqual(out.splitlines()[1:], ["alpha · 2 open/1 done", "beta · 1 open/1 done · 1 blocked",
                                                "delta · —", "gamma · 2 open/1 done"])
        rc, out, _ = self.aum("--ws", "code", "tasks")
        self.assertIn("alpha · 2 open/1 done", out)
        rc, out, _ = self.aum("--ws", "code", "LS")
        self.assertEqual(out.splitlines(), ["OK · LS · ~ · 4 projects", "alpha/", "beta/", "delta/", "gamma/"])
        rc, out, _ = self.aum("--ws", "code", "ls")
        self.assertIn("gamma/", out)
        rc, out, _ = self.aum("--ws", "code", "s")
        self.assertTrue(out.startswith("OK · STATUS · ~ · 4 projects"), out)
        self.assertIn("alpha · ", out)

    # ticket 2: cd / pwd, per-project scope

    def test_repl_cd_pwd(self):
        lines = ["pwd", "cd be", "pwd", "TOP", "cd ~", "pwd", "cd gamma", "cd ..", "cd ..", "cd -", "pwd", "q"]
        rc, out, _ = self.aum("--ws", "code", stdin="\n".join(lines) + "\n")
        self.assertEqual(rc, 0, out)
        self.assertIn("OK · pwd · ~ · code · 4 projects", out)
        self.assertIn("OK · cd ~/beta", out)
        self.assertIn(f"OK · pwd · ~/beta\n{os.path.join(self.code, 'beta')}", out)
        self.assertIn("OK · TOP · ~/beta\n#9 beta nine", out)
        self.assertIn("OK · cd ~ · code · 4 projects", out)
        self.assertIn("FAIL · cd .. · outside the workspace", out)
        self.assertIn(f"OK · pwd · ~/gamma\n{os.path.join(self.code, 'gamma')}", out)  # cd - back to gamma

    def test_cd_one_shot_and_bad_names(self):
        rc, out, _ = self.aum("--ws", "code", "cd", "alpha")
        self.assertEqual(rc, 0, out)
        self.assertIn("(one-shot: --project alpha keeps it)", out)
        rc, out, _ = self.aum("--ws", "code", "cd", "zzz")
        self.assertEqual(rc, 2, out)
        self.assertIn("no such project", out)
        w = aum_ws.Workspace("t", [])
        w._projects = [aum_ws.Project("alpha", "/a"), aum_ws.Project("alpine", "/b")]
        self.assertEqual(w.find("alpi")[0].name, "alpine")
        self.assertIsNone(w.find("al")[0])
        self.assertIn("ambiguous: alpha, alpine", w.find("al")[1])

    def test_project_one_shot(self):
        rc, out, _ = self.aum("--ws", "code", "--project", "gamma", "TOP")
        self.assertEqual(out.splitlines()[:2], ["OK · TOP · ~/gamma", "#2 gamma open"])
        rc, out, _ = self.aum("--ws", "code", "TOP", env={"AUM_PROJECT": "gamma"})
        self.assertIn("#2 gamma open", out)
        rc, out, _ = self.aum("--ws", "code", "--project", "gamma", "TASKS")
        self.assertTrue(out.startswith("OK · TASKS · ~/gamma/Tasks.md · "), out)
        self.assertIn("- [ ] gamma later", out)
        rc, out, _ = self.aum("--ws", "code", "--project", "gamma", "cat", "tasks")
        self.assertEqual(out.splitlines()[:2], ["OK · cat tasks · 5 lines", "(matched Tasks.md)"])
        rc, out, _ = self.aum("--ws", "code", "--project", "beta", "NEXT")
        self.assertEqual(out.splitlines()[:3], ["OK · NEXT · ~/beta", "#9 · next · beta nine", "⏎ ."])
        rc, out, _ = self.aum("--ws", "code", "--project", "delta", "TOP")
        self.assertEqual(rc, 1, out)
        self.assertIn("no TASKS.md here", out)
        rc, out, _ = self.aum("--ws", "code", "--project", "alpha", "LS")
        self.assertEqual(out.splitlines(), ["OK · LS", "README.md", "TASKS.md"])
        rc, out, _ = self.aum("--ws", "code", "--project", "nope", "LS")
        self.assertEqual(rc, 2, out)
        rc, out, _ = self.aum("--project", "alpha", "LS")
        self.assertEqual(rc, 2, out)
        self.assertIn("needs a workspace", out)

    def test_confinement(self):
        for line in (("cat", "../beta/tasks.md"), ("cat", "../secret.txt"), ("head", "../secret.txt"),
                     ("LS", ".."), ("ls", "../.."), ("cd", "../.."), ("cd", "/"), ("cat", "/etc/hostname")):
            rc, out, _ = self.aum("--ws", "code", "--project", "alpha", *line)
            self.assertEqual(rc, 2, f"{line}: {out}")
            self.assertIn("outside", out.splitlines()[0], f"{line}: {out}")
            self.assertNotIn("outside every project", out)
        for line in (("cat", "README.md"), ("RG", "readme"), ("DIFF",), ("head", "README.md")):
            rc, out, _ = self.aum("--ws", "code", *line)  # at ~: no single root
            self.assertEqual(rc, 1, f"{line}: {out}")
            self.assertIn("cd NAME first", out)

    # ticket 3: the TASKS adapters

    def test_adapters(self):
        fmt, items = aum_tasks.parse(AUM_BOARD)
        self.assertEqual(fmt, "aum")
        self.assertEqual([i.id for i in aum_tasks.ranked(items)], ["3", "1"])
        fmt, items = aum_tasks.parse(HEAD_BOARD)
        self.assertEqual(fmt, "heading")
        self.assertEqual([(i.id, i.status) for i in items], [("7", "done"), ("8", "blocked"), ("9", "open")])
        fmt, items = aum_tasks.parse(BOX_BOARD)
        self.assertEqual(fmt, "checkbox")
        self.assertEqual(aum_tasks.counts(items), {"open": 2, "done": 1, "blocked": 0})
        fmt, items = aum_tasks.parse("# Ideas\n\n## first idea\n## second [done]\n")
        self.assertEqual((fmt, [i.title for i in aum_tasks.ranked(items)]), ("headings", ["first idea"]))
        fmt, items = aum_tasks.parse("# T\n\n# 1 [open] later\n# 2 [open] prio: 1 sooner\n```\n# 3 [open] fenced\n```\n")
        self.assertEqual([i.id for i in aum_tasks.ranked(items)], ["2", "1"])
        self.assertEqual(aum_tasks.parse(""), ("none", []))
        self.assertEqual(os.path.basename(aum_tasks.find_board(os.path.join(self.code, "beta"))), "tasks.md")
        self.assertIsNone(aum_tasks.find_board(os.path.join(self.code, "delta")))


class CaseAndCompat(Base):
    def setUp(self):
        super().setUp()
        git_init(self.cwd)
        self.write(os.path.join(self.cwd, "TASKS.md"), "# 4 [open] the repo task\n# 5 [open] TOP PRIO the urgent one\n")

    # ticket 5: TOP vs top

    def test_top_vs_top(self):
        for word in ("TOP", "t", "T"):
            rc, out, _ = self.aum(word)
            self.assertEqual(rc, 0, out)
            self.assertEqual(out.splitlines()[:2], ["OK · TOP", "#5 TOP PRIO the urgent one"], word)
        rc, out, _ = self.aum("top")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · top\n"), out)
        self.assertNotIn("#5", out)
        if sys.platform.startswith("linux"):
            self.assertIn("Mem:", out)
        rc, out, _ = self.aum("MORE")
        self.assertIn("#4 the repo task", out)
        rc, out, _ = self.aum("HELP", "top")
        self.assertIn("load and memory", out.lower())
        rc, out, _ = self.aum("HELP", "TOP")
        self.assertIn("top open task", out)

    # ticket 6: lowercase cat (#17)

    def test_cat_lowercase(self):
        rc, out, _ = self.aum("cat", "tasks")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[:3], ["OK · cat tasks · 2 lines", "(matched TASKS.md)", "# 4 [open] the repo task"])
        rc, out, _ = self.aum("cat", "tasks.md")
        self.assertIn("(matched TASKS.md)", out)
        rc, out, _ = self.aum("cat", "TASKS.md")
        self.assertNotIn("matched", out)
        self.write(os.path.join(self.cwd, "README.md"), "one\n")
        self.write(os.path.join(self.cwd, "readme.MD"), "two\n")
        rc, out, _ = self.aum("cat", "readme")
        if len([e for e in os.listdir(self.cwd) if e.lower() == "readme.md"]) == 2:
            self.assertEqual(rc, 2, out)
            self.assertEqual(out.strip(), "FAIL · cat readme · readme: ambiguous: README.md, readme.MD")
        else:  # a case-insensitive file system (macOS): the two names are one file
            self.assertIn("(matched README.md)", out)
        self.write(os.path.join(self.cwd, "NOTES"), "a\n")  # NOTES and notes.md: two files on every file system
        self.write(os.path.join(self.cwd, "notes.md"), "b\n")
        rc, out, _ = self.aum("cat", "notes")
        self.assertEqual(rc, 2, out)
        self.assertEqual(out.strip(), "FAIL · cat notes · notes: ambiguous: NOTES, notes.md")
        for line in (("cat", "../x"), ("cat", "nope"), ("cat",), ("cat", "-n", "TASKS.md"), ("cat", "spec")):
            rc, out, _ = self.aum(*line)
            self.assertEqual(rc, 2, f"{line}: {out}")
            self.assertTrue(out.startswith("FAIL · cat"), f"{line}: {out}")
            self.assertNotIn("SHOW", out)
        rc, out, _ = self.aum("CAT", "spec")  # the uppercase register keeps SHOW
        self.assertIn("SHOW", out.splitlines()[0])
        self.assertEqual(rc, 0, out)
        self.assertIn("AUM core spec", out)

    def test_ls_rg_show_use_the_cwd(self):
        self.write(os.path.join(self.cwd, "README.md"), "cwd readme\n")
        self.write(os.path.join(self.cwd, "aum", "marker.txt"), "in aum\n")
        rc, out, _ = self.aum("LS")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · LS\n"), out)
        self.assertIn("README.md", out)
        self.assertIn("TASKS.md", out)
        self.assertNotIn("dictionary.md", out)
        self.assertNotIn("vocabularies.md", out)
        rc, out, _ = self.aum("ls")
        self.assertIn("README.md", out)
        rc, out, _ = self.aum("LS", "aum")
        self.assertEqual(rc, 0, out)
        self.assertIn("marker.txt", out)
        rc, out, _ = self.aum("LS", "..")
        self.assertEqual(rc, 2, out)
        self.assertIn("outside the current folder", out)
        if shutil.which("rg"):  # RG runs ripgrep, which the CI runners don't have
            rc, out, _ = self.aum("RG", "cwd")
            self.assertEqual(rc, 0, out)
            self.assertIn("README.md", out)
        rc, out, _ = self.aum("SHOW", "spec")
        self.assertEqual(rc, 0, out)
        self.assertIn("AUM core spec", out)
        rc, out, _ = self.aum("CAT", "README.md")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · SHOW\n"), out)
        self.assertIn("cwd readme", out)
        rc, out, _ = self.aum("SHOW", "TASKS.md")
        self.assertEqual(rc, 0, out)
        self.assertIn("the repo task", out)

    def test_help_colon_form_and_no_agent_message(self):
        rc, out, _ = self.aum("HELP")
        self.assertEqual(rc, 0, out)
        self.assertIn("SHOW:spec = one word", out)
        self.assertNotIn("HEAD:arg", out)
        rc, out, _ = self.aum("SHOW:spec")
        self.assertEqual(rc, 0, out)
        env = dict(AUM_AGENT="")
        env["PATH"] = self.tmp  # no claude / codex
        rc, out, _ = self.aum("HEAD", "README.md", env=env)
        self.assertEqual(rc, 2, out)
        self.assertIn("no agent configured", out)
        self.assertIn("AUM_AGENT", out)

    # backward compatibility: no workspace

    def test_no_workspace_unchanged(self):
        rc, out, _ = self.aum("status")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("OK · STATUS\n## "), out)
        rc, out, _ = self.aum("TASKS", "--raw")
        self.assertIn("# 4 [open] the repo task", out)
        rc, out, _ = self.aum("TASKS")
        self.assertEqual(out.splitlines()[1:], ["TOP     #5    TOP PRIO the urgent one", "NEXT    #4    the repo task"])
        rc, out, _ = self.aum("NEXT")
        self.assertIn("#5 · next · TOP PRIO the urgent one", out)
        rc, out, _ = self.aum("pwd")
        self.assertEqual(out.strip(), f"OK · pwd · {self.cwd}")
        rc, out, _ = self.aum("cd", "x")
        self.assertTrue(out.startswith("PARTIAL · cd · only inside the REPL"), out)
        rc, out, _ = self.aum("--json", "summary")
        self.assertEqual(json.loads(out)["project"], None)


class WorkbenchKeepsProject(Base):
    def test_cd_sticks_across_requests(self):
        port = free_port()
        env = dict(self.env, AUM_UI_PORT=str(port), AUM_BROWSER="none", AUM_STATE=os.path.join(self.tmp, "state"))
        try:
            rc, out, _ = self.aum("ui", "--ws", "code", env=env)
            self.assertEqual(rc, 0, out)
            self.assertIn("ws code", out)

            def post(line):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
                c.request("POST", "/command", json.dumps({"line": line}),
                          {"Content-Type": "application/json", "Host": f"127.0.0.1:{port}"})
                r = c.getresponse()
                self.assertEqual(r.status, 200)
                return json.loads(r.read())
            self.assertEqual(post("cd alpha")["heading"], "OK · cd ~/alpha")
            r = post("pwd")
            self.assertEqual(r["heading"], "OK · pwd · ~/alpha")
            self.assertEqual(r["message"], os.path.join(self.code, "alpha"))
            self.assertEqual(r["context"], "aum · ~/alpha")
            self.assertIn("README.md", post("LS")["message"])
            self.assertEqual(post("cd ~")["heading"], "OK · cd ~ · code · 4 projects")
            self.assertTrue(post("pwd")["heading"].startswith("OK · pwd · ~ · code"))
        finally:
            self.aum("ui", "stop", env=env)
            state = os.path.join(self.tmp, "state", "ui.json")
            if os.path.exists(state):  # a server left behind: kill it
                try:
                    with open(state) as f:
                        os.kill(json.load(f)["pid"], 15)
                except (OSError, ValueError, KeyError):
                    pass
                time.sleep(0.2)


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SAFE_HOME, ignore_errors=True)
