#!/usr/bin/env bash
#
# The guided route: § B, then § C, then § C2, then § D, then a stop for § E.
#
# THIS ONE ACTS. Every other script here reads and reports; this asks questions
# and creates things — a directory, a repository, a project skeleton. It is the
# exception ADR 0049 revision 2 records, and it is kept honest one way: every
# *check* it makes is one of the numbered stage scripts, run and interpreted.
# It never re-implements a check, so there is one copy of each.
#
# It stops at § E because tokens are made in a browser, by you.

set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/_lib.sh"

if inside_container; then
  echo "This is the host route, and you are inside the container."
  detail "§ 5 of START-HERE.md is where the container part begins."
  exit 3
fi

# Reads come from the terminal, never from stdin: this script may have arrived
# down a pipe, in which case stdin is the script itself.
#: Fetched again inside the container at the end — the host's cache is not
#: mounted there, so the route has to arrive over the network a second time.
BOOTSTRAP_URL=https://raw.githubusercontent.com/Eaiger-Ent/ee-standard/main/adopt.sh

if [ ! -r /dev/tty ]; then
  echo "No terminal to ask questions on. Run this from an interactive shell."
  exit 1
fi

ask() {
  local prompt="$1" default="${2:-}" answer=""
  if [ -n "$default" ]; then
    printf '%s [%s]: ' "$prompt" "$default" > /dev/tty
  else
    printf '%s: ' "$prompt" > /dev/tty
  fi
  IFS= read -r answer < /dev/tty || answer=""
  printf '%s' "${answer:-$default}"
}

confirm() {
  local prompt="$1" answer=""
  printf '%s [y/N]: ' "$prompt" > /dev/tty
  IFS= read -r answer < /dev/tty || answer="n"
  case "$answer" in [yY]*) return 0 ;; *) return 1 ;; esac
}

banner() {
  printf '\n%s──%s %s %s──%s\n' "$DIM" "$RESET" "$1" "$DIM" "$RESET"
}

# ------------------------------------------------------------------ § A and § B

banner "Tools (§ A, § B)"
# The report is kept so the runtime question below reads back what 00-tools.sh
# found, rather than asking the runtimes again.
tools_report=$(mktemp)
trap 'rm -f "$tools_report"' EXIT
tools_colour=""
if [ -t 1 ]; then
  tools_colour=1
fi
ADOPT_COLOUR="$tools_colour" "$HERE/00-tools.sh" | tee "$tools_report"
tools_exit=${PIPESTATUS[0]}

# Three different answers, and treating them alike was a real complaint: a run
# with every tool present stopped on "install what is missing", which named
# nothing because nothing was missing.
case "$tools_exit" in
  0)
    ;;
  1)
    echo
    echo "The ✗ lines above are what to install. Nothing has been changed."
    exit 1
    ;;
  2)
    echo
    echo "Nothing is missing. The • lines above are a setting or a choice, and none"
    echo "of them stops what follows."
    if ! confirm "Carry on?"; then
      echo "Stopped. Nothing has been changed."
      exit 1
    fi
    ;;
  *)
    echo
    echo "00-tools.sh could not answer from here (exit $tools_exit)."
    echo "Nothing has been changed."
    exit 1
    ;;
esac

# ------------------------------------------------------------- the runtime

# 00-tools.sh passed, so at least one runtime answers. Which one builds the
# container is the person's choice (ADR 0065): one that answers is confirmed,
# and with both, Apple container is the default answer.
apple_found=false
docker_found=false
if grep -qF "$RUNTIME_APPLE" "$tools_report"; then
  apple_found=true
fi
if grep -qF "$RUNTIME_DOCKER" "$tools_report"; then
  docker_found=true
fi

runtime=""
if [ "$apple_found" = true ] && [ "$docker_found" = true ]; then
  echo
  echo "Apple container and Docker both answer. VS Code's Reopen in Container"
  echo "works only with Docker. Apple container is for a terminal and claude."
  case "$(ask "Which one builds and runs the container, apple or docker?" apple)" in
    [aA]*) runtime=apple ;;
    [dD]*) runtime=docker ;;
  esac
