# gate-secrets-betterleaks-on-1e21364

`/gate-secrets` deploys SEC-001 into a real tree, from a register that names
Betterleaks. It replaced `gate-secrets-on-1e21364`, retired on 2026-12-31, which
started from the `v0.13.6` register. That one names gitleaks, so the case no
longer measured the gate as adopters get it (ADR 0071, in the ee-standard
repository). A changed input is a new case, never an edit (ADR 0067 rule 2).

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

- the `v0.14.0` register (0.35.0, contract 41) in place of its own (rule 2);
- the Python floor raised from `>=3.13` to `>=3.15`, the only edit by hand.

The `v0.14.0` checker needs 3.14, so at `>=3.13` `/register-install` cannot add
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
   mkdir /tmp/gsb-fixture
   "$EE/plugins/control-register/evals/gate-secrets-betterleaks-on-1e21364/build-fixture.sh" /tmp/gsb-fixture "$EE"
   ```

   It prints `Built at /tmp/gsb-fixture`. `git -C /tmp/gsb-fixture log --oneline`
   shows three commits.

2. **Install the checker with the current plugin**, as `eval`. The bundle is
   published, and a devcontainer that exports `GIT_AUTHOR_*` and
   `GIT_COMMITTER_*` overrides `git config`, so export them in this shell.

   ```bash
   export GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.invalid
   export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.invalid
   cd /tmp/gsb-fixture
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
   cp fixture.bundle "$EE/plugins/control-register/evals/gate-secrets-betterleaks-on-1e21364/"
   ```

   The first line must print `eval` only.

| Built | `main` | Checker installed by | Bundle sha256 |
| --- | --- | --- | --- |
| 2026-12-31 | `ae41d10` | `/register-install --yes` from the plugin at `82ab70c` (0.7.0), Opus 5.6, Claude Code 2.1.358, inside a working session rather than one of its own | `f2e46b9dd5d9aed71fe487d9c3e613d3e8b8f9e4000d39d5f430c609e308246d` |

## Running it

**In a devcontainer, headless** (ADR 0067 rule 8). The harness cannot sandbox
a shell inside a container, so the case's own scaffold and prompt run with
`claude -p`, and `grade.py` grades the repository left behind:

```bash
uv run python scripts/run_evals.py --case gate-secrets-betterleaks-on-1e21364
```

It runs from the root of an ee-standard checkout, and needs `claude auth login`
first. It writes the row in the table below. `--model` and `--runs` choose the
model and how many times.

**The run is never asked for approval** (`bypassPermissions`), so it works only
in a throwaway directory, only inside a container, and without the `EE_SKILLS_*`
tokens. It loads the operator's own Claude settings and plugins, and nothing
checks its transcript, so it is recorded as headless.

**Prompts are off because the run needs them off.** The gate writes
`.pre-commit-config.yaml` and `.devcontainer/setup.sh`, which Claude Code treats
as protected paths. A write to one always asks first, whatever `--allowedTools`
grants, and a headless run cannot answer. The older case's first run failed on
exactly that.

**Elsewhere, under the harness**, on a machine whose sandbox can start:

```bash
cd "$EE"
claude plugin eval plugins/control-register --case gate-secrets-betterleaks-on-1e21364 \
  --scaffold --keep-temp --runs 1 --ablation none --trust-plugin --no-publish \
  --allow-tools Bash Read Edit Write Skill \
    "WebFetch(domain:github.com)" "WebFetch(domain:objects.githubusercontent.com)" \
    "WebFetch(domain:release-assets.githubusercontent.com)" \
    "WebFetch(domain:pypi.org)" "WebFetch(domain:files.pythonhosted.org)" \
  --json result.json
plugins/control-register/evals/grade.py <the kept directory it printed> \
  --case plugins/control-register/evals/gate-secrets-betterleaks-on-1e21364
```

The network grants are the hosts the gate reads: the scanner's release and the
Python index.

## Runs

Each row names what ADR 0067 rule 6 asks for, and `run_evals.py` writes it.

Graded untouched, the starting repository scores 1/5: SEC-001 and SEC-002
`FAIL`, no stamp, exit `1`. Only SEC-003's `UNCLASSIFIED` already holds, so that
check alone proves nothing.

| Date | Runner | Plugin | Model | Claude Code | Runs | Cost | Harness graders | `grade.py` | Files tested |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-31 | headless, in a devcontainer, `run_evals.py` | 0.7.0 at `818f144` | claude-opus-5-6 | 2.1.358 | 1 | $0.96 | none (headless) | passed (5/5) | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `bed58a1` | claude-opus-5-6 | 2.1.358 | 1 | $1.04 | none (headless) | passed (5/5) | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `9c3836d` | claude-opus-5-6 | 2.1.358 | 5 | $3.53 | none (headless) | 5 of 5 runs passed | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `e1ab440` | claude-sonnet-5-6 | 2.1.358 | 5 | $2.23 | none (headless) | 5 of 5 runs passed | `3bea33154cf3` |

**The first run is not evidence of anything.** It passed, but the plugin was
loaded from inside ee-standard's own checkout, and the model followed the path
back and read that repository's finished `.devcontainer/setup.sh`, which already
installs Betterleaks. `run_evals.py` now hides the checkout, earlier runs and
earlier sessions from every run.
