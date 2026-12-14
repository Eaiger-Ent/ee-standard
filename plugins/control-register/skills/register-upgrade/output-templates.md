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
  Verified     register-check -> exit <code> (<what was not verified, or nothing>)
Pull request: <url>. Review it, and merge it when its CI is green.
Still to check by hand: <each site where the old value was not found, excluding a file that pins by version only, or nothing>.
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
