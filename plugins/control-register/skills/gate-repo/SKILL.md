---
name: gate-repo
description: >
  Deploy CI-001: record the default-branch ruleset the register requires, then
  apply it through the GitHub API after an explicit confirmation.
  Triggers: 'deploy gate-repo', 'protect the default branch', '/gate-repo'.
argument-hint: "[--repo <path>] [--register <path>] [--plan] [--answers <path>]"
allowed-tools: Read, Write, Edit, Bash, AskUserQuestion
---

# /gate-repo — deploy the default-branch protection gate

You are running the **gate-repo** skill. It deploys CI-001 (*the default branch
cannot be written to without a passing check*) in a target repository.

**This is the only gate that changes something outside the repository.** Every
other gate writes files a human reviews before they take effect. This one calls
the GitHub API, and the ruleset it creates is in force the moment the call
returns — for everyone with access, not only for whoever ran the skill. So it
confirms explicitly before acting, **regardless of any plan already approved**,
including a plan approved in `register-adopt`.

## Every call that changes platform state, and what confirms it

Three calls in this skill change platform state. **Each one asks for
itself, every time**, and an answer to one is never an answer to another: they
have different blast radii, one of them *reduces* what protects the branch, and
a mutation that inherits another's approval is one nobody agreed to.

Read `${CLAUDE_SKILL_DIR}/platform-calls.md` before Step 2. It lists each call, what
it changes and the question that confirms it, the one exception (an adoption plan
that listed that exact call), and what to do about a call it does not list.

**Two rules govern everything below.**

**The register decides, this skill writes.** Which requirements a protected
branch must carry come from CI-001's `args:` in `controls.yaml`. Nothing here
decides that a pull request is required or that force-push is forbidden. If a
value you need is not in the register, stop and say so.

**Enforcement is never Claude.** What ships is platform state: a ruleset GitHub
evaluates on every push. This skill creates it and then has no further part in
enforcement.

**Do not use when:**

- The repository has no `controls.yaml` and you have no register path to point
  at. Deploy the register first.
- You have no push access, or no token with `administration: write` on the
  repository. Say so — this is a permission a human with admin grants, not
  something to work around (`docs/08-adopting.md` § 1).
- You want every gate, not this one. Use `register-adopt`, which plans across
  the whole register and dispatches here — and which does **not** waive this
  gate's own confirmation.

## Inputs

| Input | Required | Default | Description |
| ------- | ---------- | --------- | ------------- |
| `--repo <path>` | No | current directory | The repository to deploy into |
| `--register <path>` | No | `<repo>/controls.yaml` | The register to read requirements from |
| `--plan`, `--answers <path>` | No | off | ADR 0062, read `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`. `--plan`: run to the end of § 3, *Report the plan, and what it will change for everyone*, print the `QUESTIONS` block, write nothing, stop. `--answers`: a question the file names is not asked again; any other is |

`--repo` and `--register` mirror `register-check`'s own, so a deployment and its audit can never be pointed at different things.

## Success criteria

1. Every requirement written came from the register; none was chosen here.
2. Every rule carries the `parameters` GitHub's schema requires for its type,
   and every name in `REQUIRED_CHECKS` is a job in a gating workflow that does
   not suppress its own failure.
3. The recorded ruleset carries a provenance stamp naming CI-001, this skill and
   version, and the register's version and contract.
4. The API call was made only after an explicit confirmation of its blast
   radius, and its response was shown.
5. `register-check run --control CI-001` was run afterwards, its output shown,
   and its verdict reported as given — **including a remote block that reported
   `SKIPPED (no credentials)`**, which is never reported as a pass.
6. Nothing was written outside the target repository except the ruleset itself.

---

## Pre-flight — read the register, then read the platform

Nothing is written or changed in this phase. Step 2's script makes one `POST` with no
body, to ask what the token may do: `platform-calls.md` says why it changes nothing.

