---
name: register-adopt
description: >
  Adopt the Equal Experts control standard: list every change in plain
  English, confirm once, dispatch the gates, verify through the checker, commit.
  Triggers: 'adopt the standard', 'deploy the control register', '/register-adopt'.
argument-hint: "[--repo <path>] [--register <path>] [--yes]"
disable-model-invocation: true
allowed-tools: Read, Write, Edit, Bash, AskUserQuestion, Skill
---

# /register-adopt — the front door

You are running the **register-adopt** skill. It is the only entry point a user
needs: it reads the register, works out which controls apply to this repository,
shows a plan, and dispatches the gate skills that deploy them.

**It writes no gate configuration itself.** Every artefact is written by the gate
that owns the control — that is what keeps one control's config in one place. If
you find yourself editing a `.pre-commit-config.yaml` here, a gate is missing and
that is the thing to say.

**Three rules govern everything below.**

**The register decides.** Which controls exist, which apply, and which gate
deploys each are read from `controls.yaml` and from each gate's `deploys.json`.
Nothing here holds a list of controls or a list of gates. A register that grows a
control this skill has never heard of must still be planned and dispatched.

**Predicates are evaluated, never asked.** Whether this repository is a Python
project, has Terraform, or ships a container is decided from its files. Asking
would let a user declare their way out of a control, which is the one thing
`applies_to` exists to prevent.

**Verification is the point.** Writing the config and confirming the config works
are different claims, and only the second is worth anything. Step 5 is the step
most such tools omit; a gate that deployed and does not verify is reported as a
failure of the adoption, not a success.

**Do not use when:**

- The repository has no `controls.yaml` and you have no register path to point
  at. There is nothing to derive a plan from; deploy the register first.
- You want one gate. Call it directly — `/gate-secrets`, `/gate-quality` and the
  rest each work standalone, and this skill exists to save you knowing which.
- The repository is not a git repository. Every assert reads what git tracks, so
  the plan would be computed against nothing.

## Inputs

| Input | Required | Default | Description |
| ------- | ---------- | --------- | ------------- |
| `--repo <path>` | No | current directory | The repository to adopt into |
| `--register <path>` | No | `<repo>/controls.yaml` | The register to plan from |
| `--yes` | No | off | Pre-answer the plan confirmation with **Deploy all**, and pass the same to `/register-install`. It answers nothing else — read `${CLAUDE_PLUGIN_ROOT}/reference/unattended.md` |

The first two mirror `register-check`'s own, and are passed through to every
gate, so a plan, a deployment and its audit can never be pointed at different
things.

`--yes` is passed to `/register-install` and to nothing else. **The gates never
receive it**, because none of their questions is a proceed question: they ask
before taking over a file the gate did not write, before removing something, and
— in `gate-repo` — before every call that changes platform state. What the gates
receive instead is `--plan`, then `--answers`: the questions they would ask are
shown in the plan, and the plan's one answer is passed back to them (ADR 0062,
`${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`).

## Success criteria

1. Every applicable control appears in the plan, and every one that does not
   appear is reported with the predicate it failed.
2. Nothing was written before the plan was shown and confirmed, and the plan
   listed, in plain English, every change a gate would ask about.
3. Every gate the plan names was dispatched, in dependency order.
4. `register-check` was run afterwards over the whole register, its output shown,
   and its verdict reported as given — including a failure.
5. The commit lists the control IDs deployed, and was made only after the verify
   step.

---

## Step 0 — The remote, then the checker

**First, the remote**, because installing the checker is already a write. Do §§ 1,
2 and 4 of `${CLAUDE_PLUGIN_ROOT}/reference/check-the-remote.md`: is this checkout
behind the default branch, is an `upgrade/*` pull request open, or merged
ahead of it, can this machine push, and is `origin` on GitHub at all. If the work is already
done or under way, stop and emit **Blocked** saying where.

**Then the checker**, which everything below runs. It is **this one command, once**:

