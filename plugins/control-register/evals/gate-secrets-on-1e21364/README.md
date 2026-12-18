# gate-secrets-on-1e21364

Phase 16's first criterion (ADR 0067, in the ee-standard repository) as an eval
case: `/gate-secrets`, the reference gate, deploys SEC-001 into a real tree.

| File | What it is |
| --- | --- |
| `case.yaml` | The case `claude plugin eval` runs, and two graders of what the model did |
| `scaffold.sh` | Clones `fixture.bundle` into the empty workspace |
| `fixture.bundle` | The frozen starting repository: `main` with the checker installed |
| `build-fixture.sh` | How the starting repository began, before the checker |
| `expect.yaml` | What `../grade.py` holds the kept workspace to |

**The grade is `register-check`'s, not the harness's** (ADR 0067 rule 1).
`../grade.py` runs the gate's own verify and passes only when:

- it exits `3`;
- each SEC control gets the verdict `expect.yaml` names;
- every stamp `gate-secrets` wrote carries the gate's `deploys.json`
  `contractVersion` and the register's `register_contract`.

The harness graders record how the run went: whether the gate verified through
the checker, and that no stamp was written with `sed`.

**The starting repository is real** (rule 3). It is ee-standard's own tree at
`1e21364`, the commit before secret scanning was wired there. Two commits sit
on top of it, each one change:

- the `v0.13.6` register (0.34.0, contract 40) in place of its own (rule 2);
- the Python floor raised from `>=3.13` to `>=3.15`, the only edit by hand.

The `v0.13.6` checker needs 3.14, so at `>=3.13` `/register-install` cannot add
it. A real `/register-install` run then installs the checker, and that commit
is why the starting repository is a bundle frozen from a run, not a script.

Nothing in the tree was trimmed. That includes its own `.claude/settings.json`,
whose markdown hook runs on every write during a run, as it did in ee-standard
then.

**The gate does not commit**, so the graded tree is the gate's working tree.
The checker reads only the files git tracks, staged or committed. A file the
gate writes and never stages is a file the checker cannot see.

## The starting repository

Every step runs in the devcontainer. `$EE` is a checkout of ee-standard at
`main`. Run each line on its own: long pasted lines can be cut short.

1. **Build it.**

   ```bash
   git -C "$EE" fetch --tags
   mkdir /tmp/gs-fixture
   "$EE/plugins/control-register/evals/gate-secrets-on-1e21364/build-fixture.sh" /tmp/gs-fixture "$EE"
   ```

   It prints `Built at /tmp/gs-fixture`. `git -C /tmp/gs-fixture log --oneline`
   shows three commits.

2. **Install the checker with the current plugin**, as `eval`. The bundle is
   published, and a devcontainer that exports `GIT_AUTHOR_*` and
   `GIT_COMMITTER_*` overrides `git config`, so export them in this shell.

   ```bash
   export GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.invalid
   export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.invalid
   cd /tmp/gs-fixture
   claude --plugin-dir "$EE/plugins/control-register"
   ```

   Run `/control-register:register-install` and answer **Install**. Run nothing
   else. Then, in the shell, commit what it wrote:

   ```bash
   git add -A
   git commit -m "Install the checker with /register-install"
   ```

3. **Check it before freezing it.** The starting state must be the one the case
   names, or it grades the fixture rather than the skill.

   ```bash
   uv run register-check run --control SEC-001 --control SEC-002 --control SEC-003; echo "exit=$?"
   ```

   SEC-001 and SEC-002 must read `FAIL`, SEC-003 `UNCLASSIFIED`, and the exit
   must be `1`.

4. **Freeze it** and record it in the table below.

   ```bash
   git log --format='%an <%ae> | %cn <%ce>' | sort -u
   git bundle create fixture.bundle main
   sha256sum fixture.bundle
   git rev-parse --short main
   cp fixture.bundle "$EE/plugins/control-register/evals/gate-secrets-on-1e21364/"
   ```

   The first line must print `eval` only.

| Built | `main` | Checker installed by | Bundle sha256 |
| --- | --- | --- | --- |
| 2026-12-18 | `f327abe` | `/register-install` from the plugin at `f1c39c6` (0.6.11), Opus 5.5, Claude Code 2.1.352 | `de06fb3c0fc79d7d06ad22dc5beb29550c10dd73613603476c9315cca4f81ac5` |

## Running it

**In a devcontainer, headless** (ADR 0067 rule 8), as
`register-upgrade-from-v0.13.3` runs. Run each line on its own.

