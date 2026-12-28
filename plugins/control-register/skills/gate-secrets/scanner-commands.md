# Scanner commands, ignore file and rule file

Read by `SKILL.md` at pre-flight § 1. A scanner's options decide whether it scans
at all, so the register holds the whole command for each locus and
`register-check` fails a locus that runs anything else (ADR 0071, in the
`ee-standard` repository). Never retype a command, add an option or drop one.

## Where each value comes from

| State var | From |
| --- | --- |
| `HOOK_COMMAND` | SEC-001's `secrets_gate_wired_at_all_loci` block, `args.commands.pre-commit` |
| `CI_COMMAND` | the same block, `args.commands.ci` |
| `IGNORE_FILE` | SEC-001's `ignored_secrets_are_not_tracked` block, `args.ignore_file` |

**The register has no `args.commands`.** It is older than register contract 41, and
its scanner is `gitleaks`. Use `<TOOL> protect --staged --no-banner --redact` and
`<TOOL> detect --no-banner --redact`, take `IGNORE_FILE` from
`args.ignore_file`, and skip *A rule file* below. In *The ignore file*, only the
last paragraph applies.

## Writing a command into YAML

Each template puts the command under `>-`, which joins its lines with one space.
Break it at spaces only, every line at the same indentation, so that no line is
over 100 characters. The joined text must equal the register's, word for word.

## A scanner this one replaces

`OLD_SCANNER` is another secret scanner already wired here. Every adopter that
moves to register contract 41 has one, `gitleaks`, stamped by this gate's earlier
run. Look for its hook, its CI steps and its `setup.sh` block whether or not they
are stamped: an unstamped one is a file to take over, so it needs the § 3 question.
Look for `.gitleaks.toml` and `.gitleaksignore` too, even where nothing runs it.

Replace its hook, its CI install and scan steps, and its
`.devcontainer/setup.sh` block. Leaving one behind runs an unpinned scanner
nobody audits. Name what was replaced in the report. The old binary stays on this
machine and does no harm. Say too that everyone else's existing container lacks
the new scanner until it is rebuilt, and that their commits are blocked until
then.

## A rule file

Betterleaks v2 does not load a rule file unless its command names one, and it
gives no warning. So a tracked `.gitleaks.toml` stops applying the moment the
scanner changes.

**Stop before writing anything** if the old scanner's rule file is tracked, or if
a `.betterleaks.toml` is tracked and the register's commands do not name it. Say
so. Show the file, and say what the owner has to do:

1. Move its rules to `.betterleaks.toml`, with `useDefault = true` under
   `[extend]`, and no `disabledRules`, `filter` or `prefilter`. Give each rule an
   id of its own: one that reuses a default rule's id replaces that rule, and
   `register-check` cannot see it. The
   [v2 migration guide](https://github.com/betterleaks/betterleaks/blob/main/docs/v2_migration.md)
   lists the renamed fields.
2. Add `--config .betterleaks.toml` to three of SEC-001's commands in
   `controls.yaml`. In the hook's it goes **before the closing quote**: after it,
   bash takes the option and the scanner never sees it. The aliases carry the
   first and the third to where they are repeated. For the commands of register
   contract 41, the result is:

   ```yaml
   run: &secret_scan_ci >-
     betterleaks git --no-banner --redact --analyze=false --validate=false
     --include=merges --git-max-blob-mib=4096
     --ignore-file .betterleaksignore --config .betterleaks.toml .
   ```

   ```yaml
   pre-commit: >-
     bash -o pipefail -c 'git diff --cached --text --no-ext-diff
     --no-textconv --no-color --src-prefix=a/ --dst-prefix=b/ |
     betterleaks stdin --git-diff --no-banner --redact
     --analyze=false --validate=false
     --ignore-file .betterleaksignore --config .betterleaks.toml'
   ```

   ```yaml
   tracked-files: &secret_scan_tracked >-
     betterleaks fs --silent --redact --analyze=false --validate=false
     --config .betterleaks.toml
   ```

3. Delete the old file, commit, and run this gate again.

The commands in step 2 exist only in a register at contract 41. So an adopter
with a rule file upgrades by hand, `docs/08-adopting.md` Appendix A in the
`ee-standard` repository, and does this between its steps A.3 and A.5. Say so
when `/register-upgrade` ran this gate.

Do not translate the rules yourself. A rule that is wrong finds nothing, and
nothing reports it.

## The ignore file

Both commands name `IGNORE_FILE`, and the scanner refuses to run when it is
missing. So it is always written, even empty.

- **Absent:** create it with the stamp and one comment, and nothing else:

  ```text
  # ee-control: SEC-001  ee-skill: gate-secrets@<version>  gate-contract: <n>  register: v<version>  register-contract: <n>
  # One SHA-256 of an exact secret per line. Only for one that is in history and
  # in no tracked file: register-check fails any other (ADR 0019).
  ```

- **Present:** keep every entry and refresh the stamp. The verify step scans the
  tracked files and fails an entry that hides a secret in one.
- **The old scanner has an ignore file:** it is not read any more. List its
  entries. Then run `CI_COMMAND` once the scanner is installed. If it reports
  nothing, no entry is needed. If it reports a secret that is only in history,
  show the finding's commit and path, and ask through **AskUserQuestion** whether
  to ignore it. Options: Ignore / Leave it failing. An entry is the
  `match.fingerprint` of that finding in a report written with
  `--output <file>.json --redact` to a temporary directory. Never print the
  secret, and never compute the hash from a redacted value. Delete the old file
  after its entries are dealt with, and say which were dropped.

A secret in a tracked file is never ignored. It is removed and rotated. When it
is not a secret, mark its line with `betterleaks:allow`; an old `gitleaks:allow`
comment still works. If the line was already committed without the marker, CI
still reports the old commit, so **it needs the marker and an ignore entry**. The
entry then matches only history, and is allowed.

**An ignore file that names locations**, one `commit:path:rule:line` to a line, is
gitleaks' form. An entry for a file git tracks must go, and whatever it hid must
be dealt with. One naming nothing git tracks stays.
