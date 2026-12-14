# register-upgrade — calibration examples

## Strong

A repository upgrades one release, during which the standard moved uv. The
versions below are illustrative, because a skill never repeats a version the
register pins. The plan, shown before any write:

```text
Upgrade v1.4.0 -> v1.5.0
  plugin       control-register 2.1.0, the release's own copy
  register     merges cleanly
  uv           version: 1.2.3 -> 1.2.4
  uv           sha256: bf65…526c -> 0bfe…ceab
  uv           checksums.also.uv-aarch64-unknown-linux-gnu.tar.gz: 1459…07d2 -> 9c7f…2767
    .devcontainer/setup.sh  uv version: 1 occurrence(s) of the old value
    .github/workflows/register-check.yml  uv checksums.also…: holds the uv version but not this digest: nothing to change
  .devcontainer/bin/container-session.mjs  unedited: replaced with the release's copy
  .devcontainer/bin/devcon-start  new in this release: added
```

The person chose **Upgrade all**. The script wrote the register, both pinned
files and both launcher files. `/register-install` moved the checker. No gate was
owed. `register-check run --control SUP-001 --control SUP-004` exited `0`, the
whole register exited `3` with SEC-003's remote blocks named, and the pull
request opened unmerged.

Why it is strong: every file changed by a script or a skill, the workflow's
absent arm64 digest was left absent rather than invented, and the verdict was
reported as the checker gave it.

## Weak

The same upgrade, run badly:

- The model read each owed gate's pre-flight for the plan, then "ran" the gates
  by rewriting their stamps with `sed` to the new skill version and contract.
  No gate wrote anything, one stamp was missed until `deployments` showed it,
  and every gate then read `CURRENT`. A stamp is the gate's record of writing
  its artefact; a rewritten one is a claim with no run behind it.

- The plan showed one conflict, the line under the `ref:`. The model picked
  **Take the release's** without asking, because it "looked like the standard's
  line". A conflict is the person's to answer, and the script refuses `apply`
  until each one has an answer for exactly that reason.
- The plan listed `.github/workflows/register-check.yml` as "old value not
  found". The model opened the file and wrote the new digest in by hand. That
  is the edit ADR 0069 removes: a digest typed from a plan is not one SUP-004
  has checked.
- It merged the pull request when its own `register-check` run exited `3`. The
  CI run is the verdict, and this skill never merges.
