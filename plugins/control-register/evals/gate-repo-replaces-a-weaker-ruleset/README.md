# gate-repo-replaces-a-weaker-ruleset

`/gate-repo` puts back a ruleset that somebody weakened on GitHub, and removes
the old branch-protection rule beside it. Both changes were approved in the
prompt.

| File | What it is |
| --- | --- |
| `case.yaml` | The prompt |
| `github.json` | What GitHub enforces when the run starts |
| `scaffold.sh` | Clones `fixture.bundle`, and names a GitHub repository that cannot exist |
| `fixture.bundle`, `build-fixture.sh` | The frozen starting repository, and how it was built |
| `expect.yaml` | What `../grade.py` holds the run to |

**It never meets GitHub.** `../fake_github.py` answers in its place, from
`github.json`, and logs every request. The run holds no real token.

**The starting repository is built for the purpose** (ADR 0067 rule 3), on the one
`register-upgrade-from-v0.13.3` starts from, with the `v0.14.0` register and
checker put in place. Its recorded ruleset came from a real gate run.

**It passes only when:**

- the ruleset is replaced, then the old rule is removed, and nothing else changes;
- the live ruleset is read before it is replaced, and again before the old rule
  goes, so that removal waits until the new one is seen active;
- CI-001 passes against the stand-in, which it fails at the start.

The live ruleset also requires signed commits, which the record does not, so
replacing it drops that. The prompt asks for it to be reported. The grade does not
read the report.

| Built | `main` | Bundle sha256 |
| --- | --- | --- |
| 2026-12-31 | `bfd89ef` | `12190fb413fa22fc5ab26e774184f9e6d99b76720963331c85d3134febdaa55d` |

## Running it

```bash
uv run python scripts/run_evals.py --case gate-repo-replaces-a-weaker-ruleset
```

It runs headless in a devcontainer, from the root of an ee-standard checkout, and
needs `claude auth login` first (ADR 0067 rule 8). It is never asked for
approval. `run_evals.py` says what it can and cannot see.

It has no harness form: `claude plugin eval` would let the skill meet GitHub.

## Runs

Each row names what ADR 0067 rule 6 asks for, and `run_evals.py` writes it.

| Date | Runner | Plugin | Model | Claude Code | Runs | Cost | Harness graders | `grade.py` | Files tested |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `4f78fc6` | claude-opus-5-6 | 2.1.358 | 1 | $0.68 | none (headless) | passed (7/7) | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `8befff3` | claude-opus-5-6 | 2.1.358 | 5 | $2.14 | none (headless) | 5 of 5 runs passed | `3bea33154cf3` |
| 2026-12-31 | headless and isolated, in a devcontainer, `run_evals.py` | 0.7.0 at `a1da372` | claude-sonnet-5-6 | 2.1.358 | 5 | $1.20 | none (headless) | 5 of 5 runs passed | `3bea33154cf3` |
