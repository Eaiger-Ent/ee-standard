# Promotion to ee-skills

The route from a skill authored here to a skill installable from the EE
marketplace, written against what the `ee-skills` repository **actually
contains**, not what its documentation says.

## The route

```text
  author locally, in this repo
            │
            ▼
  /skill-submit-new  (new)   or   /skill-submit-amend  (update)
            │                     one pull request per SKILL, not per plugin
            ▼
  the incubator gates, run locally, before anything is pushed
            │
            ▼
  branch + pull request on EqualExperts/ee-skills-incubator
            │
            ▼
  maintainer review → each skill lands flat at incubator skills/<skill>/
            │           and skills/promote-config.json groups them into a plugin
            ▼
  maintainer promotes to EqualExperts/ee-skills plugins/<plugin>/skills/<skill>/
            │
            ▼
  marketplace.json + readme-meta.json → installable
```

**The transport changed on 2026-08-28, and this section was rewritten the same
day.** Everything below was measured against the installed marketplace checkout
at `~/.claude/plugins/marketplaces/ee-skills/` (`0ff6b28`), and
[`15-phase-6-review.md`](15-phase-6-review.md) § The transport changed records
what it replaced and how a re-verification earlier that morning missed it.

Three properties of this route shape the build plan:

**Submission is a branch and a pull request, not an issue.** Both
`skill-submit-new` and `skill-submit-amend` build a branch —
`new/<skill>--<author>-<YYYYMMDD>` and `amend/<skill>--<author>-<YYYYMMDD>` — in
a reusable incubator checkout, run the incubator's own gates on it, and only
then push and open a pull request against `EqualExperts/ee-skills-incubator`.
The submission travels as commits: *"Nothing is serialised into text: the commit
is the submission, and a commit is its own file manifest"* (#608, #611, #615).
You still cannot self-merge, and promotion is still someone else's action — but
the branch is yours, `submit-branch.sh` is idempotent (*"PR already open for
$BRANCH — branch updated, no new PR created"*), so **there is now an
iterate-in-review loop under your control.**

That removes the argument this document used to make for finishing everything
first, and the rule survives on a better one: **the gates run before the push**
(#637). `test-local.sh` Gates 1–4 — plugin validation, smoke test, trigger
fidelity, and a rubric evaluation that calls the API — are run on the committed
branch, and a submission that fails one never reaches a pull request at all. So
an unfinished skill is not something you fix in review; it is something that
does not get filed. Testing against a real consumer repo before promotion is
attempted was never contingent on the transport anyway.

**Promotion is a maintainer action.** Whatever the incubator-to-marketplace step
is mechanically, it is not yours to run. Budget calendar time for it.

**The unit of submission is a skill, not a plugin.** `/skill-submit-new` takes a
skill name, reads one `SKILL.md`, and opens one pull request. A plugin shipping
nine skills is nine pull requests. This is the correction that matters most to
Phase 6's shape, it is the one of the three that the transport change did **not**
alter, and § What the incubator actually holds sets out what follows from it.

### What a submission now needs from the machine it runs on

None of this was in the plan before 2026-08-28, because none of it was true of a
tool that posted an issue body. Each was read from the installed
`skill-submit-new` and `skill-submit-amend` and, where it is a fact about this
container, measured here:

| Requirement | State on this machine |
| --- | --- |
| `gh` authenticated with push access to `EqualExperts/ee-skills-incubator`, or able to fork it | **Through `gh-ee-skills --incubator`.** This container's `GITHUB_TOKEN` is scoped to `Eaiger-Ent`: plain `gh api repos/EqualExperts/ee-skills-incubator` returns 404. `EE_SKILLS_INCUBATOR_AMEND_TOKEN` — a fine-grained PAT with Contents and Issues write on that one repository, and nothing else — is what pushes. The scripts call `gh-ee-skills --incubator` for every incubator call and as git's credential helper, and since #436 the wrapper's `--incubator` mode scopes that PAT to each such call. `ee-skills-submit <command>` scopes it to a whole command, for anything else. `EE_SKILLS_GITHUB_TOKEN` is the read-side token and is not used to submit |
| `claude` and `uv` on `PATH` | Both present |
| An Anthropic credential — `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` — for Gate 4 | Neither is exported in an ordinary shell here. `CLAUDE_CODE_OAUTH_TOKEN` is in `.devcontainer/.env`, so this is a `set -a; . .devcontainer/.env; set +a` away rather than a gap. Without it the scripts **stop**: the gates are refused rather than degraded, because Gate 4 skipping without failing would push an ungated submission under a "gates passed" banner |
| `tests/<skill>/triggers.yaml` and `tests/<skill>/prompt.txt` | **Drafted 2026-08-29** in [`promotion/fixtures/`](promotion/fixtures/README.md), one directory per skill, with the Q4 rationale beside them. The tool still builds the files it commits from its own Q1–Q4, so these are answers to review rather than files it reads — which turns nine live Q&A sessions into nine readings. `tests/test_submission_fixtures.py` derives the set from the plugin in both directions and holds each file to the tool's own validation |
| `SKILL_SUBMIT_CHECKOUT` — where the incubator checkout lives | Unset, so it defaults to `~/.cache/ee-skills-incubator`. It must have no uncommitted changes; the script refuses rather than resetting work it finds |

#### The drafted answers

The tool asks four questions per skill and commits two files built from the
answers. [`promotion/fixtures/`](promotion/fixtures/README.md) holds a drafted
answer to each, one directory per skill — `triggers.yaml`, `prompt.txt`, and
`rationale.txt` for Q4, which is typed into a question box and never rendered.

**Nothing reads them**, and that is the point of writing them down: the tool
resolves its fixtures from its own Q&A into temp files, so without a draft the
answers are composed live, nine times, at the one moment there is no undo. A
test derives the set from the plugin in both directions, so a tenth skill added
without answers fails the build rather than being noticed with eight
submissions already open.

Two things the drafting found, both about `prompt.txt`. **The smoke test runs
it for real** — `claude -p "$(cat prompt.txt)"` under
`--permission-mode bypassPermissions`, ten-second deadline — but in a **fresh
empty temp repository** holding only a shim of the skill under test, so nothing
in a real repository is at risk, and with no `controls.yaml` there every gate
stops at its own pre-flight, which is the most inert thing this family can be
asked to do. The gate's only assertion is that the reply is not
`Unknown command`. And **`register-adopt` gets no natural-language entries**: it
is the one skill still carrying `disable-model-invocation: true`, and Q2 is
skipped entirely for such a skill.

#### The submitting shell

Two of the five rows above are environment. The submit scripts reach the
incubator through `gh-ee-skills --incubator`, which installs the write PAT for
one `gh` call and strips the Eaiger-Ent `GITHUB_TOKEN` that would shadow it, so
they run as written:

```bash
gh-ee-skills --incubator api repos/EqualExperts/ee-skills-incubator --jq .permissions.push   # true, or stop
bash "$SKILL_DIR/scripts/submit-branch.sh" <args...>
```

`.devcontainer/check-auth.sh` runs the first line at container start and reports
`✓ incubator token` or `✗`. Gate 4's `CLAUDE_CODE_OAUTH_TOKEN` is already in the
container environment through `--env-file`, so nothing is sourced by hand.

The first line is not ceremony: it distinguishes *can push* from *cannot see*,
which is the distinction the next paragraph is about. Every other call the
script makes keeps the ambient `gh`, including the tracking issue it files on the
project it ran from, `Eaiger-Ent/ee-standard`. Until #436 the wrapper had no
`--incubator` mode: submissions ran the whole script under `ee-skills-submit`
with a scratch shim, as row 23 records, and that token could not see this
repository, so the tracking issue was filed by hand.

**Step 1a reads a 404 as good news, and on this machine a 404 is ambiguous.**
Before doing anything else, `skill-submit-new` runs
`gh api repos/EqualExperts/ee-skills-incubator/contents/skills/<name>` and treats
failure as *the skill is new — continue*. A token that cannot see the repository
at all returns exactly that, so with the ambient `GITHUB_TOKEN` the check passes
for every name, including one already there. It is the failure this repository
refuses everywhere else — SEC-001 raising rather than reading an omitted
`security_and_analysis` as "off", ADR 0043 giving a missing plugin inventory a
third state instead of reading it as agreement — and it is submission 6 below.

## What the incubator actually holds

Read from `EqualExperts/ee-skills-incubator` on 2026-08-20, because the shape of
the destination decides how much of this repository's tree can go as it stands.

**Grouping is a config file, not a directory.** `adr-toolkit` ships eight skills
and `skills/adr-toolkit` **404s** — the eight sit flat as `skills/adr-create`,
`skills/adr-new` and so on, and `skills/promote-config.json` is the only thing
that says they are one plugin:

```json
"adr-toolkit": {
  "skills": ["adr-create", "adr-new", "adr-refine", "adr-check",
             "adr-review", "adr-approve", "adr-status", "adr-consistency"],
  "description": "Full ADR lifecycle: create, refine, check, review, approve, status, consistency."
}
```

So a multi-skill plugin is ordinary rather than exotic — `git-summary-plugin`
declares ten. What is *not* ordinary is getting one out of `/skill-submit-new`,
which writes `"<name>": { "skills": ["<name>"] }`: a single-skill entry, once per
issue. The consolidated entry naming all of `control-register`'s skills has to be
written deliberately and asked for in the issues, or nine plugins arrive where
one was intended.

**Three layouts coexist there.** This is worth knowing before assuming the
incubator will accept the tree as-is:

| Shape | Example | What it looks like |
| --- | --- | --- |
| Flat skill | `skills/domain-model/` | `SKILL.md` and its supporting files; grouping only in `promote-config.json` |
| Plugin metadata beside flat skills | `skills/corpus/`, `skills/issue-workflow/` | `.claude-plugin/`, `LICENSE`, `README.md` and **no** skills — those sit flat alongside, as `skills/corpus-query/` |
| Self-contained plugin | `skills/git-summary-plugin/` | `.claude-plugin/`, `LICENSE`, `README.md` and every skill nested inside |

Three shapes in one directory is a repository mid-convention, not a rule to
follow confidently. Ask which one is wanted rather than picking; the answer
costs a sentence in an issue and the wrong guess costs a resubmission.

**The marketplace layout, by contrast, is settled — and is the one built here.**
`ee-skills/plugins/adr-toolkit/` holds exactly `.claude-plugin/`, `LICENSE`,
`README.md` and `skills/`, with one directory per skill inside. That is
`plugins/control-register/` in this repository, field for field — **including
`LICENSE`, added 2026-08-25**, which `check_plugin_license.py` fails a plugin
for lacking. It is byte-identical to the repository root's, held so by
`tests/test_skill_links.py`, because each plugin is copied into its own install
cache and a single root licence does not follow it. Nothing about the local tree
needs rearranging for the destination; what needs deciding is only how it is
handed over.

**`/skill-submit-new` will not find these skills on its own.** It resolves
`<name>/SKILL.md` in the project Claude skills directory or the user-level one,
and the skills live at `plugins/control-register/skills/<name>/`. **Settled on
2026-08-25 by [ADR 0033](adr/0033-the-submission-tool-reaches-the-skills-by-symlink.md):**
each skill is exposed at `.claude/skills/<name>` as a tracked symlink into the
plugin, so there is one definition and a second reference rather than a copy —
and the amendment that would teach the tool about plugin layouts is submission 5
rather than a blocker on submissions 1 to 4. A copy made at submission time was
rejected: eight of them, by hand, at the one moment the content has to be right.
The transport has changed since — a branch can be amended where an issue body
could not — but the decision does not move with it: the copies would be nine
files diverging from the plugin between submissions, which is the drift this
repository exists to prevent rather than a review-loop problem.

`tests/test_skill_links.py` derives the link set from the plugin in both
directions, so a ninth skill added without a link fails the build rather than
being discovered as "not found" while eight submissions are being written.

## Corrections to `CONTRIBUTING.md`

Three statements in `ee-skills/CONTRIBUTING.md` do not match the repository.
These are worth a documentation PR (Lane B — a direct PR is permitted for doc
fixes) and are recorded here so this plan is not built on them.

| `CONTRIBUTING.md` says | Actually |
| --- | --- |
| Run `/submit-amendment`; it "opens a PR against the incubator on branch `amend/<skill>--<author>-<YYYYMMDD>`" | **Only the name is wrong now:** the skill is `/skill-submit-amend`. Since 2026-08-28 it does open a pull request, on exactly that branch — `submit-branch.sh` builds `amend/${NAME}--${AUTHOR}-$(date -u +%Y%m%d)`. This row was two errors and is one. |
| "A maintainer runs `scripts/promote.py` here" | `scripts/` contains `check_duplicated_files.py`, `check_plugin_license.py`, `render_readme.py`, `sync-contrib-bundle.py`. There is no `promote.py` anywhere in the repo. |
| "Preflight P1–P6 … `plugins/skill-review/skills/skill-review/scripts/preflight-check.sh`" | The script implements **P1–P11**, and there is no `skill-review` plugin. It ships as nine byte-identical copies under `plugins/<plugin>/skills/skill-scripts/scripts/`. |
| "SKILL.md files are governed by the preflight P1–P6 checks" (a second line, further down) | The same error twice in one document, and the second instance is easy to miss when fixing the first. |

The first used to be the one that mattered operationally, for a reason that has
inverted: planning for a PR you can push commits to and finding an issue you
cannot is no longer the risk, because the tool now does what the sentence says.
`CONTRIBUTING.md` was describing the transport correctly the whole time and this
document recorded it as wrong — accurately, when it was written, which is the
argument for dating a measurement rather than stating a fact.

**All four re-verified on 2026-08-25** against an installed checkout at
`~/.claude/plugins/marketplaces/ee-skills/` (`2ce0e19`), five days after they
were first read, again on 2026-08-28 at `d83e1c6`, **and re-measured the same
evening at `0ff6b28`**, which is the run that found the transport change and
shrank the first row. The measurements behind rows 2 to 4 at `0ff6b28`:
`scripts/` holds those four files and no `promote.py`; `preflight-check.sh`
implements P1 to P11 and ships as nine copies of one md5 under
`plugins/<plugin>/skills/skill-scripts/scripts/`, with no `skill-review` plugin
among the forty-nine; and the second `P1–P6` line is still there. None of the
four has been fixed, so submission 3 still has something to say — and it is the
submission that goes first, so its evidence is the one worth being freshest.

Two things worth knowing before looking for them, neither an error:
`skill-submit-new` is not a plugin of its own — it ships inside
`ee-skills-contribute`, where `skill-submit-amend` is both a top-level plugin
**and** a skill inside `ee-skills-contribute`, two byte-identical copies that
moved together in the same hour. Both open pull requests.

## Gates a submission must pass

Verified against the current `preflight-check.sh` rather than the documented
list:

| Check | Requirement |
| --- | --- |
| P1 | `SKILL.md` ≤ 500 lines |
| P2 | `description` ≤ 250 characters |
| P3 | `name` field present and matching the directory |
| P4 | Invocation documented |
| P5 | `argument-hint` present where arguments are taken |
| P6 | Supporting files referenced correctly |
| P7 | `dependencies` declared in JSON |
| P8 | Skill-directory paths use `${CLAUDE_SKILL_DIR}` |
| P9 | Sub-skill invocation correct |
| P10 | No duplicate directory |
| P11 | Argument flags documented |

Plus the repository CI gates: `markdownlint-cli2`, `claude plugin validate .`,
`scripts/render_readme.py --check`, `scripts/check_plugin_license.py`,
`scripts/check_duplicated_files.py`.

**And, from 2026-08-28, four gates that run before the push rather than after
it.** `submit-branch.sh` runs the incubator's `test-local.sh` Gates 1–4 on the
committed branch — plugin validation, smoke test, trigger fidelity, and a rubric
evaluation — and pushes only if all four pass, because `gh pr create` is what
starts CI and gating afterwards would spend a full CI run, the paid rubric call
among it, on a tree no gate had seen (#637). Two of the four are new information
for this family: Gate 3 reads the `triggers.yaml` that does not exist yet for
any of the nine, and Gate 4 needs an Anthropic credential on the machine. The
gates are **refused rather than degraded** when they cannot run in full, which is
the same shape as this repository's own `UNCLASSIFIED`.

**Run on 2026-08-25 against all eight skills** — the six gates, `register-adopt`
and `register-install` — using the marketplace's own script from an installed
checkout rather than a description of it. Every skill returned `PASS` on P1
through P11 with no check below `PASS`.

**Re-run on 2026-08-28 against all nine**, `register-variance` having joined the
family in Phase 5, and the second run is why the first was not enough. Two
things had moved in three days:

- `gate-supply-chain` **failed P2**, at 285 characters against a ceiling of 250.
  SUP-004 landed on 2026-08-27
  ([ADR 0041](adr/0041-a-pinned-digest-is-checked-against-what-was-published.md))
  and the description grew a clause to name it. That is a `FAIL`, which is a
  submission blocker, and it sat there for a day with nothing here reporting it.
- Six gates now report **`WARN` on P4** — side-effect verbs with no
  `disable-model-invocation: true`. That is
  [ADR 0035](adr/0035-a-dispatched-skill-is-reachable.md) working as ratified
  rather than a regression: a callee carrying the flag cannot be dispatched at
  all, and `register-adopt` dispatches every one of them. A `WARN` does not
  block. It is recorded here so nobody reading *"no check below `PASS`"* above
  reads the change as a defect.

*"Worth re-running before submitting"* was the plan's answer and it is not one.
The reason has changed with the transport and has not weakened: the incubator's
own gates now run on the committed branch **before** it is pushed, so a
`FAIL` here is not something a reviewer sees and asks about — it is a submission
that is never filed, discovered by a script at the moment the operator expected
a pull-request URL. `tests/test_preflight.py` now runs the marketplace's script over
every skill in the plugin. It runs **their** script rather than reimplementing
P1–P11 here — a local copy of the 250-character ceiling would be a second source
of truth for someone else's rule, free to drift from the one a submission is
judged against — and where the machine has no marketplace checkout it skips and
says so, which is the state ADR 0043 gives the plugin inventory for the same
reason. CI has none; `git push` runs the suite
([ADR 0039](adr/0039-a-push-is-a-locus.md)) in the container where the skills
are edited, which is the locus that matters for this one.

P1 and P2 bind hardest on this family. `register-adopt` is a dispatcher across
six gates and could trivially exceed 500 lines if per-control detail is inlined
— which is the second reason, after drift, that detail belongs in the register
and in `templates/` files the skill reads.

## What ships with the plugin

The directory layout these sit in is the marketplace's, verified against
`ee-skills/plugins/adr-toolkit` and already matched by `plugins/control-register/` —
see § What the incubator actually holds rather than a second description here.

| Artefact | Requirement |
| --- | --- |
| `LICENSE` | A copy of the repo-root Apache-2.0 file. `check_plugin_license.py` fails without it. |
| `.claude-plugin/plugin.json` | Name, version, `dependencies`. |
| `skills/<gate>/deploys.json` | Each gate's deployment contract — see [`02-skill-family.md`](02-skill-family.md) and [ADR 0058](adr/0058-a-gate-declares-its-contract-in-its-own-directory.md). Not `.claude-plugin/`, which an amendment never syncs. |
| `marketplace.json` entry | Category from `categories.json`. |
| `readme-meta.json` entry | `readme_summary`, `internal`. A sidecar because `claude plugin validate` rejects unknown keys in `marketplace.json`. |
| README Plugins section | Generated. Never hand-edited between the `BEGIN`/`END` markers — change the source and run `render_readme.py`. |

**Path hygiene:** hooks and scripts use `${CLAUDE_PLUGIN_ROOT}` and
`${CLAUDE_SKILL_DIR}`. A plugin is copied into its own install cache and cannot
reference files in another plugin — a hardcoded path works in development and
breaks on install. P8 covers the skill-directory case; the plugin-root case is
documented but **not** enforced by CI, so it needs review attention.

**Duplication:** if a file must exist in more than one plugin, every copy stays
byte-identical and changes in the same commit, with the group registered in
`scripts/duplicated-files.json`. `check_duplicated_files.py` fails on drift. This
is worth noting for its own sake: the marketplace has already independently
arrived at *"one definition, many references, drift is a build failure"* — the
same principle the control register applies to controls. The precedent is
established; this plan extends it rather than importing something foreign.

## The `governance` category

None of `development`, `productivity`, `workflow`, or `contributor-tooling` fits.
`workflow` is nearest but is explicitly for coordinating cross-issue processes.
`contributor-tooling` is for contributing to `ee-skills` itself.

`categories.json` states the resolution directly: *"If your plugin doesn't fit any
category cleanly, add a new entry to `categories.json` in the same PR rather than
forcing a poor fit"* — with the caveat *"Keep categories broad — five or six is
the practical ceiling."* Adding one makes five. Within budget, and a category
added at six would deserve more scepticism than this one does.

Proposed entry:

```json
{
  "key": "governance",
  "label": "Governance",
  "description": "Skills that define, deploy, or audit engineering standards across repositories — control registers, conformance checking, drift detection, and the deployment of shared CI and pre-commit configuration.",
  "examples": ["control-register"],
  "not_for": "Single-tool setup helpers (use `development`) or one-off environment checks (use `productivity`)."
}
```

Two consequences to handle in the same PR:

1. `categories.json` is **duplicated** into
   `plugins/ee-skills-contribute/data/categories.json`, and CI fails on drift.
   Both copies change together.
2. `render_readme.py` must be re-run so the README's Categories and Plugins
   sections regenerate.

## The `promote-config.json` entry

The one thing nine pull requests have to agree about, and the one the tool
writes wrongly by default. `apply-promote-entry.py` applies
`"<name>": {"skills": ["<name>"], "description": …}` on each branch, so the
default outcome of submission 1 is **nine single-skill plugins**. The entry
below is what each branch must carry instead — one key under `plugins`, naming
all nine skills. (`skills/promote-config.json` has three top-level keys —
`plugins`, `incubatorOnly` and `removed`; this belongs under the first.)

```json
"control-register": {
  "skills": [
    "register-adopt",
    "register-upgrade",
    "gate-secrets",
    "gate-quality",
    "gate-supply-chain",
    "gate-build",
    "gate-iac",
    "gate-repo",
    "register-install",
    "register-variance"
  ],
  "description": "Deploys and verifies the Equal Experts control standard. The register in controls.yaml defines what conformant means; the gate skills write the artefacts, and register-check audits them."
}
```

It is written out here rather than left as an ellipsis because it is the text an
operator pastes onto nine branches, and because the failure it prevents is
silent: nine correct submissions, each individually gated and merged, arriving
as nine plugins nobody asked for. **It is not a second copy.**
`tests/test_promote_entry.py` derives both fields from the plugin — the skill
list from `plugins/control-register/skills/`, the description from
`.claude-plugin/plugin.json` — so a tenth skill, or a description reworded in
the plugin and not here, fails the build. The order is the two dispatchers
first, adoption then upgrade, then the six gates they dispatch, then the two skills that are on nobody's
route; the test compares the set, because ordering is presentation and a rule
about it would fail a build over a preference.

## Submission order

The family is one plugin, and it is **not** one submission: `/skill-submit-new`
is per skill, so submission 1 is one pull request per skill in the family, each
carrying the **same** `promote-config.json` entry — the consolidated one below,
not the single-skill entry the tool generates. The two changes to *existing*
plugins are separate again and should not be bundled with any of it:

| Submission | Target | Why separate |
| --- | --- | --- |
| 1. `control-register` | **Raised 2026-08-29 as [incubator#657](https://github.com/EqualExperts/ee-skills-incubator/pull/657) — one pull request, not nine** | The new plugin, plus the `governance` category. Every pull request must carry the same `promote-config.json` entry — § The `promote-config.json` entry below — or the skills are promoted as separate single-skill plugins, which is what the tool's generated entry says by default. Nine of them, and `apply-promote-entry.py` writes the generated one on each branch, so the entry is corrected on the branch rather than asked for in prose. |
| 2. `skill-update` widening | **Withdrawn 2026-08-29 — it shipped.** | Measured against the installed skill before writing it: `skill-update` already has Step 2.7 *"Is a deployment owed?"*, a `DEPLOYMENT_STATE`, a *Deployment owed* output block, and the rule **"Never emit Already done over an owed deployment"** — stating this submission's own argument almost verbatim. Nothing to raise. Kept in the table because a submission that vanishes is indistinguishable from one nobody noticed. |
| 3. `CONTRIBUTING.md` corrections | Direct PR (Lane B) | Documentation fix, explicitly permitted as a direct PR. Useful to land first — it is small, independent, and establishes contact before the large submission arrives. |
| 4. `lint-md` amendment | `/skill-submit-amend` against `ee-skills-incubator` | Raised 2026-08-18 as [issue #530](https://github.com/EqualExperts/ee-skills-incubator/issues/530), which is **closed**, and mostly answered across `lint-md@1.0.7` and `1.0.8`. **Measured against the installed 1.0.8 on 2026-08-28, one of its four rows is closed and two changed shape, and re-measured against 1.0.9 the same evening with all three still standing** — the defaults in `local-config.md` are byte-for-byte the ones 1.0.8 shipped, and `SKILL.md` still mentions no `ee-control` header anywhere. Closed: the guard that skipped Step 2b on a `grep -q "node_modules"` matching this repository's own *comment* now parses the YAML and compares the `ignores` list. Changed shape: the two disputed **values** are inputs rather than arguments, because 1.0.8 ships `local-config.md`, which is [ADR 0042](adr/0042-a-deploying-skill-reads-local-configuration.md) implemented upstream — but a key that can be set is not a default that is right, and what this amendment argues is the defaults. So three rows stand: `invocation` still defaults to `npx --no-install` ([ADR 0020](adr/0020-a-locus-reaches-the-pinned-artefact.md)) and `ignores` still defaults to a list containing `.claude/**` ([ADR 0019](adr/0019-exemptions-cannot-hide-tracked-files.md)), which local configuration fixes here and nowhere else; and the overwrite prompt still does not recognise an `ee-control:` header, so accepting it drops a provenance stamp. Two more are already filed as [#627](https://github.com/EqualExperts/ee-skills-incubator/issues/627) and belong to it: `local-config.md` says `invocation` reaches the PostToolUse hook and Step 3a is a plain `cp` of a script with the value hardcoded, and that script's shebang resolves from `PATH`. This is now a **new** amendment against a closed issue rather than a follow-up on an open one, which is what makes carrying ADR 0019's and ADR 0020's measurements — rather than their conclusions — the whole of its case. |
| 5. `skill-submit-new` layout amendment | `/skill-submit-amend` against `ee-skills-incubator` | Teaches the tool to resolve `plugins/<plugin>/skills/<skill>/`, which `preflight-check.sh` in the same marketplace already does — one of the two tools has learned about plugin layouts and the other has not. Re-read at `0ff6b28`: the resolution rule is unchanged by the transport change, so [ADR 0033](adr/0033-the-submission-tool-reaches-the-skills-by-symlink.md)'s symlinks still carry submissions 1 to 4 and this is still the general fix for the next repository rather than the one this one waits on. Deliberately last, so it is never on the critical path. |
| 6. `skill-submit-new` reads a 404 as an answer | `/skill-submit-amend` against `ee-skills-incubator` | Added 2026-08-28. Step 1a asks the API whether `skills/<name>` already exists and treats **any** failure as *it does not*, so a token that cannot see a private repository — this container's ambient one — clears every name. The fix is small (distinguish 404 from 401/403, and stop rather than continue on the latter), the argument is one this repository has made four times about its own asserts, and it is worth raising **before** submission 1 rather than after, because submission 1 is what would run into it nine times. Bundled with 5 or separate is the maintainer's call; both touch one skill. |
| 7. `lint-md` where an adopter can reach it | **Closed 2026-08-29** as [ee-skills#551](https://github.com/EqualExperts/ee-skills/issues/551) — a known limitation, already planned for | Added 2026-08-29 with [ADR 0044](adr/0044-the-adopter-installs-from-the-public-marketplace.md). `ee-skills` is private, `lint-md` owns the whole DOC-001 lifecycle, and an adopter outside Equal Experts therefore satisfies one control by hand. The ask is that `lint-md` be reachable to them — published to a public marketplace, or mirrored. **Nothing here waits on the answer**, which is the point of raising it as its own submission rather than as a precondition: ADR 0044 decided what this repository does while the answer is no, and a yes makes part 2 of it unnecessary without touching part 1. |

Submission 4 was identified by this repository deploying `lint-md` and then
having to hand-edit every artefact it wrote — recorded in
[`09-phase-1.5-review.md`](09-phase-1.5-review.md) § F, including what 1.0.7
subsequently shipped. It is listed here because a submission tracked in a build
plan and absent from the promotion order is a submission that gets forgotten at
promotion time — and one that is *partly* shipped is the easiest of all to close
prematurely, because most of the report is answered.

Submission 2 is not optional dressing. Without it, `skill-update` computes the
owed-deployment report and then prints *"Already done"* underneath it whenever
every plugin happens to be current — the exact case where the new report matters
most. Ship it, or the staleness mechanism is contradicted by the summary line
sitting below it.

## Before submitting anything

The gate is the consumer repo, not the checklist. `control-register` must have been
deployed onto a repository that did not author it, by someone following only the
published instructions, with `register-check` passing afterwards.

A conformance tool that has only ever been run against the repository that
defines conformance has not been tested. It has been demonstrated.

**That gate is Phase 4, and Phase 4 has run.** It needed a host with Docker,
which the container this repository is developed in does not have, and it got
one: `Eaiger-Ent/ee-standard-consumer` was adopted on a macOS host over
2026-08-25 and 2026-08-26, closing 6/6 and finding twenty-six things
([`12-phase-4-review.md`](12-phase-4-review.md)). The gate is open, and it was
worth having — four of the twenty-six were defects in artefacts every check here
reported healthy, including a front door that could dispatch nothing
([ADR 0035](adr/0035-a-dispatched-skill-is-reachable.md)) and a devcontainer
template that did not build.

**Promotion adds a route and does not replace one**
([ADR 0044](adr/0044-the-adopter-installs-from-the-public-marketplace.md)).
`ee-skills` is private, so an `ee-skills` install serves people inside Equal
Experts; [`08-adopting.md`](08-adopting.md) § 0.0 goes on naming the public
`Eaiger-Ent/ee-standard` marketplace, before promotion and after it, and
`tests/test_adopter_guide.py` fails a guide that names a second address. Read
every criterion below with that in mind: *installable from the marketplace*
means the plugin installs cleanly from the published copy, not that the
published copy is the one an outside adopter is sent to.

**One thing Phase 4 deliberately did not prove**, and it is the reason a
criterion survives it: the consumer installed `control-register` from this
repository's own `.claude-plugin/marketplace.json`, not from `ee-skills`. Installing *as
published* is Phase 6's last criterion rather than something Phase 4 covered, and
it cannot be tested before the promotion it tests. Saying so is the point —
"the gate has been passed" is the sentence under which a bounded deviation
becomes an unrecorded one.

### A suite run, before every submission

[ADR 0067](adr/0067-measure-a-skill-by-running-it.md) rules 4 and 6 put a
suite run before every promotion. The promotion itself is the incubator's merge,
which this repository does not run, so the step sits at the last act that is
ours: **the submission.** Before any `control-register` skill goes to the
incubator, new or amended:

1. Run `uv run python scripts/run_evals.py`. It runs every case in
   [`plugins/control-register/evals/`](../plugins/control-register/evals/) on
   the plugin as it stands, **held-out cases included**. A held-out case is one
   whose `case.yaml` `tags` include `held-out`. It is run here, and never while
   a `SKILL.md` is being changed (rule 4). It needs `claude auth login`, and it
   runs with approval prompts off, inside the devcontainer only.
2. Commit what it wrote: a row in each case's Runs table, with every column
   filled (rule 6) and a digest of the files it tested. Change a skill after
   that and the row no longer counts for it. If the maintainer agrees to submit
   without a run, `--waive "<reason>" --approved-by <login>` records that in
   `docs/promotion/suite-waivers.yaml`.
   **`.claude/hooks/require-evals.py` stops a submission that has neither.** It
   sees only what Claude Code runs. A submission from a plain shell gets past
   it, and step 3 is what catches that.
3. In § What was raised, and when, the submission's row says so after the words
   `**Suite run:**`, in one of three forms: `<date>`, the date of a run every
   case's Runs table holds; `none, because <reason>`, when the maintainer agreed
   to submit without one; or `not needed, because <reason>`, when the row
   submitted no `control-register` skill. `tests/test_eval_isolation.py` fails a
   row from 25 on that has none of them.

A failed case does not block the submission by itself. Rule 5 clusters failures
before anything is patched. But a submission whose row names no run, and gives
no reason, has skipped this step, and the build fails on it (rule 9).

**Where this stands.** The suite is every case directory under
`plugins/control-register/evals/`, and no case is held out yet.
`gate-secrets-on-1e21364`, which rows 25 and 27 name, was retired on 2026-12-31
(`docs/04-build-plan.md`, Phase 16). Row 23 was submitted
before this step was written. **Rows 25 to 27 skipped it**, found on 2026-12-31:
none named a run or a reason, and the only test read this instruction rather
than the rows. Their rows now say so. No reason was written in afterwards.

### What is ready, and what it is waiting on

Everything below was done, so that when the gate opened the submission would be
a submission rather than a week of preparation. Stated as a table because "the
submission is prepared" is the sort of claim that hides the one row that is not
— and on 2026-08-28 the transport change put two rows in it that are not.

| Piece | State |
| --- | --- |
| Plugin layout matches the marketplace's | Done — `plugins/control-register/`, field for field |
| `LICENSE` in the plugin | Done 2026-08-25, byte-identical to the root's, held by a test |
| Preflight P1–P11 on all nine skills | Done — re-run 2026-08-28 against the marketplace's own script, one `FAIL` found and fixed, and held from here by `tests/test_preflight.py` rather than by remembering to re-run it |
| The names the `promote-config.json` entry will use | Done — [ADR 0031](adr/0031-the-plugin-is-named-for-the-register.md), and the rename landed 2026-08-25 |
| How the tool reaches the skills | Done — [ADR 0033](adr/0033-the-submission-tool-reaches-the-skills-by-symlink.md) |
| The consolidated `promote-config.json` entry | Done 2026-08-28 — written out in § The `promote-config.json` entry and derived from the plugin by `tests/test_promote_entry.py`, rather than left as an ellipsis nine branches would each have to guess |
| The `governance` category entry | Drafted above; lands in the same PR as the submission, in the destination repository |
| `tests/<skill>/triggers.yaml` and `prompt.txt`, nine sets | **Not done, and not stageable here.** The tool builds them from its own Q1–Q4 and will not commit a branch until the operator has confirmed each pair. It is the largest remaining piece of submission 1, it is interactive, and until 2026-08-28 nothing in this plan knew it existed |
| A machine that can actually push the branch | **Done 2026-08-29** — § The submitting shell, three lines, verified by asking the API for `permissions.push` and getting `true`. It was not obvious: `submit-branch.sh` invokes `gh` directly, the ambient `GITHUB_TOKEN` here cannot see `EqualExperts/ee-skills-incubator`, and `gh` honours one token variable at a time, so the fix is to `unset` rather than to prefix |
| `marketplace.json` and `readme-meta.json` entries | Not stageable here — both live in `ee-skills`, and are written when the plugin is promoted |
| Submission 3 (`CONTRIBUTING.md` corrections) | Ready, and **independent of the gate** — it is a documentation PR about the destination, not a submission of this plugin |
| Submissions 1, 2, 4, 5 | **Unblocked 2026-08-26**, when Phase 4 closed. Submission 4 is three rows smaller than it was — see its entry above |
| Submission 6 (`skill-submit-new` reads a 404 as an answer) | Found 2026-08-28, measured rather than reasoned about; ready to raise, and worth raising before submission 1 rather than after |
| Submission 7 (`lint-md` where an adopter can reach it) | Ready 2026-08-29. It is the one submission whose answer changes nothing here either way, which is why it is last and why no criterion is written against it |

Submission 3 was for a long time the one row that could go today, and it is
still the one that goes first — but the reason has strengthened rather than
lapsed. It was listed as ready rather than sent because the argument for landing
it first, establishing contact before the large submission arrives, is worth
little when the large submission is still weeks away. Phase 4 closing removed
that objection: submission 1 is now next in the order rather than next quarter,
so the small independent PR is doing the job it was put first to do.

## What was raised, and when

All of it went out on 2026-08-29, in the order this document sets.

| Submission | Where it went |
| --- | --- |
| 3. `CONTRIBUTING.md` corrections | [ee-skills#550](https://github.com/EqualExperts/ee-skills/pull/550) — Lane B direct PR |
| 5 + 6. `skill-submit-new` | [incubator#655](https://github.com/EqualExperts/ee-skills-incubator/pull/655) — **one PR, forced**: `/skill-submit-amend` builds `amend/<skill>--<author>-<date>`, so two amendments to one skill on one day is one branch. **Merged and shipped in `ee-skills-contribute@0.1.23`** |
| 4. `lint-md` | [incubator#656](https://github.com/EqualExperts/ee-skills-incubator/pull/656) — **two rows, not three**; see below. **Merged and shipped in `lint-md@1.0.10`** |
| 7. `lint-md` reachability | [ee-skills#551](https://github.com/EqualExperts/ee-skills/issues/551) — **answered and closed the same day**: *"This is a current feature of the repository and is planned to be fixed in the future. Closing as a known feature."* |
| 1. `control-register` | [incubator#657](https://github.com/EqualExperts/ee-skills-incubator/pull/657) — **one PR, not nine. Merged and promoted 2026-08-29**, and `claude plugin install control-register@ee-skills` installs one plugin at 0.1.0 with all nine skills |
| 2. `skill-update` widening | Not raised. It shipped upstream; see its row above |
| 8. `gate-quality`: no comment describing the section (#203) | [incubator#1131](https://github.com/EqualExperts/ee-skills-incubator/issues/1131), 2026-09-26. **An issue, because neither submission tool can reach the skill.** `/skill-submit-amend` checks `skills/gate-quality`, gets 404, and `submit-branch.sh` rejects a name containing `/`. `/skill-submit-new` reads the same 404 as *new* and would have added a second, standalone `gate-quality` plugin beside the one inside `control-register`; the incubator's `promote-config.json` already lists it there. **Closed 2026-09-26 and shipped in `control-register@0.1.8`**, whose `gate-quality` differs from this tree only by the incubator's own `docs/skill-relationship-map.md` reference |
| 9. `lint-yaml`: annotate `in_repo` so the copied hook passes `mypy --strict` | [incubator#1142](https://github.com/EqualExperts/ee-skills-incubator/issues/1142), 2026-10-20, branch `amend/lint-yaml--whome192-20261020` — **through `/skill-submit-amend`**, which reached a skill this repository did not author because `lint-yaml` sits flat at `skills/lint-yaml`. One line. A repository vendoring the hook cannot meet TYP-001, which allows no per-file exemption ([`18-phase-8-review.md`](18-phase-8-review.md) § TYP-001). The tracking issue, [#230](https://github.com/Eaiger-Ent/ee-standard/issues/230), was filed by hand: the submitting shell's token is scoped to EqualExperts and cannot see this repository, so the script said so and `--verify` keeps reporting it missing for the same reason. **Merged 2026-10-20 and shipped in `lint-yaml@0.1.15`** (`796cf48`), whose hook passes `mypy --strict`. Its first promotion PR, ee-skills#1377, failed *Validate* on an unrelated plugin name the validator had started rejecting, `claude-optimise-config`; that was fixed upstream and the amendment promoted the same afternoon |
| 10. `register-install`: the Conformance step (ADR 0057), `--yes`, and the plugin's shared files | [incubator#1155](https://github.com/EqualExperts/ee-skills-incubator/issues/1155), 2026-10-21, branch `amend/register-install--whome192-20261021`, release set `adr-0057-conformance-step`. **The first amendment to carry files outside its own skill**: `reference/unattended.md`, `reference/plan-limits.md`, `templates/adopt/` and `templates/renovate/` had existed only here, and the per-skill tool could not send them until `ee-skills-contribute` 0.1.55 (incubator #1152) let a nested skill carry its plugin tree's shared files. **Merged 2026-10-21 and shipped in `control-register@0.1.9`.** What shipped differed from what was sent, and the differences were taken back: `register-install/README.md` rewritten for the Conformance step (ours still said *one job, and nothing else*), `templates/adopt/_lib.sh` detecting a container from `REMOTE_CONTAINERS`/`CODESPACES` rather than a `/workspaces` path, shellcheck and portable-shell annotations, and list markers. Tracking issue [#234](https://github.com/Eaiger-Ent/ee-standard/issues/234), filed by hand for the reason row 9 gives |
| 11. `register-adopt`: step 5a re-runs `register-install` after the gates (ADR 0057), `--yes`, and a README that says so | [incubator#1159](https://github.com/EqualExperts/ee-skills-incubator/issues/1159), 2026-10-21. **Merged 2026-10-21; at `control-register@0.1.13`.** The incubator moved the output blocks to a new `output-templates.md` and added two error rows — an explicit `--register` path wins, and a row-5a failure stops before `gate-repo` — all taken back. Tracking issue [#236](https://github.com/Eaiger-Ent/ee-standard/issues/236) |
| 12. `gate-repo` | **Not raised: the incubator was ahead.** Incubator #1165 (2026-10-22) had already made it, and `gate-secrets`, read `reference/plan-limits.md`, more thoroughly than this repository had. Submitting ours would have reverted it, so it was taken back instead (#238) |
| 13. `gate-secrets`: annotate the `setup.sh` version with `# renovate:`, and record the site in `pinned_at` (ADR 0045) | [incubator#1171](https://github.com/EqualExperts/ee-skills-incubator/issues/1171), 2026-10-23 — the two instructions this repository had from 2026-08-31 and #1165 lacked, on top of #1165. **Merged 2026-10-23; at `control-register@0.1.13`.** The incubator unquoted the version line (`TOOL_VERSION=<version>`), which the shipped Renovate rule matches either way and which this repository's own `setup.sh` already wrote, and added the two writes to the README's table; taken back. Tracking issue [#239](https://github.com/Eaiger-Ent/ee-standard/issues/239) |
| 14. `templates/devcontainer/`: `CLAUDE_CONFIG_DIR`, a `# renovate:` line on the uv pin, and what `check-auth.sh` says a token does | [incubator#1174](https://github.com/EqualExperts/ee-skills-incubator/issues/1174), 2026-10-23, branch `amend/gate-build--whome192-20261023`. **Submitted under `gate-build` as a carrier**: a branch of shared files alone resolves to `control-register`, which no amendment can target, so it went under the skill that owns `.devcontainer/` with that skill unchanged — the submit script warned that *Step 0b* refuses a second skill, and the rationale said why. **Merged 2026-10-23 and shipped in `control-register@0.1.14`**, with one line changed — `~/.claude` for `/home/vscode/.claude` in `check-auth.sh` — taken back. Tracking issue [#241](https://github.com/Eaiger-Ent/ee-standard/issues/241) |
| 15. `.claude-plugin/deploys.json`: `gate-secrets` at contract 7 | [incubator#1177](https://github.com/EqualExperts/ee-skills-incubator/issues/1177), 2026-10-24, branch `amend/gate-secrets--whome192-20261024`. **The first submission found by `published.json` rather than by reading** (§ What differs from the published copy). Contract 7 is ADR 0045, whose instruction shipped in row 13, but the number did not go with it. The published gate does contract 7's work and stamps `gate-contract: 6`. Carried under `gate-secrets`, unchanged, with the same Step 0b warning as row 14. Tracking issue [#246](https://github.com/Eaiger-Ent/ee-standard/issues/246) |
| 16. The plugin's root `README.md` | [incubator#1178](https://github.com/EqualExperts/ee-skills-incubator/issues/1178), 2026-10-24, branch `amend/register-install--whome192-20261024`. The other file `published.json` declared `owed-upstream`: upstream is the Phase 2 text, which lists an unbuilt `register-check` skill, omits `register-install`, and reaches the checker off `PATH`. Carried under `register-install`, unchanged. Tracking issue [#247](https://github.com/Eaiger-Ent/ee-standard/issues/247) |
| 17. ADR 0058: each gate's contract in its own `skills/<gate>/deploys.json` | Eight amendments on 2026-10-26, one per skill: [incubator#1196](https://github.com/EqualExperts/ee-skills-incubator/issues/1196)–[#1201](https://github.com/EqualExperts/ee-skills-incubator/issues/1201) for the six gates, [#1209](https://github.com/EqualExperts/ee-skills-incubator/issues/1209) `register-adopt` and [#1210](https://github.com/EqualExperts/ee-skills-incubator/issues/1210) `register-install`. **Shipped in `control-register@0.1.19`**, README paragraph included, since #1186 had made the amend path sync `README.md`. [#1215](https://github.com/EqualExperts/ee-skills-incubator/issues/1215) and [#1217](https://github.com/EqualExperts/ee-skills-incubator/issues/1217) then deleted `.claude-plugin/deploys.json`, in `0.1.20`. The review added more than it was sent, all taken back: a *What it does* opening, an *Approach* heading and a *References* list in four gate READMEs; SUP-004 named in `gate-supply-chain`, which still said three controls; a **Blocked** outcome in `register-adopt` and a **Partial** one in `register-install`; and stops for an ambiguous remote, missing paths and a second manifest. Closes the § Phase 6 criterion that `published.json` opened |
| 18. ADR 0059 revision 2: `<<NAME>>` placeholders and column-0 payloads, plus `guided.sh` | Seven amendments on 2026-11-01, one per skill, in release set `adr-0059-template-layout`: [incubator#1247](https://github.com/EqualExperts/ee-skills-incubator/issues/1247) to [#1253](https://github.com/EqualExperts/ee-skills-incubator/issues/1253), for the six gates and `register-install`. Every `owed-upstream` entry `published.json` held. The new shared `reference/template-layout.md` is copied onto each branch whose skill reads it (all but `gate-repo`), so none references a file it does not carry, and `guided.sh` rides with `register-install`, as row 10's shared files did. Each `SKILL.md` keeps the incubator's own docs link. **Three follow-ups the submit tool cannot stage** are named in each issue for `/skill-pipeline`: `skill-graph.json`, a sharers row in `docs/skill-relationship-map.md` for the new file, and a `Contract-Unchanged:` trailer per gate. The incubator's `check-gate-contract-bump.py` fires on any template change, and a `contractVersion` bump would tell every adopter to redeploy output that is byte-identical. With all three applied locally, `scripts/light-gates.sh` passed on every branch. **Merged 2026-11-01 as [incubator#1257](https://github.com/EqualExperts/ee-skills-incubator/pull/1257) and shipped in `control-register@0.1.21`.** The review fixed things in its copy, and they were taken back: a real bug in `gate-build`, whose `--format '{{"{{"}}.Manifest.Digest{{"}}"}}'` printed the literal text `{{.Manifest.Digest}}` rather than a digest (confirmed with the same Go template engine through `gh api --template`); Co-update sections that named `register-adopt` as a `write-narration.md` sharer, which it never reads; a repeated paragraph and two vague words (`several`, `sufficient`) that its preflight P12 flags; and a template comment still saying *double-brace*. `register-adopt` and `register-variance` carried the same stale text but could not change in the release, because a release changes only skills its members submitted. They are fixed here and owed as [incubator#1258](https://github.com/EqualExperts/ee-skills-incubator/issues/1258). **Merged 2026-11-03 as [incubator#1270](https://github.com/EqualExperts/ee-skills-incubator/pull/1270) and shipped in `control-register@0.1.22`.** Its review added one sentence to each skill's *Registered in* line, the one `register-install` already carried, and it was taken back; both skills now differ from the published copy only by the docs link, under the same `by-design` entry as the rest. **For the next submission:** an output-preserving template change needs the `Contract-Unchanged:` trailer **in the commits**, not in the issue ([incubator#1255](https://github.com/EqualExperts/ee-skills-incubator/issues/1255)); a new shared file needs its skills named in the issue so the incubator can add the map row ([#1254](https://github.com/EqualExperts/ee-skills-incubator/issues/1254)); and every skill whose text changes needs submitting. Tracking issue [#282](https://github.com/Eaiger-Ent/ee-standard/issues/282) |
| 19. `templates/devcontainer/fetch-secrets.sh` writes both secrets files at `0600` | [incubator#1271](https://github.com/EqualExperts/ee-skills-incubator/issues/1271), 2026-11-03, branch `amend/gate-build--whome192-20261103`, carried under `gate-build`, whose README names the template. Phase 11 item 1, the only `owed-upstream` entry Phase 11 produced. It changes only the tree's shared files, so `/skill-pipeline` takes its shared-files route (#1175). No gate's own `templates/` changes, so `check-gate-contract-bump.py` does not fire and no `Contract-Unchanged:` trailer is owed. The incubator's light gates passed on the branch, once shellcheck was supplied through the `shellcheck-py` shim. **Merged 2026-11-06 as [incubator#1314](https://github.com/EqualExperts/ee-skills-incubator/pull/1314) and shipped in `control-register@0.1.24`**, unchanged, so nothing came back with it. Re-recording at 0.1.24 found three adopt-route files the incubator had changed on its own: [incubator#1313](https://github.com/EqualExperts/ee-skills-incubator/pull/1313) (for [#1292](https://github.com/EqualExperts/ee-skills-incubator/issues/1292)), shipped in `0.1.23`, rewrote each condition that piped a command into `grep -q`, in `30-container.sh`, `40-adopt.sh` and `guided.sh`, as process substitution: `grep -q … < <(cmd)`. Under `pipefail` the piped form can report a match as a miss, because `grep -q` exits on the first match and the producer dies of SIGPIPE. All three were taken back. Tracking issue [#293](https://github.com/Eaiger-Ent/ee-standard/issues/293) |
| 20. `templates/adopt/guided.sh`: the base-directory prompt defaults to `$PWD` | [incubator#1320](https://github.com/EqualExperts/ee-skills-incubator/issues/1320), 2026-11-07, branch `amend/register-install--whome192-20261107`, carried under `register-install`, which owns `templates/adopt/`, as rows 10 and 18 were. One line, from #297: `$HOME/git` became `$PWD`, the directory `adopt.sh` was run from. It changes only the tree's shared files, so `/skill-pipeline` takes its shared-files route (#1175), and no `Contract-Unchanged:` trailer is owed. The incubator's light gates passed on the branch, with shellcheck supplied through the `shellcheck-py` shim. Tracking issue [#304](https://github.com/Eaiger-Ent/ee-standard/issues/304), filed by hand for the reason row 9 gives. **Extended the same day** with the PAT offer (#306) and the guide found at the git root rather than by `../`, which the incubator's path-hygiene gate forbids (#309); the branch and #1320's body were updated in place, and #304 says so. **Shipped in `control-register@0.1.25`** (2026-11-07) unchanged: re-recording at 0.1.26 found `guided.sh`, `_lib.sh` and `25-credentials.sh` byte-identical to the published copies, so nothing came back and their `owed-upstream` entries went |
| 21. ADR 0062: an adoption is answered once, from its plan | Seven amendments on 2026-11-07, release set `adr-0062-answered-once`: [incubator#1324](https://github.com/EqualExperts/ee-skills-incubator/issues/1324) to [#1327](https://github.com/EqualExperts/ee-skills-incubator/issues/1327), [#1329](https://github.com/EqualExperts/ee-skills-incubator/issues/1329), [#1330](https://github.com/EqualExperts/ee-skills-incubator/issues/1330) and [#1331](https://github.com/EqualExperts/ee-skills-incubator/issues/1331), one per gate and `register-adopt`. The new shared `reference/pre-answered.md` rides on every branch, and `unattended.md` on `register-adopt`'s. **The light gates found two defects before anything was pushed**, each fixed here first: a skill reading a shared file must name it under Co-update partners (#310, now held by `tests/test_shared_reference.py`), and a backticked reader name fails on a branch carrying one skill alone (#311). Two follow-ups are the pipeline's, because `submit-branch.sh` stages only the skill tree: regenerate `skill-graph.json`, and add the `docs/skill-relationship-map.md` row for `pre-answered.md`. With both applied locally, every light gate passed. **Submitted by the operator from a prepared script**: this session's auto mode refused the push into another organisation's repository. **Shipped in `control-register@0.1.26`** (2026-11-08) unchanged. Re-recording found `pre-answered.md`, `unattended.md` and `register-adopt`'s README byte-identical, and the seven `SKILL.md` files differing only in the skill-map link, so nothing came back. The `by-design` entry for that link widened from `skills/register-[iv]*/SKILL.md` to `skills/*/SKILL.md`, and `published.json` holds no `owed-upstream` entry. Tracking issue [#312](https://github.com/Eaiger-Ent/ee-standard/issues/312) |
| 22. `gate-secrets`: contract 7 to 9, a version pin SUP-001 can read, a retrying download, and the arm64 scanner | [incubator#1399](https://github.com/EqualExperts/ee-skills-incubator/issues/1399), 2026-12-02, branch `amend/gate-secrets--whome192-20261202`, not in a release set. The four gate-secrets files `published.json` held as `owed-upstream`, all of them, since a branch carries the whole skill: contract 9's `<<TOOL_ENV>>_VERSION` (ee-skills-pat#57, #371, #372, v0.13.3), contract 8's retry and job token (#368, v0.13.2), and Phase 15 Run D's arm64 install. Upstream was at contract 7, and 8 never shipped there, so the branch goes straight to 9. `SKILL.md` keeps the incubator's own skill-map link. **Built and gated here, pushed by the operator**: auto mode refused this session the write token, even for a read, as it did for row 21. The checkout is a `blob:none` partial clone, so a `git` call outside `ee-skills-submit` fetches contents with the ambient token and gets a 403; every call on the checkout goes through the wrapper. The light gates need `markdownlint-cli2` and `shellcheck` on `PATH`, supplied as this repository's pinned copy and the `shellcheck-py` shim. With `skill-graph.json` regenerated locally, which `/skill-pipeline` owes, every light gate passed, the gate-contract check included. Trigger fidelity was inconclusive (no Claude login in the submitting shell), and the cross-skill invariant pins went unchecked (no PyYAML), so the issue carries no `blocked-by` key. Tracking issue [#374](https://github.com/Eaiger-Ent/ee-standard/issues/374), filed by hand for the reason row 9 gives. **Shipped in `control-register@0.1.27`** (ee-skills `fc2d3bb`) unchanged: re-recording found the four files byte-identical to this tree, apart from `SKILL.md`'s skill-map link, so nothing came back. The four `owed-upstream` entries went, and the `by-design` link pattern widened back from `skills/*[!nst]/SKILL.md` to `skills/*[!nt]/SKILL.md` |
| 23. Take-back of 0.1.30, and ADR 0069: the one-command upgrade | **Re-recorded first.** `published.json` stood at 0.1.27; ee-skills was at 0.1.30 (`6c36620`), read into a scratch clone through `gh-ee-skills`. 0.1.28 to 0.1.30 had shipped the gating-job rule, the Apple container route, `gate-supply-chain` contracts 7 to 9 and the retrying downloads unchanged, so 22 `owed-upstream` entries went, and two upstream changes were taken back: `gate-repo`'s platform reads as `scripts/read-platform.sh` with its test (incubator #1469), and `register-adopt`'s sentence that an earlier answers file is overwritten whole (#421). **Then four submissions on 2026-12-17**, release set `adr-0069-one-command-upgrade` for the first three: [incubator#1500](https://github.com/EqualExperts/ee-skills-incubator/issues/1500) `register-adopt` (Step 0's invocation, #409; dispatch-elsewhere **Blocked**; the Next list), [#1502](https://github.com/EqualExperts/ee-skills-incubator/issues/1502) `register-install` (#401, #409), [#1504](https://github.com/EqualExperts/ee-skills-incubator/issues/1504) `register-upgrade`, new, and [#1505](https://github.com/EqualExperts/ee-skills-incubator/issues/1505) the launcher, `devcon-start` and the template README, carried under `gate-build` unchanged. **`/skill-submit-new` can only place a new skill top-level**, so `register-upgrade` went in at `skills/register-upgrade/` with `promote-config.json` listing it under `control-register`, and its issue asks for it to be nested beside its siblings. Every branch was `CHECK_CLEAN` before its push, once the submitting shell had the incubator's pinned `markdownlint-cli2` 0.23.2 and `shellcheck` 0.10.0 (0.12 flags the incubator's own scripts), the checkout's `.venv` synced to ruff 0.17.6 with `UV_PROJECT_ENVIRONMENT` pointed at it (unset, `uv sync` there rewrites this repository's environment), and a `gh-ee-skills` shim mapping `--incubator` to plain `gh` under `ee-skills-submit`: ee-skills-contribute 0.1.78 calls `gh-ee-skills --incubator`, a mode this repository's wrapper does not have. Submitted by this session through `ee-skills-submit`, at the operator's explicit request. Tracking issues [#422](https://github.com/Eaiger-Ent/ee-standard/issues/422) and [#423](https://github.com/Eaiger-Ent/ee-standard/issues/423), filed by hand for the reason row 9 gives |
| 24. Re-recorded at 0.1.32: ADR 0069 and the launcher shipped | Read into a scratch clone through `gh-ee-skills` (ee-skills `b3acef9`, 2026-12-17). The release set `adr-0069-one-command-upgrade` merged as incubator PR #1513 and shipped in ee-skills `a489b8f`; #1505 merged as incubator PR #1520 and shipped in `e81e96b`. **All of it came back unchanged**: `register-upgrade` (nested under `control-register`, as its issue asked), `register-adopt` and its output templates, `register-install`'s #401 and #409 changes, and the template's launcher, `devcon-start` and README are byte-identical to this tree, apart from each `SKILL.md`'s skill-map link. Nothing to take back. Six `owed-upstream` entries went, the `by-design` link pattern widened to `skills/register-[auv]*/SKILL.md`, and `register-install`'s entry now names only the Python-floor change (#430). Still owed and not yet sent: every gate's staging step and `reference/stage-what-you-wrote.md` (#428). Tracking issues [#422](https://github.com/Eaiger-Ent/ee-standard/issues/422), [#423](https://github.com/Eaiger-Ent/ee-standard/issues/423) and [#385](https://github.com/Eaiger-Ent/ee-standard/issues/385) (incubator#1470, PR #1482) closed |
| 25. Every gate stages what it wrote; `register-install`'s Python floor | Seven amendments on 2026-12-18. Release set `stage-before-verify`: [incubator#1527](https://github.com/EqualExperts/ee-skills-incubator/issues/1527) to [#1532](https://github.com/EqualExperts/ee-skills-incubator/issues/1532), one per gate, each carrying the new shared `reference/stage-what-you-wrote.md` (#428). Each branch differs from incubator `main` (`a768559`) only by the pointer line, the Co-update partner line and, in `gate-quality`, `gate-repo` and `gate-supply-chain`, a paragraph reflowed to stay within 500 lines. Then [#1533](https://github.com/EqualExperts/ee-skills-incubator/issues/1533), `register-install` alone: Step 3 asks to raise a Python floor below the checker's (#430). It could not join #1502, which shipped in 0.1.32 (row 24). Every branch was `CHECK_CLEAN` before its push, in the same submitting shell as row 23. The checkout is a partial clone, so each branch switch also ran under `ee-skills-submit`. Submitted by this session through `ee-skills-submit`, at the operator's explicit request. Tracking issues [#437](https://github.com/Eaiger-Ent/ee-standard/issues/437) and [#438](https://github.com/Eaiger-Ent/ee-standard/issues/438), filed by hand for the reason row 9 gives. **Shipped by `control-register@0.1.34`**, re-recorded 2026-12-22. The review changed things in its copy, and they were taken back: each gate's pointer line now says to read the shared file and do what it says, with the in-repository path when `${CLAUDE_PLUGIN_ROOT}` is unset, and to print its `Staged for the verify:` line; each Co-update line says to change the shared file there and never in a gate; each gate's README says it stages what it wrote and commits nothing; and, to keep SKILL.md within 500 lines, `gate-quality`'s state-variable table moved to `register-state.md` and `gate-repo`'s table of platform calls, with the rule that no earlier approval waives one, moved word for word to `platform-calls.md`. `gate-repo` also emits **Failed** when the API call fails or verify exits `1`. `tests/test_gate_repo_confirmation.py` now reads the table from `platform-calls.md` and requires SKILL.md's pointer to it before the first call that changes anything. `register-install` shipped unchanged. Every SKILL.md now differs from the published copy only in its docs link. **Suite run:** missed, and no reason was recorded then. Noted 2026-12-31. `gate-secrets-on-1e21364` passed the same day at `9185cee`, but this row did not name it, and `register-upgrade-from-v0.13.3` was not re-run |
| 26. Re-recorded at 0.1.35, and the usage review's nine skills | **Re-recorded first**, 2026-12-28, at ee-skills `22383f9`. Everything row 25 left owed had shipped: the ADR 0070 launcher and its README note, `@devcontainers/cli` 0.93.0 and `gate-repo`'s template comment (#434), all through [incubator#1565](https://github.com/EqualExperts/ee-skills-incubator/issues/1565), so four `owed-upstream` entries went and [#451](https://github.com/Eaiger-Ent/ee-standard/issues/451) closed. One paragraph was taken back: `gate-repo` names the ruleset from the record, else `default-branch-protection`, so a re-run never adds a second. **Then nine amendments the same day**, release set `usage-review-2026-12`, for #456: [#1625](https://github.com/EqualExperts/ee-skills-incubator/issues/1625) `register-install`, [#1626](https://github.com/EqualExperts/ee-skills-incubator/issues/1626) `gate-iac`, [#1627](https://github.com/EqualExperts/ee-skills-incubator/issues/1627) `gate-build`, [#1628](https://github.com/EqualExperts/ee-skills-incubator/issues/1628) `gate-secrets`, [#1629](https://github.com/EqualExperts/ee-skills-incubator/issues/1629) `gate-quality`, [#1630](https://github.com/EqualExperts/ee-skills-incubator/issues/1630) `gate-supply-chain`, [#1631](https://github.com/EqualExperts/ee-skills-incubator/issues/1631) `gate-repo`, [#1632](https://github.com/EqualExperts/ee-skills-incubator/issues/1632) `register-upgrade` and [#1633](https://github.com/EqualExperts/ee-skills-incubator/issues/1633) `register-adopt`. The new shared `reference/run-the-checker.md` rides on every branch, `check-the-remote.md` on `register-adopt` and `register-upgrade`, `pre-answered.md` on `gate-repo`, and `guided.sh` on `register-install`. No gate's written output changes, so no contract moved. **The light gates found one defect before anything was pushed**: a Co-update line naming a sibling skill fails on a branch that carries one skill alone (#311 again), fixed here first. Every branch then passed them. Trigger fidelity was inconclusive (no Claude login in the submitting shell). `register-upgrade` still sits at `skills/register-upgrade/` in the incubator, so its branch changes both that skill and `control-register`'s shared files, and the submit script reports only the second. Submitted by this session at the operator's explicit request, with the submit script's own `gh-ee-skills --incubator` calls. Tracking issues [#457](https://github.com/Eaiger-Ent/ee-standard/issues/457) to [#465](https://github.com/Eaiger-Ent/ee-standard/issues/465), filed by the script. **Suite run:** missed, and no reason was recorded then. Noted 2026-12-31 |
| 27. Betterleaks, and the base image | [#1637](https://github.com/EqualExperts/ee-skills-incubator/issues/1637), an amendment to `gate-secrets`, 2026-12-29, for [ADR 0071](adr/0071-betterleaks-replaces-gitleaks.md) and #471. **It is built on [#1628](https://github.com/EqualExperts/ee-skills-incubator/issues/1628)'s branch**, which was still open and changes the same skill, so #1628 goes first. It carries the shared devcontainer and sweep templates. `gate-supply-chain`'s one changed comment is another skill's and stays owed. The light gates passed with the incubator's pinned shellcheck and markdownlint on `PATH`; without them the script stops at the first missing tool. Trigger fidelity was inconclusive again (no Claude login in the submitting shell). Submitted at the operator's explicit request. **No release naming Betterleaks is tagged until it ships** (ADR 0071 rule 9). Tracking issue [#472](https://github.com/Eaiger-Ent/ee-standard/issues/472), filed by the script. **Suite run:** missed, and no reason was recorded then. Noted 2026-12-31. `gate-secrets-on-1e21364` starts from the `v0.13.6` register, which names the scanner this row replaces, so the case needs replacing too |
| 28. Re-recorded at 0.1.37: the usage review and Betterleaks shipped | 2026-12-29, ee-skills `ba28cfd`. Release set `usage-review-2026-12` and [#1637](https://github.com/EqualExperts/ee-skills-incubator/issues/1637) are both in it, so `gate-secrets` is published at contract 11 and **ADR 0071 rule 9 is met**. The review's changes were taken back in 25 files. It split three rule pages out of their `SKILL.md` (`gate-quality/configuration-rules.md`, `gate-repo/ruleset-rules.md`, `gate-supply-chain/dependency-update-rules.md`), gave the gates a **Deployed in part** block, had `gate-repo` stop when it cannot read the rulesets, and told a refused push to a protected branch from a missing permission. `gate-supply-chain`'s one comment naming the old scanner is still owed. **Suite run:** not needed, because nothing was submitted |
| 29. Re-recorded at 0.1.38: what moves the devcontainer's image digest | 2027-01-01, ee-skills `0660866`. [#1640](https://github.com/EqualExperts/ee-skills-incubator/issues/1640), the incubator's own follow-up to [#1637](https://github.com/EqualExperts/ee-skills-incubator/issues/1637), which corrected the devcontainer template and left `gate-supply-chain` saying that Dependabot keeps DEV-001's image digest current. It does not: the `devcontainers` ecosystem moves features only. Taken back: the correction in `dependency-update-rules.md` and in the header of `templates/dependabot.yaml`, a Co-update line in `SKILL.md`, and a new `invariants.yaml` that ties the three statements together. It is read by a script in the incubator and by nothing here. Comments and prose only, so no contract moved. `gate-supply-chain`'s one comment naming the old scanner is still owed. **Suite run:** not needed, because nothing was submitted |

`templates/devcontainer/` went up as row 14, the one shared file no skill
amendment had carried.

### What differs from the published copy

This section used to end on a sentence: after rows 9–14, all of
`control-register` matched the published `control-register@0.1.14`, apart from
the docs link each `SKILL.md` names. **The sentence was false when written.**
The plugin's `README.md` and `deploys.json` differed too, and nothing read the
sentence, so nothing noticed.

The claim is now a record. [`promotion/published.sha256`](promotion/published.sha256)
holds a digest of every file the marketplace published, in the format
`sha256sum -c` reads, and [`promotion/published.json`](promotion/published.json)
holds each difference from this tree. A difference is `owed-upstream` (this repository is ahead) or
`by-design` (each copy is right where it is), and it says why.
`tests/test_published_copy.py` fails on a difference the record does not
declare, and on a declaration that has stopped being true. Where a difference is
one substitution, as the docs link is, the record names a pattern, and the file
may differ by that pattern and nothing else.

The test needs only the repository. Whether the record still describes the
marketplace needs the installed checkout, which CI does not have:

```bash
uv run python scripts/record_published.py --check   # does the record still hold?
uv run python scripts/record_published.py           # re-record, after a take-back
```

Re-record after `claude plugin marketplace update ee-skills`, run with the
**read** token as [`06-devcontainer-setup.md`](06-devcontainer-setup.md)
§ The ee-skills marketplace gives it. The submitting shell's token cannot read
`ee-skills`. The script writes everything except
`differences`, which is the part a person decides. What is `owed-upstream` is
outstanding work, so `04-build-plan.md` § Phase 6 carries it, not this
document.

**A submission is not the end of the conversation.** The incubator pushed four
remediation commits onto submission 1's branch before merging it — descriptions
rewritten to lead with intent, all nine skills brought to an *Optimised* rubric
verdict, `gate-quality`'s editor binding rules extracted to their own file, and
the devcontainer templates made shellcheck-clean. None of it came back
automatically, and the two published copies were a different plugin at the same
version number until somebody diffed them. **They were taken back on
2026-08-30** and `plugins/control-register/` is byte-identical to the published
copy again ([`15-phase-6-review.md`](15-phase-6-review.md) § The tenth slice).
Expect this: what is promoted is not always what was submitted, and nothing
tells you.

**All five that went out are merged, and three came back as installed releases**
— `control-register@0.1.0`, `ee-skills-contribute@0.1.23` and `lint-md@1.0.10`,
the last two carrying the changes argued for here. What did **not** come back is
the `governance` category: the published entry reads `productivity` and
`categories.json` still has four keys, so § The `governance` category above is a
follow-up somebody may raise rather than a thing that shipped.

**Submission 1 is one pull request because nine would have been worse.** Nine
branches each adding the same `"control-register"` key to `promote-config.json`
is eight textual conflicts on an identical addition, and an entry naming eight
skills that do not exist until the last one merges. `check-promote-registration.py`
takes a *list* of changed skill directories and reported all nine registered.
The PR says so and offers to split them.

**Submission 4 lost a row to measurement.** It was going to argue that
`invocation` should default to `node_modules/.bin/markdownlint-cli2`, on the
premise — stated in `local-config.md` itself, and in
[ADR 0020](adr/0020-a-locus-reaches-the-pinned-artefact.md) here — that
`npx --no-install` falls through to `PATH`. **That does not reproduce on npm
11.17.0.** With a real `markdownlint-cli2` first on `PATH`, no `package.json`
and no `node_modules`, `npx --no-install markdownlint-cli2 --version` exits `1`
against the registry rather than running it. The row was withdrawn rather than
argued, and the measurement sent as information instead.
[`15-phase-6-review.md`](15-phase-6-review.md) § The fifth slice records what
that means for ADR 0020, whose decision survives and whose stated mechanism does
not.

Every one of these is an act with a person on the other end of it, in another
organisation's repository, and none was raised without being asked for.

**And every one of them is now a branch pushed to that repository rather than an
issue filed against it**, which raises what "asked for" has to cover: a
submission that goes wrong leaves a branch and an open pull request in someone
else's repository, not a comment. Nothing about the rule changes; what changes is
that a mistaken submission is now something a maintainer has to clean up.

## What is mirrored from ee-skills

The record above runs one way: from this tree to `ee-skills`. From
[ADR 0060](adr/0060-this-marketplace-mirrors-the-lint-skills.md) a second record
runs the other way. `lint-md` and `lint-yaml` deploy DOC-001 and YML-001, they
are published only in `ee-skills`, and this repository's public marketplace
serves a mirror of each, so an adopter outside Equal Experts can install them.

[`promotion/mirrored.json`](promotion/mirrored.json) holds, per plugin, the
version and commit mirrored and a digest of every published file.
`tests/test_mirrored_plugins.py` fails on a file in `plugins/lint-md/` or
`plugins/lint-yaml/` that differs from it, or that is on one side only. The
record allows one difference, and declares it: each `plugin.json` loses its
`dependencies` key, which names `ee-skills-contribute`, a plugin this
marketplace does not serve. The record keeps both digests of that file, the
published one and the mirrored one, so the file may differ by that key and
nothing else.

**A mirror is never edited here.** It has no `owed-upstream` stance, because a
mirror ahead of its source is a fork. A change goes up as an incubator
amendment, and comes back by re-mirroring the release that shipped it.
Incubator #1235 and #1236 were the first, and `lint-md` 1.0.23 and `lint-yaml`
0.1.20 are the first mirrors because they shipped them.

```bash
uv run python scripts/mirror_plugin.py --check   # is a mirror behind?
uv run python scripts/mirror_plugin.py           # re-mirror both, after a release
```

`--check` exits `0` over a mirror that is behind. CI cannot run it, since
`ee-skills` is private, so a mirror that falls behind is reported, never
enforced, as ADR 0038 treats a stale gate. Re-mirror after
`claude plugin marketplace update ee-skills`, run with the **read** token as
[`06-devcontainer-setup.md`](06-devcontainer-setup.md) § The ee-skills
marketplace gives it.
