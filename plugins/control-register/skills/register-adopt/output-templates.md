# register-adopt — output templates

Read by `SKILL.md` §Output. Emit the block whose trigger matches how the run ended.

## Adopted

Trigger: Step 5 exited `0` or `3` — or `1`, where every failing block is one
`SKILL.md` Step 6's exception names — and Step 6 committed.

```text
register-adopt deployed <n> controls in <repo>.
  gate-build         BLD-001, DEV-001
  gate-supply-chain  SUP-001, SUP-002, SUP-003
  gate-secrets       SEC-001, SEC-002, SEC-003
  gate-quality       LNT-001, TYP-001, TST-001
  gate-repo          CI-001 <or: cannot verify here — origin is <url>, not a GitHub repository>
  not applicable     IAC-001 (no *.tf)
  dispatch elsewhere DOC-001 (lint-md), YML-001 (lint-yaml) — already passing
Verified: register-check → exit <code>
  local loci PASS; <remote blocks that could not answer, and why>.
Still owed by a human: <platform acts>.
Landed before gate-repo: <sha> — pushed, so the protected branch already holds it.
Committed: <sha> — not pushed.

Next — the adoption is not finished until this commit is on main:
  1. <If gate-repo applied the ruleset:> main is protected, so land it by pull
     request: /exit, then `git switch -c adopt/finish`,
     `git push -u origin adopt/finish`, `gh pr create --fill`, and merge once its
     register-check job passes and its report reads CI-001 PASS. A green job
     alone is not enough: it also passes when CI-001 could not be read.
     <If the token may not open a pull request:> the same, opening it at
     https://github.com/<owner>/<name>/pull/new/adopt/finish instead of `gh`.
     <The plan found the token cannot push or cannot write rulesets, so gate-repo
     did not run:> give the token <permission> at
     https://github.com/settings/personal-access-tokens, then /register-adopt
     again. It pushes, then protects <default branch>. Do not merge before that.
     <Otherwise, on GitHub:> `git push`.
     <origin is not on GitHub:> do not merge on this result. CI-001 cannot be
     verified here. Push to a GitHub repository, then /register-adopt again.
  2. <each platform act above, one per line>
START-HERE.md § 5, *Then: land the last commit*, is this list with the reasons.
```

**The Next block is not optional, and it goes last**, where the reader's eye ends.
Number only the steps this run still owes; when nothing is, write
`Next: nothing — every control this plugin can reach holds.` If Step 5 exited
`1`, list the failing blocks verbatim above `Next`, each with the act that clears
it, so a red result reads as expected rather than as a failure.

Omit the `Landed before gate-repo` line when `gate-repo` was not selected: nothing was
committed or pushed before Step 6.

## Failed

Trigger: a gate, or `register-install` at row 5a, reported a failure and the sequence
stopped; or Step 5 exited `2`, or `1` on anything `SKILL.md` Step 6's exception does not name.

```text
register-adopt stopped at <gate>: <the failing block, verbatim>.
<n> gates ran before it and their changes are in the working tree, uncommitted.
Nothing has been committed and nothing has been pushed.
Next: <the act that clears that block>, then /register-adopt --yes again.
START-HERE.md § Your first full report says what each failure means.
```

When the push before `gate-repo` was refused, replace everything after
the first line with:

```text
<n> gates ran; their work is committed as <sha> and is not pushed: <GitHub's message>.
gate-repo did not run, so the default branch is not protected.
Next: <the token was refused: the exact git push command, once the token has <permission> |
  the branch is already protected: git push origin HEAD:refs/heads/adopt/finish, then a pull
  request from it>, then /register-adopt again.
```

When the stop is at `gate-repo`, or at Step 5 after it, the earlier gates' work was
committed and pushed before `gate-repo` ran. Replace the last two lines with:

```text
<n> gates ran before gate-repo; their work landed as <sha>, pushed.
<what gate-repo applied before it stopped, or "no ruleset was applied">.
```

## Cancelled

Trigger: **Cancel** at Step 3.

```text
register-adopt showed the plan and wrote nothing.
```

## Blocked

Trigger: a stop before Step 2 — `register-install` did not install the checker, the
register is missing or fails to load, `--repo` is not a git repository, the fetch
failed, the checkout is behind its remote, an `upgrade/*` pull request is open, or a stamp claims a contract ahead of the installed gate.

```text
register-adopt stopped before planning: <the cause, and the checker's or loader's message verbatim>.
Nothing has been written, committed or pushed.
Next: <the act that clears it — fix the register, run in a git repository, fix what git reported, update the checkout, finish the open upgrade, or report the AHEAD stamp>.
```

When `/register-install` did not install the checker, print its own block and add
nothing between it and these lines. Its `Next:` is the one next step:

```text
<register-install's Failed, Partial or Stopped block, unchanged>
register-adopt stopped there. It wrote nothing itself, and nothing is committed or pushed.
After that step, run /register-adopt again.
```

When a *dispatch elsewhere* control failed, the cause and the act are:

```text
register-adopt stopped before planning: <DOC-001, YML-001> fail, and their skills
are not this plugin's — this session cannot start them.
Nothing has been written, committed or pushed.
Next: in .claude/skill-config.yaml, under `lint-md:`, set `invocation:` to
<tools.markdownlint-cli2.invocation from the register>, or lint-md writes npx, which
DOC-001 fails; type /lint-md, then /lint-yaml; add node_modules/ to .gitignore and DOC-001's
editor extension (docs/08-adopting.md § 3); commit; then /register-adopt again.
```
