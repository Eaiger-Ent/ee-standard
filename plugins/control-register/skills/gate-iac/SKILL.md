---
name: gate-iac
description: >
  Deploy IAC-001: run the register's infrastructure analysers over all
  Terraform at pre-commit and in CI, where their exit codes block the merge.
  Triggers: 'deploy gate-iac', 'wire terraform analysis', '/gate-iac'.
argument-hint: "[--repo <path>] [--register <path>] [--plan] [--answers <path>]"
allowed-tools: Read, Write, Edit, Bash, AskUserQuestion
---

# /gate-iac — deploy the infrastructure analysis gate

You are running the **gate-iac** skill. It deploys IAC-001 (*infrastructure code
is statically analysed before apply*) in a target repository, then verifies its
own work with the same checker that audits it.

**Two rules govern everything below.**

**The register decides, this skill writes.** Which analysers run, with which
arguments, and how a locus reaches the checker all come from `controls.yaml`.
Nothing here hard-codes a tool or a version. If a value you need is not in the
register, stop and say so — inventing one puts a second copy of a rule in a
skill, which is the drift this standard exists to prevent.

**Enforcement is never Claude.** What ships is a pinned checker invoked by a
pre-commit hook and a CI step, running the analysers the register names. This
skill wires them and then has no further part in enforcement.

**Do not use when:**

- The repository has no `controls.yaml` and you have no register path to point
  at. Deploy the register first; there is nothing to derive the analysers from.
- The repository has no `*.tf` file. IAC-001 skips on its predicate — and the
  predicate is evaluated against files, never self-declared, so there is nothing
  to deploy and nothing to force. Say so.
- You want every gate, not this one. Use `register-adopt`, which plans across
  the whole register and dispatches here.

## Inputs

| Input | Required | Default | Description |
| ------- | ---------- | --------- | ------------- |
| `--repo <path>` | No | current directory | The repository to deploy into |
| `--register <path>` | No | `<repo>/controls.yaml` | The register to read the analysers from |
| `--plan`, `--answers <path>` | No | off | ADR 0062, read `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`. `--plan`: run to the end of § 3, *Report the plan before writing*, print the `QUESTIONS` block, write nothing, stop. `--answers`: a question the file names is not asked again; any other is |

`--repo` and `--register` mirror `register-check`'s own, so a deployment and its audit can never be pointed at different things.

## Success criteria

1. Every value written came from the register; none was chosen here.
2. Both loci IAC-001 declares are wired — pre-commit and ci.
3. Each artefact written carries a provenance stamp naming IAC-001, this skill
   and version, and the register's version and contract.
4. `register-check run --control IAC-001` was run afterwards, its output shown,
   and its verdict reported as given — including a failure or an
   `UNCLASSIFIED`.
5. Nothing was written outside the target repository.

---

## Pre-flight — read the register, then read the repository

Nothing is written in this phase. Any file this skill writes that is found
zero-byte or truncated — from an interrupted prior run — is treated as absent.

