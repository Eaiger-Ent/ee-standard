#!/usr/bin/env -S uv run --no-project --with pyyaml python
"""Plan and apply the deterministic half of an upgrade (ADR 0069 rules 1 to 3 and 5).

Run through uv, as `read-install-address.py` is, so it needs nothing the
repository has not already installed:

    uv run --no-project --with pyyaml python upgrade.py plan --repo . --plugin "$plugin"
    uv run --no-project --with pyyaml python upgrade.py apply --repo . --plugin "$plugin" \
        [--take 0=release]

`plan` writes nothing. It prints what `apply` would do, and `apply` recomputes the
same plan from the same inputs before acting, so there is no plan file to go
stale between the two. What a model must not decide, this decides: which hunks
of the register apply, which files repeat a moved tool, and which launcher files
the adopter never edited. What only the person can decide, a conflict in the
register, it never decides: `apply` refuses until every conflict has an answer.

The checker, the gates and the pull request are not here. They are skills or
commands the skill runs (ADR 0069 rules 4, 6 and 7), and this script owns none
of them.

Exit codes: 0 done, 1 a stop the output names, 2 a usage error or a release
that could not be read.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

#: Where a release keeps what an upgrade reads. These are this standard's own
#: layout, the same at every tag, so they are constants rather than inputs.
PUBLISHED = "controls.published.yaml"
PLUGIN_JSON = "plugins/control-register/.claude-plugin/plugin.json"
TEMPLATE_BIN = "plugins/control-register/templates/devcontainer/bin"
REGISTER = "controls.yaml"
DEVCONTAINER = ".devcontainer/devcontainer.json"

#: The files the template ships verbatim and `register-check deployments`
#: compares (ADR 0069 rule 5): name in the template's `bin/`, path in a
#: repository, and whether a host shell runs it directly. A test holds these to
#: `register_check.deployments`, so the two cannot drift apart.
LAUNCHER = ".devcontainer/bin/container-session.mjs"
VERBATIM = (
    ("container-session.mjs", LAUNCHER, False),
    ("devcon-start", ".devcontainer/bin/devcon-start", True),
)

#: A provenance stamp is never rewritten: a site rewrite is the edit a bot's
#: bump makes, and a bot's bump changes no stamp (ADR 0069 rule 3, ADR 0038).
STAMP = re.compile(r"ee-control:")

TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


class Stop(Exception):
    """A stop the person must act on. Exit 1, and nothing written."""


# --- Reading a release --------------------------------------------------------


@dataclass
class Releases:
    """Files at a tag of the standard. From GitHub, or from a directory laid out
    as `<dir>/<ref>/<path>` for tests and for a machine with no network."""

    repository: str
    local: Path | None = None

    def read(self, ref: str, path: str) -> bytes | None:
        if self.local is not None:
            target = self.local / ref / path
            return target.read_bytes() if target.is_file() else None
        url = f"{_raw_base(self.repository)}/{ref}/{path}"
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                data: bytes = response.read()
                return data
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            raise

    def require(self, ref: str, path: str) -> bytes:
        data = self.read(ref, path)
        if data is None:
            raise Stop(f"{path} is not at {ref} of {self.repository}")
        return data

    def newest_tag(self) -> str:
        if self.local is not None:
            tags = [p.name for p in self.local.iterdir() if TAG.match(p.name)]
        else:
            listed = subprocess.run(
                ["git", "ls-remote", "--tags", "--refs", self.repository],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            tags = [line.rsplit("/", 1)[-1] for line in listed.splitlines()]
            tags = [t for t in tags if TAG.match(t)]
        if not tags:
            raise Stop(f"no release tag found at {self.repository}")
        return max(tags, key=_tag_key)


def _tag_key(tag: str) -> tuple[int, ...]:
    match = TAG.match(tag)
    assert match is not None
    return tuple(int(part) for part in match.groups())


def _raw_base(repository: str) -> str:
    match = re.match(r"^https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", repository)
    if not match:
        raise Stop(
            f"cannot fetch release files from {repository}: only a github.com "
            "repository is supported. Use the manual route in docs/08-adopting.md."
        )
    return f"https://raw.githubusercontent.com/{match.group(1)}"


# --- The plan -------------------------------------------------------------------


@dataclass
class Conflict:
    index: int
    yours: str
    base: str
    release: str


@dataclass
class ToolChange:
    tool: str
    field: str
    old: str
    new: str


@dataclass
class Site:
    path: str
    tool: str
    field: str
    occurrences: int
    #: False when the register lists a path the repository does not have, which
    #: is a different finding from a file that holds some other value.
    exists: bool = True
    #: True for a digest the file does not hold, in a file that does hold the
    #: tool's old version: it pins by version alone, and nothing is missing.
    version_only: bool = False


@dataclass
class LauncherFile:
    path: str
    action: str
    diff: str = ""


@dataclass
class Plan:
    old_ref: str
    new_ref: str
    plugin: dict[str, str]
    register: str
    conflicts: list[Conflict] = field(default_factory=list)
    tools: list[ToolChange] = field(default_factory=list)
    sites: list[Site] = field(default_factory=list)
    launcher: list[LauncherFile] = field(default_factory=list)


def read_register(repo: Path) -> dict[str, Any]:
    path = repo / REGISTER
    if not path.is_file():
        raise Stop(f"no {REGISTER} in {repo}: there is no adoption to upgrade")
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise Stop(f"{REGISTER} is not a mapping")
    return loaded


def install_address(register: dict[str, Any]) -> tuple[str, str]:
    install = (((register.get("tools") or {}).get("register-check") or {}).get("install")) or {}
    repository, ref = install.get("repository"), install.get("ref")
    if not repository or not ref:
        raise Stop(
            "controls.yaml names no `tools.register-check.install` repository and "
            "ref, so there is no release to upgrade from"
        )
    return str(repository), str(ref)


def plugin_status(plugin: Path | None, release_version: str) -> dict[str, str]:
    """ADR 0069 rule 1. The `ee-skills` copy is numbered separately, so a match
    cannot be computed for it, and saying so is the honest answer."""
    if plugin is None:
        return {"status": "unknown", "release": release_version}
    manifest = plugin / ".claude-plugin" / "plugin.json"
    if not manifest.is_file():
        return {"status": "unknown", "release": release_version}
    installed = str(json.loads(manifest.read_text(encoding="utf-8")).get("version", ""))
    marketplace = plugin.parent.parent.name
    status = (
        "unmatchable"
        if marketplace == "ee-skills"
        else ("match" if installed == release_version else "differs")
    )
    return {
        "status": status,
        "installed": installed,
        "release": release_version,
        "marketplace": marketplace,
    }


def merge(base: str, release: str, yours: str) -> tuple[str, list[Conflict]]:
    """Three-way, as text (ADR 0069 rule 2). Returns the merged text with
    `git merge-file` markers, and the conflicts it found."""
    with tempfile.TemporaryDirectory() as tmp:
        paths = {}
        for name, text in (("yours", yours), ("base", base), ("release", release)):
            paths[name] = Path(tmp) / name
            paths[name].write_text(text, encoding="utf-8")
        result = subprocess.run(
            [
                "git",
                "merge-file",
                "-p",
                "--diff3",
                "-L",
                "yours",
                "-L",
                "base",
                "-L",
                "release",
                str(paths["yours"]),
                str(paths["base"]),
                str(paths["release"]),
            ],
            capture_output=True,
            text=True,
        )
    if result.returncode < 0 or result.returncode > 127:
        raise Stop(f"git merge-file failed: {result.stderr.strip()}")
    return result.stdout, _conflicts(result.stdout)


_MARK = re.compile(r"^(<{7}|\|{7}|={7}|>{7})(?: .*)?$")


def _conflicts(merged: str) -> list[Conflict]:
    found: list[Conflict] = []
    part: str | None = None
    buffers: dict[str, list[str]] = {}
    for line in merged.splitlines(keepends=True):
        mark = _MARK.match(line.rstrip("\n"))
        if mark and mark.group(1).startswith("<"):
            part, buffers = "yours", {"yours": [], "base": [], "release": []}
        elif mark and part is not None and mark.group(1).startswith("|"):
            part = "base"
        elif mark and part is not None and mark.group(1).startswith("="):
            part = "release"
        elif mark and part is not None and mark.group(1).startswith(">"):
            found.append(
                Conflict(
                    len(found),
                    "".join(buffers["yours"]),
                    "".join(buffers["base"]),
                    "".join(buffers["release"]),
                )
            )
            part = None
        elif part is not None:
            buffers[part].append(line)
    return found


def resolve(merged: str, takes: dict[int, str]) -> str:
    """Replace each conflict with the side the person chose, in order."""
    out: list[str] = []
    index, part = -1, None
    chosen: list[str] = []
    for line in merged.splitlines(keepends=True):
        mark = _MARK.match(line.rstrip("\n"))
        if mark and mark.group(1).startswith("<"):
            index += 1
            part, chosen = "yours", []
        elif mark and part is not None and mark.group(1).startswith("|"):
            part = "base"
        elif mark and part is not None and mark.group(1).startswith("="):
            part = "release"
        elif mark and part is not None and mark.group(1).startswith(">"):
            out.extend(chosen)
            part = None
        elif part is None:
            out.append(line)
        elif part == takes[index]:
            chosen.append(line)
    return "".join(out)


def tool_changes(base: dict[str, Any], release: dict[str, Any]) -> list[ToolChange]:
    """Every pinned value the release moved: a version, a digest, or another
    architecture's digest under `checksums.also`."""
    changes: list[ToolChange] = []
    old_tools, new_tools = base.get("tools") or {}, release.get("tools") or {}
    for tool, new in new_tools.items():
        old = old_tools.get(tool)
        if not isinstance(old, dict) or not isinstance(new, dict):
            continue
        for key in ("version", "sha256"):
            if key in old and key in new and str(old[key]) != str(new[key]):
                changes.append(ToolChange(tool, key, str(old[key]), str(new[key])))
        old_also = ((old.get("checksums") or {}).get("also")) or {}
        new_also = ((new.get("checksums") or {}).get("also")) or {}
        for asset, digest in new_also.items():
            if asset in old_also and str(old_also[asset]) != str(digest):
                changes.append(
                    ToolChange(tool, f"checksums.also.{asset}", str(old_also[asset]), str(digest))
                )
    return changes


