# Every gate's CI steps go in the job the register requires

One home for this rule rather than a copy in each gate (ADR 0036, in the
standard's own repository). Read by every skill in this plugin that writes a
step into a workflow: `gate-build`, `gate-supply-chain`, `gate-secrets`,
`gate-quality` and `gate-iac`. `register-install` places its step by the same
rule.

## Which job

**`GATING_JOB` is the first entry of CI-001's `required_checks:`**, in the
`args:` of its `ruleset_recorded_matches_register` block. That is the check a
merge waits for once `gate-repo` protects the branch, so a step anywhere else
runs on a job nobody requires. The register names the job; this rule does not.
In the published register it is `register-check`.

**Its workflow is `.github/workflows/<GATING_JOB>.yml`.** The published register
records that path in `tools.<tool>.pinned_at` for each tool whose version a gate
writes into CI, and declares it in every gate's `deploys.json`. A step written
into any other file fails SUP-001 on a pin site that does not exist.

## Where to write

Look for a job with the id `GATING_JOB` in any workflow under
`.github/workflows/`:

| What you find | What to do |
| --- | --- |
| The job, in a workflow that runs on `push` or `pull_request` | Add your steps to that job |
| The job, in a workflow that runs on neither | Stop the ci locus and report it. CI-001 rejects a required check that never runs, and changing another workflow's triggers is the team's decision |
| No such job | Create `.github/workflows/<GATING_JOB>.yml` from the skeleton below, then add your steps to it |

**Never add a step to any other job, even one that gates.** A repository that
ran `lint-md` first has `.github/workflows/lint.yml` with a job `lint-md`; leave
both as they are. That job goes on linting markdown, and the register simply
does not require it. Say in the plan that the gate is writing to
`GATING_JOB` and why the existing workflow is left alone.

**Your own stamped steps in another job** were written by an earlier version of
this gate. Move them into `GATING_JOB`, remove them from where they were, and
say so. A gate owns what it stamped, and steps left behind run twice.

## The skeleton

```yaml
name: Conformance

on:
  push:
    branches: [<DEFAULT_BRANCH>]
  pull_request:

permissions:
  contents: read

jobs:
  <GATING_JOB>:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<CHECKOUT_SHA> # <CHECKOUT_TAG>
        with:
          fetch-depth: 0
```

- `<DEFAULT_BRANCH>` is
  `gh repo view --json defaultBranchRef --jq .defaultBranchRef.name`, or the
  current branch when there is no remote yet.
- `<CHECKOUT_TAG>` is `gh api repos/actions/checkout/releases/latest --jq .tag_name`,
  and `<CHECKOUT_SHA>` is `gh api "repos/actions/checkout/commits/$TAG" --jq .sha`.
  SUP-003 requires the SHA. If either call fails, stop rather than write a tag:
  a guessed SHA pins code nobody chose.
- `fetch-depth: 0` is for the secret scanner, which reads commits. A shallow
  clone scans a fraction of them while reporting success.

Steps go after the checkout, in the order the adoption runs the gates:
`gate-supply-chain`'s install first, because every other step runs a tool it
installs, then each gate's own, and `register-install`'s whole-register step
last.
