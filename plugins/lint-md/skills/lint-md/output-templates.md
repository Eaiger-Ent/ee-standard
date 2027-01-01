# lint-md — Output Templates

## Success

```text
✅ lint-md setup complete
  Config:      .markdownlint.yaml (MD013: 250 chars, MD024: siblings_only, MD025: front_matter_title "", MD050: asterisk, MD060: compact)
               .markdownlint-cli2.yaml (ignores: <CLI2_IGNORES>)
  Hook:        .claude/hooks/md-lint.py — PostToolUse auto-fix wired
  Pre-commit:  .pre-commit-config.yaml — local `<CLI2_INVOCATION>` hook added
  CI:          .github/workflows/ci.yml — Lint Markdown step added
  Smoke-test:  0 violations
  Alignment:   ALIGNMENT: ALIGNED (lockfile markdownlint-cli2 0.24.2)
  Config from: invocation: node_modules/.bin/markdownlint-cli2 (.claude/skill-config.yaml)
```

Every Success block carries the `Alignment:` line, from the check that Step 6 runs again.

Omit the `Config from:` line when every value came from a default. List one entry per
value that `.claude/skill-config.yaml` pinned — see `local-config.md`.

## Success with violations

```text
⚠️ lint-md setup complete
  Config:      .markdownlint.yaml (MD013: 250 chars, MD024: siblings_only, MD025: front_matter_title "", MD050: asterisk, MD060: compact)
               .markdownlint-cli2.yaml (ignores: <CLI2_IGNORES>)
  Hook:        .claude/hooks/md-lint.py — PostToolUse auto-fix wired
  Pre-commit:  .pre-commit-config.yaml — local `<CLI2_INVOCATION>` hook added
  CI:          .github/workflows/lint.yml — created
  Smoke-test:  12 violations in 3 files (pre-existing — not auto-fixed)
               Run `<CLI2_INVOCATION> "**/*.md"` to see the full list.
```

## Success with migration

```text
✅ lint-md setup complete (migrated from pymarkdownlnt)
  Removed:     .pymarkdown.json
  Config:      .markdownlint.yaml (MD013: 250 chars, MD024: siblings_only, MD025: front_matter_title "", MD050: asterisk, MD060: compact)
               .markdownlint-cli2.yaml (ignores: <CLI2_IGNORES>)
  Hook:        .claude/hooks/md-lint.py — PostToolUse auto-fix wired
  Pre-commit:  .pre-commit-config.yaml — pymarkdown hook replaced with local `<CLI2_INVOCATION>` hook
  CI:          .github/workflows/ci.yml — pymarkdown step replaced with markdownlint-cli2
  Smoke-test:  0 violations
  Next steps:  Run `uv sync` or `pip install -r requirements.txt` to remove pymarkdownlnt
               from your environment.
```

## Success, misaligned kept

```text
⚠️ lint-md setup complete — the user kept 2 misaligned loci
  Config:      .markdownlint.yaml (MD013: 250 chars, MD024: siblings_only, MD025: front_matter_title "", MD050: asterisk, MD060: compact)
               .markdownlint-cli2.yaml (ignores: <CLI2_IGNORES>)
  Hook:        .claude/hooks/md-lint.py — PostToolUse auto-fix wired
  Pre-commit:  .pre-commit-config.yaml — hook aligned to `<CLI2_INVOCATION>`
  CI:          .github/workflows/ci.yml — install step aligned to npm ci
  Smoke-test:  0 violations
  Kept:        MISALIGNED devcontainer: .devcontainer/setup.sh installs markdownlint-cli2 outside the lockfile
               MISALIGNED ci validate.yml:lint:Markdownlint: runs markdownlint-cli2 from PATH, not the locked copy
                 (generated from gates.yaml by scripts/gen-gates.py — change it there)
  Alignment:   ALIGNMENT: MISALIGNED 2
```

## Aborted — already configured

```text
⚠️ lint-md aborted — .markdownlint.yaml already exists; user chose not to overwrite.
  Action: No changes made.
  Alignment: ALIGNMENT: ALIGNED
```

When `ALIGN_REPORT` holds a `MISALIGNED` line, list each one, so that an existing setup that
drifts is reported even when nothing is written:

```text
⚠️ lint-md aborted — .markdownlint.yaml already exists; user chose not to overwrite.
  Action: No changes made.
  Alignment: ALIGNMENT: MISALIGNED 2
    MISALIGNED pre-commit: repo https://github.com/DavidAnson/markdownlint-cli2 pins rev v0.23.2, a second copy of the version
    MISALIGNED ci validate.yml:light-gates:Install markdownlint-cli2: installs markdownlint-cli2 outside the lockfile
  Next step: re-run /lint-md and choose Overwrite to align them (alignment.md asks before each change).
```

## Install failed

```text
❌ lint-md failed — markdownlint-cli2 install returned non-zero.
  Error: <exact npm error output>
  Action: Fix the install error and re-run /lint-md.
```

## Pre-commit YAML invalid

```text
❌ lint-md failed — .pre-commit-config.yaml is malformed after edit.
  Error: <parse error from yaml.safe_load>
  Action: Repair .pre-commit-config.yaml manually and re-run /lint-md.
```

## Write failed

```text
❌ lint-md failed — .markdownlint-cli2.yaml was not written.
  Check:  WRITE_FAILED (test -s .markdownlint-cli2.yaml)
  Action: Re-run /lint-md. Steps already done are skipped on the re-run.
```

Name the file and the check that stopped the run, and quote the stop message from that step.
For `PATH_MISSING`, name the path argument instead of a file.