def _pattern(change: ToolChange) -> re.Pattern[str]:
    """The old value as a whole token: `1.2.3` must not match inside
    `1.2.34`, and a digest must not match inside a longer hex string."""
    edge = r"[\d.]" if change.field == "version" else r"[0-9A-Fa-f]"
    return re.compile(rf"(?<!{edge}){re.escape(change.old)}(?!{edge})")


def sites(repo: Path, register: dict[str, Any], changes: list[ToolChange]) -> list[Site]:
    """Every path the repository's own register lists in `tools.<tool>.pinned_at`,
    for each value that moved (ADR 0069 rule 3, ADR 0045)."""
    found: list[Site] = []
    tools = register.get("tools") or {}
    for change in changes:
        for rel in (tools.get(change.tool) or {}).get("pinned_at") or []:
            path = repo / str(rel)
            count = 0
            if path.is_file():
                pattern = _pattern(change)
                for line in path.read_text(encoding="utf-8").splitlines():
                    if not STAMP.search(line):
                        count += len(pattern.findall(line))
            found.append(Site(str(rel), change.tool, change.field, count, path.is_file()))
    versioned = {(s.tool, s.path) for s in found if s.field == "version" and s.occurrences}
    for site in found:
        if site.field != "version" and not site.occurrences:
            site.version_only = (site.tool, site.path) in versioned
    return found


