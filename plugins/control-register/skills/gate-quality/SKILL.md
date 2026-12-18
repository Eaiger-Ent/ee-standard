---
name: gate-quality
description: >
  Deploy LNT-001, TYP-001 and TST-001: wire the register's linter, type checker
  and test command at every locus they declare, stamp what it writes, verify
  through register-check. Triggers: 'deploy gate-quality', '/gate-quality'.
argument-hint: "[--repo <path>] [--register <path>] [--plan] [--answers <path>]"
allowed-tools: Read, Write, Edit, Bash, AskUserQuestion
---

# /gate-quality — deploy the code-quality gates

You are running the **gate-quality** skill. It deploys LNT-001 (*lint and format
violations block the merge*), TYP-001 (*static type checking runs in strict mode
and blocks*) and TST-001 (*a failing test fails the build*) in a target
repository, then verifies its own work with the same checker that audits it.

Three controls, one skill, because they share two files. A pre-commit config and
a gating workflow would otherwise be edited by three skills in turn, each
rewriting what the last wrote. Gates are grouped by the artefact they write, not
one per control.

**Two rules govern everything below.**

**The register decides, this skill writes.** Which linter, which type checker,
where each keeps its configuration, which key turns strictness on, which editor
extension serves it, how every locus invokes it and which test-command spellings
are acceptable all come from `controls.yaml`. Nothing here hard-codes a tool, a
version or an invocation. If a value you need is not in the register, stop and
say so — inventing one puts a second copy of a rule in a skill, which is the
drift this standard exists to prevent.

**Enforcement is never Claude.** What ships is a set of pinned binaries invoked
by pre-commit hooks and CI steps. This skill installs and wires them, and then
has no further part in enforcement.

**Do not use when:**

- The repository has no `controls.yaml` and you have no register path to point
  at. Deploy the register first; there is nothing to derive the pins from.
- The repository is in no stack the register's `stacks:` section defines. There
  is no linter to wire, and LNT-001 and TYP-001 skip on their predicate.
  TST-001 still applies — say so, and deploy that alone.
- You want every gate, not these three. Use `register-adopt`, which plans across
  the whole register and dispatches here.

## Inputs

| Input | Required | Default | Description |
| ------- | ---------- | --------- | ------------- |
| `--repo <path>` | No | current directory | The repository to deploy into |
| `--register <path>` | No | `<repo>/controls.yaml` | The register to read pins from |
| `--plan`, `--answers <path>` | No | off | ADR 0062, read `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`. `--plan`: run to the end of § 3, *Report the plan before writing*, and Step 1's choice of test command, print the `QUESTIONS` block, write nothing, stop. `--answers`: a question the file names is not asked again; any other is |

`--repo` and `--register` mirror `register-check`'s own, so a deployment and its audit can never be pointed at different things.

## Success criteria

1. Every value written came from the register; none was chosen here.
2. Every locus each control declares is wired — editor, pre-commit and ci for
   LNT-001; pre-commit and ci for TYP-001; ci for TST-001.
3. Every tool wired is pinned in a lockfile the repository tracks. An
   invocation that reaches whatever is on `PATH` is not the pin it names
   (ADR 0020, case C).
4. Each artefact written carries a provenance stamp naming the control whose
   locus it is, this skill and version, and the register's version and contract.
5. `register-check run --control LNT-001 --control TYP-001 --control TST-001`
   was run afterwards, its output shown, and its verdict reported as given —
   including a failure.
6. Nothing was written outside the target repository.

---

## Pre-flight — read the register, then read the repository

Nothing is written in this phase. Any file this skill writes that is found
zero-byte or truncated — from an interrupted prior run — is treated as absent.

### 1. Resolve and read the register

```bash
register-check --repo "$REPO" --register "$REGISTER" explain LNT-001
```

If this fails, stop and show the error. A register that does not load cannot be
the authority for anything, and every step below reads it.

Then read `stacks:` directly. For **each stack whose predicate the repository
satisfies** — the predicate is in `predicates:`, evaluated against files and
never self-declared — store:

| State var | From |
| --- | --- |
| `STACK` | the stack's key |
| `SOURCE_PATTERN` | `stacks.<STACK>.source_globs`, as one anchored regex |
| `LINT_TOOL` | `stacks.<STACK>.gates.lint.tool` |
| `LINT_INVOCATION` | `…gates.lint.invocation` |
| `LINT_HOOK_ID` | `…gates.lint.pre_commit` |
| `EDITOR_EXTENSION` | `…gates.lint.editor_extension` |
| `EDITOR_LANGUAGE` | `…gates.lint.editor_binding.language` — absent means this gate binds no file type |
| `EDITOR_BINDING_SETTING` | `…gates.lint.editor_binding.setting` |
| `LINT_CONFIG` | `…gates.lint.config` — the ordered list of places it may live |
| `TYPECHECK_TOOL` | `…gates.typecheck.tool` |
| `TYPECHECK_INVOCATION` | `…gates.typecheck.invocation` |
| `TYPECHECK_HOOK_ID` | `…gates.typecheck.pre_commit` |
| `STRICT_KEY` | `…gates.typecheck.strict_key` |
| `COVERAGE_KEY` | `…gates.typecheck.coverage_key` |
| `TYPECHECK_CONFIG` | `…gates.typecheck.config` |
| `LINT_PACKAGE` | `…gates.lint.package`, falling back to `…gates.lint.tool` |
| `TYPECHECK_PACKAGE` | `…gates.typecheck.package`, falling back to `…gates.typecheck.tool` |
| `STACK_ECOSYSTEM` | `stacks.<STACK>.ecosystem` — whose lockfile pins those two |
| `ADD_DEPENDENCY` | `ecosystems.<STACK_ECOSYSTEM>.add_dev_dependency` — command per lockfile |

And once, not per stack:

| State var | From |
| --- | --- |
| `TEST_COMMANDS` | `ecosystems.<eco>.test_commands`, for each ecosystem whose manifest the repository has |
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

**`SOURCE_PATTERN` is derived, not chosen.** `source_globs` is the set of
tracked files the stack's gates are claimed to cover; turn those globs into one
regex for the hooks' `files:` key. Picking a pre-commit `types:` tag instead
would be a second statement of that set, free to name fewer files than the
control claims.

**If an `invocation` is a bare tool name** — no path into the lockfile's
artefact, no package-manager runner in front of it — stop and say so before
writing anything. That string is what every locus will run, and a bare name
resolves from `PATH`: the gate would deploy a locus verified against whatever
global happens to be installed rather than against the version the lockfile
pins. This is the failure ADR 0020 measured for DOC-001. Offer via
**AskUserQuestion** to fix the register first. Options: Fix the register / Abort.

### 2. Read the repository's current state

| State var | Command |
| --- | --- |
| `CONFIG_STATE` | for each config location in order, whether the file exists and holds the named section |
| `STRICT_STATE` | whether `STRICT_KEY` is true in whichever location configures the type checker |
| `COVERAGE_STATE` | the value at `COVERAGE_KEY`, and which tracked files matching `SOURCE_PATTERN` it leaves out |
| `EDITOR_STATE` | `EDITOR_EXTENSION` present in `.devcontainer/devcontainer.json` or `.vscode/extensions.json` |
| `BINDING_STATE` | what holds `"[EDITOR_LANGUAGE]".EDITOR_BINDING_SETTING` in `.vscode/settings.json`, and whether `.devcontainer/devcontainer.json` sets it too |
| `PRECOMMIT_STATE` | `test -f .pre-commit-config.yaml && echo EXISTS \|\| echo ABSENT` |
| `HOOK_STATE` | whether a hook's `id` or `entry` mentions `LINT_HOOK_ID`, and the same for `TYPECHECK_HOOK_ID`, and whether a hook staged `pre-push` runs one of `TEST_COMMANDS` |
| `WORKFLOWS` | `ls .github/workflows/ 2>/dev/null \|\| echo NONE` |
| `TEST_STATE` | whether a gating step already invokes one of `TEST_COMMANDS` |
| `PIN_STATE` | which of `LINT_PACKAGE` and `TYPECHECK_PACKAGE` a tracked `STACK_ECOSYSTEM` lockfile pins, and which lockfile it is |
| `LEGACY_STATE` | configuration for a superseded linter or formatter the register does not name |

Find `GATING_JOB`, the job CI-001's `required_checks:` names, as
`${CLAUDE_PLUGIN_ROOT}/reference/gating-job.md` says, and whether it installs
dependencies from the lockfile — the three CI steps go after that install, or
they run against nothing.

### 3. Report the plan before writing

Show a table of what will be written, to which file, for which control, and what
already exists there. If any artefact exists and this skill did not write it —
no `ee-control:` stamp naming `gate-quality` — ask via **AskUserQuestion**
whether to take it over. Options: Adopt and stamp / Leave and abort. *Answerable from the plan: `takeover`, one per file.*

