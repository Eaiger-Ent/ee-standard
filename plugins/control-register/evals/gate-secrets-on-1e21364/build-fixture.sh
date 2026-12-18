#!/usr/bin/env bash
# Builds the repository this case starts from, before the checker is installed.
# Run it in the devcontainer, into an empty directory, then install the checker
# with /register-install as README.md § The starting repository says. Nothing
# here writes a stamp, and nothing here touches what gate-secrets deploys.
#
#   build-fixture.sh <empty dir> <a checkout of ee-standard holding 1e21364 and v0.13.6>
#
# Three commits, each one change, so a reader can see what was done to the tree:
#   1. the tree of 1e21364, file for file (ADR 0067 rule 3, the commit before
#      secret scanning was wired in ee-standard);
#   2. the v0.13.6 register in place of its own (register 0.34.0, contract 40),
#      as an adopter receives it;
#   3. the Python floor raised to >=3.15, the one edit by hand: the v0.13.6
#      checker needs 3.14, and at >=3.13 register-install cannot add it.
set -euo pipefail
dest="$1"
ee="$(cd "$2" && pwd)"
commit=1e213644bc3631d60db9e91f5ee05f10cb8b8c4b
ref=v0.13.6
[ -d "$dest" ] && [ -z "$(ls -A "$dest")" ] || { echo "$dest must be an empty directory" >&2; exit 2; }
for want in "$commit^{commit}" "$ref^{commit}"; do
  git -C "$ee" rev-parse -q --verify "$want" >/dev/null || { echo "$ee has no ${want%^*}" >&2; exit 2; }
done

cd "$dest"
git init -q -b main
# The identity, as environment variables: a devcontainer that exports
# GIT_AUTHOR_* and GIT_COMMITTER_* overrides `-c user.name`, and these commits
# are published. Set in the repository too, for the install commit after them.
export GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.invalid
export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.invalid
git config user.name eval
git config user.email eval@example.invalid

git -C "$ee" archive "$commit" | tar -x
git add -A
git commit -q -m "The tree of ee-standard $commit, unchanged"
want="$(git -C "$ee" rev-parse "$commit^{tree}")"
got="$(git rev-parse 'HEAD^{tree}')"
[ "$got" = "$want" ] || { echo "tree $got is not $commit's $want" >&2; exit 1; }

git -C "$ee" show "$ref:controls.published.yaml" > controls.yaml
git commit -q -am "The $ref register in place of its own"

sed -i 's/^requires-python = ">=3.13"$/requires-python = ">=3.15"/' pyproject.toml
grep -qx 'requires-python = ">=3.15"' pyproject.toml || { echo "pyproject.toml floor not raised" >&2; exit 1; }
git commit -q -am "Raise the Python floor to >=3.15, which the $ref checker can install into"
echo "Built at $dest. Next: install the checker (README.md, step 2)."