def launcher(repo: Path, releases: Releases, old_ref: str, new_ref: str) -> list[LauncherFile]:
    """ADR 0069 rule 5: replace a copy only when it is byte-identical to the old
    release's. An edited copy is the adopter's and is listed, never overwritten."""
    if not (repo / DEVCONTAINER).is_file():
        return []
    has_launcher = (repo / LAUNCHER).is_file()
    found: list[LauncherFile] = []
    for name, rel, executable in VERBATIM:
        new = releases.read(new_ref, f"{TEMPLATE_BIN}/{name}")
        if new is None:
            continue
        path = repo / rel
        if not path.is_file():
            if rel == LAUNCHER or not has_launcher:
                found.append(LauncherFile(rel, "skip-docker-only"))
            else:
                found.append(LauncherFile(rel, "add"))
            continue
        yours = path.read_bytes()
        if yours == new:
            mode_ok = not executable or _git_mode(repo, rel) == "100755"
            found.append(LauncherFile(rel, "current" if mode_ok else "fix-mode"))
        elif yours == releases.read(old_ref, f"{TEMPLATE_BIN}/{name}"):
            found.append(LauncherFile(rel, "replace"))
        else:
            diff = "".join(
                difflib.unified_diff(
                    new.decode("utf-8", "replace").splitlines(keepends=True),
                    yours.decode("utf-8", "replace").splitlines(keepends=True),
                    f"{new_ref}/{name}",
                    rel,
                )
            )
            found.append(LauncherFile(rel, "edited", diff))
    return found


