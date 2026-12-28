# ADR 0071: Replace gitleaks with Betterleaks v2

**Status:** Accepted
**Date:** 2026-12-28
**Revision:** 2

## Background

SEC-001 runs gitleaks as a pre-commit hook and as a CI job
([ADR 0001](0001-secrets-never-reach-the-remote.md)). gitleaks is now in
maintenance. Its README says it is "feature complete" and that "future releases
will be security patches only". Its last release, 8.30.1, is dated 2026-03-21.
Its author has moved to Betterleaks, and says they no longer have full control
of the gitleaks repository or name.

Two things follow. Detection stops growing: gitleaks already misses kinds of
secret that Betterleaks finds. And its known faults stay. The one that matters
most is that gitleaks can fail open. When `git log` reports an error part-way,
it prints "no leaks found" and exits `0`
([gitleaks#2129](https://github.com/gitleaks/gitleaks/issues/2129)). A
[fix](https://github.com/gitleaks/gitleaks/pull/2203) was proposed in July 2026
and is not merged. SEC-001 is a blocking Tier-1 control, so a scanner that
passes a scan it did not finish is the failure this register exists to prevent.

The table is a trial on 2026-12-28 in this repository's container, on gitleaks
8.30.1 and Betterleaks 2.0.3. "Today" is the command SEC-001 runs now. "Best
flags" is each tool with the options that close the case, where one exists. The
secrets were random strings in each provider's format, and none was real.

| Case | gitleaks today | gitleaks, best flags | Betterleaks v2, best flags |
| --- | --- | --- | --- |
| A git object is missing, so `git log` fails | **passes, secret missed** | **passes, secret missed** | fails, as it must |
| Secret in a committed file marked `-diff` | **passes, secret missed** | caught | caught |
| The same file, staged | **passes, secret missed** | caught | caught |
| Secret added only in a merge commit | **passes, secret missed** | caught | caught |
| A `textconv` helper named in `.git/config` | runs it | does not run it | does not run it |
| Secret in a committed file over 64 MiB | caught | caught | caught; **missed at the default limit** |
| Staging the *removal* of a secret | allowed | blocked | allowed |
| 19 kinds of secret, 20 random sets each | 3 kinds never found | the same | 1 kind never found |

gitleaks never found a database URL with a password, a `DB_PASSWORD=` value or a
JSON name and value pair. Betterleaks never found an Azure client secret on its
own: its rule needs the tenant and client IDs within eight lines. Both found a
bare hexadecimal `client_secret` in only 14 sets of 20. Both report this
repository's full history clean, gitleaks in 0.9 s and Betterleaks in 0.2 s.

Betterleaks v2 is not a drop-in replacement. It removed `detect` and `protect`,
the two commands SEC-001 runs. It loads no configuration or ignore file unless
told to, and its ignore entries are hashes of a secret rather than locations.

## Alternatives Considered

### Option 1: Stay on gitleaks as it is

Keep 8.30.1, the commands SEC-001 runs, and any security patches.

**Pros:** No work here or for adopters. It is widely used and well known.
**Cons:** It passes four of the cases above with a secret present, and detection
falls behind while the control still reads PASS.

### Option 2: Stay on gitleaks and harden its commands

Scan history with `--log-opts="--all --text --no-textconv --no-ext-diff -m"`,
and pipe `git diff --cached --text` to `gitleaks stdin` in the hook.

**Pros:** It closes three of those four cases with a mature tool and a small
change. The ignore file, the configuration and the pin all stay.
**Cons:** The fail-open fault stays, and only a merged upstream fix removes it.
The hook would also block a commit that removes a secret. New credential formats
are still not added, so this delays the move rather than avoiding it.

### Option 3: Betterleaks v1

Pin 1.10.1, which still accepts `detect` and `protect`.

**Pros:** The smallest move to a maintained tool: the commands can stay. It
caught the committed `-diff` file, and 1.10.0 fixed the `textconv` flaw.
**Cons:** v1 is already the maintenance line, so every adopter would migrate
twice. Its `protect` misses the staged `-diff` file, and closing that means
piping the diff to `stdin`, which is the rewrite v2 needs anyway.

### Option 4: Betterleaks v2

Pin a v2 release and rewrite both commands for it.

**Pros:** It is where detection work happens. It reads git history in-process,
which removes the cause of the fail-open fault rather than one instance of it.
With the options in the Decision it closes every case in the table except the
lone Azure secret.
**Cons:** The first stable v2 release is 13 days old. One person writes most of
it, and one company, Aikido, sponsors it. Its own default skips files over
64 MiB and still exits `0`. The commands, the ignore format and what the checker
must verify all change.

### Option 5: TruffleHog

Pin TruffleHog, an established and active scanner.

**Pros:** It is mature, and it can report only credentials that a provider
confirms are live.
**Cons:** That strength depends on sending each candidate to its provider, which
a commit gate must not do. It is licensed
[AGPL-3.0](https://github.com/trufflesecurity/trufflehog/blob/main/LICENSE),
where gitleaks and Betterleaks are MIT, so each adopter would need to clear the
licence. It was not trialled here.

## Decision

**We will replace gitleaks with Betterleaks v2 as SEC-001's scanner, at the
pre-commit and CI loci, in one register contract.**

This is Option 4. Option 1 leaves four known misses in a blocking control.
Option 2 closes three of them and keeps the worst, a scan that fails and passes.
Option 3 costs every adopter a second migration. Option 5 needs the provider
contact this gate must not make. ADR 0001's decision stands: there are still
three layers, and only the scanner in two of them changes. Its rules:

1. **CI scans all history, merges and large files included.** The default limit
   skips a file over 64 MiB with a warning and exits `0`. A limit of `0` skips
   every file, so it does not mean "no limit".

   ```bash
   betterleaks git --no-banner --redact --analyze=false --validate=false --include=merges --git-max-blob-mib=4096 --ignore-file .betterleaksignore .
   ```

2. **The pre-commit hook scans the staged diff as text.** Without `pipefail`, a
   failed `git diff` gives the scanner an empty input and the hook exits `0`.
   Without `--text`, a file marked `-diff` is not scanned.

   ```bash
   bash -o pipefail -c 'git diff --cached --text --no-ext-diff --no-textconv --no-color --src-prefix=a/ --dst-prefix=b/ | betterleaks stdin --git-diff --no-banner --redact --analyze=false --validate=false --ignore-file .betterleaksignore'
   ```

3. **SEC-001 checks the commands, not only the tool's name.** Today's check
   passes a hook or a step that names the scanner and does nothing. The options
   each locus must carry are in the control's `args:`, because they belong to
   the tool ([ADR 0018](0018-register-checker-boundary.md)), and a gate missing
   one fails.
4. **No gate contacts a provider or narrows the scan.** `-v` meant "verbose" in
   v1, and in v2 it sends each secret found to its provider. The two `=false`
   options override the environment variables that switch this on. SEC-001
   fails a gate that enables either, alone or inside a combined short flag. It
   also fails one that drops rules, raises the confidence floor, limits the
   history or changes the exit code. Those names are in `args:` too.
5. **An ignore entry must not hide a secret in a tracked file.**
   [ADR 0019](0019-exemptions-cannot-hide-tracked-files.md) is unchanged, but its
   check reads a path out of each entry, and a hash has none, so today's check
   would pass every entry. The new check scans the files git tracks, and no
   others, without the ignore file. It fails an entry whose fingerprint appears
   there, for a whole finding or for a component of one. It fails any
   `hmac-sha256:` entry, which it cannot check, and answers UNCLASSIFIED when
   the scanner is not installed. The gate creates the ignore file with only a
   comment, because naming a missing file is an error.
6. **Custom rules move deliberately.** `/gate-secrets` stops when it finds a
   `.gitleaks.toml`, because v2 would ignore it without a warning. Once
   migrated, it is named with `--config` at both loci and must extend the
   default rules.
7. **The pin keeps its present form.** `tools.betterleaks` is `source: literal`
   with a version and a digest for each architecture, checked against the
   release's `checksums.txt` by SUP-004
   ([ADR 0041](0041-a-pinned-digest-is-checked-against-what-was-published.md)).
8. **The table becomes tests.** Every case marked caught for Betterleaks is
   repeated against the pinned release, and on every later bump. The secrets
   are made at run time, so none is committed. Kinds found in only some random
   sets are left out.
9. **The release waits for the gate.** The register contract and `gate-secrets`'
   contract version are both bumped. No register release that names Betterleaks
   is tagged until `ee-skills` has published the matching `gate-secrets`,
   because the published gate writes commands that v2 rejects. That amendment
   follows incubator#1628, which changes the same skill and is in review.

Ratified on 2026-12-28 by the repository owner, choosing Option 4. They accepted
the risk of depending on a project this young, and declined Option 2 as an
interim step: the gitleaks commands are replaced, not hardened first.

## Consequences

**Positive outcomes:**

- A history scan that git cannot finish fails SEC-001 instead of passing it.
- Three further misses close: `-diff` files in history, the same files when
  staged, and secrets added while resolving a merge.
- Database URLs, `DB_PASSWORD=` values and JSON pairs are found for the first
  time, and new formats arrive as version bumps.
- Renaming a do-nothing hook `betterleaks` no longer satisfies SEC-001.

**Trade-offs and risks:**

- **The project is young.** It depends mostly on one maintainer and one sponsor.
  The pin limits the damage of a bad release, and rule 8 tests each one. If the
  project stalls, the scanner is again one register entry and one gate to
  replace.
- **An Azure client secret on its own is no longer found.** gitleaks finds it.
  This is a real loss, accepted because three kinds are gained. It is not
  reported upstream: the repository owner decided on 2026-12-28 that it need not
  be, because Azure is not in use here.
- **More false alarms, in a control that allows no exemption for a tracked file.** DeployHQ's test
  found 442 results in Laravel's history, against 35 from gitleaks, 367 of them
  low confidence. An adopter with an existing codebase clears its own before the
  gate can pass. Raising the floor to `--confidence=medium` is not the answer,
  because it drops the `DB_PASSWORD=` and JSON findings. This repository's
  history gives none. `--text` adds some for staged binaries: a 20 MB compiled
  program gave two.
- **Every adopter re-runs `/gate-secrets`.** One with a `.gitleaksignore`
  rebuilds its entries as hashes, and one with a `.gitleaks.toml` migrates it.
  Inline `gitleaks:allow` comments keep working.
- **Two kinds of checkout stop scanning.** v2 exits `1` on a
  `git clone --shared` checkout and on a repository using reftable. Both fail
  closed, and gitleaks scans both. A checkout of a submodule fails the same way.
- **A version bump is still part manual.** Renovate proposes it, and a person
  copies the digests, as for gitleaks today. The gitleaks rules in
  `renovate.json` and `CLAUDE.md` are rewritten for the new name.
- **Neither locus reads every kind of file.** CI misses a secret in a file with a
  NUL byte near its start, which gitleaks also misses, and the hook finds it. The
  hook misses one inside a zip or gzip file, and CI finds it. Both miss UTF-16
  text. `--include=objects` would close the first in CI and is not used: SEC-001
  runs the same command on a developer's machine, where it also reads content git
  staged and then dropped, so a developer whose commit was rightly blocked would
  keep failing. It also gives false alarms in this repository's history.
- **A few evasions stay open.** The check reads configuration, so it cannot judge
  an `if:` that is never true, a workflow limited to paths or branches nobody
  uses, a step's `PATH` or `BASH_ENV` that swaps the scanner for something else,
  the scanner run from a container image, or a custom rule that replaces a
  default one by reusing its id. Each takes a deliberate edit a reviewer sees.
- **The hook needs `bash`,** because plain `sh` does not promise `pipefail`.

## Related ADRs

- **Amends, once accepted,** [ADR 0001](0001-secrets-never-reach-the-remote.md):
  its decision names gitleaks at two of three layers. The layers stand, and the
  name is recorded there as a revision under
  [ADR 0025](0025-an-amendment-is-a-recorded-revision.md).
- **Applies** [ADR 0018](0018-register-checker-boundary.md): the required
  and forbidden options are register data, not checker rules.
- **Keeps** [ADR 0019](0019-exemptions-cannot-hide-tracked-files.md): the rule
  is the same, and rule 5 changes how it is checked.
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

## Revision History

| Rev | Date | What changed | Ratified by |
| --- | --- | --- | --- |
| 1 | 2026-12-28 | Original decision: Betterleaks v2 replaces gitleaks, under nine rules. | Repository owner |
| 2 | 2026-12-28 | The missed Azure client secret is not reported upstream. An independent review of the implementation added three limits to the trade-offs. The decision and its nine rules are unchanged. | Repository owner |
