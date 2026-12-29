---
name: register-install
description: >
  Install the control register's checker into a repository, pinned to the
  tagged ref the register names, so every locus that runs it has something to
  run. Triggers: 'install the checker', 'install register-check',
  '/register-install'.
argument-hint: "[--repo <path>] [--register <path>] [--yes]"
allowed-tools: Read, Write, Edit, Bash, AskUserQuestion
---

# /register-install — put the checker where the loci can reach it

You are running the **register-install** skill. It does one thing: it adds
`register-check` to this repository's dependencies, pinned to the tagged ref the
register names, and confirms the repository can run it.

**It owns one other thing, and only one: the step that runs what it installs.**
It writes no gate configuration and deploys no control. Every artefact a control
owns belongs to the gate that deploys it. This skill exists because the gates,
the pre-commit hooks and the CI job all *run* the checker and none of them
installs it — and, from ADR 0057,
because nothing else wrote the CI step that asks the checker for the **whole**
register's verdict. The gates' steps run each control's tools; without that one
step, a control whose tools pass and whose own checks fail is green in every
build. Step 5 writes it.

**It is not a gate, and the thing it installs is not a skill.** The checker is
an ordinary executable that runs in CI with no Claude present. A skill may
install a gate and cannot be one.

**No control names this.** SUP-001, SUP-002 and SUP-003 are about lockfiles,
update proposals and frozen installs; the checker being present is a
precondition of all three being *checkable*, which is a different thing. So
nothing here writes an `ee-control:` stamp — a stamp names a control, and there
is no control to name. That is the reason, and it is not the same as forgetting
(ADR 0032). It holds for the Conformance step too: GOV-001 requires the step,
and the step deploys no control.

**Do not use when:**

- The repository *is* the checker. Here `uv run register-check` resolves because
  the project being run is the project being checked, and adding a dependency on
  itself is a cycle. Step 1 detects this and stops.
- You want to upgrade an existing pin. Re-run it: Step 3 replaces the pin it
  finds. That is the same command, not a different mode.
- There is no register to read. The address is the register's, not this skill's.

## Inputs

| Input | Required | Default | Description |
| ------- | ---------- | --------- | ------------- |
| `--repo <path>` | No | current directory | The repository to install into |
| `--register <path>` | No | `<repo>/controls.yaml` | The register to read the address from |
| `--yes` | No | off | Pre-answer the install confirmation with **Install**. It answers nothing else — read `${CLAUDE_PLUGIN_ROOT}/reference/unattended.md` |

## Success criteria

1. The pin written is the register's `tools.register-check.install`, composed
   with the ecosystem's own spelling. No address, tag or grammar is written from
   this file.
2. The lockfile records it. A manifest edit no lockfile followed is a pin that
   resolves differently on the next machine.
3. `register-check --version` runs in the repository afterwards, through the
   package manager rather than off `PATH`.
4. The job CI-001's `required_checks:` names carries a step that runs the whole
   register — or, where that job does not exist yet, the report says the step
   was deferred and why.
5. Nothing was written before the plan was shown and confirmed.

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

## Step 1 — Pre-flight

Nothing is written in this phase.

### Read the address from the register

Check both paths first, and if either is missing, stop and name it — the script
below would otherwise end in a traceback rather than a reason:

```bash
test -d "$REPO" || echo "NO REPO: $REPO"
test -f "$REGISTER" || echo "NO REGISTER: $REGISTER"
```

```bash
read -r REPOSITORY REF <<<"$(uv run --no-project --with pyyaml python \
  "${CLAUDE_SKILL_DIR}/scripts/read-install-address.py" "$REGISTER")"
```

**Read through uv, not through `yq`.** This ran as `yq` until Phase 4 met a
container that had none — nothing in the devcontainer template installs one, and
nothing should: `yq` would be a tool this skill needs and no control names, so
no register pins it and nothing keeps it in step. uv is the one tool the whole
standard already depends on, `--with` fetches the parser for the length of one
command, and `--no-project` means this reads the register without touching an
environment the checker is not yet installed into.

