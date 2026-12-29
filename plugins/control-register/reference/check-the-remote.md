# Check the remote before you plan, and the token before you write

Read by `register-adopt` and `register-upgrade`, the two skills whose work ends
on a remote. It is held here, once, rather than repeated in both (ADR 0036, in
the standard's own repository).

Everything in § 1 and § 2 runs before the plan is shown, and changes nothing.

## 1 — Is this checkout current, and is the work already done?

```bash
git -C "$REPO" rev-parse --is-inside-work-tree
git -C "$REPO" remote get-url origin
git -C "$REPO" fetch --quiet origin
git -C "$REPO" ls-remote --symref origin HEAD
git -C "$REPO" rev-list --count "HEAD..origin/$DEFAULT"
```

`$DEFAULT` is the branch on the `ls-remote` command's `ref: refs/heads/…` line.
Compare with `origin/$DEFAULT`, not with the branch's own upstream: a local
branch can be level with its upstream, or have none, and still be behind. A
single-branch clone has no `origin/$DEFAULT`: fetch it by name, then count again.

```bash
git -C "$REPO" fetch --quiet origin "+refs/heads/$DEFAULT:refs/remotes/origin/$DEFAULT"
```

Where `origin` is on GitHub, look for upgrade work under way or landed:

```bash
cd "$REPO" && gh pr list --state all --search 'head:upgrade/' --limit 50 \
  --json number,state,headRefName,url
```

| What you find | What to do |
| --- | --- |
| The first command does not print `true` | **Blocked.** It is not a git repository, which is not the same as one with no `origin` |
| No `origin` | Say so, and skip the rest of this section. There is nothing to be behind |
| The fetch fails | **Blocked**, with git's error. A plan from a checkout nobody could compare may be of work already done |
| The count is not `0` | **Blocked.** Show `git log --oneline "HEAD..origin/$DEFAULT"`, and any merged `upgrade/*` pull request that is in it: that work is already done. The person updates the checkout. Do not pull for them |
| An open `upgrade/*` pull request, other than the current branch's own | **Blocked.** Name it and its URL. A second run would write the same files twice |
| `ls-remote` names no default branch, or `gh` cannot answer | Say which check did not run, and why, in the plan. Go on |

## 2 — Can this machine push, and open a pull request?

Only where `origin` is on GitHub. With any other remote, or none, go to § 4.

```bash
git -C "$REPO" push --dry-run --no-verify origin HEAD:refs/heads/register-permission-check
cd "$REPO" && gh api -i -X POST "repos/{owner}/{repo}/pulls"
```

Neither writes anything. The first is a dry run, so it creates no branch, and
`--no-verify` only keeps the `pre-push` hooks from running for a push that does
not happen. If it fails, this machine may not push: quote git's error, and expect
§ 3. If it passes, a protected branch or a ruleset can still refuse the real push.
The second sends no body, so GitHub has nothing to create, and its
status answers the question:

| Status of the second | Meaning |
| --- | --- |
| `422` | The token may open a pull request |
| `403` whose message is not about a rate limit, or `404` | It may not. GitHub hides some writes with a `404`. On a `403`, the `x-accepted-github-permissions` header names the permission that is missing |
| Anything else | Unknown. Say so, and rely on § 3 |

**Say the answer in the plan, before anything is written**: what this run will
be able to finish, and what will be left to the person. The dry run never
sees the token's **Workflows** permission, which GitHub checks only on a real
push that changes `.github/workflows/`. § 3 covers that too.

## 3 — When GitHub refuses at the last step

A `403`, or `Resource not accessible by personal access token`, is an answer.
Do not retry, do not look for another token, and do not undo the work.

**Read the message before you name a cause.** `GH006`, `GH013`, `protected branch` or
`repository rule violations` means the branch is already protected, and no
permission changes that: push the same commit to a new branch and open a pull
request from it. Only a message about access or a permission is the token's.

1. **Push the branch**, if the push itself was not what was refused.
2. **Print the exact command** that finishes the job, filled in and ready to
   paste, for example:

   ```text
   gh pr create --head upgrade/v1.2.3 --title "chore(standard): upgrade to v1.2.3" --fill
   ```

   Or the page: `https://github.com/<owner>/<name>/pull/new/<branch>`.
3. **Name the missing permission**, if that was the cause, and where it is changed:
   `https://github.com/settings/personal-access-tokens`.

## 4 — Where a control cannot be verified here

CI-001's ruleset, SEC-001's push protection and SEC-003's credentials are state
on GitHub. With a remote that is not GitHub (a git bundle, another host), or no
remote, no token and no re-run will answer them. In the plan and in the report,
give each one its own line:

```text
CI-001   cannot verify here   origin is <url, or "not set">, which is not a GitHub repository
```

CI-001 also asks for a ruleset recorded in the repository, which only `gate-repo`
writes. Where there is none, the checker reads CI-001 as `FAIL` and exits `1`.
Show that as given, with this line beside it as the reason.

- **Never call it a pass**, and never call it a missing token.
- **Do not dispatch `gate-repo`, and do not push.** There is no ruleset to apply
  and no pull request to open. Say what is committed, and that these controls
  are owed once the repository is on GitHub.

## 5 — When to say *merge*

**Never tell the person to merge while CI-001 is unverified.** A green
`register-check` job is not enough on its own: the job lets exit `3` through, so
it is green when CI-001 could not be read. Say *merge* only with this condition
attached: the job passes **and** its report reads CI-001 as `PASS`, or as
`UNAVAILABLE (plan)` against a limit the repository has recorded.

## 6 — What to commit

Stage by name, with `git -C "$REPO" add -- <each path this run wrote>`: the
files the script, `/register-install` and the gates each reported writing. Never
`git add -A`, `--all` or `.`. Anything else in `git status --porcelain` was not
this run's: leave it, and name it.
