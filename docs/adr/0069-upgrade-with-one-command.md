# ADR 0069: Upgrade an Adopted Repository With One Command

**Status:** Accepted
**Date:** 2026-12-13
**Revision:** 1

## Background

An adopted repository moves to a new release by following `UPGRADING.md`: six
steps, run by hand, over three things that nothing links. These are the plugin,
the register's pin on the checker, and the checker itself. Step 3 asks the reader
to download two published registers, `diff` them, and apply "each hunk of the
diff" to their own `controls.yaml` by hand. Other steps send the reader to the
release notes, to `docs/08-adopting.md` § 3.7 and § 4.4, to `START-HERE.md` and
to ADRs. The route assumes a reader who is diligent, technical and already
familiar with this repository's vocabulary.

The trigger was a real upgrade on 2026-12-13, from `v0.13.3` to `v0.13.5`, on
an adopted repository. The register diff had four hunks. One was the checker's
`ref:`, and three were uv's version and two digests.
`UPGRADING.md` § 3 says a release that changes no control produces one hunk, so
the reader had to ask what to do with the other three. The answer was in no
document: a tool's version is repeated in every file under
`tools.<tool>.pinned_at`, so `.devcontainer/setup.sh` and the gating workflow
had to change too, or SUP-001 would fail in step 6. The same release also
shipped `bin/devcon-start`, which reached the repository only by a separate
copy-by-hand subsection added to step 5 the same day. Five files changed by
hand, and the only route to knowing that was asking the person who built the
standard.

Three constraints bound any fix. Enforcement is never Claude, so whatever
performs the upgrade cannot also be what judges it: `register-check` and the CI
conformance job stay the verdict. Nothing rewrites a repository's configuration
unasked (`docs/00-concepts.md` § Notify, never redeploy), so an upgrade is a
deliberate act that ends in a reviewable pull request. And the adopter's
`controls.yaml` and `.devcontainer/` are theirs (`docs/08-adopting.md` § 3.7,
and `UPGRADING.md` § What an upgrade does not touch), so no tool may overwrite a
decision an adopter recorded in either. [ADR 0066](0066-apple-container-is-a-first-class-engine.md)
point 4 says it outright for the second: "no tool writes into the adopter's
`.devcontainer/`".

## Alternatives Considered

### Option 1: Keep the manual route and rewrite `UPGRADING.md`

Reword the six steps for a less technical reader, add the missing `pinned_at`
instruction, and fold the release-note and `08-adopting.md` material into the
one page.

**Pros:** No new machinery, no upstream amendment and no new skill to measure.
It can ship in the next patch release.
**Cons:** Better wording removes no step. The reader still applies a register
diff by hand, still searches for every file a tool's version repeats in, and
still compares template files. Every release that moves a tool or a template
file adds a subsection, so the page keeps growing in exactly the way that made
it hard to follow.

### Option 2: A `register-check upgrade` subcommand

Add the upgrade to the checker as Python: merge the register, rewrite the pinned
sites and copy template files, deterministically and testably.

**Pros:** Deterministic, covered by the same test suite as the checker, and
runnable without Claude Code.
**Cons:** The checker would start writing deployed artefacts, which breaks the
line between the tool that audits a repository and the skills that deploy into
it ([ADR 0032](0032-the-checker-is-installed-from-a-tagged-ref.md) gives even
installing the checker to a skill that owns nothing else). It also cannot finish
the job. Owed gates and the lint skills are Claude Code skills, and Python cannot
run them, so the reader would still need a second tool and a second set of
instructions.

### Option 3: Leave tool versions to the repository's update bots

Treat a pinned tool's version as the adopted repository's own fact, moved by the
Renovate or Dependabot configuration `gate-supply-chain` writes, and have an
upgrade apply only the register's other changes. In the `v0.13.5` case the diff
would have been one line, the `ref:`.

**Pros:** It removes the largest class of hunk from every upgrade, and the bot
already proposes the bump across every file that repeats it.
**Cons:** Dependabot has no manager for a version written in a shell script, so
a repository that runs Dependabot alone would never receive the bump, and nothing
would report that it had not. A bump made for a security fix would wait for a
bot schedule, or for ever. It also makes the adopter's register drift from the
release it names, which defeats the published register's diff as the record of
what a release changed.

