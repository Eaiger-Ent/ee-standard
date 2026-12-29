# gate-quality — configuration rules

Read by `SKILL.md` Step 2, after the pin. Stable rules, held here rather than in the step.

**The linter's configuration.** If no location in `LINT_CONFIG` holds a
configuration, create the first one listed with an empty section for the tool.
An empty section is a real configuration: the tool's defaults, stated in a place
a reviewer can find and a later commit can tighten.

Write the section with its stamp and **no comment describing its contents**. Do
not carry the sentence above into the file: *this section is empty* is true the
day it is written and false the day a later commit tightens it — which is what
it is for, and `craft-install` does exactly that into this table. No check reads
a comment, so one that describes the configuration is a second copy of it that
nothing keeps in step.

**Strictness.** If `STRICT_STATE` is not true, set `STRICT_KEY` to true in
whichever location configures the type checker. If the repository has existing
type errors this will surface them; report the count and stop rather than
weakening the setting. TYP-001 carries `baseline: null` — there is no tolerated
list to add them to, and adding one is a register change, not a config change.

**Coverage.** If `COVERAGE_KEY` names an allow-list that leaves tracked files
matching `SOURCE_PATTERN` outside it, list every one of them and extend the list
to cover them. An allow-list makes an exclusion into an *absence*: a tracked
module nothing imports is silently unchecked while the control claims all
first-party source (ADR 0019, § H). Do not extend it silently — the files being
added to coverage are the files nobody was checking.
