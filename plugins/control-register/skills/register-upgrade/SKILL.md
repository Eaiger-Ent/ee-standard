---
name: register-upgrade
description: >
  Upgrade an adopted repository to a new release in one command: merge the
  register, move pinned tools and the checker, re-run owed gates, open one PR.
  Triggers: 'upgrade the standard', '/register-upgrade'.
argument-hint: "[--repo <path>] [--to <tag>]"
disable-model-invocation: true
allowed-tools: Read, Write, Bash, AskUserQuestion, Skill
---

# /register-upgrade — one command for an upgrade

You are running the **register-upgrade** skill. It moves a repository that has
already adopted the standard onto a newer release, and ends in one pull request
for a person to review (ADR 0069, in the standard's own repository).

**The script decides what it can, and you decide nothing it can.** Which lines
of the register the release changed, which files repeat a moved tool, and which
launcher files the adopter never edited are computed by
`${CLAUDE_SKILL_DIR}/scripts/upgrade.py`. Do not edit any of those files by hand,
and do not second-guess the script's plan. If it is wrong, that is a defect in
the script to report.

**The person decides what only they can.** A line both they and the release
changed is a conflict, and the script never picks a side. Neither do you.

**Enforcement is never Claude.** `register-check` and the pull request's CI run
are the verdict. This skill writes, dispatches and reports. It never merges.

**Do not use when:**

- The repository has not adopted the standard yet. Use `/register-adopt`.
- You want to re-run one gate. Call it directly.
- The repository is not on GitHub, or the machine has no network. The release
  files come from the release tag, so use the manual route in
  `docs/08-adopting.md` of the standard's repository instead.

## Inputs

| Input | Required | Default | Description |
| --- | --- | --- | --- |
| `--repo <path>` | No | current directory | The adopted repository to upgrade |
| `--to <tag>` | No | the newest release tag | The release to move to |

The release the repository is on now is not an input. It is the `ref:` under
`tools.register-check.install` in the repository's `controls.yaml`.

## Success criteria

1. Nothing was written before the plan was shown and answered.
2. Every conflict in the register was answered by the person, not by you.
3. No file the plan names was edited by hand: the script, `/register-install` or
   a gate wrote each one. No provenance stamp was changed except by the gate it
   names, writing its artefact.
4. `register-check` was run over the whole register afterwards, and its verdict
   reported as given.
5. The work is on a new branch, committed, and a pull request is open. Nothing
   was merged.

---

## Step 0 — Preconditions

Stop with **Blocked** if any of these fails. Nothing has been written.

```bash
git -C "$REPO" rev-parse --is-inside-work-tree
git -C "$REPO" status --porcelain
git -C "$REPO" fetch --quiet
git -C "$REPO" rev-list --count 'HEAD..@{upstream}'
```

The first must print `true`. The second must print nothing: an upgrade on top of
uncommitted work mixes two changes into one pull request, and the person
reviewing it cannot tell them apart. The last must print `0`: a checkout behind
its remote plans from a register that is no longer the one on the branch, and
can plan an upgrade that is already merged. If the branch has no upstream, say
so and go on.

## Step 1 — Plan, and write nothing

```bash
uv run --no-project --with pyyaml python "${CLAUDE_SKILL_DIR}/scripts/upgrade.py" \
  plan --repo "$REPO" --plugin "${CLAUDE_PLUGIN_ROOT}" [--to "$TO"]
```

Run it again with `--json` and keep that output: the steps below read it.

| Exit | Meaning | What to do |
| --- | --- | --- |
| `0` | A plan | Go on |
| `1` | The installed plugin is not the release's copy | Emit **Blocked**, quoting the script's line, which names the command that updates the plugin. A skill cannot update the plugin it is running from |
| `2` | A release file could not be read | Emit **Blocked** with the error. Name the manual route in `docs/08-adopting.md` |

**If `register` is `current`**, the repository is already on the release. Emit
**Already current** and stop.

**If the branch `upgrade/<new_ref>` already exists**, locally or on the remote,
emit **Blocked** and name it. An earlier run made it: its pull request is open,
merged or abandoned, and the person decides which before a second one is made.

```bash
git -C "$REPO" show-ref --verify --quiet "refs/heads/upgrade/$NEW_REF"
git -C "$REPO" ls-remote --exit-code --heads origin "upgrade/$NEW_REF"
```

Either exiting `0` means the branch exists.

**If `plugin.status` is `unmatchable`**, the plugin came from the `ee-skills`
marketplace, which numbers releases separately, so the script cannot tell which
release it is. Ask via **AskUserQuestion**: *"Your control-register plugin is
`<installed>` from ee-skills, which can't be matched to a release. Upgrade to
`<new_ref>` anyway?"* Options: **Upgrade anyway** / **Cancel**.

**Then ask what is owed.** These read the repository as it is now, and change
nothing:

```bash
uv run register-check --repo "$REPO" deployments --plugin "${CLAUDE_PLUGIN_ROOT}"
```

Every gate with a `→` line is owed a run. Dispatch each owed gate with `--plan`,
as `register-adopt` does, and keep its `QUESTIONS` block
(`${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md`). A skill listed under
*Deployed by a skill this plugin does not ship* with a `→` line, such as
`lint-md` for DOC-001 or `lint-yaml` for YML-001, is owed a run too. It belongs
to another plugin and asks its own questions.

## Step 2 — Answer each conflict

For each entry in `conflicts`, ask via **AskUserQuestion**, up to four per call.
Show both versions as the script gives them:

```text
controls.yaml, conflict <index>: you and the release both changed these lines.
  Yours:    <yours>
  Release:  <release>
```

Options: **Keep mine** / **Take the release's**. Record each answer as
`<index>=yours` or `<index>=release`.

**Never answer one yourself**, and never offer a merged version you wrote. If
the person wants something other than either side, they choose one here and
edit the line in the pull request, where a reviewer sees it.

## Step 3 — Show the plan, and confirm once

Print one plan, in plain English, in this order:

1. **The release:** `<old_ref> → <new_ref>`, and the plugin line.
2. **The register:** "merges cleanly", or the conflicts and the answers given.
3. **Tool versions:** each moved value, then each file it is rewritten in. A file
   that holds the tool's version but not a digest pins by version alone, and the
   script says there is nothing to change. A file where the old value was not
   found at all is listed as the script says: left alone, to check by hand. Say
   that SUP-001 will fail the pull request if one was missed.
4. **Launcher files:** each one and what happens to it. An edited copy is kept,
   and its diff is shown.
5. **The checker:** "moved to `<new_ref>` by `/register-install`".
6. **Gates owed a run:** each gate's `QUESTIONS` rows, numbered, with the answer
   each will get, as `register-adopt` shows them.
7. **Other plugins' skills owed a run:** each by name. They ask their own
   questions.
8. **The pull request:** the branch name `upgrade/<new_ref>`, and that nothing
   will be merged.

Then one **AskUserQuestion**. Options: **Upgrade all** / **Change an answer** /
**Cancel**. On **Change an answer**, ask which numbered gate rows to change, then
ask each as the gate would. On **Cancel**, emit **Cancelled** and stop. Nothing
has been written.

Write the gate answers to `$(git rev-parse --git-dir)/register-upgrade/answers.json`
in the shape `${CLAUDE_PLUGIN_ROOT}/reference/pre-answered.md` gives. It is inside
`.git`, so it is never committed.

## Say what each write is for, before you make it

**Read `${CLAUDE_PLUGIN_ROOT}/reference/write-narration.md` and use the shape it
gives, before your first write.** This skill's writes serve no single control,
so name the rule of ADR 0069 the write carries out where the shape names a
control, and name the check that verifies it: SUP-001 and SUP-004 for the tool
versions, `register-check deployments` for the launcher files.

## Step 4 — Apply

Work on a new branch, so the upgrade lands as one reviewable change:

```bash
git -C "$REPO" switch -c "upgrade/$NEW_REF"
```

**4a. The register, the tool versions and the launcher files**, by the script,
with every conflict's answer:

```bash
uv run --no-project --with pyyaml python "${CLAUDE_SKILL_DIR}/scripts/upgrade.py" \
  apply --repo "$REPO" --plugin "${CLAUDE_PLUGIN_ROOT}" --to "$NEW_REF" \
  --take 0=release --take 1=yours
```

It recomputes the plan before writing, and refuses if a conflict has no answer or
the plugin is not the release's copy. If it exits `1`, stop and emit **Failed**
with its line. Do not finish its work by hand.

**4b. The checker**, by **`/register-install`**, with `--repo "$REPO"` and
`--register "$REPO/controls.yaml"`. It reads the new `ref:` that 4a wrote. Do
not install the checker here (ADR 0032).

**4c. Each owed gate**, in `register-adopt`'s dispatch order, with `--repo`,
`--register` and `--answers` pointing at the file Step 3 wrote. Run one, read
its output, and stop if it reports a failed deployment. A question a gate still
asks was not in the plan. Pass it to the person.

**Dispatch each gate with the Skill tool, and let it run its own steps to its
own verify.** Reading a gate's pre-flight during Step 2 is not a run of it.
Never rewrite a stamp yourself, with `sed` or by any other edit: a gate's
contract moves because its output changed, and a stamp moved without the gate
claims an output nobody wrote. `register-check deployments` then reads
`CURRENT` about a deployment that did not happen, and nothing downstream can
tell. If a gate cannot be dispatched, emit **Failed** and name it.

**4d. Each other plugin's skill owed a run**, such as `/lint-md` or
`/lint-yaml`. They ask their own questions.

## Step 5 — Verify

First the two controls the tool-version rewrite answers to:

```bash
uv run register-check --repo "$REPO" run --control SUP-001 --control SUP-004
```

SUP-001 fails a file that still repeats an old version, and SUP-004 fetches each
release's published digests, so a wrong digest fails here rather than in a
build. Then the whole register:

```bash
uv run register-check --repo "$REPO"
```

| Exit | Meaning | What to say |
| --- | --- | --- |
| `0` | Every applicable control verified and clean | Upgraded and verified |
| `1` | A verified violation | **Failed.** Show every failing block verbatim, and do not open a pull request |
| `2` | Usage error | Nothing was verified. Fix the invocation |
| `3` | Nothing failed, something could not be verified | Upgraded at the local loci. Name each unverified block. Locally this is expected: SEC-003's remote blocks answer only in CI |

Then run `register-check deployments` again. The launcher files the plan took
read `CURRENT`, and no gate the plan ran is still owed.

## Step 6 — Commit and open the pull request

Only after Step 5 exited `0` or `3`. Show `git diff --stat` first, then one
commit:

```text
chore(standard): upgrade to <new_ref>

Upgraded by register-upgrade from <old_ref> (register-contract <n>).
Register: <merged cleanly | n conflicts, answered: …>.
Tool versions moved: <tool field old -> new, …>.
Gates re-run: <names, or none>.
Verified: register-check -> exit <code> (<what was not verified>).
```

Push the branch and open the pull request with `gh pr create`, with the plan from
Step 3 as its body. **Do not merge it.** The CI conformance job on the pull
request runs the register with the credential this machine does not hold, and
that run is the verdict.

---

## Output

Read `${CLAUDE_SKILL_DIR}/output-templates.md` and emit the block whose trigger
matches:

| State | Trigger |
| --- | --- |
| **Upgraded** | Step 5 exited `0` or `3`, and the pull request is open |
| **Already current** | The repository's `ref:` is already the release |
| **Failed** | The script's `apply`, `/register-install` or a gate failed, or Step 5 exited `1` or `2` |
| **Cancelled** | **Cancel** at Step 1 or Step 3 |
| **Blocked** | A stop at Step 0 or Step 1, before anything was written |

## Error handling

| Condition | Action |
| --- | --- |
| Uncommitted changes in the repository | **Blocked.** Ask the person to commit or stash them first |
| The checkout is behind its remote | **Blocked.** Ask the person to pull first. Do not pull for them |
| `upgrade/<new_ref>` already exists | **Blocked.** Name it, and say whether its pull request is open or merged |
| The plugin is not the release's copy | **Blocked**, naming the update command the script prints |
| A release file cannot be fetched | **Blocked**, naming the manual route |
| A conflict in the register | Ask the person. Never choose a side |
| A site where the old value was not found, and not because the file pins by version only | List it in the plan. Do not edit it: SUP-001 reports it if it matters |
| An edited launcher file | Keep it and show its diff. Do not overwrite it |
| `apply` exits `1` | **Failed.** Do not finish its work by hand |
| A gate fails | Stop the sequence. Do not run the gates after it |
| Step 5 exits `1` | **Failed.** Do not commit or open a pull request |

## Idempotency

Re-running is safe. On a repository already at the release, the plan says
**Already current** and nothing is written. After a failed run, the branch holds
whatever the script wrote. Delete the branch and run the skill again, or finish
the review on it: the script's `apply` on an upgraded repository changes nothing.

## Standards

- Human-readable overview: `${CLAUDE_SKILL_DIR}/README.md`
- The manual route this replaces: `docs/08-adopting.md`, in the standard's
  repository

## Calibration

- **Strong:** `${CLAUDE_SKILL_DIR}/examples.md` §Strong — the plan shown before
  any write, every conflict answered by the person, and the checker's verdict
  reported as given.
- **Weak:** `${CLAUDE_SKILL_DIR}/examples.md` §Weak — a run that edited a pinned
  file by hand, or chose a side of a conflict.

## Co-update partners

Canonical source for the shared standards below:
`${CLAUDE_PLUGIN_ROOT}/reference/`. Registered in `docs/02-skill-family.md`.

- **Answered from the plan** (`reference/pre-answered.md`) — shared with every
  gate and with `register-adopt` (ADR 0062). This skill uses it the way
  `register-adopt` does, to pass the plan's answers to each owed gate.
- **Write narration shape** (`reference/write-narration.md`) — shared with every
  skill that writes into the target repository (ADR 0036).
- **The launcher files** — the script's `VERBATIM` list is the files
  `register-check deployments` compares. `tests/test_register_upgrade.py`, in the
  standard's repository, holds the two to one list.
