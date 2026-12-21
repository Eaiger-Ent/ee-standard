# ADR 0070: The Launcher Returns a Container's Freed Disk to the Host

**Status:** Accepted
**Date:** 2026-12-21
**Revision:** 1

## Background

**The problem.** On Apple `container`, a container's root filesystem is a sparse
file on the Mac, `containers/<id>/rootfs.ext4` under the runtime's application
directory. Its limit is 512 GiB. Each named volume is a sparse file of the same
kind, `volumes/<name>/volume.img`. The guest formats both as ext4 and mounts
them `nodiscard`, and nothing runs `fstrim`. When the guest frees a block, the
host is not told, so the block stays allocated on the Mac. The file's
allocated size is the high-water mark of everything ever written to it, not
what it holds.

**What was measured, on 2026-12-21,** on one Mac running seven containers this launcher
started, one per repository, under `container` 1.7.1:

| Container | Allocated on the Mac | In use in the guest | Written to the root disk since it was created |
| --- | --- | --- | --- |
| `ee-standard-dev` | 119 GB | 7.0 GB | 553 GiB |
| Another repository's | 140 GB | 4.6 GB | 247 GiB |
| A third | 55 GB | 8.2 GB | 179 GiB |
| The other four, together | 31 GB | 12 GB | 66 GiB |

That is 345 GB of the Mac's disk held against 32 GB of data.

Two writers were identified inside `ee-standard-dev`:

- **Temporary files.** One run of `uv run pytest` wrote 411 MiB to the root
  disk. With `TMPDIR` pointed at the bind-mounted checkout, the same run wrote
  62 MiB. About 85% of the suite's root writes are temporary files that it
  later deletes.
- **Claude Code updating itself.** The `claude-code` feature installs Claude
  into `/usr/local/share/nvm`, about 650 MB, and every update rewrites it there
  and adds to `~/.npm/_cacache`. That cache held 3.1 GB, and 848 MiB of it had
  been written in the previous seven days.

Neither writer is a fault. Only the disk's failure to shrink is.

