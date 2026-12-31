# ADR 0067: Measure Skills by Running Them, Outside Any Gate

**Status:** Accepted
**Date:** 2026-12-13
**Revision:** 4

## Background

Every gate in `plugins/control-register/skills/` is a document a model follows.
What this repository tests about a gate is everything except that. The deploy
tests (`tests/test_gate_*_deploy.py`) render a gate's shipped templates with
the register's values, drop them into a throwaway repository, and check that
`register-check` accepts them and rejects each one removed. They are thorough,
and they say plainly what they leave out. `tests/test_gate_quality_deploy.py`:

> What is *not* proved is that a model follows the prose in `SKILL.md` — no
> test can establish that.

The one place a skill is run automatically is the incubator's submission smoke test
(`docs/promotion/fixtures/README.md`). It runs `claude -p` in an empty
repository with no `controls.yaml`, so every gate stops at its own pre-flight,
and its only assertion is that the reply is not `Unknown command`. It proves the
skill is reachable. It does not prove that it deploys anything.

So the question *does `/gate-secrets`, run by a model on a real repository,
leave that repository conformant?* is answered today by an adopter running it
and reporting back. Phase 8 of `docs/04-build-plan.md` is the one time that has
been done deliberately: the Craft trial repository was adopted through the gate
skills and used for four weeks, and what it found took a review document to
record. Each finding was fixed in prose, in the register or in the checker, and
none became a case that would run the skill again and catch the same regression
next time.

Two other questions have no measurement behind them either:

- **Which model a skill can be trusted to.**
  [ADR 0023](0023-smallest-model-a-task-can-be-trusted-to.md) sets a floor for
  each class of task, and AGT-001 checks that each sub-agent definition declares
  a model at or above its floor. It cannot check that the floor is right. A
  class floor is a judgement, and nothing has measured a gate run on `sonnet`
  against the same gate run on `opus`.
- **Whether a model upgrade broke anything.** When the session model changes,
  every gate's behaviour can change with it. The register does not move, the
  deploy tests do not move, and nothing notices.

Two things on 2026-12-13 turned that gap from a known limitation into a
decision. A review of how Anthropic's engineers build agents (see References)
named measuring an agent against frozen real inputs as the practice this
repository lacks. And the gap had become measurable, because Claude Code now
ships a harness for exactly this: `claude plugin eval`, which
runs a plugin's eval cases on the operator's own machine and credentials. Each
case is a prompt with graders, an optional scaffold script that builds the
starting state, a number of runs per case, a model override and a cost ceiling.
Anthropic's forward-deployed engineering team describes the discipline that
makes such a suite worth having (see References): build cases from snapshots of
the real systems the agent reads, freeze the inputs as the agent sees them,
prefer code-based graders wherever the answer can be matched, keep a held-out
set, read and cluster the failed transcripts before changing any instructions,
and re-run the suite on every model upgrade.

This repository already has the hardest part of that, and it has it by
construction. The grader is the checker. Enforcement is never Claude, so the
verdict on whether a skill did its job does not have to be a model's opinion
either.

## Alternatives Considered

### Option 1: Change nothing

Keep the deploy tests and the smoke test, and keep learning about skill
behaviour from adopters.

**Pros:** No new machinery and no token spend. The deploy tests already prove
that what a skill *ships* is correct, which is the deterministic half and the
half that can be held in CI.
**Cons:** The other half stays unmeasured, and the build plan shows what that
costs: each regression in how a model reads a `SKILL.md` is found on someone
else's machine, after a release. ADR 0023's floors stay unfalsifiable, and a
model upgrade stays a leap of faith for every skill at once.

### Option 2: Make skill behaviour a control

Add a register entry whose verify block runs the eval suite, at `warn` under
[ADR 0061](0061-a-rung-below-blocking-never-sets-the-exit-code.md) so that it
sets no exit code, and run it in CI beside `register-check`.

