#!/bin/sh
# CI test for the public repo: the aum/ folder works as an installed skill, and the license is in place.
# Run from the repo root: sh ci/smoke.sh. Exit 0 = all ok, 1 = a check failed.
set -u
root=$(pwd)
fail=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1"; fail=1; }

[ -f "$root/aum/SKILL.md" ] && [ -f "$root/aum/aum.py" ] && ok "aum/ folder" || bad "aum/ folder missing"
[ -f "$root/LICENSE" ] && cmp -s "$root/LICENSE" "$root/aum/LICENSE" && ok "LICENSE" || bad "LICENSE missing or not the same as aum/LICENSE"
case "$(tr -d ' \n' < "$root/VERSION" 2>/dev/null)" in [0-9]*.[0-9]*.[0-9]*) ok "VERSION" ;; *) bad "VERSION" ;; esac
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -m py_compile "$root"/aum/*.py && ok "py_compile" || bad "py_compile"

# The two vocabularies (private home, proposals, <PRIVATE, pr, core): temp homes only, no GitHub
PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -I "$root/ci/test_vocab.py" 2>&1 | tail -1 | grep -q '^OK' && ok "vocabularies (ci/test_vocab.py)" || bad "vocabularies (python3 -I ci/test_vocab.py)"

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
rm -rf "$home" "$cwd"
exit $fail