### Option 4: A `/register-upgrade` skill, driven from one plan

A `register-*` skill in the `control-register` plugin that performs the whole
route on a branch, from one plan with one answer, and ends in a pull request.
Deterministic steps, such as the merge and the site rewrite, run as scripts the
skill ships, with their own tests. Gates and lint skills run as skills.

**Pros:** It removes every by-hand edit from the `v0.13.3` → `v0.13.5` case. It
reuses what already works: the plan-and-answer pattern of
[ADR 0062](0062-an-adoption-is-answered-once-from-its-plan.md), `/register-install`
for the checker, and `register-check deployments` for what is owed. The checker
stays read-only.
**Cons:** A model follows the skill's prose, so its behaviour has to be measured
rather than assumed, under [ADR 0067](0067-measure-a-skill-by-running-it.md). It
ships through the incubator, so it reaches `ee-skills` adopters a promotion
later. It adds a tenth skill to the plugin. And it writes into the adopter's
`.devcontainer/`, which ADR 0066 point 4 rules out today.

## Decision

We will upgrade an adopted repository with one skill, `/register-upgrade`, that
merges the register, moves every pinned tool and the checker, takes the template
files the adopter never edited, and runs every owed gate from one plan, ending in
one pull request.

This is Option 4. Option 1 rewords the steps and removes none of them. Option 2
would make the auditing tool write deployed artefacts and cannot run a gate.
Option 3 would leave a Dependabot-only repository without tool bumps, silently.
Its rules:

1. **The plugin update stays the person's.** A skill cannot update or reload the
   plugin it ships in. `/register-upgrade` compares its own version with
   `plugins/control-register/.claude-plugin/plugin.json` at the newest release
   tag, and stops before writing anything if they differ, naming the command
   that updates it. A copy from the `ee-skills` marketplace is numbered
   separately and cannot be matched to a release, so the skill says so and asks
   which release it is.
2. **The register is merged three ways, as text.** The base is
   `controls.published.yaml` at the release the repository's
   `tools.register-check.install.ref` names, the incoming side is the same file
   at the new release, and the repository's `controls.yaml` is its own side.
   The merge is `git merge-file`, run by a script the skill ships. Text in, text
   out, for the reason `register-check publish` gives: the comments are the
   reasoning an adopter most needs. A hunk only the release changed applies by
   itself. A hunk both sides changed is shown to the person with both versions,
   and the skill never picks one.
3. **A moved tool moves at every site.** For each tool whose version or digests
   the merge changed, the skill's script rewrites the old value to the new one
   in every path in the repository's `tools.<tool>.pinned_at`, only where the
   old value appears exactly. This is the edit a Renovate bump makes, and like a
   bot's bump it changes no provenance stamp. A site where the old value does not
   appear is listed and left alone. SUP-001 and SUP-004 verify the result.
4. **The checker moves by `/register-install`**, unchanged
   ([ADR 0032](0032-the-checker-is-installed-from-a-tagged-ref.md)).
5. **A template file is taken only if the adopter never edited it.** This
   covers the files the template ships verbatim and `register-check deployments`
   compares: today `bin/container-session.mjs` and `bin/devcon-start`. A file
   rendered at adoption, such as `setup.sh` with its pinned values, never matches
   the template and is not covered. A copy byte-identical to the old release's is
   replaced by the new release's, with its file mode recorded in git. An edited
   copy is listed with its diff and never overwritten. A file the template
   gained, such as `bin/devcon-start` in `v0.13.5`, is offered in the plan. This
   rule amends ADR 0066 point 4's "no tool writes into the adopter's
   `.devcontainer/`", which becomes "no tool writes there unasked, and none
   overwrites a file the adopter edited". ADR 0066 takes a revision saying so when
   this ADR is accepted.
6. **One plan, one answer.** Every change in rules 2 to 5, every owed gate's
   `--plan` and every lint skill owed a run are listed in plain English before
   anything is written, with **Upgrade all**, **Change an answer** and
   **Cancel**, as `register-adopt` does under
   [ADR 0062](0062-an-adoption-is-answered-once-from-its-plan.md). A question the
   plan did not show is still asked.
