# lint-yaml — Output Templates

The `Stamp:` line names the control and every file stamped (`provenance-stamp.md`). Leave it out
when there is no stamp.

## Success

```text
lint-yaml setup complete
  Config:      .yamllint.yml (floor at error: key-duplicates, truthy; line-length 200; comments enforced)
  Claude hook: .claude/hooks/yaml-lint.py — written; PostToolUse entry added to .claude/settings.json
  Invocation:  uv run yamllint (every locus)
  Pre-commit:  .pre-commit-config.yaml — yamllint hook added (repo: local)
  CI:          .github/workflows/ci.yml — Lint YAML step added
  Stamp:       YML-001 — .yamllint.yml, .pre-commit-config.yaml, .github/workflows/ci.yml
  Smoke-test:  0 violations
```

## Success with violations

```text
lint-yaml setup complete
  Config:      .yamllint.yml
  Claude hook: .claude/hooks/yaml-lint.py — already up to date; PostToolUse entry already present
  Invocation:  uvx --from yamllint==1.38.0 yamllint (every locus)
  Pre-commit:  .pre-commit-config.yaml — yamllint hook added (repo: local)
  CI:          .github/workflows/lint.yml — created
  Stamp:       YML-001 — .yamllint.yml, .pre-commit-config.yaml, .github/workflows/lint.yml
  Smoke-test:  7 violations in 2 files (pre-existing — not auto-fixed)
               Run `<YAMLLINT_INVOCATION> .` to see the full list.
```

## Aborted — already configured

```text
lint-yaml aborted — .yamllint.yml already exists; user chose not to overwrite.
  Action: No changes made.
```

## Stopped — incomplete config

```text
lint-yaml stopped — .yamllint.yml exists but is 0 bytes; the previous setup was incomplete.
  Action: Delete .yamllint.yml and re-run /lint-yaml. No changes made.
```

## Stopped — path missing

```text
lint-yaml setup complete, smoke-test not run — path `infra/` not found.
  Action: Check the path argument and re-run /lint-yaml.
```

## Stopped — stamp failed

```text
lint-yaml stopped — the provenance stamp could not be computed.
  Error: <the ERROR line yaml-stamp-line.py printed>
  Action: Fix controls.yaml or reinstall the plugin, and re-run /lint-yaml. No changes made.
```

## Install failed

```text
lint-yaml failed — yamllint install returned non-zero.
  Error: <exact uv error output, or UV_MISSING>
  Action: Fix the install error and re-run /lint-yaml.
```

## Config write failed

```text
lint-yaml failed — .yamllint.yml was not written correctly (empty or absent after the write).
  Action: Check the project root is writable and re-run /lint-yaml.
```

## Hook write failed

```text
lint-yaml failed — .claude/hooks/yaml-lint.py could not be written.
  Error: <the ERROR line yaml-set-invocation.py printed, or the cp error>
  Action: Check .claude/hooks/ is writable and re-run /lint-yaml.
```

## Settings invalid

```text
lint-yaml failed — .claude/settings.json did not parse after the edit; the original was restored.
  Error: <parse error from yaml-validate-config.py>
  Action: Repair .claude/settings.json manually and re-run /lint-yaml.
```

## Pre-commit YAML invalid

```text
lint-yaml failed — .pre-commit-config.yaml is empty or malformed (before or after the edit).
  Error: <parse error from yaml-validate-config.py>
  Action: Repair .pre-commit-config.yaml manually and re-run /lint-yaml.
```
