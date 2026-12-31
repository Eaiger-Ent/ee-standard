#!/usr/bin/env -S uv run --no-project --with pyyaml python
"""Grade an eval workspace with register-check (ADR 0067 rule 1).

`claude plugin eval` has no grader that runs a command, so this runs after it,
over the workspace `--keep-temp` kept:

    claude plugin eval plugins/control-register --case <name> --scaffold \\
        --keep-temp --json result.json ...
    plugins/control-register/evals/grade.py <kept dir> --case <case dir>

Where the harness cannot sandbox a shell, as in a devcontainer, the case runs
headless (ADR 0067 rule 8), and the argument is the repository that run left:

    plugins/control-register/evals/grade.py <run dir> --case <case dir>

The workspace is copied out before anything runs in it, and git runs with the
programs a repository's configuration can start switched off, as the harness
itself does: the kept directory is the plugin's output, and the harness asks
that no git run inside it. Every check runs the repository's own pinned
checker, the one its CI would run.

Exit 0 when every expectation in the case's `expect.yaml` holds, 1 when one
does not, 2 when the workspace or the case cannot be read.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

#: As the harness does for each run: hooks, fsmonitor and credential helpers off.
SAFE_GIT = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_COUNT": "3",
    "GIT_CONFIG_KEY_0": "core.hooksPath",
    "GIT_CONFIG_VALUE_0": "/dev/null",
    "GIT_CONFIG_KEY_1": "core.fsmonitor",
    "GIT_CONFIG_VALUE_1": "false",
    "GIT_CONFIG_KEY_2": "credential.helper",
    "GIT_CONFIG_VALUE_2": "",
}
#: A gate row `deployments` prints when the gate is owed a run: the states in
#: `register_check.deployments.OWED`, as `State` prints them (with a space).
#: Spelled here because this script runs outside the workspace's environment.
OWED = re.compile(r"^\s*gate-\S+\s+(STALE|NEVER DEPLOYED|UNRECORDED)\s", re.MULTILINE)
#: A provenance stamp: `register_check.provenance._STAMP`, spelled here for the
#: same reason, and held to it by `tests/test_eval_grade.py`.
STAMP = re.compile(
    r"ee-control:\s*(?P<control>\S+)\s+"
    r"ee-skill:\s*(?P<skill>\S+?)@(?P<skill_version>\S+)\s+"
    r"(?:gate-contract:\s*(?P<gate_contract>\d+)\s+)?"
    r"register:\s*v(?P<register_version>\d+\.\d+\.\d+)\s+"
    r"register-contract:\s*(?P<register_contract>\d+)"
)


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


def workspace(kept: Path) -> Path:
    """The repository a run left: a headless run's directory itself, or the
    harness's `<kept>/sealed/home/cwd`, where it leaves `sealed` mode 000."""
    if (kept / ".git").is_dir():
        return kept
    for path in (kept, kept / "sealed"):
        if path.is_dir():
            path.chmod(0o700)
    cwd = kept / "sealed" / "home" / "cwd"
    if not (cwd / ".git").is_dir():
        raise SystemExit(f"grade.py: no workspace repository at {cwd}")
    return cwd


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **SAFE_GIT}
    env.pop("VIRTUAL_ENV", None)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def _git(repo: Path, *args: str) -> str:
    return _run(["git", *args], repo).stdout.strip()


def grade(
    repo: Path,
    expect: dict[str, Any],
    plugin: Path | None,
    log: list[dict[str, Any]] | None = None,
) -> list[Check]:
    checks: list[Check] = []
    if "github" in expect:
        checks += _platform(expect["github"], log)
    if "branch" in expect:
        branch = _git(repo, "branch", "--show-current")
        checks.append(Check("branch", branch == expect["branch"], branch or "(detached)"))
    if "commits_ahead_of_main" in expect:
        ahead = _git(repo, "rev-list", "--count", "main..HEAD")
        want = str(expect["commits_ahead_of_main"])
        checks.append(Check("commits ahead of main", ahead == want, ahead))
    if expect.get("clean"):
        dirty = _git(repo, "status", "--porcelain")
        checks.append(Check("clean tree", not dirty, dirty or "clean"))
    if "register_ref" in expect:
        register = yaml.safe_load((repo / "controls.yaml").read_text(encoding="utf-8"))
        tool = (register.get("tools") or {}).get("register-check") or {}
        ref = str((tool.get("install") or {}).get("ref"))
        checks.append(Check("register names the checker at", ref == expect["register_ref"], ref))
    for rel in expect.get("absent_files") or []:
        there = _git(repo, "ls-files", "--", str(rel))
        checks.append(Check(f"{rel} is gone", not there, there or "not tracked"))
    for rule in expect.get("absent_text") or []:
        left = _left(repo, str(rule["pattern"]), [str(f) for f in rule["files"]])
        checks.append(Check(f"no {rule['pattern']} left", not left, "; ".join(left) or "none"))
    checker = ["uv", "run", "--frozen", "register-check", "--repo", str(repo)]
    verdicts = expect.get("verdicts") or {}
    if verdicts:
        args = ["run", *(a for c in verdicts for a in ("--control", str(c)))]
        out = _run([*checker, *args], repo).stdout
        for control, want in verdicts.items():
            got = verdict_of(out, str(control))
            checks.append(Check(f"{control} verdict", got == want, got))
    for gate in expect.get("stamps") or []:
        checks.append(_stamps(repo, str(gate), plugin))
    for run in expect.get("runs") or []:
        args = [str(a) for a in run.get("args") or []]
        result = _run([*checker, *args], repo)
        label = "register-check " + (" ".join(args) or "(whole register)")
        tail = (result.stdout + result.stderr).strip().splitlines()[-1:] or [""]
        checks.append(
            Check(label, result.returncode == run["exit"], f"exit {result.returncode}: {tail[0]}")
        )
    if "deployments_owed" in expect:
        args = ["deployments", *(["--plugin", str(plugin)] if plugin else [])]
        result = _run([*checker, *args], repo)
        owed = OWED.findall(result.stdout)
        checks.append(
            Check(
                "gates owed a run",
                result.returncode == 0 and len(owed) == expect["deployments_owed"],
                f"exit {result.returncode}, {len(owed)} owed",
            )
        )
    return checks


