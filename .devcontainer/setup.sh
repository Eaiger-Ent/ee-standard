#!/usr/bin/env bash
# Runs on container create (postCreateCommand).
#
# Deliberately short. Per docs/03-devcontainer.md, anything long enough to need
# sectioning is doing work that belongs in the image or a pinned feature.
# Everything installable here is a feature; what remains is wiring.
set -euo pipefail

# The named volume mounts root-owned on first create.
sudo chown -R vscode:vscode /home/vscode/.claude

# **Trust the workspace, or nothing here can read git.** On a macOS host the
# workspace is a bind mount and git inside the container refuses it — "detected
# dubious ownership" — even though the directory and `.git` both stat as the
# container user. The failure is partial, which is worse than total: `git status`
# and `git add` work while `git commit` and `git log` do not.
#
# Every assert in this register reads what git tracks, so a repository git will
# not open makes `register-check` report nothing rather than report a violation.
# Back-ported from the shipped template, which met this in Phase 4's consumer
# repository; the rule is that a fix belongs in both.
#
# Scoped to this workspace, never `*`: the check exists to stop hooks running out
# of a repository somebody else owns.
git config --global --add safe.directory "$PWD"

# The claude-code feature runs `npm install -g` as root, so the package tree it
# writes is root-owned while the container's user is vscode (BLD-001) — and
# `claude update` then fails with "Insufficient permissions to install update"
# on a release cadence of roughly one a day. Hand the one package it owns to
# vscode; the surrounding node_modules and bin are already group-writable.
for d in /usr/local/share/nvm/versions/node/*/lib/node_modules/@anthropic-ai; do
  [ -d "$d" ] && sudo chown -R vscode:vscode "$d"
done

# DOC-001's tool, from the one authority that owns its version:
# package-lock.json. Every locus runs `node_modules/.bin/markdownlint-cli2` —
# the path this install writes, which is the artefact the lockfile owns — so
# there is no version to keep in step here: the lockfile is the pin, and
# SUP-001 already enforces that it is committed and installed frozen.
#
# This said `npx markdownlint-cli2` until register contract 35. ADR 0020
# measured `npx` reaching a binary the lockfile does not own — its own cache or
# the registry — so the two spellings are not interchangeable, and a comment
# naming the wrong one is a second copy of a rule, in the file whose job is to
# install the tree the pinned one lives in.
npm ci --no-audit --no-fund

# The devcontainer CLI the Apple container launcher runs on the host, pinned by
# .devcontainer/package-lock.json (ADR 0066). Installed here too because the
# launcher's tests resolve it.
npm ci --prefix .devcontainer --no-audit --no-fund

# ee-control: SUP-001  ee-skill: gate-supply-chain@0.6.9  gate-contract: 9  register: v0.34.0  register-contract: 40
#
# `gate-build` owns this file; each gate writes and stamps its own region inside
# it, exactly as three gates write their own hooks into one
# `.pre-commit-config.yaml`. Until contract 15 these two installs were nobody's
# — listed in `tools.<tool>.pinned_at`, compared by
# `tool_versions_match_register`, and claimed by no gate. A locus with no owner
# is how a locus gets forgotten.
#
# uv bootstraps the Python environment, so it cannot come from it — its
# version is a literal at each locus, kept in step by Renovate rather than by
# a human remembering. See controls.yaml `tools:`.
#
# From the pinned release rather than `pip install`, per
# [ADR 0030](../docs/adr/0030-uv-is-bootstrapped-from-a-pinned-release.md):
# nothing here can pip — the only Python left is the base image's
# `python3-minimal`, which carries neither `pip` nor `ensurepip`. The feature
# `devcontainers/features/python` used to supply one for this single line, and
# charged three VS Code extensions and an autopep8 formatter binding for it — a
# binding that beat the ruff LNT-001 pins, because a feature pin governs what a
# feature installs and says nothing about what it configures. uv is a static
# binary that needs no Python, and `uv sync` fetches the interpreter
# `.python-version` names, so after this the only interpreter anything here runs
# on is the one `.python-version` names.
# The base image's stays where it is; ADR 0030 revision 2 records why it is
# neither upgraded nor removed, and why the shebang rule is what makes it safe.
#
# Same shape as the betterleaks install below: pinned release, checksum verified.
# Unlike betterleaks, the checksum is published beside the artefact
# (`<asset>.sha256`), so a bump can fetch and compare it rather than needing a
# human to derive one. It still needs one — an unrevised digest fails the
# install rather than passing it.
#
# `datasource=pypi` even though the artefact comes from a GitHub release: a
# datasource is where Renovate *discovers* versions, and uv publishes the same
# numbers to both. Using `github-releases` here would split uv into two
# dependencies bumped by two proposals — and would silently find none, because
# that manager strips a leading `v` for betterleaks' tags and uv's carry none.
# Where the artefact is fetched from is recorded in `controls.yaml` as
# `tools.uv.release_repo`.
# renovate: datasource=pypi depName=uv
UV_VERSION=0.14.0
case "$(uname -m)" in
  aarch64|arm64) UV_ARCH=aarch64 UV_SHA=8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef ;;
  *)             UV_ARCH=x86_64  UV_SHA=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9 ;;
esac
UV_DIR="uv-${UV_ARCH}-unknown-linux-gnu"
curl -sSfL -o /tmp/uv.tgz \
  "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/${UV_DIR}.tar.gz"
echo "${UV_SHA}  /tmp/uv.tgz" | sha256sum -c --quiet -
tar -xzf /tmp/uv.tgz -C /tmp --strip-components=1 "${UV_DIR}/uv" "${UV_DIR}/uvx"
sudo install /tmp/uv /tmp/uvx /usr/local/bin/
rm /tmp/uv.tgz /tmp/uv /tmp/uvx

# Downloads the interpreter `.python-version` names on a fresh container, since
# nothing else installs one now. `--frozen` still refuses to re-resolve.
uv sync --frozen

# **The hook is installed on the config's own terms.** It used to hang off this
# lockfile branch, which is fine here — this repository has always had both
# `uv.lock` and `pre-commit` — and was not fine in the consumer repository,
# where `.pre-commit-config.yaml` was deployed, every gate reported the locus
# wired, and nothing ran at it. Each arm asks whether the tool is reachable
# *that way* before using it, because an unguarded `uv run pre-commit` exits
# non-zero and, under `set -e`, aborts container create.
#
# Both hook types, from register contract 31 (ADR 0039). `pre-commit install`
# alone writes `.git/hooks/pre-commit` and nothing else, so a repository whose
# register declares a `pre-push` locus would have had that locus wired in the
# config, reported as wired by every gate, and running nothing.
if [ -f .pre-commit-config.yaml ]; then
  if uv run pre-commit --version >/dev/null 2>&1; then
    uv run pre-commit install --hook-type pre-commit --hook-type pre-push
  else
    echo "note: .pre-commit-config.yaml exists and pre-commit is not installed," >&2
    echo "      so nothing runs at the pre-commit or pre-push loci." >&2
  fi
fi

# ee-control: SEC-001  ee-skill: gate-secrets@0.6.12  gate-contract: 11  register: v0.34.0  register-contract: 41
#
# The third of SEC-001's three sites for this version, and the one the Phase 2
# review recorded as belonging to no gate. `gate-secrets` writes and stamps it;
# `gate-build`, which owns the file, leaves it alone. The gate replaced its own
# gitleaks block here (ADR 0071).
#
# betterleaks at SEC-001's shared pin, verified by checksum (a pinned release
# artefact — preference 3 in docs/03-devcontainer.md). Same version as CI.
# renovate: datasource=github-releases depName=betterleaks/betterleaks
BETTERLEAKS_VERSION=2.0.3
case "$(uname -m)" in
  aarch64|arm64) BL_ARCH=arm64 BL_SHA=8790663ed57553f56aa8b750773c745fc900a5bf88055a224317fea37f096927 ;;
  *)             BL_ARCH=x64   BL_SHA=08300905d9c526a19712779ba05084a734ed9fdcc633da72a8ec4a708a6ba2ac ;;
esac
curl -sSfL -o /tmp/betterleaks.tgz \
  "https://github.com/betterleaks/betterleaks/releases/download/v${BETTERLEAKS_VERSION}/betterleaks_${BETTERLEAKS_VERSION}_linux_${BL_ARCH}.tar.gz"
echo "${BL_SHA}  /tmp/betterleaks.tgz" | sha256sum -c --quiet -
tar -xzf /tmp/betterleaks.tgz -C /tmp betterleaks
sudo install /tmp/betterleaks /usr/local/bin/betterleaks
rm /tmp/betterleaks.tgz /tmp/betterleaks

# The host ~/.gitconfig may name a Homebrew gh path that does not exist here.
GH_BIN="$(command -v gh)"
for host in github.com gist.github.com; do
  git config --global --unset-all "credential.https://${host}.helper" || true
  git config --global --add "credential.https://${host}.helper" \
    "!${GH_BIN} auth git-credential"
done

# Wrappers scope the second org's PATs: per `gh` call (gh-ee-skills) or per
# whole command (ee-skills-submit). They are reviewed files rather than heredocs — they are executables that land on PATH, so they
# belong in a diff and under the same gates as the rest of the repo.
sudo install -m 0755 .devcontainer/bin/gh-ee-skills /usr/local/bin/gh-ee-skills
sudo install -m 0755 .devcontainer/bin/ee-skills-plugins /usr/local/bin/ee-skills-plugins
sudo install -m 0755 .devcontainer/bin/ee-skills-submit /usr/local/bin/ee-skills-submit

# The ee-skills marketplace and the plugins this repo's workflow depends on.
# The list, and why each entry is on it, live in that script and nowhere else —
# a copy here would be free to drift from the one a person re-runs by hand.
# Plugin state lives in the ~/.claude volume, so this only does work on a fresh
# volume. Exit 3 is "no second PAT, nothing else wrong": the script prints the
# Keychain step and this build carries on, because the rest of the image is
# still correct.
ee-skills-plugins || [ "$?" = 3 ]

echo "✓ setup complete"