### 1. Resolve and read the register

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" explain IAC-001
```

`<INVOCATION>`, here and at the verify, is the register's: read `${CLAUDE_PLUGIN_ROOT}/reference/run-the-checker.md`.
If this fails, stop, show the error, and say which of that page's two causes it is. A register that does not load cannot be
the authority for anything, and every step below reads it.

| State var | From |
| --- | --- |
| `ANALYSERS` | IAC-001's `kind: command` blocks — each `run:` string, verbatim |
| `TOOL` | IAC-001's `gate_wired_at_declared_loci` block, `args.tool` |
| `TOOL_INVOCATION` | `tools.<TOOL>.invocation` — how a locus reaches the checker |
| `SUPPRESSION` | `suppression:` — the idioms nothing this gate writes may contain |
| `REGISTER_VERSION` | top-level `version` |
| `REGISTER_CONTRACT` | `meta.register_contract` |
| `SKILL_VERSION` | the plugin's `.claude-plugin/plugin.json`, `version` |
| `GATE_CONTRACT` | this gate's own `deploys.json`, `contractVersion` |

The last two rows are the **plugin's** numbers, not the register's: from
`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json` and from this gate's own
`${CLAUDE_SKILL_DIR}/deploys.json` (ADR 0058). `GATE_CONTRACT` is the stamp's
`gate-contract`; it moves only when this gate's output does, so a documentation
release recommends nothing (ADR 0038). If either is unset, stop and say so.

**`ANALYSERS` is read, not run, and not rewritten.** The arguments in each
`run:` string are the register's — `--compact --quiet`, `--recursive`. A repo
that needs different ones changes the register, because a control whose
arguments a skill chooses is a control nobody can review.

**If `tools.<TOOL>` has no `invocation`**, stop. The pre-commit gate would have
to run a bare tool name, which resolves from `PATH` — and what answered would be
auditing the repository (ADR 0020). That is a defect in the register to fix
there.

### 2. Read the repository's current state

| State var | Command |
| --- | --- |
| `TF_FILES` | every tracked `*.tf` and `*.tfvars` |
| `ANALYSER_STATE` | for each entry in `ANALYSERS`, whether its tool is installed and at what version |
| `PINNED_STATE` | whether `tools:` pins each analyser, and at which loci |
| `WORKFLOWS` | `ls .github/workflows/ 2>/dev/null \|\| echo NONE` |
| `PRECOMMIT_STATE` | `test -f .pre-commit-config.yaml && echo EXISTS \|\| echo ABSENT` |
| `HOOK_STATE` | whether a hook's `entry` runs `TOOL_INVOCATION` for IAC-001 |
| `AUDIT_STATE` | whether a gating step already runs `TOOL_INVOCATION` with no `--control` |
| `LEGACY_STATE` | an existing `terraform validate`, `tfsec` or `terrascan` step the register does not name |

Find `GATING_JOB`, the job CI-001's `required_checks:` names, as
`${CLAUDE_PLUGIN_ROOT}/reference/gating-job.md` says. `AUDIT_STATE` reads it.

**If `TF_FILES` is empty**, stop and say so. The predicate is not satisfied,
IAC-001 skips, and deploying a gate for infrastructure the repository does not
have is a hook that can only ever be noise.

### 3. Report the plan before writing

Show a table of what will be written, to which file, and what already exists
there. If any artefact exists and this skill did not write it — no `ee-control:`
stamp naming `gate-iac` — ask via **AskUserQuestion** whether to take it over.
Options: Adopt and stamp / Leave and abort. *Answerable from the plan: `takeover`, one per file.*

**Report `ANALYSER_STATE` and `PINNED_STATE` here, before writing anything.**
This is the state most likely to make the deployment report something other than
a pass, and saying it up front is cheaper than explaining it afterwards.

---

## Before you write a pre-commit hook, make sure something runs it

**Read `${CLAUDE_PLUGIN_ROOT}/reference/pre-commit-runner.md` and do what it
says, before your first write into `.pre-commit-config.yaml`.** A hook in that
file is a statement of intent; the runner and the installed git hook are whether
anything happens, and this gate is one of five writing into it. The steps are
held there rather than here because five copies of a rule is the drift this
standard exists to prevent — see ADR 0036. If `${CLAUDE_PLUGIN_ROOT}` is unset,
the skill was reached as a project skill rather than through the plugin, and the
file is at `plugins/control-register/reference/` in the standard's repository.

## Say what each write is for, before you make it

**Read `${CLAUDE_PLUGIN_ROOT}/reference/write-narration.md` and use the shape it
gives, before your first write.** One line before every file write, and no write
without one: the person approving it sees a diff and nothing else, and this
skill deploys first and verifies last, so nothing has failed or passed yet. The
shape is held there rather than here because seven copies of a rule is the drift
this standard exists to prevent — see ADR 0036. If `${CLAUDE_PLUGIN_ROOT}` is
unset, the skill was reached as a project skill rather than through the plugin,
and the file is at `plugins/control-register/reference/` in the standard's
repository.

## Step 1 — Make sure the analysers are pinned, or say they are not

IAC-001's blocks name two analysers and the register may pin neither. An absent
analyser is `UNCLASSIFIED — cannot verify`, not a pass
(ADR 0016),
and that is the honest verdict for a control whose tool is not installed.

- **`PINNED_STATE` shows a `tools:` entry for each analyser:** install each at
  the version the register names, verifying the checksum before running
  anything from it, and add the install's file to that tool's `pinned_at` if it
  is not already listed.
- **`PINNED_STATE` shows no entry:** **do not install anything.** Say plainly
  that the register mandates an analyser it does not pin, that the control will
  report `UNCLASSIFIED` until it does, and what closes it — a `tools.checkov`
  and `tools.tflint` entry in *this repository's* register, naming the loci it
  installs them at (`docs/08-adopting.md` § 3.5).

Installing an unpinned tool is the tempting move and the wrong one: it makes the
report green while leaving the version unrecorded, which is precisely the
condition `tool_versions_match_register` exists to fail.

---

## Step 2 — Wire both loci

IAC-001 declares `locus: [pre-commit, ci]`, and until register contract 16
neither was verified. The blocks that were there run the analysers over the
files, which is a different claim from *something enforces this before a commit
lands and before a merge does*.

**One hook for two analysers.** The hook runs the control and the control runs
both, so there is no second wiring for either and the two can never disagree
about what "analysed" means.

**The pre-commit locus.** Read
`${CLAUDE_SKILL_DIR}/templates/precommit-hook.yaml` and substitute `<<TOOL>>`,
`<<TOOL_INVOCATION>>`, `<<SKILL_VERSION>>`, `<<GATE_CONTRACT>>`, `<<REGISTER_VERSION>>` and
`<<REGISTER_CONTRACT>>`.

Write every YAML template as `${CLAUDE_PLUGIN_ROOT}/reference/template-layout.md`
says: the payload below its `# ---` marker, indented to the list it joins.

