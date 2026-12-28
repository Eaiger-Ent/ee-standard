# ADR 0071: Replace gitleaks with Betterleaks v2

**Status:** Proposed
**Date:** 2026-12-28
**Revision:** 1

## Background

SEC-001 runs gitleaks as a pre-commit hook and as a CI job
([ADR 0001](0001-secrets-never-reach-the-remote.md)). gitleaks is now in
maintenance. Its README says it is "feature complete" and that "future releases
will be security patches only". Its last release, 8.30.1, is dated 2026-03-21.
Its author has moved to Betterleaks, and says they no longer have full control
of the gitleaks repository or name.

Maintenance alone would not justify a change. The stronger reason is that
gitleaks can fail open: it can miss a secret, print "no leaks found" and exit
`0`. SEC-001 is a blocking Tier-1 control, so a scanner that passes a scan it
did not finish is the failure this register exists to prevent.

The table is a trial run on 2026-12-28 in this repository's container, against
gitleaks 8.30.1 and Betterleaks 2.0.3. The secrets were generated at random in
each provider's format, and none was real.

| Case | gitleaks 8.30.1 | Betterleaks 2.0.3 |
| --- | --- | --- |
| This repository's full history | clean, 0.9 s | clean, 0.2 s |
| `git log` writes to stderr during the scan ([gitleaks#2129](https://github.com/gitleaks/gitleaks/issues/2129), open) | **exit `0`, secret missed** | caught |
| Secret in a committed file marked `-diff` | **exit `0`, secret missed** | caught |
| The same file, staged ([gitleaks#2337](https://github.com/gitleaks/gitleaks/issues/2337), open) | missed | missed, unless the diff is made with `--text` |
| A `textconv` helper named in `.git/config` | **runs the helper** | does not run it |
| Secret added only in a merge commit | missed | missed, unless `--include=merges` is given |
| 19 kinds of secret, 20 random sets | 3 kinds never found | 1 kind never found |

gitleaks never found a database URL with a password, a `DB_PASSWORD=` value or a
JSON name and value pair. Betterleaks never found an Azure client secret on its
own: its rule needs the tenant and client IDs within eight lines.

Betterleaks v2 is not a drop-in replacement. It removed `detect` and `protect`,
the two commands SEC-001 runs. It loads no configuration or ignore file unless
told to, and its ignore entries are hashes of a secret rather than locations.

## Alternatives Considered

### Option 1: Stay on gitleaks

Keep 8.30.1 and take its security patches.

**Pros:** No work here or for adopters. It is widely used and its behaviour is
well known.
**Cons:** It fails open in the two history cases above. A fix for the first has
been proposed upstream since July 2026 and is not merged. New credential formats
will not be added, so detection falls behind while the control still reads PASS.

### Option 2: Betterleaks v1

Pin 1.10.1, which still accepts `detect` and `protect`.

**Pros:** The smallest change: the tool's name and pin move and the commands
stay. It caught both history cases, and 1.10.0 fixed the `textconv` flaw.
**Cons:** v1 is already the maintenance line, so every adopter would migrate
twice. It still misses the staged `-diff` file, and its `protect` command makes
the diff itself, so `--text` cannot be added.

### Option 3: Betterleaks v2

Pin a v2 release and rewrite both commands for it.

**Pros:** It is where detection work happens. It closes every case in the table
except the lone Azure secret. It reads git history in-process, which removes the
fault behind #2129 and the `textconv` case, rather than patching it.
**Cons:** The first stable v2 release is 13 days old. One person writes most of
it, and one company, Aikido, sponsors it. The commands, the ignore format and
the checker's reading of it all change.

### Option 4: TruffleHog

Pin TruffleHog, an established and active scanner.

**Pros:** It is mature, and it can report only credentials that a provider
confirms are live.
**Cons:** That strength depends on sending each candidate to its provider, which
a commit gate must not do. It is licensed AGPL-3.0, where gitleaks and
Betterleaks are MIT, and some adopters' clients will not accept that. It was not
trialled here.

## Decision

**We will replace gitleaks with Betterleaks v2 as SEC-001's scanner, at the
pre-commit and CI loci, in one register contract.**

This is Option 3. Option 1 keeps a gate known to pass scans it did not finish.
Option 2 costs every adopter a second migration to avoid a one-off change of
command. Option 4 is a different kind of tool under a licence some adopters
cannot take. ADR 0001's decision stands: there are still three layers, and only
the scanner in two of them changes. Its rules:

1. **CI scans history, merges included.** The command is
   `betterleaks git --no-banner --redact --include=merges .`
2. **The pre-commit hook scans the staged diff as text.** The command is below.
   `pipefail` is required: without it a failed `git diff` gives the scanner an
   empty input, and the hook exits `0`. `--text` is required: without it a file
   marked `-diff` is not scanned.

   ```bash
   bash -o pipefail -c 'git diff --cached --text --no-ext-diff --no-textconv --no-color --src-prefix=a/ --dst-prefix=b/ | betterleaks stdin --git-diff --redact'
   ```

3. **No gate contacts a provider.** `-v` meant "verbose" in v1. In v2 it sends
   each secret found to its provider. SEC-001 fails if a gate passes
   `-v`, `--validate`, `-a` or `--analyze`, or sets `BETTERLEAKS_VALIDATE` or
   `BETTERLEAKS_ANALYZE`. The names are in the control's `args:`, because they
   belong to the tool ([ADR 0018](0018-register-checker-boundary.md)).
4. **An ignore entry may not hide a secret in a tracked file.**
   [ADR 0019](0019-exemptions-cannot-hide-tracked-files.md) is unchanged, but
   its check reads a path out of each entry, and a hash has none, so today's
   check would pass every entry. The new check scans the tracked files without
   the ignore file and fails an entry whose fingerprint appears. An entry that
   matches only history passes.
5. **The pin keeps its present form.** `tools.betterleaks` is `source: literal`
   with a version and a digest for each architecture, checked against the
   release's `checksums.txt` by SUP-004
   ([ADR 0041](0041-a-pinned-digest-is-checked-against-what-was-published.md)).
6. **The trial is repeated on the release that gets pinned**, as tests in this
   repository. The pin does not land if a case in the table that Betterleaks
   2.0.3 catches is missed.
7. **The register and the gate move together.** The register contract and
   `gate-secrets`' contract version are both bumped. The `gate-secrets`
   amendment goes to `ee-skills` after incubator#1628, which changes the same
   skill and is still in review.

## Consequences

**Positive outcomes:**

- SEC-001 stops passing the two history scans that gitleaks does not finish, and
  the staged `-diff` case closes with them.
- Secrets added while resolving a merge are scanned for the first time.
- New credential formats arrive as version bumps, which Renovate proposes.

**Trade-offs and risks:**

- **The project is young.** It depends mostly on one maintainer and one sponsor.
  The pin limits the damage of a bad release, and rule 6 checks a release
  before it is adopted. If the project stalls, the scanner is again one register
  entry and one gate to replace.
- **An Azure client secret on its own is no longer found.** gitleaks finds it.
  This is a real loss of coverage, accepted because the cases gained are wider.
  It should be reported upstream.
- **More false alarms.** DeployHQ's test found 442 results in Laravel's history,
  against 35 from gitleaks, most of them low confidence. This repository's
  history gives none. `--text` adds some for staged binaries: a 20 MB compiled
  program gave two.
- **Every adopter re-runs `/gate-secrets`,** and one with a `.gitleaksignore`
  must rebuild its entries, because the old format is not read. Inline
  `gitleaks:allow` comments keep working.
- **The hook needs `bash`,** because plain `sh` does not promise `pipefail`.

## Related ADRs

- **Amends, once accepted,** [ADR 0001](0001-secrets-never-reach-the-remote.md):
  its decision names gitleaks at two of three layers. The layers stand, and the
  name is recorded there as a revision under
  [ADR 0025](0025-an-amendment-is-a-recorded-revision.md).
- **Applies** [ADR 0018](0018-register-checker-boundary.md): the forbidden
  options are register data, not checker rules.
- **Keeps** [ADR 0019](0019-exemptions-cannot-hide-tracked-files.md): the rule
  is the same, and rule 4 changes how it is checked.
- **Relies on** [ADR 0041](0041-a-pinned-digest-is-checked-against-what-was-published.md):
  the digest check reads Betterleaks' manifest as it reads gitleaks'.

## References

- [gitleaks README](https://github.com/gitleaks/gitleaks#readme): the
  maintenance notice.
- [Betterleaks: the gitleaks successor](https://www.aikido.dev/blog/betterleaks-gitleaks-successor):
  the author on control of the gitleaks repository, and on sponsorship.
- [Betterleaks v2 migration guide](https://github.com/betterleaks/betterleaks/blob/v2.0.3/docs/v2_migration.md):
  the removed commands, `-v`, and ignore files.
- [GHSA-93cv-92xc-php5](https://github.com/betterleaks/betterleaks/security/advisories/GHSA-93cv-92xc-php5):
  the `textconv` flaw, fixed in Betterleaks 1.10.0.
- [DeployHQ's comparison](https://www.deployhq.com/blog/gitleaks-vs-trufflehog):
  the Laravel figures, from its own test on 2026-12-21.