elif [ "$apple_found" = true ]; then
  if confirm "Apple container answers. Use it to build and run the container?"; then
    runtime=apple
  fi
elif [ "$docker_found" = true ]; then
  if confirm "Docker answers. Use it to build and run the container?"; then
    runtime=docker
  fi
fi

if [ -z "$runtime" ]; then
  echo "No container runtime chosen. Nothing has been changed."
  detail "§ A names the two runtimes and who each is for."
  exit 1
fi
echo "  The container runs on: $runtime"

# --------------------------------------------------------------------- § 1

banner "The plugin (§ 1)"
# An install finds an existing copy and leaves it, however old, so an installed
# plugin is updated rather than reported. A cache left at 0.1.0 once supplied a
# template with no Apple container launcher, and nothing said so until § 5.
if grep -q "control-register@ee-standard" < <(claude plugin list 2>/dev/null); then
  detail "control-register is already installed."
  if confirm "Update it to the newest release? It touches no project"; then
    claude plugin marketplace update ee-standard
    claude plugin update control-register@ee-standard
  fi
elif confirm "Install the control-register plugin? It touches no project"; then
  claude plugin marketplace add Eaiger-Ent/ee-standard
  claude plugin install control-register@ee-standard
  claude plugin marketplace update ee-standard
  claude plugin update control-register@ee-standard
else
  detail "Skipped. § 4 copies the devcontainer template out of it, so it is needed."
fi

# The plugin cache is versioned, and more than one version can be present — a
# glob would expand to all of them, which is a broken path rather than a newer
# one, and plain `sort` puts 0.1.0 above 0.10.0.
plugin_cache="$HOME/.claude/plugins/cache/ee-standard/control-register"
plugin_version=""
if [ -d "$plugin_cache" ]; then
  plugin_version=$(ls "$plugin_cache" | sort -V | tail -1)
fi

# --------------------------------------------------------------------- § C

banner "Where the project lives (§ C)"

