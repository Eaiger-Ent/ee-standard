# Provenance stamp

Read by `SKILL.md` Pre-flight, and written at the start of Step 5.

A repository that adopts the Equal Experts control register names the skill that deploys each
control in its `controls.yaml` (`deployed_by: lint-yaml`). Its `register-check deployments`
command reads an `ee-control:` comment in each deployed file to tell whether the deployment is
current. Without one, the control reads `UNRECORDED` for ever, and a fix to this skill never
reaches that repository as a run it is owed.

## Compute it

From the project root, run this. `<SKILL_DIR>` is the directory you read this file from, and
`<PLUGIN_ROOT>` is the plugin's own directory, two levels above it:

```bash
uv run --script "<SKILL_DIR>/scripts/yaml-stamp-line.py" lint-yaml \
  "<PLUGIN_ROOT>/.claude-plugin/plugin.json"
```

Store the output as `STAMP`. Each line is one stamp.

- **No output** — the repository has no register, or its register names no control this
  skill deploys. Write no stamp anywhere, and leave any existing `ee-control:` line alone.
- **One or more lines** — write them as described below.
- **Exit 2** — stop and show the error. Never type a stamp in by hand: every field is read
  from the register and the installed plugin, and a stamp naming a register contract the
  repository has not reached fails its own check.

## Where it goes

Write each `STAMP` line as a comment (`#`, a space, then the line), directly above what this
skill owns in the file:

| File | Above |
| --- | --- |
| `.yamllint.yml` | the first line |
| `.pre-commit-config.yaml` | the `- repo: local` entry whose hook id is `yamllint` |
| the CI workflow from Step 4 | the `- name: Lint YAML` step |

A file this skill owns in part carries the stamp above its own section, never at the top: a
whole-file stamp would claim the other tools' entries.

**On a re-run, refresh rather than add.** Where a `# ee-control:` line naming the same control
already sits directly above that section, replace it. This includes a section a step
reported as already present and skipped: the run reconciled it, so the stamp records this
run.

**Not in the hook script.** `.claude/hooks/yaml-lint.py` carries no stamp.
`yaml-check-hook-freshness.py` compares it line by line with the shipped script, so a stamp
there would read as drift and be overwritten on the next run.

Name each stamped file in the completion report.