7. **It ends in a pull request and never merges.** The skill works on a new
   branch, runs the whole register, commits, and opens the pull request. The CI
   conformance job is the verdict, as it is for every other change.
8. **`UPGRADING.md` becomes one page**: update the plugin, run
   `/register-upgrade`, review the pull request. It keeps a table of each
   question the skill can ask and each stop it can make, with what each means.
   The manual route moves to an appendix of `docs/08-adopting.md`.

The first build-plan criterion is the `v0.13.3` → `v0.13.5` upgrade that
triggered this ADR, run by the skill on a fixture repository, ending with
`register-check` at exit `3` and no by-hand edit.

Ratified on 2026-12-13 by WhoMe192, choosing Option 4 over Options 1 to 3 as
set out above.

## Consequences

**Positive outcomes:**

- The `v0.13.3` → `v0.13.5` upgrade takes three steps: update the plugin, run
  `/register-upgrade`, and review the pull request. By hand it took five files
  edited and ten blocks of commands pasted from `UPGRADING.md`.
- The reader reads one page, `UPGRADING.md`, instead of five documents.
- A tool bump reaches every file that repeats it on every upgrade, whichever
  update bot the repository runs, and SUP-001 fails the pull request if one was
  missed.
- A template file such as `bin/devcon-start` reaches every repository that has
  not edited its copy, and `register-check deployments` stops reporting those
  copies as `DIFFERS` or `ABSENT` after the upgrade.
- The `v0.13.3` → `v0.13.5` fixture becomes an ADR 0067 eval case, so the skill
  is measured by the same frozen-repository method as the gates.

**Trade-offs and risks:**

- **A model follows the skill.** The merge and the site rewrite are scripts, so
  they are tested like the checker. Dispatching gates and reading the plan are
  prose, and a regression there is caught only by the eval case above.
- **A heavily edited register produces conflicts.** Every hunk both sides
  changed becomes a question. A repository that has rewritten most of its
  register gets a long plan, which is still shorter than the manual route,
  because each conflict comes with both versions side by side.
- **It needs the network.** The merge base and the old template files come from
  the old release's tag. With no access to GitHub the skill stops at pre-flight
  and names the manual appendix.
- **`ee-skills` adopters wait.** The skill ships through an incubator
  amendment. Until it is promoted, an adopter on the `ee-skills` marketplace
  follows the manual appendix.
- **"An upgrade does not touch your devcontainer" stops being true.** It becomes
  "an upgrade replaces only the launcher files you never edited", and
  `UPGRADING.md` must say so in those words.

## Related ADRs

- **Extends** [ADR 0062](0062-an-adoption-is-answered-once-from-its-plan.md):
  the plan-and-answer pattern, applied to an upgrade.
- **Uses** [ADR 0032](0032-the-checker-is-installed-from-a-tagged-ref.md):
  `/register-install` stays the only thing that moves the checker.
- **Relies on** [ADR 0048](0048-the-published-register-is-derived.md): the
  published register is this repository's register as text, so a three-way text
  merge against it is well defined.
- **Applies** [ADR 0045](0045-a-gate-records-where-it-installed-a-tool.md):
  `pinned_at` is the list of sites rule 3 updates.
- **Stays within** [ADR 0038](0038-the-stamp-records-the-deployment-contract.md):
  a site rewrite changes no stamp, as a bot's bump does not, so no stamp claims
  a run that did not happen.
- **Amends** [ADR 0066](0066-apple-container-is-a-first-class-engine.md)
  point 4: an upgrade may replace a launcher file the adopter never edited.
  ADR 0066 takes a revision when this ADR is accepted.
- **Is measured under** [ADR 0067](0067-measure-a-skill-by-running-it.md).

## References

- [`git merge-file`](https://git-scm.com/docs/git-merge-file): the three-way
  file merge rule 2 uses.
- [Dependabot supported ecosystems and repositories](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories):
  none of the listed ecosystems reads a version written in a shell script,
  which is Option 3's main con.
- [`UPGRADING.md`](../../UPGRADING.md): the manual route this replaces.
- `docs/00-concepts.md` § Notify, never redeploy: why the skill ends in a pull
  request and never merges.
