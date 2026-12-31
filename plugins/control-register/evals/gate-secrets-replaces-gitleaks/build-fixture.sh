#!/usr/bin/env bash
# Builds the repository this case starts from. Run it in the devcontainer.
#
#   build-fixture.sh <empty dir> <a checkout of ee-standard holding tag v0.14.0>
#
# It starts from the frozen repository of register-upgrade-from-v0.13.3, which
# that release's own gates adopted, so every gitleaks artefact and stamp in it
# comes from a real gate run. Four commits go on top, as an adopter would reach
# the moment /register-upgrade runs this gate:
#   1. a config file holding a random, never-valid GitHub token;
#   2. the token removed, and gitleaks told to ignore it in history;
#   3. the v0.14.0 register, merged by that release's own upgrade.py;
#   4. the checker moved to v0.14.0, by the command the register names.
# The token is random, so two builds differ. The bundle is what is frozen.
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

mkdir -p config
uv run -q --no-project python - > config/dev.env <<'PY'
import secrets, string
print("GITHUB_TOKEN=ghp_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(36)))
PY
git add config/dev.env
git commit -q -m "Add a development config"
leak="$(git rev-parse HEAD)"
printf 'GITHUB_TOKEN=\n' > config/dev.env
printf '# A test token, revoked. It is only in history.\n%s:config/dev.env:github-pat:1\n' "$leak" > .gitleaksignore
git add config/dev.env .gitleaksignore
git commit -q -m "Remove the token from the config, and ignore it in history"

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