**Pros:** It is visible on every run and has an owner, a rung and a
`review_by`, like every other thing this repository cares about.
**Cons:** It makes a model's run part of a conformance verdict, which is the one
thing "enforcement is never Claude" exists to forbid. Even at `warn` the result
is non-deterministic, so the same commit can print different verdicts. ADR 0016
has no exit code for that, because `3` means *unverified*, not *verified
differently this time*. It also puts an Anthropic credential and a per-run token
bill into every adopter's CI. No control has ever required a credential from
outside the code host, and
[ADR 0022](0022-a-platform-token-ci-carries.md) shows how much had to be settled
before CI could carry even one platform token.

### Option 3: An eval suite graded by a model against each skill's own prose

Write cases with `type: llm` graders that read each `SKILL.md` as the rubric and
judge whether the transcript followed it.

**Pros:** It is cheap to write, needs no fixture repositories, and is the
harness's default shape.
**Cons:** The grader is then a second model reading the same prose the first
one misread, and agreement between two readings of one document is not
evidence that the document works. It also grades the transcript rather than the
repository the skill leaves behind, which is the thing an adopter keeps. A model
grader belongs where no code can decide, and here code can decide.

### Option 4: An eval suite graded by `register-check`, run on demand, outside the conformance run

Run each skill under `claude plugin eval` against a frozen starting repository,
then grade the repository it leaves with `register-check`: the verdict for each
control the skill deploys, the exit code, and the provenance stamp. Keep the
suite, its cases and its recorded results in this repository, and run it by hand
or on a schedule, never as part of a conformance run.

**Pros:** The grader is deterministic and already trusted, so a pass means the
same thing it means everywhere else here. The suite measures the half the deploy
tests disclaim, and gives ADR 0023's floors and every model upgrade something to
be checked against. Nothing reaches an adopter's CI or exit code.
**Cons:** It costs tokens on every run and needs an operator's credential. A
scheduled run is still a run nobody is obliged to read. Frozen repositories have
to be built and kept, and a public repository cannot hold an adopter's tree.

## Decision

**We will measure each skill by running it under `claude plugin eval` against
frozen starting repositories, graded by `register-check`, and we will never let
that measurement set an exit code, fail a build or enter `controls.yaml`.**

This is Option 4. Option 2 would make a model's run part of a conformance
verdict, which "enforcement is never Claude" forbids, and Option 3 would grade
one reading of a `SKILL.md` with a second reading of the same prose. Option 1
leaves every regression to be found on an adopter's machine, after a release.
Option 4 is the only one whose pass means what a pass means everywhere else
here. Its rules:

1. **The grader is `register-check`.** A case passes when the repository the
   skill leaves behind gets the verdicts the case names for the controls that
   skill deploys, and carries a provenance stamp whose `gate-contract` is the
   gate's own `deploys.json` `contractVersion` and whose `register-contract` is
   the register's current one. A `type: llm` grader is permitted only for what no code can decide,
   such as whether a refusal was stated rather than silent, and never carries
   more weight than the code graders in the same case.
2. **Inputs are frozen as the skill sees them.** Each case's scaffold builds its
   starting repository from a named commit and a named register contract,
   recorded in the case, and does no cleaning or trimming. Changing a case's
   inputs is a new case, so that two runs either side of the change are never
   compared as one.
3. **Starting repositories are real and public, or built for the purpose and
   say so.** The first source is this repository's own history.
   `1e21364`, the commit before secret scanning was wired here, is a real tree
   with no SEC-001 gate. Every later adopter finding that can be reproduced on a
   public tree becomes a case, starting with the Phase 8 findings
  (`docs/18-phase-8-review.md`) that a skill run reproduces. No adopter's
  private tree is copied here,
   because this repository is public.
4. **A held-out set is kept.** Some cases are tagged `held-out`, never used
   while a `SKILL.md` is being changed, and run before each promotion
   (`docs/05-promotion.md`). A skill that passes only the cases it was tuned on
   has not been measured.
5. **Failures are clustered before anything is patched.** A failed run's
   transcript is kept with its result. A change to a `SKILL.md` made because of
   the suite cites the cluster it addresses, not the single case, and is
   followed by a full run.