def _git_mode(repo: Path, rel: str) -> str | None:
    staged = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-s", "--", rel],
        capture_output=True,
        text=True,
    ).stdout.split()
    return staged[0] if staged else None


def make_plan(repo: Path, plugin: Path | None, to: str | None, local: Path | None) -> Plan:
    register = read_register(repo)
    repository, old_ref = install_address(register)
    releases = Releases(repository, local)
    new_ref = to or releases.newest_tag()
    release_plugin = json.loads(releases.require(new_ref, PLUGIN_JSON))
    plan = Plan(
        old_ref,
        new_ref,
        plugin_status(plugin, str(release_plugin.get("version", ""))),
        "current" if old_ref == new_ref else "clean",
    )
    if old_ref == new_ref:
        return plan
    base = releases.require(old_ref, PUBLISHED).decode("utf-8")
    release = releases.require(new_ref, PUBLISHED).decode("utf-8")
    yours = (repo / REGISTER).read_text(encoding="utf-8")
    _, plan.conflicts = merge(base, release, yours)
    if plan.conflicts:
        plan.register = "conflicts"
    plan.tools = tool_changes(yaml.safe_load(base), yaml.safe_load(release))
    plan.sites = sites(repo, register, plan.tools)
    plan.launcher = launcher(repo, releases, old_ref, new_ref)
    return plan


# --- Applying it ----------------------------------------------------------------


def apply(
    repo: Path, plugin: Path | None, to: str | None, local: Path | None, takes: dict[int, str]
) -> Plan:
    plan = make_plan(repo, plugin, to, local)
    if plan.plugin["status"] == "differs":
        raise Stop(_plugin_stop(plan))
    if plan.register == "current":
        return plan
    unanswered = [c.index for c in plan.conflicts if c.index not in takes]
    if unanswered:
        raise Stop(
            f"conflicts {unanswered} in controls.yaml have no answer: pass --take N=yours|release"
        )
    releases = Releases(install_address(read_register(repo))[0], local)
    base = releases.require(plan.old_ref, PUBLISHED).decode("utf-8")
    release = releases.require(plan.new_ref, PUBLISHED).decode("utf-8")
    path = repo / REGISTER
    merged, _ = merge(base, release, path.read_text(encoding="utf-8"))
    path.write_text(resolve(merged, takes), encoding="utf-8")

    for site in plan.sites:
        if site.occurrences == 0:
            continue
        change = next(c for c in plan.tools if (c.tool, c.field) == (site.tool, site.field))
        target = repo / site.path
        pattern = _pattern(change)
        lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        rewritten = [
            line if STAMP.search(line) else pattern.sub(change.new, line) for line in lines
        ]
        # Writing an existing file keeps its mode, so setup.sh stays executable.
        target.write_text("".join(rewritten), encoding="utf-8")

    for entry in plan.launcher:
        if entry.action not in {"replace", "add", "fix-mode"}:
            continue
        name, rel, executable = next(v for v in VERBATIM if v[1] == entry.path)
        target = repo / rel
        if entry.action != "fix-mode":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(releases.require(plan.new_ref, f"{TEMPLATE_BIN}/{name}"))
        if executable:
            target.chmod(0o755)
        # The mode a clone gets is the index's, so the file is staged with it.
        subprocess.run(["git", "-C", str(repo), "add", "--", rel], check=True)
        if executable:
            subprocess.run(
                ["git", "-C", str(repo), "update-index", "--chmod=+x", "--", rel], check=True
            )
    return plan


