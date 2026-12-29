# register-upgrade — output templates

Read by `SKILL.md` § Output. Emit the block whose trigger matches, with the
values filled in.

## Upgraded

```text
register-upgrade moved <repo> from <old_ref> to <new_ref>.
  Register     merged cleanly | <n> conflicts, answered by you
  Tools        <tool> <field>: <old> -> <new>, in <n> file(s)
  Launcher     <path>: replaced | added | kept (edited) | current
  Checker      moved to <new_ref> by /register-install
  Gates        re-run: <names> | none owed
  Still owed   <gate-repo, or a skill the person declined, with the reason | nothing>
  Verified     register-check -> exit <code> (<what was not verified, or nothing>)
Pull request: <url>. Review it. Merge it only when its CI is green and the
conformance report reads CI-001 PASS, or UNAVAILABLE (plan) against a limit you
recorded: the job is also green when CI-001 could not be read.
Still to check by hand: <each site where the old value was not found, excluding a file that pins by version only, or nothing>.
```

## Committed, no pull request

```text
register-upgrade moved <repo> from <old_ref> to <new_ref>, and could not open the pull request.
  <the Register, Tools, Launcher, Checker, Gates, Still owed and Verified lines of Upgraded>
  Committed    <sha> on upgrade/<new_ref>, <pushed | not pushed>
  Refused      <GitHub's message, and the permission it names | origin is <url>, not a GitHub repository>
  Cannot verify here  <CI-001 and each other block, with the reason | nothing>
Next: <the exact git push or gh pr create command, or the pull request page>.
Do not merge it while CI-001 cannot be verified.
Still to check by hand: <as in Upgraded>.
```

## Already current

```text
register-upgrade: <repo> is already on <new_ref>. Nothing to do.
```

## Failed

```text
register-upgrade stopped at <step>: <reason, quoted from the script, the skill
or the checker>.
The branch upgrade/<new_ref> holds what was written before the stop. Nothing
was committed and no pull request was opened.
```

## Cancelled

```text
register-upgrade cancelled at the plan. Nothing was written.
```

## Blocked

```text
register-upgrade could not start: <reason>.
<what to do, for example the plugin update command the script printed>
Nothing was written.
```