- **`PRECOMMIT_STATE` is `ABSENT`:** create `.pre-commit-config.yaml` with a
  single `repos: - repo: local` entry holding the block.
- **`PRECOMMIT_STATE` is `EXISTS`, `HOOK_STATE` is `ABSENT`:** append the block
  to the existing `repo: local` hooks list, preserving every other hook.
- **`HOOK_STATE` is wired:** replace only this hook's own lines and its stamp.

**The ci locus.** If `AUDIT_STATE` shows a gating step already running the
checker with no `--control`, that step audits every applicable control and
reaches this one. Write no second step; stamp the one that is there and **say
that you did not add one**. Otherwise read
`${CLAUDE_SKILL_DIR}/templates/ci-steps.yaml`, substitute the same values, and
add its step to `GATING_JOB` as `${CLAUDE_PLUGIN_ROOT}/reference/gating-job.md`
says, creating its workflow if it does not exist — never to another job.

**Nothing this gate writes may carry a suppression.** No `continue-on-error`,
and no idiom from `SUPPRESSION` after the invocation. IAC-001 is
`narrowing-only` with `baseline: null`: a step that reports findings without
blocking is a gate that is not a gate, and there is no tolerated list to record
its findings in.

**Running the checker is not the same as auditing with it.** A hook or step
invoking `register-check schema`, `meta`, `assert` or `explain` reaches no
control at all, and the verify step below will not credit it.

---

## Step 3 — Migrate what this replaces

- **`LEGACY_STATE` shows a `terraform validate` step:** leave it. It checks
  syntax and provider schema, which neither analyser does; it is not a
  predecessor, it is a different check.
- **`LEGACY_STATE` shows `tfsec` or `terrascan`:** these overlap with `checkov`
  and the register does not name them. Show what each is configured to do, and
  ask via **AskUserQuestion** whether to remove it. *Answerable from the plan: `removal`, one per analyser's configuration.* Options: Remove / Keep. A
  second analyser is not a violation — but two analysers with two suppression
  files is two places a finding can be hidden, and only one of them is a place
  this standard checks (ADR 0019).
- **An analyser suppression file** — `.checkov.yaml` skips, `.tflint.hcl`
  disabled rules — is judged by what it hides. An entry that suppresses a
  finding in a file **git tracks** weakens a `narrowing-only` control with
  `baseline: null`; one naming nothing tracked scopes the tool. List what is
  going, what is staying, and why each.

---

## Step 4 — Verify, through the checker and not otherwise