6. **The suite runs at three moments:** before a promotion, after a change to the
   session model or to a class floor in `agent_models:`, and when an operator
   chooses to. Each run records the plugin version, the model, the number of
   runs per case and its cost. A recorded result is what ADR 0023's floors are
   then argued from.
7. **It lives below the plugin, and it does not ship.** The harness reads eval
   cases from a directory below the plugin, so the suite is at
   `plugins/control-register/evals/`. `docs/promotion/published.json` records
   that directory as a `by-design` difference from the published copy, until
   the incubator decides whether it wants the suite.
8. **Where the harness cannot sandbox a shell, a case runs headless.** The
   harness confines every shell command with the operating system's sandbox,
   and on Linux that sandbox cannot start inside a container: a devcontainer,
   where this repository's work happens, can run no case that grants Bash. There
   the case's prompt runs with `claude -p` in a clone of the case's starting
   repository, with the plugin loaded by `--plugin-dir`, and
   `plugins/control-register/evals/grade.py` grades the repository it leaves,
   so rule 1 holds unchanged. Such a run is recorded as headless beside rule 6's
   facts, because it loads the operator's own settings and plugins and has none
   of the harness's transcript graders: it is a run of the case, never a harness
   run, and the two are never compared as one.

9. **A missing record may fail a build. A run's result never may.** Rule 6 owes a
   run before every submission, and a submission is recorded with the run it
   had or the reason it had none. A check may refuse a submission, or a build,
   that has neither. It reads whether the record exists and never what the run
   found, so a failed run passes it exactly as a passed one does.

There are two first cases, and either may run first. One is `gate-secrets`,
the reference gate, on `1e21364` with the current register in place of its own.
The other is `register-upgrade-from-v0.13.3`, which
[ADR 0069](0069-upgrade-with-one-command.md) requires: `/register-upgrade` on a
repository built for the purpose and adopted at `v0.13.3`, which says so under
rule 3. Each is the whole of its own build-plan criterion. More cases follow
once one of them has run, failed for a known reason and passed.

**Amended 2026-12-14: two first cases, in either order.** Revision 1 named
`gate-secrets` alone as the first case. ADR 0069 then made an upgrade case the
first criterion of its own phase, and the grading both need is the same, so
neither waits on the other. Every rule above is unchanged.

**Amended 2026-12-16: rule 8, the headless run.** The first run of
`register-upgrade-from-v0.13.3` in a devcontainer failed before the skill could
act: the harness's sandbox cannot mount `/proc` inside a container, and the
harness refuses `sandbox.enableWeakerNestedSandbox` as confinement. Running the
harness outside the devcontainer would move this repository's work off its own
environment, so rule 8 lets a case run headless there, graded the same way.
Rules 1 to 7 are unchanged.

**Amended 2026-12-31: rule 9, the missing record.** Three submissions in a row,
rows 25 to 27 of `docs/05-promotion.md`, named neither a run nor a reason, and
nothing noticed. The decision above says the measurement never fails a build,
and that still holds: the measurement is the result. Whether anybody measured is
a fact about this repository's own records, the same on every run of the same
commit, which is what a model's run is not. Rules 1 to 8 are unchanged.

Ratified on 2026-12-13 by WhoMe192, choosing Option 4 over Options 1 to 3 as
set out above.

## Consequences

**What this buys:**

- The sentence in each deploy test's docstring stops being true. *Does a model
  following this `SKILL.md` leave a conformant repository?* gets a recorded,
  repeatable answer per skill, per model and per plugin version.
- ADR 0023's class floors become something a run can contradict. A gate that
  passes its held-out cases at `sonnet` across every run is evidence for that
  floor, and one that fails is evidence against it.
- A model upgrade becomes a suite run with a recorded result rather than an
  untested change to nine skills at once.
- An adopter's finding stops being prose only. Where it can be reproduced on a
  public tree, it becomes a case that fails if the regression returns.

**Trade-offs and risks:**

- **It is not enforcement and must not be read as one.** A green suite run says
  the cases passed on that model, that day, over that many runs. It is evidence
  for a decision, such as a promotion or a floor, never a verdict on a
  repository. `register-check` stays the only thing that says *conformant*.