**Do not fall back to `grep`.** The register comments these blocks, so a
line-offset extraction returns empty rather than failing — Phase 4 wrote exactly
that into the adoption guide and had to correct it. An extraction that quietly
yields nothing is worse than one that errors, which is why the check below is
for *absence* and stops.

If either is absent, **stop**. The register is older than contract 29 and does
not say where the checker comes from; say so and name the contract, rather than
guessing an address. A guessed address is the one failure mode this skill has
that nobody would notice — it would install *something*.

### Work out the ecosystem, from files

```bash
ls "$REPO"/pyproject.toml "$REPO"/package.json "$REPO"/go.mod 2>/dev/null
ls "$REPO"/uv.lock "$REPO"/poetry.lock "$REPO"/pdm.lock 2>/dev/null
```

Match what is present against `ecosystems.<name>.manifest` and
`.lockfiles` in the register. Never ask which ecosystem this is — a repository
that declares its way into one is a repository whose predicate was not
evaluated, which is the thing `applies_to` exists to prevent.

**Only an ecosystem with a `git_dependency` can hold the checker.** A manifest
of any other ecosystem is not a second place the pin could go, so it is not a
second match. `package.json` beside `pyproject.toml` is the usual case: `lint-md`
writes it for DOC-001 in every adopter, and `node` has no spelling for a
dependency on a git ref. Name it as ignored and go on. If every manifest
present is of such an ecosystem, nothing can hold the checker: stop as
*If `git_dependency` is absent* below says.

**More than one match is a stop, not a choice.** Two manifests that could each
hold the checker, or two lockfiles of one ecosystem (`uv.lock` beside
`poetry.lock`), mean the repository records its dependencies two ways. Name
every file found and stop: picking one would decide which tool the team uses,
and a pin recorded in the lockfile nobody reads is not a pin.

Then read two commands out of that ecosystem:

| State var | From |
| --- | --- |
| `GIT_DEPENDENCY` | `ecosystems.<eco>.git_dependency` |
| `ADD` | `ecosystems.<eco>.add_dev_dependency.<the lockfile present>` |

**If `git_dependency` is absent, stop and say so.** That ecosystem has no
spelling for a dependency on a git ref in this register, and inventing one is
worse than not having one: the wrong grammar fails at install time in the
adopter's repository rather than here. Today only `python` declares one, and
ADR 0032
§ The non-Python adopter is not solved says that is known and not an oversight.

### Compose the requirement

```text
GIT_DEPENDENCY with {package}=register-check, {repository}=$REPOSITORY, {ref}=$REF
```

For python that reads:

```text
register-check @ git+https://github.com/<owner>/<repo>@v<x.y.z>
```

**Do not write that string from this file.** It is shown here so a reader knows
what to expect, not so a skill can shortcut to it. Every field comes from the
register, and the ADR's whole point is that a fork, an internal mirror or a new
release changes the address without changing this skill.

### Is it already installed?

```bash
grep -n 'register-check' "$REPO"/pyproject.toml || echo ABSENT
```

Three states, and they are not the same:

- **Absent** — nothing to replace; this is an install.
- **Pinned to this ref** — no install is owed. Skip Step 3, then do Steps 4 and 5: a
  Conformance step an earlier run deferred lands here. Ask at Step 2 only if Step 5
  would write.
  Re-running must be safe, and a no-op that reports success is not the same as a
  no-op that reports having done something.
- **Pinned to another ref** — this is an *upgrade*, and the plan says which ref
  it replaces. A reader who thinks they are installing and is in fact moving a
  version has been told the wrong thing.

### The one repository this does not run in

```bash
grep -n '^name = "register-check"' "$REPO"/pyproject.toml && echo SELF
```

If this repository *is* the checker, **stop**. It cannot depend on itself, and
the loci here already reach it through the project's own environment.

---

## Step 2 — Plan, and confirm once

Show what will change, then ask.

```text
register-install will add to <repo>:

  register-check @ git+<repository>@<ref>        (dev dependency)

  written by:  <ADD, with {package} substituted>
  recorded in: <the lockfile present>
  replacing:   <the ref currently pinned, or "nothing — this is a new install">

  Conformance step → <workflow path>, job <the required check's job id>
                     (or: deferred — no job <id> yet; see Step 5)
```

