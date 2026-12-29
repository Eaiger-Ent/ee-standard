#!/usr/bin/env bash
# Read the platform state gate-repo's pre-flight needs: the default branch, the existing
# rulesets, and any classic branch protection (#1469).
#
# Usage: read-platform.sh <owner> <name>
#
# Prints KEY=VALUE lines, one per state var, for pre-flight step 2 to read:
#   DEFAULT_BRANCH=<branch>
#   RULESETS=<JSON array of {id,name,target,enforcement}>  or  RULESETS=unread
#   RULESETS_HTTP=<status>                  only when the rulesets read was refused
#   RULESETS_MESSAGE=<GitHub's message>     only when the rulesets read was refused
#   RULESETS_ACCEPTED=<x-accepted-github-permissions header>, when GitHub sent one
#   PLAN_LIMIT=yes|no
#   TOKEN_SCOPE=yes | no (<GitHub's message>) | unknown (<why>)
#   LEGACY_PROTECTION=<JSON>  or  none (404)  or  unread (<status> <message>)
#
# PLAN_LIMIT is set as reference/plan-limits.md says: yes only when the refusal's message is
# GitHub's "Upgrade to GitHub Pro or make this repository public". A 403 is never read as a
# missing token scope on its status alone, and never as a plan limit on its status alone.
#
# Exit: 0 the state was read, refusals included — a refused read is state, reported above
#       1 the repository itself could not be read, so there is no state to report
#       2 usage
#
# TOKEN_SCOPE says whether the token may write rulesets. GitHub has no read for that, so it
# is asked with a POST that has NO BODY. GitHub cannot create a ruleset from no body, so it
# refuses either way: 422 when the token is allowed, 403 or 404 when it is not. The 422 was
# seen on 2026-12-28. The 403 was seen on 2026-12-29 from a read-only token, so GitHub checks
# the permission before the body. Never add a body to that call. It is not made when the plan
# is already the refusal, and a plan refusal of the POST itself is unknown, not no: either
# way the answer is about the plan.
#
# Nothing here changes the platform or the working directory.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: read-platform.sh <owner> <name>" >&2
  exit 2
fi
owner=$1 name=$2
repo="repos/$owner/$name"
plan_limit_message="Upgrade to GitHub Pro or make this repository public"

# One call with the response head kept, a GET unless more arguments say otherwise, so a
# refusal can be told apart by its body and headers rather than its status. Sets STATUS, ACCEPTED, MESSAGE and BODY.
read_with_head() {
  local raw head
  raw=$(gh api -i "$@" 2>/dev/null) || true
  raw=${raw//$'\r'/}
  head=${raw%%$'\n\n'*}
  BODY=${raw#*$'\n\n'}
  [ "$BODY" = "$raw" ] && BODY=""
  STATUS=$(printf '%s\n' "$head" | awk 'NR == 1 { print $2 }')
  ACCEPTED=$(printf '%s\n' "$head" | awk -F': ' 'tolower($1) == "x-accepted-github-permissions" { print $2 }')
  MESSAGE=$(sed -n '/"message":"/{s/.*"message":"\([^"]*\)".*/\1/p;q;}' <<<"$BODY")
}

if ! default=$(gh api "$repo" --jq '.default_branch' 2>&1) || [ -z "$default" ]; then
  echo "read-platform: cannot read $owner/$name: $default" >&2
  exit 1
fi
echo "DEFAULT_BRANCH=$default"

read_with_head "$repo/rulesets"
if [ "$STATUS" = 200 ]; then
  echo "RULESETS=$(gh api "$repo/rulesets" --jq '[.[] | {id, name, target, enforcement}]')"
  plan_limit=no
else
  echo "RULESETS=unread"
  echo "RULESETS_HTTP=${STATUS:-none}"
  echo "RULESETS_MESSAGE=$MESSAGE"
  [ -n "$ACCEPTED" ] && echo "RULESETS_ACCEPTED=$ACCEPTED"
  case "$MESSAGE" in
    *"$plan_limit_message"*) plan_limit=yes ;;
    *) plan_limit=no ;;
  esac
fi
echo "PLAN_LIMIT=$plan_limit"

if [ "$plan_limit" = yes ]; then
  echo "TOKEN_SCOPE=unknown (the plan refuses rulesets)"
else
  read_with_head "$repo/rulesets" -X POST
  case "$STATUS:$MESSAGE" in
    422:*) echo "TOKEN_SCOPE=yes" ;;
    403:*"$plan_limit_message"*) echo "TOKEN_SCOPE=unknown (403 $MESSAGE)" ;;
    403:*"rate limit"*) echo "TOKEN_SCOPE=unknown (403 $MESSAGE)" ;;
    403:*) echo "TOKEN_SCOPE=no ($MESSAGE)" ;;
    # The repository was readable a moment ago, so a 404 is GitHub hiding a write.
    404:*) echo "TOKEN_SCOPE=no (404 $MESSAGE)" ;;
    *) echo "TOKEN_SCOPE=unknown (${STATUS:-none} $MESSAGE)" ;;
  esac
fi

read_with_head "$repo/branches/$default/protection"
case "$STATUS" in
  200) echo "LEGACY_PROTECTION=$(printf '%s' "$BODY" | tr -d '\n')" ;;
  404) echo "LEGACY_PROTECTION=none" ;;
  *) echo "LEGACY_PROTECTION=unread (${STATUS:-none} $MESSAGE)" ;;
esac
