# Upgrading an adoption

You adopted the standard with [`START-HERE.md`](START-HERE.md) and a new release
is out. An upgrade is three steps, all inside the container and in Claude Code.
`/register-upgrade` does the work between them: it merges your register with
the release's, moves the pinned tools and the checker, takes the launcher files
you never edited, re-runs every gate that is owed, and opens one pull request.

## 1 — Update the plugin

A skill cannot update the plugin it runs from, so this step is yours. Find the
copy you have; a shell command takes a `!` prefix in Claude Code:

```text
! claude plugin list | grep control-register
```

| The row ends | Run |
| --- | --- |
| `@ee-standard` | `/plugin marketplace update ee-standard`, then `/plugin update control-register@ee-standard` |
| `@ee-skills` | `/ee-skills-manage:skill-update`. If that copy has no `/register-upgrade` yet, upgrade by hand: [`docs/08-adopting.md`](docs/08-adopting.md) Appendix A |

Two rows means two copies: keep one, with
`/plugin uninstall control-register@ee-skills` to keep `ee-standard`. Then run
`/reload-plugins`.

**Done when** the command above prints one row, at a newer version.

## 2 — Run `/register-upgrade`

Start from your default branch, committed and pulled. The skill fetches first and
stops if the upgrade is already open or merged. In Claude Code:

```text
/register-upgrade
```

It moves to the newest release; `--to <tag>` names another. It plans first,
shows you one plan, and writes nothing until you answer **Upgrade all**. The
questions it can ask, and the places it stops, are in the two tables below.

**Done when** it reports **Upgraded** and names the pull request.

## 3 — Review the pull request

The pull request's body is the plan you confirmed. Its CI conformance run is the
verdict: it answers the remote checks your laptop cannot. The skill never
merges, so merging is yours, once that run is green **and** its report reads
CI-001 as `PASS`, or as `UNAVAILABLE (plan)` against a limit you recorded. The job
is also green when CI-001 could not be read, so the colour alone is not enough.

## What it asks you

| Question | When | What it means |
| --- | --- | --- |
| *Your control-register plugin is … from ee-skills, which can't be matched to a release. Upgrade anyway?* | Your plugin came from `ee-skills` | That marketplace numbers releases separately. **Upgrade anyway** if you updated it in step 1 |
| *controls.yaml, conflict N:* **Keep mine** / **Take the release's** | You and the release changed the same lines of your register | Pick one side. To have something else, pick one and edit the line in the pull request, where a reviewer sees it |
| The plan: **Upgrade all** / **Change an answer** / **Cancel** | Always, once | **Change an answer** re-asks the numbered gate questions you choose. **Cancel** writes nothing |
| A gate's own question, such as taking over a file | A gate owed a run has one | Answered from the plan. A question the plan did not show is asked during the run |
| Whatever `lint-md` or `lint-yaml` asks | Either is owed a run | They belong to other plugins and ask their own |

## Where it stops

| It says | Why | What to do |
| --- | --- | --- |
| **Blocked**: uncommitted changes | An upgrade on top of other work mixes two changes in one pull request | Commit or stash them, then run it again |
| **Blocked**: behind `origin`'s default branch | It would plan from a register that is no longer the branch's, and the upgrade may already be merged | `git pull`, then run it again |
| **Blocked**: an `upgrade/*` pull request is open | Somebody has an upgrade under way | Finish or close that pull request first |
| **Blocked**: `upgrade/<tag>` exists, or was merged | An earlier run made it | Merge, close or delete that branch and its pull request first |
| **Blocked**: the plugin is not the release's copy | Step 1 was skipped, or not reloaded | Run the commands it names, then `/reload-plugins` |
| **Blocked**: a release file cannot be fetched | The network, or GitHub | Try again, or upgrade by hand: Appendix A |
| **Failed**: `/gate-secrets` stopped at a `.gitleaks.toml` | From register contract 41 the scanner is Betterleaks, which does not read it | Upgrade by hand: Appendix A.3, *Moving past register contract 40* |
| **Already current** | Your register already names the newest release | Nothing |
| **Committed, no pull request** | Your token may not push or open one, or `origin` is not on GitHub. The plan said so before anything was written | Run the exact command it prints. Do not merge while CI-001 cannot be verified |
| **Cancelled** | You chose **Cancel** | Nothing was written |
| **Failed** | A script step, `/register-install` or a gate failed, or the whole register failed | No pull request. Read the failure it shows. Delete the branch and run again once it is fixed |

## What an upgrade does not touch

- **Your devcontainer, except its launcher.** An upgrade replaces only the
  launcher files you never edited: `.devcontainer/bin/container-session.mjs`
  and `devcon-start`. An edited one is kept, and the plan shows its diff. Any
  other template change you apply by hand, as Appendix A.3 does.
- **Your register's decisions.** It is merged with the release's, never
  replaced, and a conflict is yours to answer.
- **Decisions you recorded.** `deployment-decisions.yaml` stays as it is. One
  naming a version the release moved past reads as a **stale record** in
  `register-check deployments`.
- **The bots.** Dependabot and Renovate keep their configuration unless a gate
  that is owed a run rewrites it.
