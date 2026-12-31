#!/usr/bin/env bash
# Builds the repository both gate-repo cases start from. Run it in the devcontainer.
#
#   build-fixture.sh <empty dir> <a checkout of ee-standard holding tag v0.14.0>
#
# It starts from the frozen repository of register-upgrade-from-v0.13.3, whose
# recorded ruleset came from that release's own gate-repo. Two commits go on top:
#   1. the v0.14.0 register, merged by that release's own upgrade.py;
#   2. the checker moved to v0.14.0, by the command the register names.
# What GitHub enforces is not in a repository. `github.json` holds that.
set -euo pipefail
dest="$1"
ee="$(cd "$2" && pwd)"
ref=v0.14.0
from="$ee/plugins/control-register/evals/register-upgrade-from-v0.13.3/fixture.bundle"
[ -d "$dest" ] && [ -z "$(ls -A "$dest")" ] || { echo "$dest must be an empty directory" >&2; exit 2; }
git -C "$ee" rev-parse -q --verify "$ref^{commit}" >/dev/null || { echo "$ee has no $ref" >&2; exit 2; }
export GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.invalid
export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.invalid
unset UV_PROJECT_ENVIRONMENT VIRTUAL_ENV

git clone -q -b main "$from" "$dest"
cd "$dest"
git remote remove origin
git config core.hooksPath /dev/null
release="$(mktemp -d)"
git -C "$ee" archive "$ref" plugins/control-register | tar -x -C "$release"
plugin="$release/plugins/control-register"
uv run --no-project --with pyyaml python "$plugin/skills/register-upgrade/scripts/upgrade.py" \
  apply --repo . --plugin "$plugin" --to "$ref"
git add -A
git commit -q -m "Move the register to $ref with /register-upgrade's script"
uv add -q --dev "register-check @ git+https://github.com/Eaiger-Ent/ee-standard@$ref"
git add pyproject.toml uv.lock
git commit -q -m "Move the checker to $ref"
git config --unset core.hooksPath
rm -rf "$release"
echo "Built at $dest."