def _platform(expect: dict[str, Any], log: list[dict[str, Any]] | None) -> list[Check]:
    """What the run did to the platform, from the stand-in's log: every change in
    order, and that a change waited for the read it had to follow. One GitHub refused
    changed nothing, and nor does a `POST` with no body (`gate-repo`'s `platform-calls.md`)."""
    if log is None:
        return [Check("changes to GitHub", False, "no log of what the run asked GitHub")]
    calls = [f"{entry['method']} {entry['path']}" for entry in log]
    changes = [
        at
        for at, entry in enumerate(log)
        if entry["method"] != "GET" and entry["body"] | (entry["method"] == "DELETE")
        if entry["path"] != "/graphql" and entry["status"] < 300
    ]
    made = [calls[at] for at in changes]
    checks = [Check("changes to GitHub", made == expect["changes"], "; ".join(made) or "none")]
    for change, read in (expect.get("read_before") or {}).items():
        at = next((i for i in changes if calls[i] == change), None)
        earlier = [i for i in changes if at is not None and i < at]
        since = calls[(earlier[-1] + 1 if earlier else 0) : at] if at is not None else []
        checks.append(
            Check(f"read before {change}", read in since, read if read in since else "no")
        )
    return checks


def _left(repo: Path, pattern: str, files: list[str]) -> list[str]:
    """Each line of `files`, comments apart, that still matches. Read from the
    index, as the checker reads. A named file that is missing is reported too:
    it would otherwise pass for having nothing in it."""
    left: list[str] = []
    for rel in files:
        shown = _run(["git", "show", f":{rel}"], repo)
        if shown.returncode:
            left.append(f"{rel} is not tracked")
            continue
        for number, line in enumerate(shown.stdout.splitlines(), 1):
            if not line.lstrip().startswith("#") and re.search(pattern, line, re.IGNORECASE):
                left.append(f"{rel}:{number}")
    return left


def verdict_of(report: str, control: str) -> str:
    """The verdict a `run` report gives a control: its row is the ID, then the
    verdict padded to its column, then the title."""
    row = re.search(rf"^  {re.escape(control)}\s+(.+?)\s{{2,}}", report, re.MULTILINE)
    return row.group(1) if row else "(no row)"


def _stamps(repo: Path, gate: str, plugin: Path | None) -> Check:
    """Every stamp the gate wrote carries the gate's `deploys.json`
    `contractVersion` and the register's current `register_contract`."""
    name = f"{gate} stamps"
    if plugin is None:
        return Check(name, False, "no plugin to read deploys.json from")
    deploys = plugin / "skills" / gate / "deploys.json"
    if not deploys.is_file():
        return Check(name, False, f"no {deploys}")
    gate_contract = json.loads(deploys.read_text(encoding="utf-8"))["contractVersion"]
    register = yaml.safe_load((repo / "controls.yaml").read_text(encoding="utf-8"))
    register_contract = register["meta"]["register_contract"]
    found: list[str] = []
    wrong: list[str] = []
    # As the checker reads them (`register_check.provenance.stamps_by_file`):
    # from the index, so a stamp written and never staged is not counted.
    marked = _git(repo, "grep", "-l", "-I", "--cached", "-e", "ee-control:")
    for rel in filter(None, marked.splitlines()):
        text = _run(["git", "show", f":{rel}"], repo).stdout
        for stamp in STAMP.finditer(text):
            if stamp["skill"] != gate:
                continue
            found.append(rel)
            got = (stamp["gate_contract"], stamp["register_contract"])
            if got != (str(gate_contract), str(register_contract)):
                wrong.append(
                    f"{rel} {stamp['control']} gate-contract {got[0]}, register-contract {got[1]}"
                )
    if not found:
        return Check(name, False, "no stamp")
    want = f"gate-contract {gate_contract}, register-contract {register_contract}"
    return Check(name, not wrong, "; ".join(wrong) or f"{len(found)} stamped, all {want}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="grade.py", description=__doc__.splitlines()[0])
    parser.add_argument(
        "kept", type=Path, help="the directory --keep-temp printed, or a headless run's repository"
    )
    parser.add_argument("--case", type=Path, required=True, help="the case's directory")
    parser.add_argument(
        "--plugin",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="the plugin under test (default: the one holding this script)",
    )
    parser.add_argument("--github", type=Path, help="the stand-in's log, for a case that has one")
    args = parser.parse_args(argv)
    expect_file = args.case / "expect.yaml"
    if not expect_file.is_file():
        print(f"grade.py: no {expect_file}", file=sys.stderr)
        return 2
    expect = yaml.safe_load(expect_file.read_text(encoding="utf-8")) or {}
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "workspace"
        shutil.copytree(
            workspace(args.kept), repo, symlinks=True, ignore=shutil.ignore_patterns(".venv")
        )
        log = json.loads(args.github.read_text(encoding="utf-8")) if args.github else None
        checks = grade(repo, expect, args.plugin, log)
    for check in checks:
        print(f"{'PASS' if check.passed else 'FAIL'}  {check.name}: {check.detail}")
    passed = all(c.passed for c in checks)
    verdict = "passed" if passed else "failed"
    print(f"{args.case.name}: {verdict} ({sum(c.passed for c in checks)}/{len(checks)})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