Adopting is the honest option, not the polite one: hand-wired quality gates are
the normal starting state of a repository that has any at all. Say so in the
stamp's surrounding comment, so the stamp records what happened rather than
claiming a deployment that never took place.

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
unset, the skill was reached as a project skill, not through the plugin, and
the file is at `plugins/control-register/reference/` in the standard's repo.

## Step 1 — Confirm the test invocation

TST-001 is the one control here whose command the register does not settle. It
records the spellings it accepts for each ecosystem — `TEST_COMMANDS` — and a
repository picks one. Which member is a repository's own fact, so ask rather
than choose.

**If `TEST_STATE` shows a gating step already invoking one of them:** that is
the answer. Do not ask, and do not rewrite the step.

**Otherwise:** ask via **AskUserQuestion**, offering the register's spellings for
each ecosystem the repository is in. Two things must be true of the answer, and
say both when you ask:

- It matches one of `TEST_COMMANDS` as an invocation — the checker matches the
  same way, and a command outside that set is a step it will not credit.
- It reaches the artefact the lockfile pins, the way `LINT_INVOCATION` does. A
  bare test runner resolves from `PATH` (ADR 0020).

Store the answer as `TEST_COMMAND`. *Answerable from the plan: `choice`, subject `test command`.*

---

## Step 2 — Pin the tools, then make the configuration say what the controls claim

The tools are installed by the repository's package manager from its lockfile,
so there is no binary to fetch here and no version for this skill to hold. There
are two things to do: make sure the lockfile actually pins them, and make the
configuration say what the controls claim.

**The pin.** `LINT_INVOCATION` reaches the artefact the lockfile pins — and
reaches whatever is on `PATH` instead if the tool is not in the project at all
(ADR 0020, case C). An invocation cannot assert the existence of the thing it
invokes, so from register contract 13 `LNT-001` and `TYP-001` each verify the
pin as well as the wiring, and a gate that wired a tool it never added would
deploy a control it cannot satisfy.

For each of `LINT_PACKAGE` and `TYPECHECK_PACKAGE` that `PIN_STATE` shows
unpinned, run the `ADD_DEPENDENCY` command for the lockfile the repository has,
substituting the package name for `{package}`:

```bash
# The command comes from the register, keyed by the lockfile that is present.
# Do not spell one here — `uv add` and `poetry add` are both python, and which
# one is right is a fact about the repository.
$(printf '%s' "$ADD_DEPENDENCY_FOR_THIS_LOCKFILE")
```

Two states are not this skill's to resolve. If the repository has **no** tracked
lockfile for `STACK_ECOSYSTEM`, stop: SUP-001 owns that, `gate-supply-chain`
deploys it, and adding a dependency to a project with no lockfile creates one
whose contents nobody reviewed. If it has more than one, ask via
**AskUserQuestion** which package manager governs — two lockfiles is a fact
about the repository, not a thing to guess. *Answerable from the plan: `choice`, subject `package manager`.*

Report every dependency added, by name. A tool the repository did not previously
depend on is a change to what it builds, not a change to how it is checked.

**The linter's configuration.** If no location in `LINT_CONFIG` holds a
configuration, create the first one listed with an empty section for the tool.
An empty section is a real configuration: the tool's defaults, stated in a place
a reviewer can find and a later commit can tighten.

Write the section with its stamp and **no comment describing its contents**. Do
not carry the sentence above into the file: *this section is empty* is true the
day it is written and false the day a later commit tightens it — which is what
it is for, and `craft-install` does exactly that into this table. No check reads
a comment, so one that describes the configuration is a second copy of it that
nothing keeps in step.

**Strictness.** If `STRICT_STATE` is not true, set `STRICT_KEY` to true in
whichever location configures the type checker. If the repository has existing
type errors this will surface them; report the count and stop rather than
weakening the setting. TYP-001 carries `baseline: null` — there is no tolerated
list to add them to, and adding one is a register change, not a config change.

**Coverage.** If `COVERAGE_KEY` names an allow-list that leaves tracked files
matching `SOURCE_PATTERN` outside it, list every one of them and extend the list
to cover them. An allow-list makes an exclusion into an *absence*: a tracked
module nothing imports is silently unchecked while the control claims all
first-party source (ADR 0019, § H). Do not extend it silently — the files being
added to coverage are the files nobody was checking.

---

## Step 3 — Wire the editor locus

LNT-001 is the only one of the three that declares an `editor` locus, so this
step writes one stamp and it names LNT-001.

Read `${CLAUDE_SKILL_DIR}/templates/editor-extensions.json` and substitute
`<<EDITOR_EXTENSION>>`, `<<STACK>>`, `<<SKILL_VERSION>>`,
`<<GATE_CONTRACT>>`, `<<REGISTER_VERSION>>` and `<<REGISTER_CONTRACT>>`.