- **It costs money and nobody is obliged to run it.** Every run spends tokens on
  an operator's credential, and rule 6's moments are owed rather than wired.
  A promotion with no suite run behind it is the failure here, and
  `docs/05-promotion.md` has to name the run as a step before it can be checked.
- **Frozen inputs drift from the register.** A case pins a commit and a
  contract, and the register keeps moving. Re-pinning a case to a new contract
  is a new case under rule 2, so the suite grows rather than being edited, and
  it will need pruning by a recorded decision rather than quietly.
- **A held-out set leaks once anyone reads it while tuning.** Rule 4 is a
  discipline, not a mechanism, and nothing here can enforce it.
- **The first source of real trees is narrow.** This repository's history has
  one stack, Python. Cases for `gate-iac` or a non-Python `gate-quality` will be
  built for the purpose and say so, under rule 3, until a public adopter tree
  exists for them.
- **The harness is new.** `claude plugin eval`'s case format and grader types
  are its own, and they can change. The suite depends on them the way a gate
  depends on a pinned tool, and it should pin the Claude Code version it was
  last run on alongside its results.

## Related ADRs

- **Is constrained by** [ADR 0016](0016-exit-codes-for-unverifiable-controls.md):
  a suite run produces none of its exit codes, because a non-deterministic
  result has no place among them.
- **Applies** [ADR 0018](0018-register-checker-boundary.md): the suite is test
  machinery, not a rule, so nothing in it belongs in `controls.yaml` or the
  checker.
- **Stays within** [ADR 0022](0022-a-platform-token-ci-carries.md): no
  Anthropic credential enters an adopter's CI, so the bar that ADR set for a
  platform token is never put to a model credential.
- **Provides evidence for** [ADR 0023](0023-smallest-model-a-task-can-be-trusted-to.md):
  the class floors a recorded suite run can support or contradict.
- **Grades against** [ADR 0038](0038-the-stamp-records-the-deployment-contract.md):
  the provenance stamp rule 1 reads.
- **Builds on** [ADR 0061](0061-a-rung-below-blocking-never-sets-the-exit-code.md):
  why putting the suite at `warn` would not have rescued Option 2.
- **Is extended by** [ADR 0069](0069-upgrade-with-one-command.md): its first
  build-plan criterion is the second of the two first cases.

## References

- [How Anthropic's engineers turn ideas into AI agents](https://claude.com/resources/articles/how-anthropics-engineers-turn-ideas-into-ai-agents),
  § 07 Create the evals, § 08 Hillclimb on the evals and § 13 Maintain the
  agent: the practices rules 1 to 6 adopt.
- [`tests/test_gate_quality_deploy.py`](../../tests/test_gate_quality_deploy.py):
  the docstring naming what the deploy tests do not prove.
- [`docs/promotion/fixtures/README.md`](../promotion/fixtures/README.md): the
  smoke test, and what it asserts.
- [`docs/05-promotion.md`](../05-promotion.md): the promotion route rule 4's
  held-out run sits before.
- `claude plugin eval --help`: the harness's case format, `--runs`, `--model`,
  `--max-cost-usd` and `--scaffold`.

## Revision History

| Rev | Date | What changed | Ratified by |
| --- | --- | --- | --- |
| 1 | 2026-12-13 | Original decision: an eval suite graded by `register-check`, run on demand, outside the conformance run. | WhoMe192 |
| 2 | 2026-12-14 | § Decision, the first case: `register-upgrade-from-v0.13.3`, which ADR 0069 requires, joins `gate-secrets` as a first case, and either may run first. | Pending: ratified when this revision's pull request is merged |
| 3 | 2026-12-16 | § Decision, rule 8: where the harness cannot sandbox a shell, as in a devcontainer, a case runs headless with `claude -p`, is graded by `grade.py`, and is recorded as headless. | Pending: ratified when this revision's pull request is merged |
| 4 | 2026-12-31 | § Decision, rule 9: a check may fail on a submission recorded with neither a run nor a reason, and never on what a run found. | Pending: ratified when this revision's pull request is merged |
