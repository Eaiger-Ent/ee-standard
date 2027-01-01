# gate-supply-chain — dependency-update rules

Read by `SKILL.md` Step 2. Stable rules, held here rather than in the step.

**Lockfiles that must move together share one entry.** When two directories of
one ecosystem pin the same package and the repository holds them identical (a
template's copy of a lockfile, checked against the one in use), one proposal
per directory would leave each pull request failing until someone combined them
by hand. Write those directories as one entry, with `directories:` in place of
`directory:` and a group matching every dependency. The group needs
`group-by: dependency-name`: without it Dependabot still opens one pull request
per directory. The paths below are placeholders for the two directories the
repository holds identical:

```yaml
  - package-ecosystem: npm
    directories: [/.devcontainer, /<the directory holding the copy>]
    groups:
      together:
        patterns: ["*"]
        group-by: dependency-name
    schedule:
      interval: weekly
```

- **`UPDATE_STATE` shows a config covering every ecosystem and directory:**
  stamp it, and say it was adopted.
- **`UPDATE_STATE` shows a config missing an ecosystem or a directory:** add
  only the missing entries. Do not reformat the file — a wholesale rewrite makes this gate's
  change unreviewable.
- **Two bots configured:** leave both. A repository may run Dependabot for the
  ecosystems it understands and Renovate for what it cannot reach — a version
  literal in a shell script has no Dependabot manager. Check they do not overlap
  and say so; duplicate proposals for one ecosystem are noise a reviewer learns
  to ignore, which is how a real proposal gets ignored too.

Two entries are not package ecosystems and are added by repository feature
rather than by manifest: `github-actions` for a repository with workflows, and
`devcontainers` for one with a devcontainer. The checker requires both where the
feature is present. They are what keep SUP-003's SHA pins and DEV-001's feature
digests current — **a pin nothing updates rots at a known version**, which is a
different failure from an unpinned one and not a better one.

DEV-001 also pins the devcontainer's base **image** by digest, and Dependabot's
`devcontainers` ecosystem does not update it: it proposes new feature versions
only. Nothing in this gate's configuration moves the image digest. It needs
Renovate's `devcontainer` manager or a check by hand. The shared devcontainer
template's comment on its `image` line says the same.