- **The repository has a devcontainer:** merge the extension into
  `customizations.vscode.extensions`, preserving every other entry.
- **It does not:** write the extension into `.vscode/extensions.json` as a
  `recommendations` entry instead. Do not create a devcontainer for this —
  demanding one would invent a dependency of LNT-001 on DEV-001's artefact, and
  a repository whose editor locus is `.vscode/` satisfies the control (§ D).

### Step 3b — Bind the file type, where the register says one

**Read `${CLAUDE_SKILL_DIR}/editor-binding-rules.md` and apply it.** It holds the
skip condition, the template substitution, both `BINDING_STATE` cases and the
rule that the binding never goes into `devcontainer.json` — held there rather
than here because it is a stable rule set, not a step this file re-decides.

---

## Step 4 — Wire the local loci

Read `${CLAUDE_SKILL_DIR}/templates/precommit-hooks.yaml` and substitute the
stack's values. One pair of hooks per applicable stack, plus the test hook once
if TST-001 declares a `pre-push` locus — the template carries its `stages:` key
and dropping that would run the suite on every commit instead.

Write every YAML template as `${CLAUDE_PLUGIN_ROOT}/reference/template-layout.md`
says: the payload below its `# ---` marker, indented to the list it joins.

- **`PRECOMMIT_STATE` is `ABSENT`:** create `.pre-commit-config.yaml` with a
  single `repos: - repo: local` entry holding the blocks.
- **`PRECOMMIT_STATE` is `EXISTS`, `HOOK_STATE` is `ABSENT`:** append the blocks
  to the existing `repo: local` hooks list, preserving every other hook. Do not
  reformat the file — other controls' hooks live there, and a wholesale rewrite
  makes this gate's change unreviewable.
- **A hook is already wired:** replace only that hook's own lines and its stamp,
  and record in the stamp comment that an existing hook was adopted.

The stamps go at the hooks, never at the top of the file.

---

## Step 5 — Wire the ci locus

Read `${CLAUDE_SKILL_DIR}/templates/ci-steps.yaml` and substitute the same
values plus `<<TEST_COMMAND>>`.

**Write the steps into `GATING_JOB`, as
`${CLAUDE_PLUGIN_ROOT}/reference/gating-job.md` says**, creating its workflow if
it does not exist, and into no other job.

- **It has a frozen-install step:** add the three steps after the install. They
  run the tools the lockfile just placed, and a lint step before the install
  lints against nothing.
- **It has none:** say plainly that the repository's CI does not install from
  its lockfile, which is SUP-001's property rather than this gate's, and that
  the steps below will not run until `/gate-supply-chain` writes it. Add the
  steps; report the control as **not deployed** at the ci locus.

Nothing written here may carry `continue-on-error`, and no `run:` may contain an
idiom from `SUPPRESSION`. LNT-001 and TST-001 both verify through
`no-failure-suppression`, and a suppressed step is a gate that reports rather
than blocks.

---

## Step 6 — Migrate what this replaces

- **`LEGACY_STATE` names a superseded linter or formatter:** the register
  mandates one linter per stack, and a second one configured alongside it is a
  second rule set — two tools disagreeing about the same file, with no recorded
  decision about which wins. Show what is configured, and offer via
  **AskUserQuestion** to remove its configuration and its hooks. Options:
  Remove / Keep. Keeping is a variance, so say what it is a variance from. *Answerable from the plan: `removal`, one per configuration file.*
- **A per-file opt-out exists in the type checker's configuration** — a blanket
  override that ignores errors for every module, or a suppression comment
  regime — read every one. TYP-001's `enforces` says *no per-file opt-out beyond
  the recorded baseline*, and its baseline is `null`. An override that switches
  strictness off in a second place is strict mode not being on.

Do not delete anything silently in either direction. List what is going, what is
staying, and why each.

---

## Step 7 — Verify, through the checker and not otherwise

Stage what you wrote first: `${CLAUDE_PLUGIN_ROOT}/reference/stage-what-you-wrote.md`.

```bash
register-check --repo "$REPO" --register "$REGISTER" \
  run --control LNT-001 --control TYP-001 --control TST-001
```

This is the only verification step. It runs each control's own verify blocks
through the same code path that audits the repository, so this gate cannot pass
itself where the auditor would fail it. **Do not** re-implement any of these
checks here, and do not read the files back yourself to decide whether the
deployment worked — a second opinion computed a second way is exactly the
disagreement that surfaces at the worst moment.

Report the verdict as given:

| Exit | Meaning | What to say |
| --- | --- | --- |
| `0` | Every selected control verified and clean | Deployment succeeded |
| `1` | A verified violation | Deployment **failed** — show the failing block verbatim |
| `2` | Usage error, or the target is not a repository | Fix the invocation; nothing was verified |
| `3` | No violation, but something could not be verified | Say which block was skipped and why, and do not round it up |

Exit `0` is the expected result here: all three controls verify from files, and
none of them declares a `remote` locus. If the run reports `3`, something
declared itself partial or could not be classified — name it rather than
treating it as a pass.

---

## Output

**Deployed:**

```text
gate-quality deployed LNT-001, TYP-001 and TST-001 in <repo>.
  editor      <file> — <extension> (stamped, LNT-001)
  pre-commit  .pre-commit-config.yaml — hooks '<lint>', '<typecheck>' (stamped)
  pre-push    .pre-commit-config.yaml — hook 'tests' (stamped, TST-001)
  ci          .github/workflows/<file> — lint, type check, tests (stamped)
Coverage: <n> tracked file(s) added to <coverage key>, previously unchecked.
Verified: register-check run --control LNT-001 --control TYP-001
          --control TST-001 → exit 0
```

**Failed verification:**

```text
gate-quality wrote its artefacts, and register-check does not accept them.
<the failing block, verbatim>
This is a failed deployment, not a partial one. Nothing has been committed.
```

**Aborted:**

```text
gate-quality stopped at <phase>: <reason>. Nothing was written.
```

## Error handling

| Condition | Action |
| ----------- | -------- |
| No register found or it fails to load | Stop. Emit **Aborted**; there is nothing to derive pins from |
| The repository is in no stack the register defines | Deploy TST-001 alone and say that LNT-001 and TYP-001 skip on their predicate |
| An `invocation` is a bare tool name | Stop. The register names a locus that resolves from `PATH` (ADR 0020) — fix it there |
| A stack's gate names no `pre_commit` or `editor_extension` its control's loci need | Stop. The register declares a locus it gives no way to wire |
| Turning strictness on surfaces existing type errors | Report the count and stop. `baseline: null` means there is nowhere to put them |
| `GATING_JOB` is in a workflow that does not run on `push` or `pull_request` | Write the editor and pre-commit artefacts, then report the ci locus as **not deployed** — a partial deployment is reported as one |
| Verify exits `1` | Report a failed deployment. Do not retry with a narrower check |

## Idempotency

Re-running is safe. Pre-flight reads what is already wired, Step 4 replaces only
this gate's own hooks and stamps, and Step 5 adds steps only where they are
missing. A re-run after a register bump rewrites the stamps with the new
contract, which is what makes a stale deployment visible rather than permanent.

This skill never commits. Deployment produces a reviewable change and a human
decides whether it lands (`docs/00-concepts.md` § Notify, never redeploy).

## Standards

- Human-readable overview, and why one skill deploys three controls:
  `${CLAUDE_SKILL_DIR}/README.md`
- The artefacts it writes:
  `${CLAUDE_SKILL_DIR}/templates/editor-extensions.json`,
  `${CLAUDE_SKILL_DIR}/templates/editor-settings.json`,
  `${CLAUDE_SKILL_DIR}/templates/precommit-hooks.yaml` and
  `${CLAUDE_SKILL_DIR}/templates/ci-steps.yaml`

## Calibration

- **Strong:** `${CLAUDE_SKILL_DIR}/examples.md` §Strong — a deployment where
  every value came from the register, every declared locus is wired and stamped,
  and the checker's verdict is reported as given.
- **Weak:** `${CLAUDE_SKILL_DIR}/examples.md` §Weak — a run whose output
  claims more than the artefacts deliver.

## Co-update partners

Canonical source for the shared standards below: `${CLAUDE_PLUGIN_ROOT}/reference/`.
Registered in `docs/02-skill-family.md`.

- **Answered from the plan** (`reference/pre-answered.md`) — shared with every gate and with register-adopt (ADR 0062). What `--plan` reports and how `--answers` matches are stated there once; change them there, never here.
- **Staging before verify** (`reference/stage-what-you-wrote.md`) — every gate.
- **Write narration shape** (`reference/write-narration.md`) — shared with every gate,
  `register-install` and `register-variance`. Change the shape there, never here;
  ADR 0036 is the reason it is one file rather than a copy per skill.
- **Pre-commit runner precondition** (`reference/pre-commit-runner.md`) — shared
  with every gate that writes a pre-commit hook: all of them but `gate-repo`.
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