Stage what you wrote first: read `${CLAUDE_PLUGIN_ROOT}/reference/stage-what-you-wrote.md`
(`plugins/control-register/reference/` in the standard's repository when that is unset) and do what it says, including the one `Staged for the verify:` line it tells you to print.

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" run --control IAC-001
```

This is the only verification step. It runs the control's own verify blocks
through the same code path that audits the repository, so this gate cannot pass
itself where the auditor would fail it. **Do not** re-implement any of these
checks here, and do not read the files back yourself to decide whether the
deployment worked — a second opinion computed a second way is exactly the
disagreement that surfaces at the worst moment.

Report the verdict as given:

| Exit | Meaning | What to say |
| --- | --- | --- |
| `0` | Verified and clean | Deployment succeeded |
| `1` | A verified violation | Either the wiring is wrong or the Terraform has findings — show the failing block verbatim |
| `2` | Usage error, or the target is not a repository | Fix the invocation; nothing was verified |
| `3` | No violation, but something could not be verified | Say which block was skipped and why |

**Exit `1` here has two very different causes and they must not be conflated.**
A failing `gate_wired_at_declared_loci` or `provenance_stamp_present` block is a
failed deployment. A failing `checkov` or `tflint` block is a **successful**
deployment finding real problems in the repository's infrastructure — the gate
working on its first run. Say which, quote the block, and do not describe the
second as a deployment failure.

**`UNCLASSIFIED` is not a pass.** An absent analyser means the control could not
be verified; report it as unverified and repeat what closes it.

---

## Output

**Deployed:**

```text
gate-iac deployed IAC-001 in <repo>.
  pre-commit  .pre-commit-config.yaml — hook '<tool>-iac' (stamped)
  ci          reached by the existing full audit — no step added
  analysers   <checkov, tflint> — <pinned and installed | not pinned: <what closes it>>
Verified: <INVOCATION> run --control IAC-001 → exit 0
```

**Findings rather than a failure:**

```text
gate-iac deployed IAC-001, and the gate is doing its job on the first run.
<the failing analyser block, verbatim>
The wiring verified; these are findings in the repository's Terraform.
```

**Failed verification:**

```text
gate-iac wrote its artefacts, and register-check does not accept them.
<the failing block, verbatim>
This is a failed deployment, not a partial one. Nothing has been committed.
```

**Deployed in part** — verify exited `3`, or a locus was reported as not deployed:

```text
gate-iac wrote its artefacts, and not everything is verified.
  not verified  <control> — <block>: <why, and what closes it>
  not deployed  <control> <locus> — <why, and what closes it>
This is not a clean pass. Nothing has been committed.
```

**Aborted:**

```text
gate-iac stopped at <phase>: <reason>. Nothing was written.
```

## Error handling

| Condition | Action |
| ----------- | -------- |
| No register found or it fails to load | Stop. Emit **Aborted**; there is nothing to derive the analysers from |
| No `*.tf` in the repository | Stop. The predicate is not satisfied and a gate for absent infrastructure can only be noise |
| `tools.<TOOL>` has no `invocation` | Stop. The pre-commit gate would resolve from `PATH`, and what answered would be auditing the repository |
| The register names an analyser it does not pin | Do **not** install it. Report `UNCLASSIFIED` as the expected verdict and say what closes it |
| Checksum mismatch on a pinned analyser | Stop. Do not run the binary or write any artefact |
| Verify exits `1` on an analyser block | Report a **successful** deployment with findings, not a failed one |
| Verify exits `1` on a wiring or stamp block | Report a failed deployment. Do not retry with a narrower check |

## Idempotency

Re-running is safe. Pre-flight reads what is already wired, Step 1 installs only
what the register pins, and Step 2 replaces only this gate's own hook and stamp.
A re-run after a register bump rewrites the stamp with the new contract, which
is what makes a stale deployment visible rather than permanent.

This skill never commits. Deployment produces a reviewable change and a human
decides whether it lands (`docs/00-concepts.md` § Notify, never redeploy).

## Standards

- Human-readable overview, and why one hook runs two analysers:
  `${CLAUDE_SKILL_DIR}/README.md`
- The artefacts it writes:
  `${CLAUDE_SKILL_DIR}/templates/precommit-hook.yaml` and
  `${CLAUDE_SKILL_DIR}/templates/ci-steps.yaml`

## Calibration

- **Strong:** `${CLAUDE_SKILL_DIR}/examples.md` §Strong — a deployment where
  every value came from the register, every declared locus is wired and stamped,
  and the checker's verdict is reported as given.
- **Weak:** `${CLAUDE_SKILL_DIR}/examples.md` §Weak — a run whose output
  claims more than the artefacts deliver.

## Co-update partners

Canonical source for the shared standards below:
`${CLAUDE_PLUGIN_ROOT}/reference/`. Registered in
`docs/02-skill-family.md`.

- **Answered from the plan** (`reference/pre-answered.md`) — shared with every gate and with register-adopt (ADR 0062). What `--plan` reports and how `--answers` matches are stated there once; change them there, never here.
- **Running the checker** (`reference/run-the-checker.md`) — shared with every skill that runs `register-check`. Change it there, never here.
- **Staging before verify** (`reference/stage-what-you-wrote.md`) — shared with every gate. Change it there, never here.
- **Write narration shape** (`reference/write-narration.md`) — its map row lists who shares it. Change it there, never here (ADR 0036).
- **Pre-commit runner precondition** (`reference/pre-commit-runner.md`) —
  shared with every gate skill that writes a pre-commit hook: `gate-build`,
  `gate-iac`, `gate-quality`, `gate-secrets` and `gate-supply-chain`.
- **Template layout** (`reference/template-layout.md`) — shared with every
  skill that writes a YAML template: all the gates but `gate-repo`, and `register-install`.
- **Gating job** (`reference/gating-job.md`) — shared with every skill that writes a CI step: all the gates but `gate-repo`, and `register-install`. Which job and file they write into is stated there once; change it there, never here.
- **Provenance stamp and verify contract** — every skill here stamps what it
  writes and verifies through `register-check`. The stamp fields and the
  checker's exit codes are the register's contract, not any one skill's;
  co-update all nine when the contract version changes. Canonical source: each
  gate's `contractVersion` in its own `skills/<gate>/deploys.json` (ADR 0058),
  and the stamp grammar and exit codes in `register-check`, in the `ee-standard`
  repository (ADR 0016) — never a skill's restatement of either.