**What the runtime already offers.** `container clean <id>`, added in 1.4.1
([apple/container#1949](https://github.com/apple/container/pull/1949), closing
[#1763](https://github.com/apple/container/issues/1763)), trims a running
container's root filesystem and its read-write block volumes from the host,
through the runtime. Virtualization framework releases the blocks the guest
trims. The request that led to it,
[#1402](https://github.com/apple/container/issues/1402), describes this
fault. A probe container confirmed it under 1.7.1. Writing and deleting 1 GiB
grew its `rootfs.ext4` from 1.9 GB to 2.9 GB. One `container clean` took it back
to 1.9 GB in 0.4 seconds, with the container running and nothing in it
changed.

Release 1.8.0 (2026-12-15) also cleans every running container hourly
([#2380](https://github.com/apple/container/pull/2380), closing
[#2206](https://github.com/apple/container/issues/2206)). An open request,
[#2629](https://github.com/apple/container/issues/2629), adds a first clean
soon after start, because a container that runs for less than an hour is never
cleaned under 1.8.0.

## Alternatives Considered

### Option 1: Write less to the root disk (`--tmpfs`, named volumes)

Mount `/tmp` as tmpfs, and put `~/.cache` and `~/.npm` on named volumes.

**Pros:** Needs no privilege. A tmpfs `/tmp` removes about 85% of a test run's
root writes.

**Cons:** A named volume is the same sparse ext4 file as the root disk, so it
moves the growth without stopping it. A tmpfs is charged to the `--memory` the
container is given, and under ADR 0063 F8 the host keeps what the guest has
touched until `stop`, so the tmpfs's high-water mark becomes host memory.
`--tmpfs` would also be a new `runArgs` flag that Docker reads too, and Docker
mounts it `noexec` by default. A `/tmp` that cannot run a file is a different
container on the other engine. Even then it fixes one writer. Claude's
updates, `uv`, `npm` and pre-commit write elsewhere.

### Option 2: A disposable root disk, rebuilt when it drifts

Have the launcher compare the host's allocated size of `rootfs.ext4` with `df`
in the guest, and warn or offer `up --rebuild` past a threshold.

**Pros:** Needs no privilege, and it works on any `container` version.

**Cons:** A rebuild loses `~/.cache`, `~/.local`, shell history and anything in
`/tmp`, and it interrupts every session open in the container. The launcher
would also read a path inside Apple's application directory, which is an
implementation detail with no documented contract. It treats the symptom
by throwing away the container when the runtime can return the space with the
container still running.

### Option 3: Trim from inside the container (`--cap-add SYS_ADMIN`)

Give the container `CAP_SYS_ADMIN` and run `fstrim /` at start or on a timer.

**Pros:** It is the textbook fix, and the virtual disk supports discard
(`discard_max_bytes` is non-zero).

**Cons:** `vscode` has passwordless `sudo` in the base image, so the capability
would reach any code running in the session as `mount`, `unshare`, namespace
and device control. That is the "materially better starting position" ADR 0006
exists to deny. It would also add a privileged flag to `runArgs` that Docker
honours as well. Rejected without being tried.

### Option 4: Let the runtime do it (`container clean`)

The launcher runs `container clean <container>` whenever it starts a session,
and before `stop`. A `container` at 1.8.0 or later also cleans hourly by
itself.

**Pros:** It fixes the cause, freed blocks never reaching the host, for every
writer at once, including the `~/.claude` volume. It runs from the host through
the runtime, so the container gains no capability and `runArgs` does not
change. Docker does not see it. It is one runtime call that the platform owns
and documents.

**Cons:** Under 1.7.1, a container grows between cleans by whatever a session
writes and deletes. A long session can still reach several gigabytes before the
next `up` or `stop`. That is a bound set by work, where the fault was a bound
set by the container's lifetime. Under 1.8.0, the hourly clean bounds it to
about an hour of churn. Below 1.4.1 the subcommand does not exist.

## Decision

**We will take Option 4.** The launcher runs `container clean` against its own
container:

1. at the end of every `up`, so every `claude`, `shell` and `exec` session
   starts by returning what earlier sessions freed, and
2. at `stop`, before stopping, because a stopped container cannot be cleaned.

It names its own container, never every container on the Mac. A clean that
fails is a **warning, not a refusal**, naming the exit status. It changes how
much of the Mac's disk the container holds, never what the container is, so it
is not part of the launcher's refusal rule (ADR 0063).

Options 1 and 2 stay unadopted. Neither is needed once the runtime returns the
space, and each changes what a session gets: a `/tmp` with a memory cost and a
different meaning on Docker, or a container thrown away. Option 3 is rejected
under ADR 0006.

`docs/06-devcontainer-setup.md` § 1 recommends `container` 1.8.0 or later for
its hourly clean, and gives the procedure for reclaiming the space already
held. Nothing requires 1.8.0. The launcher works the same on 1.7.1, and a
version floor would refuse a working container over disk usage.

Ratified on 2026-12-21 by WhoMe192, choosing Option 4 over Options 1 to 3 as
set out above.

## Consequences

**Positive outcomes:**

- A container's disk files stay close to what is in them, with no change to
  `devcontainer.json`, `runArgs`, the image or any control.
- The space already held is reclaimed with the containers running. No session
  is interrupted and no state is lost.
- The fix covers every repository that copies the template launcher, because
  the template's copy is identical.

**Trade-offs and risks:**

- `container clean` runs on every `up`. On a container with a large backlog of
  freed blocks, the first clean takes longer than 0.4 seconds.
- Between cleans, under 1.7.1, the disk grows by a session's churn. The two
  writers measured above remain. Turning off Claude Code's self-update in the
  container would remove one of them, but it changes which Claude version
  runs. That is a separate decision.
- A `container` older than 1.4.1 gets a warning at every `up`. That is the
  intended behaviour: the disk is not being reclaimed, and the developer
  should know.

**What this ADR does not change.** ADR 0006: the container gains no
capability. ADR 0063: the launcher's inputs, its closed sets and its refusal
rule are unchanged. `RUN_ARG_FLAGS` does not widen. ADR 0066: both engines stay
first class. Docker is unaffected.

## Related ADRs

- [ADR 0006](0006-containers-run-unprivileged.md): why Option 3 is rejected.
- [ADR 0063](0063-apple-container-runs-what-the-cli-resolved.md): the launcher.
  This adds a runtime call it makes. F8 is the memory counterpart of this
  fault.
- [ADR 0066](0066-apple-container-is-a-first-class-engine.md): the template
  copy that carries the fix to adopters.

## References

- [apple/container#1402](https://github.com/apple/container/issues/1402):
  freed filesystem blocks are not returned to macOS.
- [apple/container#1949](https://github.com/apple/container/pull/1949): the
  `container clean` command, in 1.4.1.
- [apple/container#2380](https://github.com/apple/container/pull/2380): the
  hourly clean, in 1.8.0.
- [apple/container#2629](https://github.com/apple/container/issues/2629): open,
  a first clean soon after start.
- [`06-devcontainer-setup.md`](../06-devcontainer-setup.md) § 1: the operator
  steps.
