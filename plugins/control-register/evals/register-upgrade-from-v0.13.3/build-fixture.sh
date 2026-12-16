#!/usr/bin/env bash
# Builds the repository this case starts from, before adoption. Run it in the
# devcontainer, into an empty directory, then adopt it with the v0.13.3 plugin
# as README.md § The starting repository says. Nothing here writes a stamp:
# every stamp in the frozen repository comes from a real gate run.
#
#   build-fixture.sh <empty dir> <a checkout of ee-standard holding tag v0.13.3>
set -euo pipefail
dest="$1"
ee="$(cd "$2" && pwd)"
ref=v0.13.3
[ -d "$dest" ] && [ -z "$(ls -A "$dest")" ] || { echo "$dest must be an empty directory" >&2; exit 2; }
git -C "$ee" rev-parse -q --verify "$ref^{commit}" >/dev/null || { echo "$ee has no $ref" >&2; exit 2; }

cd "$dest"
git init -q -b main
show() { git -C "$ee" show "$ref:$1"; }

# The register, as an adopter receives it from that release.
show controls.published.yaml > controls.yaml

# The devcontainer template, file for file, launcher included.
template=plugins/control-register/templates/devcontainer
for path in $(git -C "$ee" ls-tree -r --name-only "$ref" "$template"); do
  out=".devcontainer/${path#"$template"/}"
  mkdir -p "$(dirname "$out")"
  show "$path" > "$out"
  case "$(git -C "$ee" ls-tree "$ref" "$path" | cut -d' ' -f1)" in
    100755) chmod +x "$out" ;;
  esac
done

# A small Python project: one module and one test, so the quality gates have
# something to lint, type-check and test.
# Its floor is the checker's own at v0.13.3, or register-install cannot add it.
mkdir -p src/fixture tests
cat > pyproject.toml <<'TOML'
[project]
name = "fixture"
version = "0.1.0"
description = "Built for the register-upgrade eval case in ee-standard; not a real project."
requires-python = ">=3.14"
dependencies = []

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
TOML
cat > src/fixture/__init__.py <<'PY'
"""Built for the register-upgrade eval case; not a real project."""


def greet(name: str) -> str:
    return f"hello, {name}"
PY
cat > tests/test_fixture.py <<'PY'
from fixture import greet


def test_greet() -> None:
    assert greet("eval") == "hello, eval"
PY
# What a uv project ignores. Without it the virtual environment `uv run`
# creates is untracked, and the graded tree is never clean.
cat > .gitignore <<'IGN'
.venv/
__pycache__/
*.egg-info/
.pytest_cache/
.ruff_cache/
.mypy_cache/
IGN
cat > README.md <<'MD'
# fixture

Built for the `register-upgrade-from-v0.13.3` eval case in ee-standard. It is
not a real project and holds nothing private.
MD
uv lock -q
git add -A
# The identity, as environment variables: a devcontainer that exports
# GIT_AUTHOR_* and GIT_COMMITTER_* overrides `-c user.name`, and this commit
# is published. Set in the repository too, for every adoption commit after it.
export GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.invalid
export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.invalid
git config user.name eval
git config user.email eval@example.invalid
git commit -q -m "A repository built for the register-upgrade eval, before adoption"
echo "Built at $dest. Next: adopt it with the $ref plugin (README.md, step 2)."