base_directory=$(ask "Base directory — where you keep projects" "$PWD")
base_directory=${base_directory/#\~/$HOME}

if [ ! -d "$base_directory" ]; then
  if confirm "$base_directory does not exist. Create it?"; then
    mkdir -p "$base_directory"
  else
    echo "Nothing created. Re-run when you have chosen a directory."
    exit 1
  fi
fi

project_name=$(ask "Project name — this becomes the repository name")
if [ -z "$project_name" ]; then
  echo "A name is needed. Nothing has been changed."
  exit 1
fi

project_path="$base_directory/$project_name"
github_account=$(gh api user --jq .login 2>/dev/null || echo "")
remote_exists=no
if [ -n "$github_account" ] && gh repo view "$github_account/$project_name" >/dev/null 2>&1; then
  remote_exists=yes
fi

echo
detail "local directory : $project_path $([ -d "$project_path" ] && echo '(exists)' || echo '(does not exist)')"
detail "on GitHub       : $([ "$remote_exists" = yes ] && echo "yes — $github_account/$project_name" || echo 'no')"

# The four situations § C's table names, decided from what was just read rather
# than from what the reader believes. Running the wrong one of these is the
# mistake § C warns about, so it is not offered as a choice.
if [ "$remote_exists" = yes ] && [ ! -d "$project_path" ]; then
  echo
  echo "It is on GitHub and not here. Cloning it — never recreating it."
  gh repo clone "$github_account/$project_name" "$project_path" || exit 1

elif [ "$remote_exists" = yes ] && [ -d "$project_path" ]; then
  echo
  detail "Both exist. Using what is here; nothing created."

elif [ -d "$project_path" ] && git -C "$project_path" rev-parse --git-dir >/dev/null 2>&1; then
  echo
  echo "A local repository with nothing on GitHub."
  visibility=$(ask "Visibility — private or public" "private")
  if confirm "Publish $project_name as $visibility?"; then
    ( cd "$project_path" && gh repo create "$project_name" "--$visibility" \
        --source=. --remote=origin --push ) || exit 1
  fi

else
  echo
  echo "Neither exists. Creating both."
  visibility=$(ask "Visibility — private or public" "private")
  if ! confirm "Create $project_path and $github_account/$project_name as $visibility?"; then
    echo "Nothing created."
    exit 1
  fi
  mkdir -p "$project_path"
  ( cd "$project_path" \
    && git init -b main -q \
    && git commit -q --allow-empty -m "Initial commit" \
    && gh repo create "$project_name" "--$visibility" --source=. --remote=origin --push ) || exit 1
fi

cd "$project_path" || exit 1
echo
pass "standing in $project_path"

# -------------------------------------------------------------------- § C2

banner "A project for the gates to gate (§ C2)"
if [ -f pyproject.toml ]; then
  detail "pyproject.toml is already here — nothing to create."
else
  echo "This standard cannot be adopted by an empty repository: three controls"
  echo "need a project, a lockfile and a passing test before they mean anything."
  if confirm "Create the smallest project that satisfies all three?"; then
    uv init --name "$(basename "$PWD" | tr '_' '-')" --python 3.15
    uv add --dev pytest
    mkdir -p tests
    printf 'def test_it_runs() -> None:\n    assert True\n' > tests/test_smoke.py
    printf '__pycache__/\n.venv/\n' >> .gitignore
    git add pyproject.toml uv.lock .python-version README.md .gitignore tests/
    [ ! -d src ] || git add src/
    pass "created, and staged — not committed"
  else
    detail "Skipped. § 5 will stop, having written nothing, until this exists."
  fi
fi

# --------------------------------------------------------------------- § 2

banner "The register (§ 2)"
if [ -f controls.yaml ]; then
  detail "controls.yaml is already here — nothing to fetch."
else
  echo "The plugin ships no register. The register is what you adopt, and it"
  echo "becomes yours the moment you edit it — so it is fetched into your"
  echo "repository rather than read from somewhere else."
  echo

  if confirm "Fetch the newest published register?"; then
    register_repo=https://github.com/Eaiger-Ent/ee-standard
    register_tag=$(git ls-remote --tags --refs "$register_repo" \
      | awk -F/ '{print $NF}' | sort -V | tail -1)

    if [ -z "$register_tag" ]; then
      echo "Could not resolve a tag — no network, or the repository moved."
      detail "§ 2 has the four lines to run by hand."
    else
      # controls.published.yaml, not controls.yaml: the register an adopter
      # takes is derived, with this repository's own entries removed
      # (ADR 0048). The tag it ships names that same tag.
      curl -fsSL --retry 3 --retry-all-errors -o controls.yaml \
        "https://raw.githubusercontent.com/Eaiger-Ent/ee-standard/${register_tag}/controls.published.yaml"
      git add controls.yaml
      echo "  fetched controls.yaml at ${register_tag}, and staged it"
      detail "It is yours now. § 3.7 of the reference is where you start editing it."
    fi
  else
    detail "Skipped. 10-repo.sh will keep reporting it, and § 5 needs it."
  fi
fi

echo
detail "Where the repository stands now:"
"$HERE/10-repo.sh" || true

# --------------------------------------------------------------------- § D

banner "What your plan supports (§ D)"
"$HERE/20-platform.sh" || true

# --------------------------------------------------------------------- § E

banner "Credentials (§ E) — your turn"
cat <<'MSG'

The next part cannot be scripted. The tokens are made in a browser, by you.

  START-HERE.md § E

That one section has both of them: which tokens, what each is for, the exact
fields and permissions, and the command that puts the result in the Keychain.

You only need the first one today. The second is CI's, it is not a Keychain
entry, and nothing before § 6 asks for it.

If the GitHub PAT is not there yet, the check below shows you what to make —
the fields and permissions, read from that section — and can store it for you.
MSG

# The guide sits at the root of the checkout adopt.sh fetched, at the same tag
# as this script. Printing from it rather than from here keeps one copy of the
# permissions. The root is asked of git rather than climbed to with `..`: a
# plugin-cache copy of the route is not a git checkout, so it finds no guide and
# names the section instead.
guide_root=$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || true)
GUIDE="${guide_root:+$guide_root/START-HERE.md}"
credentials_report=$(mktemp)
trap 'rm -f "$tools_report" "$credentials_report"' EXIT