**Without `--yes`:** one **AskUserQuestion**. Options: **Install** / **Cancel**.

**With `--yes`** — passed directly, or through from `/register-adopt` — do not
ask. Proceed as though **Install** had been chosen, and say so in one line:
`--yes: proceeding as Install`. Print the block above either way; the flag
removes the keystroke, not the disclosure. Read
`${CLAUDE_PLUGIN_ROOT}/reference/unattended.md` and follow it.

Say what the pin means, because it is the part a reader is entitled to weigh:
the checker will not move until this ref does, and moving it is a change to this
repository that someone reviews. A dependency that tracked a branch would change
under them between two runs of the same commit.

---

## Step 3 — Install

```bash
cd "$REPO" && <ADD, with {package} replaced by the composed requirement>
```

For a `uv.lock` repository that is `uv add --dev "register-check @ git+…@v…"`,
which writes the manifest **and** the lockfile in one call. If the ecosystem's
command writes only the manifest, run that ecosystem's lock command afterwards
and say that you did — a manifest edit no lockfile followed is a pin that
resolves differently on the next machine.

**On failure, stop and emit Failed**: the command exactly as it was run, its
output verbatim, and **one** next step. Paraphrasing the output loses the only
diagnosis available. Do not run it again, and do not try another way in. Say what
`git status --porcelain -- <manifest> <lockfile>` shows, because a package manager
can fail after writing one of them. The next step is the first row that matches:

| The output says | The one next step |
| --- | --- |
| The tag or ref does not exist | Correct `ref:` under `tools.register-check.install` in the register |
| The repository cannot be reached, or needs a credential | Run `git ls-remote <repository>` and fix what it reports: the network, or the sign-in |
| The Python floor below | The question below |
| Anything else | Fix what the last error line names. Name that line |

**One failure is the repository's, not the address's: a Python floor below the
checker's.** uv refuses when `requires-python` admits a version the checker
does not support, and says so:
`register-check==<version> only supports >=<floor>`.
Take the floor from that line, never from this file or from memory: the
checker's floor moves with its releases, and the register does not record it.
Quote the line, then ask via **AskUserQuestion**: *"The checker needs Python
`<floor>`, and this repository declares `requires-python = "<current>"`. Raise
it to `">=<floor>"`?"* Options: **Raise it and retry** / **Cancel**.

Raising a floor drops support for every Python below it. That is the
repository's decision, so it is always asked: `--yes` answers the install, not
this, because the plan never listed it. With `--yes`, stop and say why. On
**Raise it and retry**, change that one line of the manifest, say so, and run
the install again. If a `.python-version` names an interpreter below the new
floor, name it and stop rather than change it. Which interpreter the
repository runs is its own pin. A stop here emits **Failed** too: the install ran.

---

## Step 4 — Verify

```bash
cd "$REPO" && <INVOCATION> --version
```

`<INVOCATION>` is `tools.register-check.invocation` in the register, verbatim:
`uv run register-check` for uv. Never a bare `register-check`, which could answer
from some other copy (ADR 0020): read `${CLAUDE_PLUGIN_ROOT}/reference/run-the-checker.md`.

If it fails, emit **Failed** with that command and its output. The pin is written and
does not run, which is not an install. The one next step is to fix what the last
error line names. Name that line.

Then confirm the lockfile carries it:

```bash
grep -n 'register-check' "$REPO"/<lockfile> || echo "NOT LOCKED"
```

`NOT LOCKED` is a failure, not a warning. It is the state in which every locus
works on the machine that ran the install and on no other. The manifest is
already written by now, so emit **Partial**, not **Stopped**.

**Do not run the full audit here.** `register-check run` over a repository with
no gates deployed reports failures for every control, which reads as this skill
having broken something. `register-adopt` runs it at Step 1 as its starting
state, which is where that output means something.

---

## Step 5 — Write the Conformance step

Read `${CLAUDE_SKILL_DIR}/templates/conformance-step.yaml` and substitute
`<<CHECKER_INVOCATION>>` with the register's `tools.register-check.invocation`.
Nothing else in it is a value of yours to choose.

