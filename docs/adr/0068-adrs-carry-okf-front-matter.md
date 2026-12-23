# ADR 0068: ADRs Carry OKF Front Matter, Checked Against Their Body

**Status:** Proposed
**Date:** 2026-12-13
**Revision:** 1

## Background

`adr-toolkit` 1.0.0, the plugin this repository uses to write, check and accept
ADRs, now treats `docs/adr/` as an Open Knowledge Format (OKF) v0.3 bundle. Each
ADR may open with a YAML front matter block giving its `type`, `title`,
`description` and a lifecycle `status`, plus two trust fields. `generated` says
who wrote the content and when. `verified` lists human approvals, each with a
stated id and a time, which only `/adr-approve` adds. Beside the ADRs, the
toolkit keeps `docs/adr/index.md`, the bundle's index, with one entry per ADR.
`/okf-consume` can then answer questions from the bundle and report each ADR's
trust tier and freshness.

The trigger was accepting [ADR 0067](0067-measure-a-skill-by-running-it.md) on
2026-12-13. `/adr-approve` added front matter to 0067, recorded the approver as
`human:WhoMe192` and created `docs/adr/index.md`. The commit was then blocked by
DOC-001, a blocking Tier-1 control. markdownlint's MD025 counts a front matter
`title:` as a top-level heading, so the front matter and the `# ADR 0067: …`
line counted as two. The index entry also broke the 250-character line cap.
0067 was accepted without front matter, and `docs/adr-config.yaml` switched OKF
off until this ADR decides it. The owner asked for OKF front matter to be used.

Four constraints shape the answer:

