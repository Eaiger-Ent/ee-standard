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
# Reads only. Nothing here writes to the platform or to the working directory.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: read-platform.sh <owner> <name>" >&2
  exit 2
fi
owner=$1 name=$2
repo="repos/$owner/$name"
plan_limit_message="Upgrade to GitHub Pro or make this repository public"

# One GET with the response head kept, so a refusal can be told apart by its body and
# headers rather than its status. Sets STATUS, ACCEPTED, MESSAGE and BODY.
read_with_head() {
  local raw head
  raw=$(gh api -i "$1" 2>/dev/null) || true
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
  echo "PLAN_LIMIT=no"
else
  echo "RULESETS=unread"
  echo "RULESETS_HTTP=${STATUS:-none}"
  echo "RULESETS_MESSAGE=$MESSAGE"
  [ -n "$ACCEPTED" ] && echo "RULESETS_ACCEPTED=$ACCEPTED"
  case "$MESSAGE" in
    *"$plan_limit_message"*) echo "PLAN_LIMIT=yes" ;;
    *) echo "PLAN_LIMIT=no" ;;
  esac
fi

read_with_head "$repo/branches/$default/protection"
case "$STATUS" in
  200) echo "LEGACY_PROTECTION=$(printf '%s' "$BODY" | tr -d '\n')" ;;
  404) echo "LEGACY_PROTECTION=none" ;;
  *) echo "LEGACY_PROTECTION=unread (${STATUS:-none} $MESSAGE)" ;;
esac