def _plugin_stop(plan: Plan) -> str:
    p = plan.plugin
    return (
        f"the installed control-register is {p.get('installed')} and {plan.new_ref} ships "
        f"{p.get('release')}. Update the plugin first: in Claude Code, "
        "/plugin marketplace update ee-standard, then "
        "/plugin update control-register@ee-standard, then /reload-plugins."
    )


# --- Output ---------------------------------------------------------------------


def render(plan: Plan) -> str:
    lines = [f"Upgrade {plan.old_ref} -> {plan.new_ref}"]
    p = plan.plugin
    lines.append(
        {
            "match": (
                f"  plugin       control-register {p.get('installed')}, the release's own copy"
            ),
            "differs": f"  plugin       STOP: {_plugin_stop(plan)}",
            "unmatchable": (
                f"  plugin       control-register {p.get('installed')} from ee-skills, which is "
                "numbered separately: say which release it was promoted from"
            ),
            "unknown": "  plugin       not checked: no plugin directory was given",
        }[p["status"]]
    )
    if plan.register == "current":
        lines.append(f"  register     already at {plan.new_ref}: nothing to upgrade")
        return "\n".join(lines)
    if plan.conflicts:
        lines.append(f"  register     {len(plan.conflicts)} conflict(s), each needs your answer:")
        for c in plan.conflicts:
            lines.append(
                f"    [{c.index}] yours:\n{_indent(c.yours)}    release:\n{_indent(c.release)}"
            )
    else:
        lines.append("  register     merges cleanly")
    for change in plan.tools:
        lines.append(f"  {change.tool:<12} {change.field}: {change.old} -> {change.new}")
    for site in plan.sites:
        if not site.exists:
            verdict = "not in this repository: pinned_at lists a file you do not have"
        elif site.occurrences:
            verdict = f"{site.occurrences} occurrence(s) of the old value"
        elif site.version_only:
            verdict = f"holds the {site.tool} version but not this digest: nothing to change"
        else:
            verdict = "old value not found: left alone, check it by hand"
        lines.append(f"    {site.path}  {site.tool} {site.field}: {verdict}")
    words = {
        "current": "already the release's copy",
        "replace": "unedited: replaced with the release's copy",
        "add": "new in this release: added",
        "fix-mode": "the release's copy, but git does not record its exec bit: the upgrade sets it",
        "edited": "you edited it: kept, with the difference below",
        "skip-docker-only": "absent: this repository runs on Docker only, left alone",
    }
    for entry in plan.launcher:
        lines.append(f"  {entry.path}  {words[entry.action]}")
        if entry.diff:
            lines.append(_indent(entry.diff))
    return "\n".join(lines)


def _indent(text: str) -> str:
    return "".join(f"      {line}" for line in text.splitlines(keepends=True))


def _takes(values: list[str]) -> dict[int, str]:
    takes: dict[int, str] = {}
    for value in values:
        index, _, side = value.partition("=")
        if not index.isdigit() or side not in {"yours", "release"}:
            raise SystemExit(f"--take {value!r}: expected N=yours or N=release")
        takes[int(index)] = side
    return takes


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="upgrade.py", description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "apply"])
    parser.add_argument("--repo", type=Path, default=Path())
    parser.add_argument("--plugin", type=Path, help="the installed control-register's directory")
    parser.add_argument("--to", help="the release tag to move to (default: the newest)")
    parser.add_argument("--releases", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--take", action="append", default=[], metavar="N=yours|release")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    try:
        if args.command == "plan":
            plan = make_plan(repo, args.plugin, args.to, args.releases)
        else:
            plan = apply(repo, args.plugin, args.to, args.releases, _takes(args.take))
    except Stop as stop:
        print(f"STOP: {stop}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, subprocess.CalledProcessError) as err:
        print(f"ERROR: could not read the release: {err}", file=sys.stderr)
        return 2
    print(json.dumps(asdict(plan), indent=2) if args.json else render(plan))
    if args.command == "plan" and plan.plugin["status"] == "differs":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
