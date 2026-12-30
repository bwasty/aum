#!/bin/sh
# CI test for the public repo: the aum/ folder works as an installed skill, and the license is in place.
# Run from the repo root: sh ci/smoke.sh. Exit 0 = all ok, 1 = a check failed.
set -u
root=$(pwd)
fail=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1"; fail=1; }

[ -f "$root/aum/SKILL.md" ] && [ -f "$root/aum/aum.py" ] && ok "aum/ folder" || bad "aum/ folder missing"
[ -f "$root/LICENSE.md" ] && cmp -s "$root/LICENSE.md" "$root/aum/LICENSE.md" && ok "LICENSE.md" || bad "LICENSE.md missing or not the same as aum/LICENSE.md"
case "$(tr -d ' \n' < "$root/VERSION" 2>/dev/null)" in [0-9]*.[0-9]*.[0-9]*) ok "VERSION" ;; *) bad "VERSION" ;; esac
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -m py_compile "$root"/aum/*.py && ok "py_compile" || bad "py_compile"

# The two vocabularies (private home, proposals, <PRIVATE, pr, core): temp homes only, no GitHub
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -I "$root/ci/test_vocab.py" 2>&1 | tail -1 | grep -q '^OK' && ok "vocabularies (ci/test_vocab.py)" || bad "vocabularies (python3 -I ci/test_vocab.py)"
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -I "$root/ci/test_tracker.py" 2>&1 | tail -1 | grep -q '^OK' && ok "tracker fallback (ci/test_tracker.py)" || bad "tracker fallback (python3 -I ci/test_tracker.py)"
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -I "$root/ci/test_tasks_view.py" 2>&1 | tail -1 | grep -q '^OK' && ok "tasks view (ci/test_tasks_view.py)" || bad "tasks view (python3 -I ci/test_tasks_view.py)"
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -I "$root/ci/test_workspaces.py" 2>&1 | tail -1 | grep -q '^OK' && ok "workspaces (ci/test_workspaces.py)" || bad "workspaces (python3 -I ci/test_workspaces.py)"
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -I "$root/ci/test_version.py" 2>&1 | tail -1 | grep -q '^OK' && ok "version word (ci/test_version.py)" || bad "version word (python3 -I ci/test_version.py)"
# The shared, language-independent fixtures (ci/fixtures/README.md) against the Python reference
fx=$(python3 -I -B "$root/ci/run_fixtures.py" 2>&1 | tail -1)
case "$fx" in "OK · fixtures · "*) ok "$fx" ;; *) bad "shared fixtures · $fx (python3 -I ci/run_fixtures.py)" ;; esac

home=$(mktemp -d); cwd=$(mktemp -d)
export AUM_HOME="$home/.config/aum"  # never the real private vocabulary
mkdir -p "$home/.claude/skills"
cp -R "$root/aum" "$home/.claude/skills/aum"
for words in "SKILL" "def DWIM" "summary" "am prims" "am cheat" "am expand ;s"; do
  # shellcheck disable=SC2086
  first=$(cd "$cwd" && env -u AUM_ROOT -u CHATSH_ROOT -u CHATSH_HISTORY HOME="$home" python3 -I "$home/.claude/skills/aum/aum.py" $words 2>&1 | head -1)
  case "$first" in "OK · "*|"am · "* ) ok "aum $words · $first" ;; *) bad "aum $words · $first" ;; esac
done

# Test am validate (all primitives exist in sources)
result=$(cd "$cwd" && env -u AUM_ROOT -u CHATSH_ROOT -u CHATSH_HISTORY HOME="$home" python3 -I "$home/.claude/skills/aum/aum.py" "am validate" 2>&1 | head -1)
case "$result" in "OK · am validate"* ) ok "am validate · $result" ;; *) bad "am validate · $result" ;; esac

# Test am test (all examples pass)
result=$(cd "$cwd" && env -u AUM_ROOT -u CHATSH_ROOT -u CHATSH_HISTORY HOME="$home" python3 -I "$home/.claude/skills/aum/aum.py" "am test" 2>&1 | head -1)
case "$result" in "OK · am test"* ) ok "am test · $result" ;; *) bad "am test · $result" ;; esac

# Test am REPL: pipe 's' and 'q', check expansion works (STATUS may fail in non-git dir)
result=$(cd "$cwd" && printf 's\nq\n' | env -u AUM_ROOT -u CHATSH_ROOT -u CHATSH_HISTORY HOME="$home" python3 -I "$home/.claude/skills/aum/am.py" 2>&1)
case "$result" in *"→ STATUS"* ) ok "am REPL s q" ;; *) bad "am REPL s q · $result" ;; esac

# Test ;; escape through aum.py (must NOT go through dense mode)
result=$(cd "$cwd" && env -u AUM_ROOT -u CHATSH_ROOT -u CHATSH_HISTORY HOME="$home" python3 -I "$home/.claude/skills/aum/aum.py" ';;literal' 2>&1 | head -1)
case "$result" in "FAIL · ;literal"*) ok "am ;; escape · $result" ;; *) bad "am ;; escape · expected 'FAIL · ;literal', got: $result" ;; esac

# The layers (1.3.0): aumsh, forest, test stress, the Workbench (real server on a free port, killed in any case)
skill="$home/.claude/skills/aum"
run() { (cd "$cwd" && env -u AUM_ROOT -u CHATSH_ROOT -u CHATSH_HISTORY HOME="$home" "$@" 2>&1 < /dev/null); }
result=$(run sh "$skill/aumsh" -n 'git st' | head -1)
case "$result" in "→ git status --short --branch") ok "aumsh -n 'git st' · $result" ;; *) bad "aumsh -n 'git st' · $result" ;; esac
result=$(run python3 -I "$skill/aum.py" --sh -n 'git st' | head -1)
case "$result" in "→ git status --short --branch") ok "aum --sh -n 'git st'" ;; *) bad "aum --sh -n 'git st' · $result" ;; esac
result=$(run python3 -I "$skill/aum.py" forest DWIM --brief | head -1)
case "$result" in "OK · forest"*) ok "aum forest DWIM --brief · $result" ;; *) bad "aum forest DWIM --brief · $result" ;; esac
mkdir -p "$home/stress/namah"
printf 'kind: translit\nfile: text.txt\n' > "$home/stress/namah/check"
printf '[deva]\nनमः\n[iast-sandhi]\nnamaḥ\n[iast-perf]\nnamaḥ\n' > "$home/stress/namah/text.txt"
result=$(AUM_STRESS_DIR="$home/stress" run python3 -I "$skill/aum.py" test stress | head -1)
case "$result" in "OK · test stress · 1/1 pass"*) ok "aum test stress · $result" ;; *) bad "aum test stress · $result" ;; esac
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
export AUM_UI_PORT="$port" AUM_BROWSER=none AUM_STATE="$home/state"
result=$(run python3 -I "$skill/aum.py" ui | head -1)
case "$result" in "OK · ui") ok "aum ui · port $port" ;; *) bad "aum ui · $result" ;; esac
probe() { python3 - "$port" "$1" "$2" <<'EOF'
import http.client, sys
c = http.client.HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=10)
c.request("GET", sys.argv[2])
r = c.getresponse()
sys.exit(0 if r.status == 200 and sys.argv[3].encode() in r.read() else 1)
EOF
}
probe / '<title>aum Workbench</title>' && ok "Workbench GET /" || bad "Workbench GET / (title)"
probe /app/ '<title>aum</title>' && ok "Workbench GET /app/ (phone app)" || bad "Workbench GET /app/"
result=$(run python3 -I "$skill/aum.py" ui stop | head -1)
case "$result" in "OK · ui stop") ok "aum ui stop" ;; *) bad "aum ui stop · $result" ;; esac
if [ -f "$home/state/ui.json" ]; then  # a server left behind: kill it
  kill "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$home/state/ui.json")" 2>/dev/null || true
fi
unset AUM_UI_PORT AUM_BROWSER AUM_STATE
rm -rf "$home" "$cwd"
exit $fail