### 1. Resolve and read the register

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" explain CI-001
```

`<INVOCATION>`, here and at the verify, is the register's: read `${CLAUDE_PLUGIN_ROOT}/reference/run-the-checker.md`.
If this fails, stop and show the error.

| State var | From |
| --- | --- |
| `RULESET_PATH` | CI-001's `ruleset_recorded_matches_register` block, `args.path` |
| `REQUIREMENTS` | the same block's remaining `args:` — each requirement and its value |
| `REQUIRED_CHECKS` | the same block's `args.required_checks` — the status checks a merge must wait for |
| `STRICT_CHECKS` | the same block's `args.require_branches_up_to_date` |
| `REGISTER_VERSION` | top-level `version` |
| `REGISTER_CONTRACT` | `meta.register_contract` |
| `SKILL_VERSION` | the plugin's `.claude-plugin/plugin.json`, `version` |
| `GATE_CONTRACT` | this gate's own `deploys.json`, `contractVersion` |

The last two rows are the **plugin's** numbers, not the register's: from
`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json` and from this gate's own
`${CLAUDE_SKILL_DIR}/deploys.json` (ADR 0058). `GATE_CONTRACT` is the stamp's
`gate-contract`; it moves only when this gate's output does, so a documentation
release recommends nothing (ADR 0038). If either is unset, stop and say so.

`REQUIREMENTS` and the `kind: remote` block's `args:` are the **same** values,
and that is deliberate: two blocks would be two definitions of "protected", free
to drift. Read them once.

**`REQUIRED_CHECKS` is a list of job ids, and an empty one is not a deployment.**
A `required_status_checks` rule naming no context requires no check, so a pull
request merges with CI red while the control reports satisfied. If the register
names none, stop: the register is what needs fixing, not this file. Register
contract 19 added the field for exactly this, after the rule shipped without it.

### 2. Read the platform's current state

Run `bash "${CLAUDE_SKILL_DIR}/scripts/read-platform.sh" "$OWNER" "$NAME"`. It prints
`DEFAULT_BRANCH`, `RULESETS`, `LEGACY_PROTECTION`, `PLAN_LIMIT` and `TOKEN_SCOPE` as
`KEY=VALUE` lines (its header and `tests/test-read-platform.sh`); exit `1` is an unreadable repo: stop.

| State var | From |
| --- | --- |
| `DEFAULT_BRANCH` | the repository's default branch |
| `RULESETS` | every existing ruleset, with its id, name and enforcement |
| `CONTEXTS` | the job ids of every workflow that runs on `push` or `pull_request`, and whether each carries `continue-on-error` |
| `LEGACY_PROTECTION` | a classic branch-protection rule, if one exists |
| `RECORDED` | `RULESET_PATH` in the repository, if it exists, and whether this skill wrote it. A zero-byte or truncated file — from an interrupted prior run — is treated as absent |
| `TOKEN_SCOPE` | whether the token can write rulesets: `yes`, `no (<GitHub's message>)` or `unknown (<why>)`, from a `POST` with no body, which GitHub refuses either way |
| `PLAN_LIMIT` | whether a `403` from the rulesets read is the plan refusing rulesets, not the token |

**A `403` from the rulesets read may be the plan, not the token.** The script sets
`PLAN_LIMIT` from the refusal's message as `${CLAUDE_PLUGIN_ROOT}/reference/plan-limits.md`
says, never from the status code, and prints the header that page reads to rule out scope.

**If `TOKEN_SCOPE` is `no` and `PLAN_LIMIT` is not set,** stop before
writing anything, under `--plan` too. Say which permission is missing and who
grants it. A skill that writes the record and cannot apply it leaves a repository
looking protected in a diff and unprotected in fact — the exact half-state this
gate must not create. **If it is `unknown`,** say so and go on: Step 2 will tell.

**If `PLAN_LIMIT` is set,** do not stop: write the record at Step 1, then follow
§2P. `plan-limits.md` says why the record is owed anyway.

### 3. Report the plan, and what it will change for everyone

Show a table of what will be recorded and what will be called. Then state the
blast radius plainly, in these terms:

- Which branch stops accepting direct pushes, and from whom — **everyone**,
  including administrators, unless a bypass is configured.
- Whether any open pull request will now require a check that has never run.
- What happens to `LEGACY_PROTECTION` if one exists.

---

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

## Step 1 — Record the ruleset

Read `${CLAUDE_SKILL_DIR}/templates/default-branch.json` and substitute
`<<RULESET_NAME>>`, `<<REQUIRED_CHECKS>>`, `<<REQUIRE_BRANCHES_UP_TO_DATE>>`,
`<<SKILL_VERSION>>`, `<<GATE_CONTRACT>>`, `<<REGISTER_VERSION>>` and `<<REGISTER_CONTRACT>>`. Write it
to `RULESET_PATH` and **git-add it**; a ruleset git does not carry is not one
anybody can review.

**`<<RULESET_NAME>>` is the `name` already in `RECORDED`, if it has one; otherwise
`default-branch-protection`.** Never choose one per run. Step 2 updates the platform's
ruleset of this name rather than creating one, so the name is what stops a re-run
adding a second ruleset to the same branch. When `RECORDED` is adopted from the
platform, as below, the name is the one it transcribes.

`<<REQUIRED_CHECKS>>` becomes one `{ "context": "<job id>" }` object per entry
in `REQUIRED_CHECKS`, comma-separated. Before writing them, check each against
`CONTEXTS`:

- **A name no gating job produces.** GitHub waits forever for a check nothing
  reports, so the ruleset blocks every merge rather than gating one. Stop, show
  `CONTEXTS`, and say which name has no job — the register and the workflows
  disagree, and only a human knows which of the two is right.
- **A name whose job carries `continue-on-error`.** It reports success whatever
  happens, so requiring it requires nothing. Stop and say so.

Do not quietly drop either kind. A ruleset that was accepted because it required
less is a control silently downgraded.

The file is JSONC, as `.devcontainer/devcontainer.json` is, and for the same
reason: the stamp is a `//` comment and a file that cannot carry one cannot
carry its own provenance. Step 2 strips those lines before the API call.

**If `RECORDED` shows a ruleset already on the platform that this skill did not
write**, transcribe what `GET /rulesets/<id>` returns rather than what a
deployment would have produced, and say in the stamp's comment that it was
adopted. A record that disagrees with what is enforced is worse than one that
carries more than the register asks for.

Render each entry in `REQUIREMENTS` into GitHub's own spelling. One mapping
needs stating rather than inferring: `allow_force_push: false` becomes the
`non_fast_forward` rule, because the register says what is *allowed* and GitHub
names what is *blocked*. Reading one as the other is how a control ends up
inverted.

**Every rule carries the `parameters` its type requires, and no others.**
GitHub's REST schema requires a `parameters` object on `pull_request` and
`required_status_checks`, and accepts none on `non_fast_forward` or `deletion`.
The template already has this right; the point of saying it here is that a rule
added by hand needs the same treatment. Until register contract 19 this skill
wrote bare `{ "type": ... }` objects for all four, and the apply call in Step 2
returned 422 every time — a gate that could not deploy the one control it
exists for, with nothing to show for the failure but an error nobody had seen.

Target `~DEFAULT_BRANCH`, never a branch name. A ruleset naming `main` stops
protecting the default branch the day the default moves, silently.

**`enforcement` is `active`.** GitHub also accepts `evaluate`, which reports
what would have happened and blocks nothing. That is a control declared and
unreachable, and the checker rejects it.

---

## Step 2 — Confirm, then apply

### 2P — The plan refuses rulesets: record, do not call

Only when `PLAN_LIMIT` is set, and instead of 2.0, 2a and 2b: no call is made,
so none is confirmed and no branch is locked. Follow `plan-limits.md` §What a
gate does about it and §What a gate never does, emit **Recorded, not applied
(plan limit)**, then go to Step 4. Step 3 has no ruleset to migrate onto.

### 2.0 — Land what is already written, first

```bash
git status --porcelain
git log --branches --not --remotes --oneline
```

**If either says anything, stop and say so before asking to apply.** The ruleset
requires a pull request for the default branch from the moment the call returns,
so applying it locks that branch against every change that has not landed yet —
including the ones the gates before this one just wrote, and including
`register-adopt`'s own commit, which comes two steps *after* this gate runs.

The result is a repository with a conformant working tree, a protected branch,
and no route from one to the other except a pull request nobody set up. It is
recoverable and it is nobody's idea of a good first experience of a control
standard. Phase 4 landed its work twenty-one seconds before the ruleset applied,
and only because the operator was told to.

Say which files are outstanding and let the operator commit and push them. Then
continue. Do not commit on their behalf: this gate writes one file and makes API
calls, and a gate that started committing other gates' work would be the wrong
thing to have learned from this.

**Ask via AskUserQuestion before the API call, every time.** Not "shall I
proceed with the plan" — name the change. Which of the two questions below to
ask is decided by `RULESETS`: whether the platform already carries a ruleset of
this name. Ask exactly one of them, and ask it even on a re-run that would
change nothing.

### 2a. No ruleset of this name exists — create

> This creates an active ruleset on `<owner>/<name>`. From the moment it
> returns, `<default branch>` cannot be pushed to directly by anyone, every
> merge requires a pull request with a passing check, and history cannot be
> rewritten. It affects every collaborator, not only you. Apply it?

Options: **Apply now** / **Record only, do not apply**. *Answerable from the plan: `platform`, subject `POST /repos/{owner}/{name}/rulesets`.*

**On Apply now:**

```bash
# The record is JSONC so that it can carry its own stamp; GitHub's API takes
# strict JSON, so the comment lines come out on the way. A filter on a payload,
# not a second copy of the ruleset — every value still comes from the file.
grep -v '^[[:space:]]*//' "$RULESET_PATH" |
  gh api --method POST "repos/$OWNER/$NAME/rulesets" --input -
```

### 2b. A ruleset of this name already exists — update

`PUT` it rather than creating a second. Two rulesets targeting one branch is two
places a requirement can be removed from, and only one of them is the one
anybody looks at.

**A `PUT` replaces the ruleset entire**, so anything the live one carries and
the record does not is dropped by the call — a bypass list, an extra rule, a
wider `include`. That is a different change from creating one, and it is the
direction that can *weaken* protection, so it gets its own question with its own
words. Read `GET repos/$OWNER/$NAME/rulesets/$ID` first and name the difference:

> This replaces ruleset `<id>` on `<owner>/<name>`. It requires `<what it
> requires now>`; afterwards it requires `<what the record requires>`. This call
> drops `<anything the live ruleset carries and the record does not — or
> "nothing">`. It affects every collaborator, not only you. Apply it?

Options: **Apply now** / **Record only, do not apply**. *Answerable from the plan: `platform`, subject `PUT /repos/{owner}/{name}/rulesets/{id}`; its sentence names what the call drops.*

**If the diff is empty, ask anyway**, and say the diff is empty. A call whose
effect is invisible until it is wrong is not one to make silently, and "nothing
changes" is the answer the person is entitled to hear rather than one to act on
for them.

**On Apply now:**

```bash
grep -v '^[[:space:]]*//' "$RULESET_PATH" |
  gh api --method PUT "repos/$OWNER/$NAME/rulesets/$ID" --input -
```

### Either way

Show the response. If it fails, emit **Failed** with the error verbatim, the exact
command to run again and the repository's rules page, and **do not retry with
a weaker ruleset** — a ruleset that was accepted because it required less is a
control silently downgraded, and CI-001 is `variance: forbidden` with
`baseline: null`.

**On Record only:** say plainly that the file is written, that nothing on the
platform has changed, and that CI-001 is **not** deployed. A recorded ruleset
protects nothing. Do not re-ask in the same run: an answer of *record only* is
an answer, not a step to retry until it changes.

---

## Step 3 — Migrate what this replaces

**If `LEGACY_PROTECTION` exists:** a classic branch-protection rule and a
ruleset both apply, and the *union* of their requirements is enforced — so
leaving the old one is safe but confusing, and removing it is a real reduction
in what protects the branch until the ruleset is confirmed active.

Show what the classic rule requires, show what the ruleset requires, and ask via
**AskUserQuestion** whether to remove the classic rule:

> This removes classic branch protection from `<default branch>` on
> `<owner>/<name>`. It currently requires `<what the classic rule requires>`;
> after this, only ruleset `<id>` protects the branch. Anything the classic rule
> required and the ruleset does not stops being required. Remove it?

Options: **Remove** / **Keep**. *Answerable from the plan: `platform`, subject `DELETE /repos/{owner}/{name}/branches/{branch}/protection`, used only once the ruleset reads back active.*

This is a third confirmation, not a continuation of Step 2's. Step 2 asked about
adding protection; this asks about taking some away, and an approval to apply a
ruleset is not an approval to delete what stood beside it. **Do not remove it in
the same breath as creating the ruleset**: confirm the ruleset is active first —
`GET repos/$OWNER/$NAME/rulesets/$ID` returning `"enforcement": "active"` — then
ask.

**On Remove:**

```bash
gh api --method DELETE "repos/$OWNER/$NAME/branches/$DEFAULT/protection"
```

**On Keep:** say that both apply and that the union of their requirements is
enforced, which is safe and confusing rather than wrong. Do not ask again.

---

## Step 4 — Verify, through the checker and not otherwise

Stage what you wrote first: read `${CLAUDE_PLUGIN_ROOT}/reference/stage-what-you-wrote.md`
(`plugins/control-register/reference/` in the standard's repository when that is unset) and do what it says, including the one `Staged for the verify:` line it tells you to print.

```bash
cd "$REPO" && <INVOCATION> --repo "$REPO" --register "$REGISTER" run --control CI-001
```

This is the only verification step. **Do not** call the API again and read the
ruleset back yourself to decide whether the deployment worked — a second opinion
computed a second way is exactly the disagreement that surfaces at the worst
moment.

Report the verdict as given:

| Exit | Meaning | What to say |
| --- | --- | --- |
| `0` | Verified and clean | Both halves answered: the record matches the register **and** GitHub is enforcing it |
| `1` | A verified violation | The recorded ruleset, or the enforced one, does not match the register — show the block verbatim |
| `2` | Usage error, or the target is not a repository | Fix the invocation; nothing was verified |
| `3` | No violation, but something could not be verified | The remote block could not answer — say which block was skipped and why |

**Which of `0` and `3` you get turns on credentials, and saying which one
happened matters more than which one it was.** CI-001's `remote` block reads
the ruleset GitHub is enforcing, so with a token that can read it the run
verifies both halves and exits `0`. Without one the block reports
`SKIPPED (no credentials)`, the run exits `3`, and what is verified is only that
the repository **records** the ruleset the register requires — not that GitHub
is enforcing it.

Say which. The API call's response is evidence that it was applied; it is not
evidence that it is still applied tomorrow, and it is not this checker's verdict.
Never report `3` as a clean pass, and never re-run with a flag that hides it.

**After §2P**, a token finds no enforced ruleset: say that is the plan limit,
the record is sound, and CI-001 does not hold — until ADR 0047's record makes
the block read `UNAVAILABLE (plan)`.

---

## Output

Read `${CLAUDE_SKILL_DIR}/output-templates.md` and emit the block whose trigger matches:

| State | Trigger |
| --- | --- |
| **Deployed** | Step 2 applied the ruleset and Step 4 verified it |
| **Recorded only** | **Record only, do not apply** at Step 2 |
| **Recorded, not applied (plan limit)** | §2P ran |
| **Failed** | The API call failed, or verify exited `1` |
| **Aborted** | A pre-flight stop |

## Error handling

| Condition | Action |
| ----------- | -------- |
| No register found or it fails to load | Stop. Emit **Aborted** |
| `--repo` has no GitHub remote, or more than one naming different `<owner>/<name>` | None: stop, emit **Aborted**, saying CI-001 cannot be verified here and that no token changes that. Two or more: ask which repository to protect; never pick a remote silently |
| No `administration: write` on the token | Stop **before writing the record**. Say which permission is missing and who grants it |
| A `403` that `reference/plan-limits.md` classifies as the plan | Write the record, make no call, emit **Recorded, not applied (plan limit)** (§2P) |
| The user chooses **Record only** | Write the file, report CI-001 as not deployed, and do not soften that |
| The API call fails | Show the error verbatim, then the command and the settings page. Do not retry with a weaker ruleset. Emit **Failed** |
| A ruleset of this name already exists | `PUT` it rather than creating a second |
| Verify exits `1` | The record disagrees with the register. Emit **Failed** |
| Verify exits `3` | The remote block could not answer. Report what is verified and what is not |

## Idempotency

Re-running is safe and is the intended way to reconcile drift: Step 1 rewrites
the record from the register, and Step 2 updates an existing ruleset rather than
creating a second. The confirmation is asked **every time**, including on a
re-run that would change nothing — a call whose effect is invisible until it is
wrong is not one to make silently.

This skill never commits the recorded file. Deployment produces a reviewable
change and a human decides whether it lands (`docs/00-concepts.md` § Notify,
never redeploy). The API call is the exception, and is why Step 2 exists.

## Standards

- Human-readable overview, and why a recorded ruleset is not a protected branch:
  `${CLAUDE_SKILL_DIR}/README.md`
- The artefact it writes:
  `${CLAUDE_SKILL_DIR}/templates/default-branch.json`

## Calibration

- **Strong:** `${CLAUDE_SKILL_DIR}/examples.md` §Strong — a deployment where
  every value came from the register, every declared locus is wired and stamped,
  and the checker's verdict is reported as given.
- **Weak:** `${CLAUDE_SKILL_DIR}/examples.md` §Weak — a run whose output
  claims more than the artefacts deliver.

## Co-update partners

Canonical source for the shared standards below: `${CLAUDE_PLUGIN_ROOT}/reference/`.
Registered in `docs/02-skill-family.md`, whose generated rows list each
file's readers and win when this list disagrees.

- **Answered from the plan** (`reference/pre-answered.md`) — shared with every gate and with register-adopt (ADR 0062). What `--plan` reports and how `--answers` matches are stated there once; change them there, never here.
- **Running the checker** (`reference/run-the-checker.md`) — shared with every skill that runs `register-check`. Change it there, never here.
- **Staging before verify** (`reference/stage-what-you-wrote.md`) — shared with every gate. Change it there, never here.
- **Write narration shape** (`reference/write-narration.md`) — shared with every gate,
  `register-install` and `register-variance`. Change the shape there, never here;
  ADR 0036 is the reason it is one file rather than a copy per skill.
- **Plan limits** (`reference/plan-limits.md`) — shared with `gate-secrets`.
  How a plan refusal is told from a scope refusal, and what a gate writes and
  says when the plan wins, are stated there once; change them there, never here.
- **Pre-commit runner precondition** (`reference/pre-commit-runner.md`) —
  shared with every gate skill that writes a pre-commit hook: `gate-build`,
  `gate-iac`, `gate-quality`, `gate-secrets` and `gate-supply-chain`.
- **Provenance stamp and verify contract** — every skill here stamps what it
  writes and verifies through `register-check`. The stamp fields and the
  checker's exit codes are the register's contract, not any one skill's;
  co-update all nine when the contract version changes. Canonical source: each
  gate's `contractVersion` in its own `skills/<gate>/deploys.json` (ADR 0058),
  and the stamp grammar and exit codes in `register-check`, in the `ee-standard`
  repository (ADR 0016) — never a skill's restatement of either.
