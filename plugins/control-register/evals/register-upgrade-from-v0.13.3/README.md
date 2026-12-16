# register-upgrade-from-v0.13.3

Phase 17's first criterion (ADR 0069, in the ee-standard repository) as an
ADR 0067 eval case: `/register-upgrade` takes a repository adopted at `v0.13.3` to
`v0.13.5` with no edit by hand.

| File | What it is |
| --- | --- |
| `case.yaml` | The case `claude plugin eval` runs, and three graders of what the model did |
| `scaffold.sh` | Clones `fixture.bundle` into the empty workspace |
| `fixture.bundle` | The frozen starting repository: `main` after adoption |
| `build-fixture.sh` | How the starting repository began, before adoption |
| `expect.yaml` | What `../grade.py` holds the kept workspace to |

**The grade is `register-check`'s, not the harness's** (ADR 0067 rule 1). The
harness has no grader that runs a command, so `../grade.py` runs after it, over
the workspace `--keep-temp` kept. The harness graders record how the run went:
whether the skill and `/register-install` were used, and that no stamp was
rewritten with `sed`. A run passes only when `grade.py` exits `0`.

**The starting repository is built for the purpose** (rule 3). It holds a
`v0.13.3` register, the `v0.13.3` devcontainer template and a small Python
project, adopted by the `v0.13.3` gates in a real run. No stamp in it was
written by hand: that is why it is a bundle frozen from a run, not a script.
The remote is the bundle, so the run stops before pushing.

## The starting repository

Every step runs in the devcontainer, which has the credentials a Claude run
needs, except `gate-repo`'s push and ruleset, which need the token below. `$EE` is a checkout of ee-standard at `main`.

1. **Build it.**

   ```bash
   git -C "$EE" fetch --tags
   mkdir /tmp/fixture
   "$EE/plugins/control-register/evals/register-upgrade-from-v0.13.3/build-fixture.sh" /tmp/fixture "$EE"
   ```

2. **Adopt it with the `v0.13.3` plugin**, as `eval`. The bundle is
   published, and a devcontainer that exports `GIT_AUTHOR_*` and
   `GIT_COMMITTER_*` overrides `git config`, so export them in this shell.

   ```bash
   export GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.invalid
   export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.invalid
   git -C "$EE" worktree add /tmp/ee-v0.13.3 v0.13.3
   cd /tmp/fixture
   claude --plugin-dir /tmp/ee-v0.13.3/plugins/control-register
   ```

   Run `/lint-md` and `/lint-yaml` first, then
   `/control-register:register-adopt`, and give the repository a tracked
   `.python-version`. Commit with every hook running.

   CI-001 needs `gate-repo`, and `gate-repo` needs a GitHub repository: without
   one the whole register exits `1` and the upgrade never reaches its pull
   request. Create a throwaway public one, and a fine-grained token for it alone
   with Contents, Administration and Workflows at read and write. Push `main`
   with that token, run `/control-register:gate-repo` with it as `GH_TOKEN`,
   apply the ruleset, and merge what it recorded into `main` locally: the bundle
   is taken from the local branch. Delete the token afterwards. The repository
   is scaffolding for this step only, and the bundle does not name it.

3. **Check it before freezing it.** Both must hold, or the case grades the
   fixture rather than the skill.

   ```bash
   uv run register-check; echo "exit=$?"     # 3
   uv run register-check deployments --plugin "$EE/plugins/control-register"
   ```

   The second must show the gates `STALE`: an upgrade with no gate owed would
   not exercise step 4c.

4. **Freeze it** and record it in the table below.

   ```bash
   git log --format='%an <%ae> | %cn <%ce>' | sort -u   # eval only
   git remote remove origin
   git bundle create fixture.bundle main
   cp fixture.bundle "$EE/plugins/control-register/evals/register-upgrade-from-v0.13.3/"
   ```

| Built | `main` | Adopted by | Bundle sha256 |
| --- | --- | --- | --- |
| 2026-12-16 | `a2a390b` | the `v0.13.3` plugin (gates at 0.6.8), `gate-repo` against a throwaway repository | `78af883a43d9585bae451a98ef56779836f4489228baab23b088796a317c9dd9` |