# 25-credentials.sh is the check; this only reads back what it reported.
run_credentials() {
  local colour=""
  if [ -t 1 ]; then
    colour=1
  fi
  ADOPT_COLOUR="$colour" "$HERE/25-credentials.sh" | tee "$credentials_report"
  return "${PIPESTATUS[0]}"
}

offer_pat() {
  local name token=""
  name="$(project_prefix)_GITHUB_TOKEN"

  banner "The GitHub PAT to make (§ E)"
  if [ -n "$GUIDE" ] && [ -f "$GUIDE" ]; then
    echo
    sed -n '/^#### Creating the GitHub token$/,/^\*\*Store it in the Keychain\*\*/p' "$GUIDE" \
      | sed '1d;$d'
  else
    detail "START-HERE.md § E has the fields and the exact permissions."
  fi

  echo
  echo "To store it yourself, scoped to this project, from $(repository_root):"
  echo
  # The "$USER" is for the reader's shell to expand, so it is printed as written.
  # shellcheck disable=SC2016
  printf '    security add-generic-password -a "$USER" -s "%s" -w "<paste the token>"\n' "$name"
  echo
  printf 'Or paste the token here and it is stored as %s (Enter to skip): ' "$name" > /dev/tty
  IFS= read -rs token < /dev/tty || token=""
  printf '\n' > /dev/tty

  if [ -z "$token" ]; then
    detail "Skipped. When you have stored it, run:"
    run_hint 25-credentials.sh
    return
  fi
  if security add-generic-password -a "$USER" -s "$name" -w "$token"; then
    unset token
    echo "  Stored as $name. Checking again:"
    run_credentials || true
  else
    unset token
    detail "security did not store it, and said why above."
  fi
}

echo
if confirm "Check what the Keychain holds now?"; then
  run_credentials || true
  if grep -qF "$PAT_MISSING" "$credentials_report"; then
    offer_pat
  fi
else
  echo "  When you have, run:"
  run_hint 25-credentials.sh
fi

# --------------------------------------------------------------------- § 4

banner "The container (§ 4)"
if [ -d .devcontainer ]; then
  detail ".devcontainer is already here — nothing copied."
elif [ -z "$plugin_version" ]; then
  echo "The plugin cache is empty, so there is no template to copy."
  detail "§ 1 installs it. § 4 has the steps if you would rather do it by hand."
elif [ ! -f "$plugin_cache/$plugin_version/templates/devcontainer/bin/container-session.mjs" ]; then
  echo "The newest plugin in the cache, $plugin_version, predates the launcher every"
  echo "repository now needs, so its template is not copied."
  detail "§ 1 has the update lines. Run them, then run this again."
elif ! [ -f controls.yaml ]; then
  echo "No controls.yaml, and the uv version and digest are read out of it."
  detail "§ 2 is where the register comes from."