```bash
CASE="$EE/plugins/control-register/evals/gate-secrets-on-1e21364"
RUN=$(mktemp -d /tmp/gs-run.XXXX)
cd "$RUN" && "$CASE/scaffold.sh"
PROMPT=$(uv run --no-project --with pyyaml python -c 'import sys,yaml;print(yaml.safe_load(open(sys.argv[1]))["execution"]["prompt"])' "$CASE/case.yaml")
claude -p "$PROMPT" --plugin-dir "$EE/plugins/control-register" --max-budget-usd 15 --permission-mode bypassPermissions --output-format json > "$RUN.json"
"$EE/plugins/control-register/evals/grade.py" "$RUN" --case "$CASE"
python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d.get("total_cost_usd"),d.get("num_turns"),d.get("duration_ms"))' "$RUN.json"
```

The run loads the operator's own Claude settings and plugins, and nothing
checks its transcript, so record it as headless.

**`--permission-mode bypassPermissions` is required, and only in a throwaway
directory inside a container.** The gate writes `.pre-commit-config.yaml` and
`.devcontainer/setup.sh`, which Claude Code treats as protected paths. A write
to one always asks first, whatever `--allowedTools` grants, and a headless run
cannot answer, so the write is denied. The first run failed on exactly that.

**Elsewhere, under the harness**, on a machine whose sandbox can start:

```bash
cd "$EE"
claude plugin eval plugins/control-register --case gate-secrets-on-1e21364 \
  --scaffold --keep-temp --runs 1 --ablation none --trust-plugin --no-publish \
  --allow-tools Bash Read Edit Write Skill \
    "WebFetch(domain:github.com)" "WebFetch(domain:objects.githubusercontent.com)" \
    "WebFetch(domain:release-assets.githubusercontent.com)" \
    "WebFetch(domain:pypi.org)" "WebFetch(domain:files.pythonhosted.org)" \
  --json result.json
plugins/control-register/evals/grade.py <the kept directory it printed> \
  --case plugins/control-register/evals/gate-secrets-on-1e21364
```

The network grants are the hosts the gate reads: the scanner's release and the
Python index.

## Runs

Each row names what ADR 0067 rule 6 asks for. A row missing one is not a result
a class floor can be argued from. The criterion asks for two: a run that failed
for a reason the record names, then a run that passed.

Graded untouched, the starting repository scores 1/5: SEC-001 and SEC-002
`FAIL`, no stamp, exit `1`. Only SEC-003's `UNCLASSIFIED` already holds, so that
check alone proves nothing.

| Date | Runner | Plugin | Model | Claude Code | Runs | Cost | Harness graders | `grade.py` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-18 | headless, in a devcontainer, `--allowedTools` | 0.6.11 at `4648ee0` | Opus 5.5 | 2.1.352 | 1 | $0.92 | none (headless) | 2/5 as graded then; 1/5 by the corrected stamp check; failed |
| 2026-12-18 | headless, in a devcontainer, `bypassPermissions` | 0.6.11 at `9185cee` | Opus 5.5 | 2.1.352 | 1 | $0.79 | none (headless) | 5/5, passed |

**The first run failed, for two reasons.**

1. **Two writes were denied as protected paths.** `.pre-commit-config.yaml`
   and `.devcontainer/setup.sh` need a prompt that a headless run cannot
   answer. The run's `permission_denials` lists exactly those two `Edit` calls,
   and what they would have written was right: both stamps at gate-contract 10
   and register-contract 40, the pinned gitleaks with both checksums. The gate
   stopped, did not route around the refusal, and reported a failed
   deployment. The run command now uses `--permission-mode bypassPermissions`.
2. **No gate stages what it writes, and the checker reads stamps from git's
   index.** The run's stamped workflow was new and its stamped `.gitignore`
   line unstaged, so the read-back found no stamp. Even with both writes
   allowed, the verify would have failed. Every gate now stages its own files,
   by name, before its verify (`reference/stage-what-you-wrote.md`).

The run also showed `grade.py` disagreeing with the checker. It read stamps from
the working tree and passed its stamp check where the checker found none. It now
reads the index, as the checker does, and a test holds the two together.

**The second run passed.** With both writes allowed and the gates staging
their own files, it took 17 turns. It left `.pre-commit-config.yaml`,
`.devcontainer/setup.sh` and `.gitignore` modified, and
`.github/workflows/register-check.yml` added. All four were staged, nothing was
committed, and no permission was denied. Six stamps, all at gate-contract 10
and register-contract 40. The gate's own verify exited `3`: every file block
passed, and the blocks that ask GitHub could not answer against a bundle.
