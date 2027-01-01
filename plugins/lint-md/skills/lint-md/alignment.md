# Alignment — every locus runs the locked version

Read by the steps of `SKILL.md` when `ALIGN_REPORT` (Pre-flight item 4) holds a `MISALIGNED`
line. The model of this skill is one authority: `package-lock.json` pins markdownlint-cli2, and
the PostToolUse hook, the pre-commit hook, CI and the devcontainer all run that copy. A locus
that installs or runs another copy drifts from the others, and the drift shows up later as a
check that passes in one place and fails in another.

A locus that is *present* is not therefore *aligned*. Before this check, a workflow that ran
`npm install -g markdownlint-cli2@<version>` passed Step 5a, because the step only asked
whether the file mentioned the tool.

## Ask first

A repository can choose to leave a locus misaligned — for example, it installs the linter
globally on purpose. So do not edit anything until the user has decided. Show every
`MISALIGNED` line, then ask with **AskUserQuestion**:

> "These places do not run the markdownlint-cli2 version that package-lock.json pins: `<lines>`.
> Align them all, choose for each one, or keep them as they are?"

Options: **Align all** / **Choose each** / **Keep as is**. With **Choose each**, ask once per
line. Each line the user keeps stays as it is. Name it in the completion output, and emit the
**Success, misaligned kept** state for it.

## Generated files

Before you edit a file, read its first lines. If it says that it is generated (for example
`GENERATED`, `DO NOT EDIT`, or "generated from `<source>` by `<script>`"), do not edit it. An edit
there is lost at the next generation. Tell the user which source and which generator to change,
and count the line as kept.

## What to change, by locus

| `ALIGN_REPORT` line | Change |
| --- | --- |
| `MISALIGNED lockfile: no package.json` or `does not list` | Step 1's install: `npm install --save-dev --save-exact markdownlint-cli2` (after `npm init -y` when there is no `package.json`). |
| `MISALIGNED lockfile: … not an exact version` | `npm install --save-dev --save-exact markdownlint-cli2@<the version the range resolves to>`, so the range becomes that version. |
| `MISALIGNED lockfile: … package-lock.json has …` | `npm install`, so the lockfile takes the version that `package.json` pins. |
| `MISALIGNED invocation` | The repository's `.claude/skill-config.yaml` sets a `lint-md.invocation` that runs the copy on `PATH`. To align it, set the key to `node_modules/.bin/markdownlint-cli2`, or delete it to take the default. Then read `CLI2_INVOCATION` again, because every later step writes it. |
| `MISALIGNED claude-hook` | Step 3a writes `LINT_INVOCATION` from `CLI2_INVOCATION`. Align the invocation first, and Step 3a then fixes this line. |
| `MISALIGNED pre-commit: repo … pins rev` | Step 4's `LEGACY_PINNED` branch: replace the remote repo block with the `repo: local` block. Keep the hook's `args` and `files`. |
| `MISALIGNED pre-commit: hook … runs …` | **Edit** that hook's `entry` to `CLI2_INVOCATION`. Keep its other keys. |
| `MISALIGNED ci …: installs … outside the lockfile` | Replace the install command with `npm ci`, and keep the step's name. Remove a cache that is keyed on the old version. If a version variable or file then has no reader, tell the user, and do not delete it without asking. |
| `MISALIGNED ci …: … brings its own` | Replace the `uses:` step with a `run:` step: `npm ci`, then `CLI2_INVOCATION` with the action's globs. |
| `MISALIGNED ci …: runs … from PATH` | Replace the bare `markdownlint-cli2` command word with `CLI2_INVOCATION`. Keep the arguments and pipes. |
| `MISALIGNED ci …: no npm ci before it` | Add `npm ci` before the call, in that step or in an earlier step of the same job. |
| `MISALIGNED devcontainer` | Replace the global install line in `.devcontainer/setup.sh` with `npm ci`. |

A `ci` line names `<workflow file>:<job>:<step name>`. Fix every `ci` line, in every workflow:
Step 5 picks one workflow to add a step to, but alignment is about each step that already runs
the linter.

An `UNREADABLE` line names a file that did not parse. It is not counted either way. Tell the
user, because the check could not see into that file.

## Check again

After the changes, run the check again. `<SKILL_DIR>` is the directory you read this file from:

```bash
uv run --script "<SKILL_DIR>/scripts/check-alignment.py" "<CLI2_INVOCATION>"
```

Each `MISALIGNED` line that remains must be one that the user kept. If another one remains, the
change did not land: show the line and the file, and do not report the locus as aligned.