elif confirm "Copy the devcontainer template and substitute it?"; then
  template="$plugin_cache/$plugin_version/templates/devcontainer"
  cp -R "$template" .devcontainer

  # Its README explains the placeholders, so while it is there the "any
  # placeholders left?" check below can never come back clean.
  rm -f .devcontainer/README.md

  uv_block() { sed -n '/^  uv:/,/^  [a-z-]*:$/p' controls.yaml; }
  uv_version=$(uv_block | sed -n 's/^ *version: *"\{0,1\}\([0-9][^"]*\)"\{0,1\} *$/\1/p')
  uv_sha_x86=$(uv_block | sed -n 's/^ *sha256: *//p')
  uv_sha_arm=$(curl -fsSL --retry 3 --retry-all-errors \
    "https://github.com/astral-sh/uv/releases/download/${uv_version}/uv-aarch64-unknown-linux-gnu.tar.gz.sha256" \
    | cut -d' ' -f1)

  # An extraction that quietly yields nothing is worse than one that errors: the
  # substitution writes emptiness over the placeholder and the build fails much
  # later at `sha256sum -c`, with nothing pointing back here.
  if [ -z "$uv_version" ] || [ -z "$uv_sha_x86" ] || [ -z "$uv_sha_arm" ]; then
    echo "  one of the three values came back empty — nothing substituted:"
    detail "version='$uv_version' x86='${uv_sha_x86:0:12}' aarch64='${uv_sha_arm:0:12}'"
    rm -rf .devcontainer
    detail "Removed the copy rather than leave a half-substituted one. § 4 by hand."
  else
    # portable-shell: guarded — an attached -i.bak suffix is read the same by GNU and BSD sed; the .bak files are removed below
    sed -i.bak -e "s/{{PROJECT_NAME}}/$(basename "$PWD")/g" .devcontainer/devcontainer.json
    # portable-shell: guarded — an attached -i.bak suffix is read the same by GNU and BSD sed; the .bak files are removed below
    sed -i.bak \
      -e "s/{{UV_VERSION}}/${uv_version}/g" \
      -e "s/{{UV_SHA256_X86_64}}/${uv_sha_x86}/g" \
      -e "s/{{UV_SHA256_AARCH64}}/${uv_sha_arm}/g" \
      .devcontainer/setup.sh
    rm -f .devcontainer/*.bak

    left=$(grep -rl --exclude-dir=node_modules '{{' .devcontainer 2>/dev/null || true)
    if [ -n "$left" ]; then
      echo "  a placeholder survived, in: $left"
      detail "That is what fails the build later at sha256sum -c. § 4 by hand."
    else
      echo "  .devcontainer copied and substituted — uv ${uv_version}"
    fi
  fi
else
  detail "Skipped. § 4 has the steps."
fi

echo
detail "Where the container stands now:"
"$HERE/30-container.sh" || true

echo
echo "Building it is one command and takes a few minutes. It needs"
echo "CLAUDE_OAUTH_TOKEN in the Keychain, which is the § E step above."
if [ ! -d .devcontainer ]; then
  :
elif [ "$runtime" = apple ] && [ ! -f .devcontainer/bin/container-session.mjs ]; then
  echo "This .devcontainer has no Apple container launcher. It was copied before"
  echo "the template carried one."
  detail "§ 4 names the files the Apple container route needs."
elif confirm "Build the container now?"; then
  if [ "$runtime" = apple ]; then
    npm ci --prefix .devcontainer --no-audit --no-fund \
      && node .devcontainer/bin/container-session.mjs up
  else
    devcontainer up --workspace-folder . --remove-existing-container
  fi
fi

# --------------------------------------------------------------------- § 6

banner "The bots (§ 6)"
if [ -f renovate.json ]; then
  detail "renovate.json is already here."
elif [ -z "$plugin_version" ]; then
  detail "No plugin cache to copy it from. § 6 has the step."
elif confirm "Copy the Renovate config? Without it, uv stays pinned for ever"; then
  cp "$plugin_cache/$plugin_version/templates/renovate/renovate.json" .
  git add renovate.json
  [ -f .github/dependabot.yml ] && git add .github/dependabot.yml
  echo "  renovate.json copied and staged"
  detail "Installing the Renovate app is yours, in a browser: § 6."
fi

# ------------------------------------------------------------------- handover

banner "Where you are"
"$HERE/status.sh" || true

# This script cd'd into the project. Your shell did not — a child process cannot
# move its parent — so a reader who follows a printed command straight after
# this runs it from wherever they started. That happened, and answered
# `zsh: no such file or directory`.
banner "Your shell is still where you started"
cat <<MSG

This ran in $project_path, but your terminal is not there. Before running
anything the route prints, go to the repository:

  cd $project_path

Every command the route prints already includes that line, because each stage
reads the repository you are standing in.
MSG

# The handover used to name § 4 and § 5 and stop. A reader who has got this far
# has been given commands at every step, and being handed a section number at
# the last one is where the momentum goes.
banner "What happens next (§ 5)"
if [ "$runtime" = apple ]; then
  enter_command="node .devcontainer/bin/container-session.mjs shell"
  enter_note="On Apple container the route is a terminal. VS Code needs Docker."
else
  enter_command="devcontainer exec --workspace-folder . bash"
  enter_note="VS Code's \"Reopen in Container\" and its built-in terminal do the same thing."
fi
cat <<MSG

Everything from here runs INSIDE the container. Four things, in order.

1. Get a shell in it. From your Mac:

  cd $project_path
  $enter_command

You are in when \`pwd\` prints a path beginning /workspaces.
$enter_note

2. Install the plugin again, inside. This is not a mistake in § 1 and not a
mistake here: the container's ~/.claude is a named volume, not your Mac's home
directory, so what you installed on the host is not in it. The last two lines
install the skills that deploy DOC-001 and YML-001.

  claude plugin marketplace add Eaiger-Ent/ee-standard
  claude plugin install control-register@ee-standard
  claude plugin install lint-md@ee-standard
  claude plugin install lint-yaml@ee-standard
  claude plugin marketplace update ee-standard
  claude plugin update control-register@ee-standard
  claude plugin update lint-md@ee-standard
  claude plugin update lint-yaml@ee-standard

The update lines matter after a new release: the volume outlives a rebuild
and keeps whatever version it was given, and an install leaves it there.

3. The route is on your Mac, and this is a different machine. ~/.cache is
not mounted into the container, so fetch the bootstrap again in there:

  curl -fsSL $BOOTSTRAP_URL -o /tmp/adopt.sh
  bash /tmp/adopt.sh status

That reports the stages this side can answer for — 40-adopt.sh is the one that
was "n/a here" on your Mac.

4. Run the adoption. It is a Claude Code session rather than a command:

  claude --permission-mode acceptEdits

The first run asks you to choose a login method, and that is not a failure. The
Keychain token is real and works — \`claude -p "say ok"\` answers using it — but
the interactive CLI also wants an account record, and a fresh config directory
has none. Choose the subscription account. It is asked once, not once per build.

Set the terminal interface at its prompt first, or you cannot select and copy
what it prints — and this step prints verdicts you will want:

  /tui default

First commit what the earlier steps made, so the lint commit below holds only
lint. .devcontainer/.gitignore keeps your secrets file out:

  ! git add -- .devcontainer
  ! git commit -m "chore(standard): add the register and the devcontainer"

Then the two controls it cannot deploy, which only you can start. The first
line makes every hook run the markdownlint-cli2 your lockfile pins; if you already
have that file, add the lint-md: key to it instead:

  ! test -e .claude/skill-config.yaml || { mkdir -p .claude && printf 'lint-md:\\n  invocation: node_modules/.bin/markdownlint-cli2\\n' > .claude/skill-config.yaml; }
  /lint-md
  /lint-yaml

then node_modules/ in .gitignore and DOC-001's editor extension in
.devcontainer/devcontainer.json (docs/08-adopting.md § 3, items 1 and 2), and
commit them from the same prompt:

  ! git add -- .claude/skill-config.yaml .claude/settings.json .claude/hooks/md-lint.py .claude/hooks/yaml-lint.py package.json package-lock.json .markdownlint.yaml .markdownlint-cli2.yaml .yamllint.yml .pre-commit-config.yaml .github/workflows .gitignore .devcontainer/devcontainer.json .devcontainer/setup.sh pyproject.toml uv.lock
  ! git commit -m "chore(standard): deploy DOC-001 and YML-001"

The add names what those steps write, and never everything you have. If a path
did not match any files it staged nothing: take that path out and run it again.

/register-adopt stops while DOC-001 or YML-001 fails: it pushes before it
protects main, and the pre-push hook refuses that push without lint-md's
lockfile. Then, at the same prompt:

  /register-adopt --repo . --register ./controls.yaml

Re-running a failed or partial adoption? Add --yes. It pre-answers the plan and
the checker install, which get the same answer every time, and answers nothing
else: gate-repo still asks before every call that changes what your colleagues
can push.

5. It pushes its gates' work, protects main, and commits the rest without
pushing. Its last lines are a numbered Next list: on a protected main, a branch
and a pull request for that commit. START-HERE.md § 5, "Then: land the last
commit", is that list with the reasons. The adoption is not done until it lands.
MSG

echo
detail "§ 4 and § 5 of START-HERE.md are the same steps, with the reasons."
