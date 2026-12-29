# Run the checker the register names, and no other

Read by the skills that name it under *Co-update partners*. It is held here, once,
rather than repeated in each of them (ADR 0036, in the standard's own
repository).

**`<INVOCATION>` in a skill's command is `tools.register-check.invocation` in
the register the skill is reading, verbatim:** the file at `$REGISTER`, which is the
repository's `controls.yaml` unless `--register` named another. For a Python project that is
`uv run register-check`, so the check that it is there is:

```bash
cd "$REPO" && uv run register-check --version
```

The register owns that value, and it is the only place a runner is named. An
ecosystem the register gives no `git_dependency` has no way to hold the checker,
and `/register-install` says so.

## What to do

- **Run it from the repository**, as `cd "$REPO" && <INVOCATION> …`. Make
  `$REPO` and `$REGISTER` absolute first, so they still resolve after the `cd`.
- **Never run a bare `register-check`.** It is not on `PATH` in a repository
  that pins it, and one that does answer is some other copy.
- **Asking whether it is there is that one command, run once.** Do not look for
  it first or afterwards with `which`, `command -v`, `pipx`, `npx`, `pip` or
  `find`, and do not join several of them into one command. None of them can
  answer the question: each reports on a copy the repository does not pin.
- **If it fails, the checker is not installed.** Whatever the error says, the
  next step is `/register-install`. `register-adopt` dispatches it. Any other
  skill stops, shows the error, and names it. Do not retry and do not install
  the checker another way.

A failure of a *later* command, once `--version` has answered, is a different
thing: a register that does not load, or a control that does not hold. Show it
as given.

**A skill whose first command is not `--version`** cannot tell the two apart from
that failure alone. When its first command fails, run `--version` once. If that
fails too, the checker is not installed: name `/register-install`. If it answers,
the fault is in the register: show the first command's error.
