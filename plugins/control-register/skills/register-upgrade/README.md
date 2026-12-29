# register-upgrade

Moves a repository that has already adopted the control standard onto a newer
release, in one command, and ends in one pull request.

## What it does

1. **Checks the work is not already done.** It fetches, compares your checkout
   with the default branch on `origin`, and looks for `upgrade/*` pull requests.
2. **Checks the plugin is the release's copy.** A skill cannot update the plugin
   it runs from, so it stops and names the update command when they differ.
3. **Merges your register three ways.** It compares your `controls.yaml` with the
   register published at the release you are on and at the release you are
   moving to, using `git merge-file`. A line only the release changed applies by
   itself. A line you both changed is a question for you.
4. **Moves every pinned tool.** When the release moves a tool's version or
   digest, it rewrites that value in every file your register lists under
   `tools.<tool>.pinned_at`, the way a Renovate bump would.
5. **Moves the checker**, by running `/register-install`.
6. **Takes the launcher files you never edited.** `bin/container-session.mjs`
   and `bin/devcon-start` are replaced only if your copy matches the old
   release's exactly. An edited copy is kept, and its difference is shown.
7. **Re-runs the gates that are owed**, from one plan with one answer.
8. **Opens a pull request**, and never merges it. It asks what your token may do
   before it writes anything. If the token cannot open a pull request, the plan
   says so, and you get the pushed branch and the exact command instead.

## Approach

### Why a script does half of it

Steps 3, 4 and 6 are decided by `scripts/upgrade.py`, not by the model. Which
hunks apply, which files repeat a version, and which launcher files are
unedited are facts a computer can settle, and a model reading prose can get
them wrong. The script has its own tests in the standard's repository
(`tests/test_register_upgrade.py`), built from the real `v0.13.3` and `v0.13.5`
releases.

The model's part is what a script cannot do: ask you about a conflict, run the
gates and `/register-install`, and open the pull request.

### Why the remote and the token are read first

A checkout behind `origin` plans an upgrade that may already be merged, and a token
that cannot open a pull request is found at the last step, after everything is
written. Both are cheap to ask first, and asking changes nothing.

## Running it

```text
/register-upgrade
```

Update the plugin first. The skill tells you how if you have not.

## References

- [`git merge-file`](https://git-scm.com/docs/git-merge-file), the three-way merge the
  script runs on `controls.yaml`.
- [Permissions required for fine-grained personal access tokens](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens),
  which is what a `403` from the pull-request check is about.

ADR 0069 in the standard's repository is the decision this skill implements, and
`docs/04-build-plan.md` Phase 17 is its criteria.
