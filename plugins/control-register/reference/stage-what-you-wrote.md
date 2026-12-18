# Stage the files you wrote, before you verify them

Read by every gate in this plugin, at its verify step. It is held here, once,
rather than repeated in each of them (ADR 0036, in the standard's own
repository).

**`register-check` reads provenance stamps from git's index**, not from the
working tree. A stamp in a file git does not track, or in a tracked file's
unstaged change, is not evidence of a deployment, and the read-back fails. A
gate verifies before anything is committed, so a fresh deployment fails its own
verify unless what it wrote is staged first.

The standard's eval case `gate-secrets-on-1e21364` found this on 2026-12-18
(ADR 0067). Its first run wrote a stamped workflow and a stamped `.gitignore`
line, and staged neither, so the checker saw no stamp at all.

## What to do

Just before the verify command, stage every file this run wrote or changed in
the repository, **by name**:

```bash
git -C "$REPO" add -- <each path this run wrote>
```

- **Every file**: new ones, edited ones, and any you adopted and stamped.
- **By name, never `git add -A` or `git add .`.** The person's other changes
  are theirs, and staging them would put them into a commit they did not choose.
- **Never `-f`.** If git refuses a path because it is ignored, that path was not
  meant to be tracked. Say so, and do not force it.
- **Never commit, and never unstage** anything the person had already staged.

Then say what you staged, in one line, and how to undo it:

```text
Staged for the verify: <paths>. Nothing is committed.
  (undo: git restore --staged <paths>)
```
