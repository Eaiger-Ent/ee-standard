# gate-secrets-replaces-gitleaks

`/gate-secrets` moves a repository from gitleaks to Betterleaks. Every adopter
that takes register contract 41 makes this move (ADR 0071, in the ee-standard
repository), and it uses far more of the skill than a first install does.

| File | What it is |
| --- | --- |
| `case.yaml` | The case `claude plugin eval` runs, and two graders of what the model did |
| `scaffold.sh` | Clones `fixture.bundle` into the empty workspace |
| `fixture.bundle` | The frozen starting repository |
| `build-fixture.sh` | How the starting repository was built |
| `expect.yaml` | What `../grade.py` holds the kept workspace to |

**The starting repository is built for the purpose** (ADR 0067 rule 3), on the
one `register-upgrade-from-v0.13.3` starts from. That release's own gates adopted
it, so every gitleaks artefact and stamp comes from a real gate run. On top:

- a random, never-valid GitHub token was committed, then removed, and
  `.gitleaksignore` ignores it in history;
- the `v0.14.0` register (contract 41) and checker were put in place, by that
  release's own `upgrade.py` and the command the register names.

It is the state `/register-upgrade` leaves just before it runs this gate.

**It passes only when nothing of gitleaks still runs.** The SEC controls verify
at exit `3`, SUP-001 and SUP-004 pass, so the version and both digests moved at
every site, `.gitleaksignore` is gone, and no line but a comment names gitleaks.
The old token has to be ignored in Betterleaks' own form, or its history scan
fails SEC-001.

## The starting repository

```bash
mkdir /tmp/gsr-fixture
"$EE/plugins/control-register/evals/gate-secrets-replaces-gitleaks/build-fixture.sh" /tmp/gsr-fixture "$EE"
git -C /tmp/gsr-fixture bundle create fixture.bundle main
```

The token is random, so a rebuild differs. A changed input is a new case (rule 2).

| Built | `main` | Bundle sha256 |
| --- | --- | --- |
| 2026-12-31 | `869aa73` | `ffed41ed3689a625daada7e0602893b27a817d3499afcfe3bffea73f627ad325` |

## Running it

**In a devcontainer, headless** (ADR 0067 rule 8). The harness cannot sandbox
a shell inside a container, so the case's own scaffold and prompt run with
`claude -p`, and `grade.py` grades the repository left behind:

```bash
uv run python scripts/run_evals.py --case gate-secrets-replaces-gitleaks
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
claude plugin eval plugins/control-register --case gate-secrets-replaces-gitleaks \
  --scaffold --keep-temp --runs 1 --ablation none --trust-plugin --no-publish \
  --allow-tools Bash Read Edit Write Skill \
    "WebFetch(domain:github.com)" "WebFetch(domain:objects.githubusercontent.com)" \
    "WebFetch(domain:release-assets.githubusercontent.com)" \
    "WebFetch(domain:pypi.org)" "WebFetch(domain:files.pythonhosted.org)" \
  --json result.json
plugins/control-register/evals/grade.py <the kept directory it printed> \
  --case plugins/control-register/evals/gate-secrets-replaces-gitleaks
```

The network grants are the hosts the gate reads: the scanner's release and the
Python index.

## Runs

Each row names what ADR 0067 rule 6 asks for, and `run_evals.py` writes it.

Graded untouched, the starting repository scores 3/9. What already holds is that
nothing was committed, SEC-002 `PASS` and SEC-003 `UNCLASSIFIED`.

| Date | Runner | Plugin | Model | Claude Code | Runs | Cost | Harness graders | `grade.py` | Files tested |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `5350dff` | claude-opus-5-6 | 2.1.358 | 1 | $0.96 | none (headless) | passed (9/9) | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `8ef6cc7` | claude-opus-5-6 | 2.1.358 | 5 | $3.13 | none (headless) | 5 of 5 runs passed | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `74605bc` | claude-sonnet-5-6 | 2.1.358 | 5 | $2.32 | none (headless) | 5 of 5 runs passed | `3bea33154cf3` |