- **DOC-001 is `narrowing-only`.** `.markdownlint.yaml` is `lint-md`'s deployed
  artefact, and may be tightened here but not loosened. When 0067 was blocked
  it was stamped at `lint-md@1.0.26`. `lint-md` 1.0.27, mirrored on 2026-12-01
  under [ADR 0060](0060-this-marketplace-mirrors-the-lint-skills.md), already
  wrote `MD025: front_matter_title: ""`. Its rationale: a front matter `title:`
  is OKF metadata, which ADRs carry, and two `#` headings in a body still fail.
  [PR #393](https://github.com/Eaiger-Ent/ee-standard/pull/393) re-ran
  `/lint-md` at 1.0.28 later the same day, and that rule set is now on `main`.
- **ADR 0026 rejected a hand-kept index.** Its Option 4 lost because a list of
  files kept beside the files "is wrong the first time someone adds an ADR
  without updating it". The same ADR accepted a second encoding of "is this
  active", the archive directory, only because a test checks it against
  `**Status:**` in both directions.
- **The front matter repeats the body.** `status` is derived from
  `**Status:**`, and `description` repeats the first sentence of `## Decision`.
  Each is a second copy, which is theme T-2 unless something checks it.
  `adr-toolkit` 1.0.2, installed here on 2026-12-22, stopped writing a `title`
  key (incubator #1484), because MD025's default counts one as a second
  heading. OKF v0.3 requires only `type`, and a consumer takes the title from
  the heading, so the heading stays the only copy of the title.
- **The toolkit adds front matter only to an ADR it changes, and offers no bulk
  migration.** Left to that rule alone, this repository's active ADRs, this one included, would
  carry front matter in whatever order they happened to be edited, and the
  index would list only those.

## Alternatives Considered

### Option 1: Keep OKF off

Leave `features.okf` switched off in `docs/adr-config.yaml`, as ADR 0067's
acceptance left it.

**Pros:** One encoding of every fact, no index to drift, and no change to
DOC-001's deployed rule set.
**Cons:** The toolkit's trust record goes unused, so an acceptance is visible
only as prose in the Decision section, and `/okf-consume` cannot read the
bundle. The owner asked for the front matter, and the config would have to keep
overriding the toolkit's default for good.

### Option 2: Front matter as the toolkit adds it, ADR by ADR

Switch OKF on and let `/adr-new`, `/adr-refine`, `/adr-status` and
`/adr-approve` add front matter, and index entries, to each ADR they touch.

**Pros:** It is the toolkit's own rule, needs no migration, and every block is
written by the skill that owns the format.
**Cons:** The index lists only the ADRs touched since, while presenting itself
as the index. That is ADR 0026 Option 4's failure exactly: a list a reader
trusts and that is wrong. The corpus stays mixed for as long as some ADR is
never edited, which for most Accepted ADRs is forever, because ADR 0026 says
they are written once.

### Option 3: Front matter on every active ADR, generated once, held by a test

Re-run `/lint-md` so DOC-001's rule set carries `MD025: front_matter_title: ""`.
Then give every ADR in `docs/adr/` front matter derived from its own body, and
write an index that lists all of them. Add a test that fails any disagreement
between the two, in both directions.

**Pros:** The bundle is complete from its first commit, so the index means what
it says. Every repeated fact is checked against the body it repeats, which is
what made the archive safe under ADR 0026. The DOC-001 change comes from the
gate's own release, with a provenance stamp from a real run, not from a hand
edit.
**Cons:** It is one large commit touching every accepted ADR, and it departs
knowingly from the toolkit's "no bulk migration" rule. It also adds two
second encodings (status and description), which are safe only while the
test exists. A `description` taken mechanically from ADRs whose Decision opens
"We choose Option 1" reads less well than one that opens "We will".

### Option 4: Front matter with an inline markdownlint suppression

Keep `.markdownlint.yaml` as it is and put
`<!-- markdownlint-disable-next-line MD025 -->` above the heading in each ADR
and in the index.

**Pros:** No change to the deployed rule set and no gate re-run.
**Cons:** A suppression of a blocking control in every ADR, and one more in the index. The register's
`suppression:` list exists because a swallowed failure is the thing a gate must
never carry. An inline disable is the markdown form of the same thing, even
though that list does not name it, and any one of them hides a real second
heading.

## Decision

**We will give every ADR in `docs/adr/` OKF front matter derived from its own
body, keep `docs/adr/index.md` listing all of them, and hold both to the body by
a test, after `/lint-md` has written `MD025: front_matter_title: ""` into
DOC-001's rule set.**

This is Option 3. Option 2 rebuilds the index ADR 0026 rejected, because it
is wrong for as long as any ADR goes unedited. Option 4 suppresses a blocking
control once per ADR. Option 1 refuses what the owner asked for, when Option 3
makes the copies safe the same way ADR 0026 made the archive safe. Its rules:

1. **DOC-001 changes first, through the gate.** `/lint-md` is re-run at its
   mirrored release, 1.0.28 or later, and writes
   `MD025: front_matter_title: ""`, restamping `.markdownlint.yaml`. This ADR
   records the judgement that this is not a loosening: MD025 still fails two
   `#` headings in a body, and only a front matter title stops counting as a
   heading. No front matter lands before the restamped rule set does. This
   step is done: [PR #393](https://github.com/Eaiger-Ent/ee-standard/pull/393)
   deployed `lint-md` 1.0.28 to `main` on 2026-12-13.
2. **The front matter is derived, never authored.** `type` is
   `Architecture Decision Record`. There is no `title` key: the heading is the
   title, as `adr-toolkit` 1.0.2 writes it. `status` follows `adr-toolkit`'s
   mapping from `**Status:**`. `description` is the first sentence of `## Decision`, with its emphasis markup removed.
   `generated` is left out of every block written by the migration, because
   the migration writes none of the content.
3. **`verified` records only approvals stated in a session.** The one entry
   today is ADR 0067's: `human:WhoMe192` at `2026-12-13T12:11:51Z`, the id the
   owner gave to `/adr-approve`. No other ADR gets an entry from a
   "Ratified by" line or from git history. An approval recorded only in prose
   stays prose.
4. **A test holds it**, as `tests/test_adr_revisions.py` holds the archive.
   For each ADR in `docs/adr/` it checks that the front matter exists, that
   any `title` key matches the heading, that `status` agrees with
   `**Status:**` by the mapping, and that `description` matches the first sentence of the Decision.
   It also checks that `docs/adr/index.md` lists exactly the ADRs in
   `docs/adr/`, no more and no fewer, each with its heading's title and its
   own description.
   The index's long lines are wrapped to stay inside DOC-001's 250-character cap.
5. **The archive is not migrated.** ADR 0026 freezes archived ADRs, so the three
   in `docs/adr/archive/` keep their form and are not in the index. The bundle
   is the decisions in force.
6. **Adding front matter is not a revision.** It changes neither the decision
   nor what the record asserts, so no `**Revision:**` moves under
   [ADR 0025](0025-an-amendment-is-a-recorded-revision.md). A later edit that
   changes the body moves the front matter with it, and the test fails if it
   does not.
7. **`docs/adr-config.yaml` switches OKF back on** in the same change, so that
   every later ADR is written with front matter by the toolkit itself.

## Consequences

**What this buys:**

- Every acceptance from now on is recorded as a `verified` event with a stated
  id and a time, which `/okf-consume` reports as the ADR's trust tier.
- `docs/adr/index.md` lists every active ADR from its first commit, and a build fails the first time it disagrees
  with the directory. ADR 0026 Option 4's objection is answered by a test, not
  by care.
- `/adr-check`, `/adr-review` and `/adr-consistency` stop reporting OKF gaps
  for this corpus, and the toolkit runs at its default with nothing
  overridden but the number of digits.
- DOC-001's rule set has caught up with the `lint-md` release this repository
  mirrors (PR #393), so the deployed config and the mirrored skill agree again.

**Trade-offs and risks:**

- **Two new copies of facts in every ADR.** Status and description each
  repeat the body. They are safe only while the rule 4 test runs, and
  deleting that test turns them back into the drift this repository exists to
  prevent.
- **A one-time edit to every accepted ADR.** The diff is large and mechanical,
  and reviewing it means trusting the generator and the test, not reading every
  file. The migration script is not kept: after it runs, the toolkit maintains
  front matter and the test checks it.
- **A departure from the toolkit's own rule.** `adr-okf-rules.md` says never to
  offer a bulk migration. This repository migrates anyway, because a partial
  index is the worse failure here. If the toolkit later ships its own migration,
  this ADR does not stop it being used.
- **`verified` starts nearly empty.** Every accepted ADR but 0067 carries no
  human verification, although many record a ratification in prose. A reader
  using `/okf-consume` sees them as unverified. That is accurate about the
  record, and will surprise someone who knows they were ratified.
- **The gate re-run is a deployment.** `/lint-md` writes into this repository
  and restamps DOC-001's artefacts. It was run deliberately, once, as rule 1's
  step (PR #393), not casually.

## Related ADRs

- **Follows** [ADR 0067](0067-measure-a-skill-by-running-it.md): its acceptance
  hit the DOC-001 failure and deferred OKF to this ADR.
- **Revisits** [ADR 0026](0026-an-adr-stands-on-its-own.md): adopts the index
  its Option 4 rejected, answering that objection with a two-way test, as 0026
  did for the archive. 0026's decision, write once and archive when inactive,
  stands unchanged.
- **Stays within** [ADR 0013](0013-one-markdown-rule-set.md): one markdown rule
  set, changed only by the skill that deploys it.
- **Relies on** [ADR 0060](0060-this-marketplace-mirrors-the-lint-skills.md):
  the mirrored `lint-md` release whose rule set rule 1 deploys.
- **Applies** [ADR 0025](0025-an-amendment-is-a-recorded-revision.md): adding
  front matter is not an amendment, so no revision moves.

## References

- [Open Knowledge Format specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md):
  the bundle, front matter keys and trust fields.
- [markdownlint MD025](https://github.com/DavidAnson/markdownlint/blob/main/doc/md025.md):
  single-title, and its `front_matter_title` parameter.
- [`plugins/lint-md/skills/lint-md/SKILL.md`](../../plugins/lint-md/skills/lint-md/SKILL.md)
  § Step 2: the mirrored rule set, with the MD025 rationale.
- [`docs/adr-config.yaml`](../adr-config.yaml): where OKF is switched off
  today, and where rule 7 switches it back on.
- [`.markdownlint.yaml`](../../.markdownlint.yaml): DOC-001's deployed rule set,
  stamped at `lint-md@1.0.28` on `main`.
