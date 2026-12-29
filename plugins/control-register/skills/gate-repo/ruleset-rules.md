# gate-repo — ruleset rules

Read by `SKILL.md` Step 1, before the ruleset is recorded. Stable rules, held here
rather than in the step.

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