```bash
cd "$REPO" && <INVOCATION> --version
```

`<INVOCATION>` is `tools.register-check.invocation`, verbatim: for Python the
command is `uv run register-check --version`. Every command below uses the same
one. Read `${CLAUDE_PLUGIN_ROOT}/reference/run-the-checker.md`.

**If it fails, for any reason, go straight to `/register-install`**, with the same
`--repo` and `--register`, and let it ask its own question. Make no other probe:
not `PATH`, `pipx` or `npx`, and not the same command again. Do not install the
checker here: the address, the tag and the spelling are that skill's (ADR 0032).
It is not a gate: it appears in no plan row and writes no stamp.

**If `/register-install` stops or fails, stop too.** Emit **Blocked**, carrying
its block word for word: the command, its output and its one next step.

---

## Step 1 — Pre-flight

Nothing is written in this phase.

### Read the register

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" schema
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" run
```

The first tells you the register loads; if it does not, stop and show the error.
**The second is the starting state**, and Step 5 compares against it.

For every control in the register, record:

| State var | From |
| --- | --- |
| `ID` | the control's id |
| `APPLIES` | whether its `applies_to` predicates hold — from the run above, where a `SKIPPED (predicate)` verdict names the one that did not |
| `GATE` | the control's `deployed_by`, or `—` where the register names none |
| `VERDICT` | its verdict in the starting run |

Then read every `${CLAUDE_PLUGIN_ROOT}/skills/*/deploys.json` — each gate in this
plugin has its own (ADR 0058). Read them all, not only those of the gates a
`deployed_by` names: a gate can verify a control nothing names it for, and the
**checked, not deployed** row below is found only from the gate's side. A
`deployed_by` with no such file is not a gate in this plugin:

| State var | From |
| --- | --- |
| `CONTROLS` | `controls` — what that gate verifies |
| `ARTIFACTS` | `artifacts` — what that gate writes |
| `CONTRACT` | `contractVersion` |

### Read what is already deployed

Ask the checker, which reads each gate's `deploys.json` and the repository's
stamps through the one parser everything else reads them through:

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" deployments
```

Record the state it gives each gate. They are not the same act:

- **NOT APPLICABLE** — no control this gate carries applies to this repository.
  Nothing is owed, and planning it as a deployment would invent work.
- **NEVER DEPLOYED** — no stamp names this gate. The ordinary case here.
- **UNRECORDED** — deployed before the stamp carried a `gate-contract`
  (ADR 0038). Whether it is current cannot be known, so it is treated as owed.
- **STALE** — the gate's stamped contract is behind the installed one, so what
  it writes has changed. *Staleness is reported and never enforced*: a re-run
  may be owed, and it is not owed by this skill's judgement.
- **CURRENT** — stamped at the installed contract. Skip it unless the operator
  asks otherwise.
- **AHEAD** — a stamp claims a contract the installed gate has not reached. A
  defect, not staleness; stop and report it rather than deploying over it.

A gate's *version* moving is not any of these. The plugin's version moves for
documentation and trigger-phrase releases, and eight skills share it, so nothing
here reads it.

### Ask the gates what they would ask

Read `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`. Then dispatch every gate the plan will select with `--plan`, plus
`--repo` and `--register`, in Step 4's order. Each one reads, writes nothing and
asks nothing, and ends with a `QUESTIONS` block. Keep every row.

A gate that cannot produce its block — it stopped on an error in its pre-flight
— is a gate that would stop at Step 4 too. Plan it as the error it reported,
not as a deployment.

### The controls that are not simply "deploy"

Four plan rows, and only the first is the ordinary case. None of the other three
is an error, and **none may be dropped from the plan** — a control absent from
the plan reads as a control that does not apply.

| Row | When | What the plan says |
| --- | --- | --- |
| **deploy** | `deployed_by` names a gate in this plugin | the gate's name |
| **dispatch elsewhere** | `deployed_by` names a skill this plugin does not contain — DOC-001 is `lint-md`'s | the skill's name, and that it is another plugin's |
| **checked, not deployed** | a gate's `deploys.json` lists the control, and the control has no `deployed_by` | the gate that verifies it, and that nothing is written for it |
| **manual** | neither | a pointer to `docs/08-adopting.md` |

**The third row is not a gap in the register.** SEC-003 — *CI carries no
platform credential the register does not name* — reads `platform_credentials:`,
a register fact rather than an artefact. There is nothing to write and so no
`deployed_by` to name; `gate-secrets` verifies it.

Which row a control belongs in is read from the register at plan time, never
remembered: controls move. Planning this one as **manual** would tell a reader
there is an act they owe, and there is not.

### A failing *dispatch elsewhere* control stops the run here

If one fails, as DOC-001 and YML-001 do on a first adoption, emit **Blocked**: the
operator runs those skills, then this one. Otherwise SUP-001 fails at Step 4's push
on `lint-md`'s untracked lockfile, and run first they give the node ecosystem to cover.

---

## Step 2 — Plan

Show one table. One row per control, in register order:

```text
Control  Applies  Now                Gate               Action
SEC-001  yes      FAIL               gate-secrets       deploy
SEC-002  yes      FAIL               gate-secrets       deploy
SEC-003  yes      PASS               gate-secrets       verify only
SUP-001  yes      FAIL               gate-supply-chain  deploy
…
IAC-001  no       SKIPPED (terraform) —                 not applicable
DOC-001  yes      FAIL               lint-md            dispatch elsewhere
```

Then, below it, four things the table cannot hold:

**What will change, in plain English.** Every row from every gate's
`QUESTIONS` block, grouped by gate in dispatch order, one numbered sentence
each — the row's `says`, then its answer. For example:

```text
What will change
gate-build
  1. Rewrites .devcontainer/Dockerfile's image line to a digest pin, and stamps it   → Adopt and stamp
gate-quality
  2. Wires `uv run pytest` as the test command, at pre-push and in CI                 → uv run pytest
gate-repo
  3. Protects main for every collaborator: PRs only, a passing check, no force-push   → Apply now
     POST /repos/acme/my-app/rulesets  (body sha256 3f9a…)
lint-md, lint-yaml
     Another plugin's skills. They ask their own questions when they run.
```

A platform row keeps its method, route and digest on screen, because that is
what its answer is matched on.

**What will be written**, by file rather than by control — the union of every
selected gate's `ARTIFACTS`. A reader wants to know which files in their
repository are about to change, and the per-control view does not answer that.

**What needs a human**, gathered from the gates rather than guessed:
Dependabot or Renovate enabled on the repository, GitHub secret-scanning push
protection, and `administration: write` for the branch ruleset. These are
platform acts (`docs/08-adopting.md` § 1), and a plan that omits them promises
an outcome it cannot reach.

**What will not be verified without a credential.** `kind: remote` blocks read
platform API state, and with no token they report `SKIPPED (no credentials)` —
which is never a pass. SEC-001's push protection, SEC-003's token and CI-001's
ruleset are then deployed and unverified, and GOV-001 can read only the
file-level half of the chain. Say which, here, before deployment, rather than
explaining an exit `3` afterwards (`docs/08-adopting.md` § 4.1).

**What cannot be verified here at all.** If `origin` is not a GitHub repository,
no token helps: list CI-001 and the others as § 4 of `check-the-remote.md` says,
and plan `gate-repo` as *cannot verify here*, not dispatched. If the token cannot
push, or cannot write rulesets, plan `gate-repo` as not dispatched and name the
permission: it runs only after a push, and it is better known now than then.

---

## Step 3 — Confirm, once

**Print the plan either way.** `--yes` removes the keystroke, not the
disclosure: a reader who passes it sees the same plan go by and can still stop
the run.

**Without `--yes`:** one **AskUserQuestion** covering the whole plan. Options:
**Deploy all** / **Change an answer** / **Choose gates** / **Cancel**.
**Deploy all** accepts every numbered change as listed.

On **Change an answer**, ask which numbers to change, then ask each of those as
the gate would have asked it, with the gate's own options. Every other number
keeps the answer listed.

**With `--yes` and a plan that lists a platform call:** ask anyway. `--yes`
never answers a change to platform state (`reference/unattended.md`). Say so in
one line, then ask the one plan question above.

**With `--yes` and no platform call in the plan:** do not ask. Proceed as though **Deploy all** had been chosen,
and say so in one line — `--yes: proceeding as Deploy all` — so the output
records that a question was answered rather than never posed. Read
`${CLAUDE_PLUGIN_ROOT}/reference/unattended.md` and follow it; it also states
which questions `--yes` may never answer, and this skill's own exclusion below
is one of them.

On **Choose gates**, ask a second, multi-select question listing the gates the
plan selected. A partial adoption is a legitimate answer — and say what it
costs: the controls left out keep failing, and `register-check` will exit
non-zero until they are deployed or the register says they do not apply.

**This confirmation covers `gate-repo` only call by call.** That gate calls the
GitHub API and its ruleset is in force the moment the call returns, for everyone
with access. It confirms once for each call that changes platform state, not
once for the gate. Since ADR 0062 that confirmation can be this plan's answer,
but only for a call the plan listed on its own row, matched on method, route and
body digest. A call the plan did not list, or whose body has changed since, is
asked by the gate. Never pass a flag that suppresses one.

**Then write the answers.** After the answer, and before Step 4, write every
accepted row to `$(git rev-parse --git-dir)/register-adopt/answers.json`, in the
shape `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md` gives. It sits inside
`.git`, so it is never tracked or committed. A file left by an earlier run is
overwritten whole, never merged: its answers were given to a different plan, and
a row carried over from it would answer a call this plan never showed. On
**Cancel**, write nothing.

---

## Step 4 — Dispatch

Invoke each selected gate in this order, and the order is not alphabetical.
`register-install` is not a gate and is not selectable — a plan that offered to
skip it would offer to compute itself without the instrument it is computed with.
It ran at Step 0, and it runs **once more**, at row 5a, because of what it could
not write then.

| # | Gate | Why here |
| --- | --- | --- |
| 1 | `gate-build` | Owns `.devcontainer/` and creates `setup.sh`, which two later gates write their own regions into |
| 2 | `gate-supply-chain` | Writes the frozen install that every other gate's CI steps run after — a lint step before it lints against nothing |
| 3 | `gate-secrets` | Writes into `setup.sh` and the gating workflow, both of which now exist |
| 4 | `gate-quality` | Same two files, plus the editor locus |
| 5 | `gate-iac` | Independent; last of the file-writing gates |
| 5a | `register-install`, again | Not a gate, and not optional. At Step 0 the job CI-001 requires did not exist, so it deferred the step that runs the whole register (ADR 0057); the gates above created it (`reference/gating-job.md`), so it writes the step now. Before `gate-repo`, so the step is in the commit that lands before the branch is protected |
| 6 | `gate-repo` | Last, because it is the only one whose effect is not a file and cannot be reviewed before it takes effect |

**`gate-repo` runs at Step 4 and the commit is at Step 6, and that order is a
trap.** Its ruleset requires a pull request for the default branch from the moment
the API call returns. What the five gates before it wrote is still uncommitted
then, so applying first locks the branch against this adoption's own commit.

So **before dispatching `gate-repo`, commit and push what the earlier gates
wrote.** Step 6's commit then has nothing left to do for those files, which is
the right shape: the branch is protected against everything *after* the
adoption, not against the adoption. Stage by name, as § 6 of
`check-the-remote.md` says. If the push is refused, do § 3 there and stop before
`gate-repo`, which would protect a branch that lacks the work.

Pass `--repo`, `--register` and `--answers <the file Step 3 wrote>` through to
each. **Do not batch them**: run one,
read its output, and stop the sequence if it reports a failed deployment. A gate
that failed and a gate that ran after it are two problems reported as one.

A question the plan listed is answered from `--answers`, and the gate prints
one `Answered in the adoption plan:` line in its place. If a gate still stops
and asks something, the plan did not list it — the repository changed since, or
the gate met an error. That is the gate doing its job. Pass it to the user. Do
not answer it from the plan, and do not re-invoke the gate with a flag that
skips the question.

---

## Step 5 — Verify

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" run
```

Over the **whole register**, not only the controls just deployed. A gate that
wired its own control and broke another's CI step is exactly what a per-gate
verify cannot see, and it is the reason this step exists at the adoption level
as well as inside each gate.

Report the verdict as given:

| Exit | Meaning | What to say |
| --- | --- | --- |
| `0` | Every applicable control verified and clean | Adoption succeeded and is fully verified |
| `1` | A verified violation | Adoption **failed** — show every failing block verbatim |
| `2` | Usage error, or the target is not a repository | Fix the invocation; nothing was verified |
| `3` | No violation, but something could not be verified | Adoption succeeded **at the local loci** — name every block that was skipped and why |

**Whether `3` is the expected result depends on the credential.** Without a
token every `kind: remote` block reports `SKIPPED (no credentials)`, and `3` is
what a fully deployed repository returns; with one they answer, and `0` is
reachable. Either way `3` is not a pass. Say which blocks were skipped, and say
that the platform acts from Step 2 are still owed.

Then show the difference from the starting run recorded in Step 1: which
controls changed verdict, and which did not. A control that was failing and still
is has not been adopted, whatever was written for it.

**Never report `3` as a clean pass, and never re-run with a flag that hides it.**

---

## Step 6 — Commit

Only after Step 5, and only if it did not exit `1` or `2` — with one exception. A
first adoption can exit `1` on remote blocks awaiting a platform act Step 2 listed
under *What needs a human*, or on CI-001 where the plan said `gate-repo` would not
be dispatched, because nothing recorded its ruleset. If those are the only
failures, commit: Output's **Adopted** block says what runs next. CI-001 is then
reported as it reads, `FAIL`, with the reason it could not be deployed.

One commit, conventional format, listing the control IDs deployed:

```text
chore(standard): adopt SEC-001, SUP-001, SUP-002, SUP-003, LNT-001, …

Deployed by register-adopt against register v<version> (contract <n>).
Verified: register-check → exit <code> (<what was skipped, or "nothing">).
Still owed, and not this commit's: <the platform acts from Step 2>.
```

Stage by name, as at Step 4, and show the diff before committing. This is the last
moment anyone sees it as one change.

Do not push, and do not open a pull request unless asked: a human decides.

---

## Output

Read `${CLAUDE_SKILL_DIR}/output-templates.md` and emit the block whose trigger matches:

| State | Trigger |
| --- | --- |
| **Adopted** | Step 5 exited `0` or `3`, or `1` only on what Step 6's exception names, and Step 6 committed |
| **Failed** | A gate, or `register-install` at row 5a, failed; or Step 5 exited `2`, or `1` on anything else |
| **Cancelled** | **Cancel** at Step 3 |
| **Blocked** | A stop before Step 2: no checker, no register, not a git repository, a failed fetch, a checkout behind its remote, an open `upgrade/*` pull request, a stamp ahead of the installed contract, or a failing *dispatch elsewhere* control |

## Error handling

| Condition | Action |
| ----------- | -------- |
| `register-check` is not installed | Dispatch `/register-install` at Step 0. Never install it here |
| `register-install` stops or fails at Step 0 | Emit **Blocked** with its block, unchanged. A plan computed without the checker is a plan nobody checked |
| The checkout is behind, or an `upgrade/*` pull request is open | Emit **Blocked**, naming the commits or the pull request. Never pull for the person |
| `origin` is not on GitHub, or there is none | Deploy the file gates and commit. Do not dispatch `gate-repo` and do not push. CI-001 is *cannot verify here* and reads `FAIL` with no recorded ruleset: Step 6's exception commits |
| The push before `gate-repo` is refused | Emit **Failed**, with the commit, GitHub's message and the one next step § 3 of `check-the-remote.md` gives for it. Do not dispatch `gate-repo` |
| No register found or it fails to load | Emit **Blocked** with the loader's error. There is nothing to plan from |
| `--register` names a file and `<repo>/controls.yaml` also exists | Plan from `--register`: the explicit path wins, and it is the one passed to every gate, so plan, deployment and audit read one register. Name the path used above the plan table |
| Not a git repository | Emit **Blocked**. Every assert reads what git tracks |
| A control's `deployed_by` names a gate this plugin does not have | Plan it as **dispatch elsewhere** or **manual**. Never drop it from the plan |
| A gate reports a failed deployment | Stop the sequence. Do not run the gates after it |
| `register-install` at row 5a stops, or cannot place the Conformance step | Stop before `gate-repo`, emit **Failed** naming `register-install`, and say the branch is not yet protected. Dispatching `gate-repo` would protect a branch whose required check carries no register verdict (ADR 0057) |
| A gate asks a question | Answer it or pass it on. Do not re-invoke with the question suppressed |
| Verify exits `1` | Report a failed adoption and **do not commit**, unless Step 6's exception holds |
| Verify exits `3` | Report success at the local loci, naming every skipped block |
| A stamp names a contract ahead of the register | A defect, not staleness. Emit **Blocked** naming the gate and both contract numbers |

## Idempotency

Re-running is safe and is how a stale deployment is refreshed: every gate reads
what is already wired and replaces only its own regions. A gate whose controls
already pass changes nothing except its stamp's contract number.

## Standards

- Human-readable overview, and why the dispatch order is what it is:
  `${CLAUDE_SKILL_DIR}/README.md`
- What an adopter must do that no skill can: `docs/08-adopting.md`

## Calibration

- **Strong:** `${CLAUDE_SKILL_DIR}/examples.md` §Strong — a deployment where
  every value came from the register, every declared locus is wired and stamped,
  and the checker's verdict is reported as given.
- **Weak:** `${CLAUDE_SKILL_DIR}/examples.md` §Weak — a run whose output
  claims more than the artefacts deliver.

## Co-update partners

Canonical source for the shared standards below:
`${CLAUDE_PLUGIN_ROOT}/reference/`. Registered in
`docs/02-skill-family.md`, whose rows list the skills that read each
file — generated from the skills, so the row is the authority when this list
and it disagree. This skill writes no gate configuration itself, so it does
not follow the write-narration shape the gates share.

- **Answered from the plan** (`reference/pre-answered.md`) — shared with every gate and with register-adopt (ADR 0062). What `--plan` reports and how `--answers` matches are stated there once; change them there, never here.
- **Running the checker** (`reference/run-the-checker.md`) — shared with every skill that runs `register-check`. Change it there, never here.
- **The remote and the token** (`reference/check-the-remote.md`) — shared with every skill whose work ends on a remote. Change it there, never here.
- **Pre-commit runner precondition** (`reference/pre-commit-runner.md`) — shared
  with every gate that writes a pre-commit hook: all of them but `gate-repo`.
- **Provenance stamp and verify contract** — every skill here stamps what it
  writes and verifies through `register-check`; co-update all nine when the
  contract version changes. Canonical source: each gate's `contractVersion` in its
  own `${CLAUDE_PLUGIN_ROOT}/skills/<gate>/deploys.json` (ADR 0058), and the stamp
  grammar and exit codes in `register-check` itself (ADR 0016).
- **Unattended `--yes`** (`reference/unattended.md`) — shared with
  `register-install`. Change it there, never here.