Write every YAML template as `${CLAUDE_PLUGIN_ROOT}/reference/template-layout.md`
says: the payload below its `# ---` marker, indented to the list it joins.

**Where it goes is the register's.** The job is the one CI-001's verify block
names in `required_checks:` — the check a merge waits for is the one that has to
carry the verdict, or the verdict blocks nothing. Find that job in a workflow
that runs on `push` or `pull_request`:

| What you find | What to do |
| --- | --- |
| The job exists | Add the step as its **last** step, after every gate's own. Say so in the plan |
| The job carries a step that already runs the checker with no `--control` | Write nothing. Say which step already does it — a second full run is the same verdict twice |
| The job exists, in a workflow that runs on neither | Stop this step, emit **Partial**, and report it: CI-001 rejects a required check that never runs, and changing that workflow's triggers is the team's decision |
| No such job, whatever other workflows exist | **Defer**, write nothing to CI, and say so: the gates create that job (`${CLAUDE_PLUGIN_ROOT}/reference/gating-job.md`) with its frozen install and pinned uv, and a workflow written here would be a second copy of their setup. Another job, such as `lint-md`'s, is not a home for this step. `register-adopt` re-runs this skill after the gates for exactly this case |

**Nothing written here may carry `continue-on-error`**, and the script is the
template's: it lets exit `3` through and nothing else. Do not shorten it to
`|| true` or `|| :` — those are in the register's `suppression:` list, and they
let a verified violation through as well.

**Say what the step will fail on, before the yes.** From the moment it lands,
any control reading FAIL fails the required check — including controls that
were failing unseen before. On a re-run, where the checker is already here, run
`cd "$REPO" && <INVOCATION>` first and name every FAIL in the plan, so a red build
after the merge is the expected one. On a first install nothing can run it yet:
say so.

---

## Output

**Installed:**

```text
register-install added register-check @ git+<repository>@<ref> to <repo>.
  written to:  <manifest>
  locked in:   <lockfile>
  verified:    <runner> register-check --version → <version>
  conformance: <workflow>, job <id> — the whole register, last step
               (or: deferred — no job <id> yet)
Not committed.
```

**Already present** — and Step 5 wrote nothing, because the step is there or is deferred:

```text
register-install found register-check already pinned to <ref> in <repo>.
Nothing was written. Verified: <runner> register-check --version → <version>.
```

**Conformance step written** — the pin was already there, and Step 5 wrote the step:

```text
register-install found register-check already pinned to <ref> in <repo>, and wrote the Conformance step.
  verified:    <runner> register-check --version → <version>
  conformance: <workflow>, job <id> — the whole register, last step
Not committed.
```

**Upgraded:**

```text
register-install moved register-check from <old ref> to <new ref> in <repo>.
```

**Partial** — Step 3 wrote the pin, then Step 4 found it `NOT LOCKED` or Step 5
found the required check's job in a workflow that does not gate:

```text
register-install wrote register-check @ git+<repository>@<ref> to <manifest>, then stopped.
  not done:    <locking — the lockfile does not record the pin | the Conformance step — <workflow> runs job <id> on neither push nor pull_request>
  next:        <run the ecosystem's lock command | make <workflow> run on push and pull_request, then re-run /register-install>
Not committed. Revert <manifest> to undo, or fix the above and re-run.
```

**Failed** — Step 3's command did not complete, or Step 4's `--version` failed:

```text
register-install failed in <repo>: <register-check could not be installed | register-check is installed and does not run>.
  command: <the command, exactly as run>
  exit:    <code>
  changed: <nothing | the manifest or lockfile it left modified, and the git restore that undoes it>
  output:
<the command's output, verbatim>
Next: <the one next step>, then /register-install again.
```

**Stopped** — any stop before Step 3, so nothing was written:

```text
register-install wrote nothing: <the reason, verbatim>.
```

## Error handling

