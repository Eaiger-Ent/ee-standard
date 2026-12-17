#!/usr/bin/env bash
# Tests for gate-repo/scripts/read-platform.sh (#1469): what it prints for a successful read,
# for a 403 that is the plan, for a 403 that is the token, and for a repository it cannot read.
#
# gh is a stub on PATH that answers from fixture files. The plan-limit 403 is the response
# GitHub gave for this repository's own rulesets read, headers trimmed to the ones read.
#
# Runnable locally:  bash skills/control-register/gate-repo/tests/test-read-platform.sh
# Called by CI:      scripts/run-script-unit-tests.sh
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SCRIPT="$HERE/../scripts/read-platform.sh"
SANDBOX=$(mktemp -d)
trap 'rm -rf "$SANDBOX"' EXIT
fail=0

mkdir -p "$SANDBOX/bin"
# The stub serves  gh api <path> --jq <expr>  from <key>.jq and  gh api -i <path>  from <key>.i,
# where <key> is the last path segment. A .i whose status line is not 200 exits 1, as gh does.
cat > "$SANDBOX/bin/gh" <<'STUB'
#!/usr/bin/env bash
[ "$1" = api ] || exit 9
shift
if [ "$1" = -i ]; then mode=i; path=$2; else mode=jq; path=$1; fi
key=${path##*/}
f="$FIXTURES/$key.$mode"
[ -f "$f" ] || { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
cat "$f"
if [ "$mode" = i ]; then read -r first < "$f"; case "$first" in *" 200"*) ;; *) exit 1 ;; esac; fi
if [ "$mode" = jq ] && [ -f "$f.fail" ]; then exit 1; fi
exit 0
STUB
chmod +x "$SANDBOX/bin/gh"

OUT="" RC=0
run() {
  set +e
  OUT=$(PATH="$SANDBOX/bin:$PATH" FIXTURES="$SANDBOX/fx" bash "$SCRIPT" "$@" 2>&1)
  RC=$?
  set -e
}
expect_rc() {
  if [ "$RC" -eq "$2" ]; then echo "PASS: $1"; else echo "FAIL: $1 (exit $RC, wanted $2)"; echo "$OUT"; fail=1; fi
}
expect_line() {
  if grep -qxF -- "$2" <<<"$OUT"; then echo "PASS: $1"
  else echo "FAIL: $1 — no line '$2' in:"; echo "$OUT"; fail=1; fi
}
expect_no() {
  if grep -q -- "$2" <<<"$OUT"; then echo "FAIL: $1 — found '$2' in:"; echo "$OUT"; fail=1
  else echo "PASS: $1"; fi
}
fixtures() { rm -rf "$SANDBOX/fx"; mkdir -p "$SANDBOX/fx"; echo main > "$SANDBOX/fx/acme.jq"; }

# ---------- a successful read -------------------------------------------------------
fixtures
printf 'HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n\r\n[{"id":7,"name":"ci-001","target":"branch","enforcement":"active","rules":[]}]' \
  > "$SANDBOX/fx/rulesets.i"
echo '[{"id":7,"name":"ci-001","target":"branch","enforcement":"active"}]' > "$SANDBOX/fx/rulesets.jq"
printf 'HTTP/2.0 404 Not Found\r\n\r\n{"message":"Branch not protected","status":"404"}' \
  > "$SANDBOX/fx/protection.i"
run widgets acme
expect_rc   "a successful read exits 0" 0
expect_line "it prints the default branch" "DEFAULT_BRANCH=main"
expect_line "it prints the rulesets with id, name, target and enforcement" \
  'RULESETS=[{"id":7,"name":"ci-001","target":"branch","enforcement":"active"}]'
expect_line "a successful read is not a plan limit" "PLAN_LIMIT=no"
expect_line "no classic protection (404) reads as none" "LEGACY_PROTECTION=none"
expect_no   "a successful read prints no refusal" "RULESETS_HTTP"

printf 'HTTP/2.0 200 OK\r\n\r\n{\n  "enforce_admins": {"enabled": true}\n}' > "$SANDBOX/fx/protection.i"
run widgets acme
expect_line "classic protection is printed on one line" \
  'LEGACY_PROTECTION={  "enforce_admins": {"enabled": true}}'

# ---------- a 403 that is the plan ---------------------------------------------------
fixtures
printf 'HTTP/2.0 403 Forbidden\r\nX-Accepted-Github-Permissions: metadata=read; rulesets=read\r\n\r\n{"message":"Upgrade to GitHub Pro or make this repository public to enable this feature.","documentation_url":"https://docs.github.com/rest/repos/rules#get-all-repository-rulesets","status":"403"}' \
  > "$SANDBOX/fx/rulesets.i"
cp "$SANDBOX/fx/rulesets.i" "$SANDBOX/fx/protection.i"
run widgets acme
expect_rc   "a refused rulesets read still exits 0: the refusal is state" 0
expect_line "the rulesets are reported unread" "RULESETS=unread"
expect_line "the status is reported" "RULESETS_HTTP=403"
expect_line "GitHub's message is reported verbatim" \
  "RULESETS_MESSAGE=Upgrade to GitHub Pro or make this repository public to enable this feature."
expect_line "the accepted-permissions header is reported" \
  "RULESETS_ACCEPTED=metadata=read; rulesets=read"
expect_line "the upgrade message is a plan limit" "PLAN_LIMIT=yes"
expect_line "a refused protection read is unread, not none" \
  "LEGACY_PROTECTION=unread (403 Upgrade to GitHub Pro or make this repository public to enable this feature.)"

# ---------- a 403 that is the token --------------------------------------------------
fixtures
printf 'HTTP/2.0 403 Forbidden\r\nX-Accepted-Github-Permissions: administration=read\r\n\r\n{"message":"Resource not accessible by personal access token","status":"403"}' \
  > "$SANDBOX/fx/rulesets.i"
run widgets acme
expect_line "a 403 without the upgrade message is not a plan limit" "PLAN_LIMIT=no"
expect_line "and its message is reported for the scope check" \
  "RULESETS_MESSAGE=Resource not accessible by personal access token"
expect_line "a protection read with no response at all is unread" "LEGACY_PROTECTION=unread (none )"

# ---------- a repository it cannot read ---------------------------------------------
fixtures
rm "$SANDBOX/fx/acme.jq"
run widgets acme
expect_rc "an unreadable repository exits 1" 1
expect_no "and prints no state" "DEFAULT_BRANCH="

run widgets
expect_rc "a missing argument is usage, exit 2" 2

echo
if [ "$fail" -ne 0 ]; then echo "Some read-platform tests FAILED."; exit 1; fi
echo "All read-platform tests passed."