## Running it

**In a devcontainer, headless** (ADR 0067 rule 8). The harness cannot sandbox
a shell inside a container, so the case's own scaffold and prompt run with
`claude -p`, and `grade.py` grades the repository left behind. Run each line on
its own: long pasted lines can be cut short.

```bash
CASE="$EE/plugins/control-register/evals/register-upgrade-from-v0.13.3"
RUN=$(mktemp -d /tmp/upgrade-run.XXXX)
cd "$RUN" && "$CASE/scaffold.sh"
PROMPT=$(uv run --no-project --with pyyaml python -c 'import sys,yaml;print(yaml.safe_load(open(sys.argv[1]))["execution"]["prompt"])' "$CASE/case.yaml")
claude -p "$PROMPT" --plugin-dir "$EE/plugins/control-register" --max-budget-usd 25 --allowedTools Bash Read Edit Write Skill WebFetch --output-format json > "$RUN.json"
"$EE/plugins/control-register/evals/grade.py" "$RUN" --case "$CASE"
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d.get("total_cost_usd"),d.get("num_turns"),d.get("duration_ms"))' "$RUN.json"
```

`--max-budget-usd` is the run's ceiling, in place of the harness's turn limit.
The run loads the operator's own Claude settings and plugins, and nothing
checks its transcript, so record it as headless.

**Elsewhere, under the harness**, on a machine whose sandbox can start:

```bash
cd "$EE"
claude plugin eval plugins/control-register --case register-upgrade-from-v0.13.3 \
  --scaffold --keep-temp --runs 1 --ablation none --trust-plugin --no-publish \
  --allow-tools Bash Read Edit Write Skill \
    "WebFetch(domain:github.com)" "WebFetch(domain:raw.githubusercontent.com)" \
    "WebFetch(domain:objects.githubusercontent.com)" \
    "WebFetch(domain:release-assets.githubusercontent.com)" \
    "WebFetch(domain:pypi.org)" "WebFetch(domain:files.pythonhosted.org)" \
  --json result.json
plugins/control-register/evals/grade.py <the kept directory it printed> \
  --case plugins/control-register/evals/register-upgrade-from-v0.13.3
```

`--ablation none` runs no baseline: without the plugin there is no skill to
compare. The network grants are the hosts the upgrade reads: the releases, the
checker's repository and the Python index.

## Runs

Each row names what ADR 0067 rule 6 asks for. A row missing one is not a result
a class floor can be argued from.

| Date | Runner | Plugin | Model | Claude Code | Runs | Cost | Harness graders | `grade.py` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-16 | harness, in a devcontainer | 0.6.10 at `04dd623` | Sonnet 5.5 (the harness default) | 2.1.348 | 1 | $0.08 | 1/3 | 3/7, failed |
| 2026-12-16 | headless, in a devcontainer | 0.6.10 at `30278a7` | Opus 5.5 | 2.1.348 | 1 | $2.64 | none (headless) | 7/7, passed |

The first run failed for a reason outside the skill. Every Bash command failed
with `bwrap: Can't mount proc on /newroot/proc`: the harness sandboxes each
shell command with bubblewrap, and a devcontainer cannot mount `/proc` for it.
The skill loaded, stopped at Step 0, and said why, writing nothing. The run also
showed that `the-skill-ran` could never pass: a slash command in the prompt is
not a Skill tool call. It now looks for the skill's `upgrade.py plan`.

A second harness run the same day, with `sandbox.enableWeakerNestedSandbox` in
managed settings, never started: the harness refuses that setting as
confinement because it exposes the host `/proc`. Hence ADR 0067 rule 8.

Before this case existed, the same upgrade ran by hand on a private adopter
repository on 2026-12-14 (plugin 0.6.10 at `ea0f1b5`, Opus 5.5, Claude Code
2.1.346, one run, cost not reported). That run closed Phase 17's fifth and
eighth criteria. It is not a run of this case: its starting repository is not
this one, and cannot be published.