| Condition | Action |
| ----------- | -------- |
| `--repo` is not a directory, or the register file does not exist | Stop before reading anything, naming the missing path |
| More than one manifest of an ecosystem with a `git_dependency`, or more than one of an ecosystem's lockfiles, is present | Stop and name every file found. Never pick one. A manifest of another ecosystem is not counted |
| The register has no `tools.register-check.install` | Stop. Name the contract the register declares and the contract this needs (29). Never guess an address |
| The ecosystem has no `git_dependency` | Stop. Say which ecosystem, and that no spelling for a git dependency exists for it in this register |
| No lockfile matches the ecosystem's list | Stop. There is nowhere to record the pin, and an unrecorded pin is not one |
| This repository *is* the checker | Stop. It cannot depend on itself |
| The package manager cannot resolve the ref | Emit **Failed**. The tag is the register's claim, and it is wrong |
| The install command fails for any other reason | Emit **Failed**: the command, its output and one next step |
| The checker's Python floor is above the repository's `requires-python` | Quote uv's line naming the floor, and ask to raise it. Never with `--yes`, and never from a floor this skill remembers |
| Installed but not in the lockfile | Emit **Partial**. A manifest-only pin resolves differently on the next machine |

## Idempotency

Re-running is safe and is how the pin is moved: the plan names the ref being
replaced, and installing the ref already present writes nothing. It is also how a
deferred Conformance step lands: a re-run after the gates finds the required
job, writes the step, and writes nothing on the run after that. There is no
provenance stamp to refresh, because nothing here deploys a control.

## Standards

- Why a tagged git ref rather than a published package, and why this is a skill
  of its own: `${CLAUDE_SKILL_DIR}/README.md`
- The decision: `docs/adr/0032-the-checker-is-installed-from-a-tagged-ref.md`
- What an adopter must do that no skill can: `docs/08-adopting.md`

## Calibration

- **Strong:** `${CLAUDE_SKILL_DIR}/examples.md` §Strong — an install where
  every value came from the register, the pin is recorded in both the manifest
  and the lockfile, and the checker's version is verified through the package
  manager's runner.
- **Weak:** `${CLAUDE_SKILL_DIR}/examples.md` §Weak — a run whose output
  claims more than the artefacts deliver.

## Co-update partners

Canonical source for the shared standards below:
`${CLAUDE_PLUGIN_ROOT}/reference/`. Registered in
`docs/02-skill-family.md`, whose rows list the skills that read each
file — generated from the skills, so the row is the authority when this list
and it disagree.

- **Write narration shape** (`reference/write-narration.md`) — shared with
  `gate-build`, `gate-iac`, `gate-quality`, `gate-repo`, `gate-secrets`,
  `gate-supply-chain` and `register-variance`. Change the
  shape there, never here; ADR 0036 is the reason it is one file rather than a
  copy per skill.
- **Running the checker** (`reference/run-the-checker.md`) — shared with every
  skill that runs `register-check`. Change it there, never here.
- **Unattended `--yes`** (`reference/unattended.md`) — shared with
  `register-adopt`. Which questions `--yes` answers, and the three kinds it
  must never answer, are stated there once; change them there, never here.
- **Pre-commit runner precondition** (`reference/pre-commit-runner.md`) —
  shared with every gate skill that writes a pre-commit hook: `gate-build`,
  `gate-iac`, `gate-quality`, `gate-secrets` and `gate-supply-chain`.
- **Template layout** (`reference/template-layout.md`) — shared with every
  skill that writes a YAML template: all the gates but `gate-repo`, and `register-install`.
- **Gating job** (`reference/gating-job.md`) — shared with every skill that writes a CI step: all the gates but `gate-repo`, and `register-install`. Which job and file they write into is stated there once; change it there, never here.
- **Provenance stamp and verify contract** — every gate here stamps what it
  writes and verifies through `register-check`; this skill writes no stamp, but
  its Conformance step runs that checker. The stamp fields and the
  checker's exit codes are the register's contract, not any one skill's;
  co-update all nine when the contract version changes. Canonical source: each
  gate's `contractVersion` in its own `${CLAUDE_PLUGIN_ROOT}/skills/<gate>/deploys.json` (ADR 0058),
  and the stamp grammar and exit codes in `register-check`, in the `ee-standard`
  repository (ADR 0016) — never a skill's restatement of either.
