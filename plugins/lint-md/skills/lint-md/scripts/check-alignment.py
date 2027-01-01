#!/usr/bin/env -S uv run --script
# /// script
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Reports whether every place that runs markdownlint-cli2 gets the version the lockfile pins.

Usage: uv run --script check-alignment.py <CLI2_INVOCATION>   (run from the repository root)

This skill's model is one authority: `package-lock.json` pins markdownlint-cli2, and every
locus — the PostToolUse hook, the pre-commit hook, CI and the devcontainer — runs that copy.
The steps used to ask only whether a locus *mentioned* markdownlint-cli2. A workflow that ran
`npm install -g markdownlint-cli2@<another version>` passed Step 5a as PRESENT, and an
`invocation` set to a bare `markdownlint-cli2` ran whichever copy was on PATH. A repository
set up that way stayed "already configured" while its versions drifted apart, and nothing
reported it. This script asks the question that matters: does each locus resolve through the
lockfile?

Prints one line per locus it finds:

    ALIGNED <locus>: <detail>
    MISALIGNED <locus>: <reason>

then one summary line, `ALIGNMENT: ALIGNED` or `ALIGNMENT: MISALIGNED <count>`. A locus the
repository does not have prints nothing: the steps that add it handle that. A file that cannot
be parsed prints `UNREADABLE <path>: <error>` and does not count either way. Exit 0 whatever
it finds: this is a report, and alignment.md says what to do with each line.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

TOOL = "markdownlint-cli2"
EXACT = re.compile(r"^\d+\.\d+\.\d+$")
# A command that reaches the locked copy: the local bin, or npx told not to fetch one.
LOCKED_FORMS = (f"node_modules/.bin/{TOOL}", f"npx --no-install {TOOL}")
# The tool's name as a command word. Not a config file (.markdownlint-cli2.yaml), not the
# GitHub Action (markdownlint-cli2-action), and not a package spec (markdownlint-cli2@1.2.3).
COMMAND = re.compile(r"(?<![\w./-])markdownlint-cli2(?![\w.@-])")
_NPM_ADD = r"npm\s+(?:install|i|add)\b[^\n]*"
_GLOBAL = r"\s(?:-g|--global)\b"
GLOBAL_INSTALL = re.compile(
    _NPM_ADD + _GLOBAL + r"[^\n]*" + TOOL + "|" + _NPM_ADD + TOOL + r"[^\n]*" + _GLOBAL
)
PINNED_SPEC = re.compile(TOOL + r"@")

results: list[tuple[str, str, str]] = []


def report(state: str, locus: str, detail: str) -> None:
    results.append((state, locus, detail))


def resolves_through_lockfile(command: str) -> bool:
    return any(form in command for form in LOCKED_FORMS)


def bare_calls(text: str) -> list[str]:
    """Each command word `markdownlint-cli2` that is not part of a locked form."""
    masked = text
    for form in LOCKED_FORMS:
        masked = masked.replace(form, "")
    return COMMAND.findall(masked)


def check_lockfile() -> None:
    manifest = Path("package.json")
    if not manifest.is_file():
        report("MISALIGNED", "lockfile", f"no package.json, so nothing pins {TOOL}")
        return
    try:
        pkg = json.loads(manifest.read_text())
    except ValueError as err:
        report("UNREADABLE", "package.json", str(err))
        return
    spec = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}.get(TOOL)
    if spec is None:
        report("MISALIGNED", "lockfile", f"package.json does not list {TOOL}")
        return
    if not EXACT.match(str(spec)):
        report("MISALIGNED", "lockfile",
               f"package.json gives the range {spec!r}, not an exact version (--save-exact)")
        return
    lock = Path("package-lock.json")
    if not lock.is_file():
        report("MISALIGNED", "lockfile",
               f"package.json pins {spec}, but there is no package-lock.json")
        return
    try:
        locked = json.loads(lock.read_text()).get("packages", {}).get(f"node_modules/{TOOL}", {})
    except ValueError as err:
        report("UNREADABLE", "package-lock.json", str(err))
        return
    if locked.get("version") != spec:
        report("MISALIGNED", "lockfile",
               f"package.json pins {spec}, package-lock.json has {locked.get('version')}:"
               " run npm install")
        return
    report("ALIGNED", "lockfile", f"{TOOL} {spec}")


def check_invocation(invocation: str) -> None:
    if resolves_through_lockfile(invocation):
        report("ALIGNED", "invocation", invocation)
    else:
        report("MISALIGNED", "invocation",
               f"{invocation!r} runs whichever copy is on PATH, not the locked one")


def check_claude_hook() -> None:
    hook = Path(".claude/hooks/md-lint.py")
    if not hook.is_file():
        return
    match = re.search(r'^LINT_INVOCATION = "([^"]*)"$', hook.read_text(), re.MULTILINE)
    if match is None:
        report("MISALIGNED", "claude-hook", f"{hook} has no LINT_INVOCATION line")
    elif resolves_through_lockfile(match.group(1)):
        report("ALIGNED", "claude-hook", match.group(1))
    else:
        report("MISALIGNED", "claude-hook",
               f"{hook} runs {match.group(1)!r}, not the locked copy")


def check_precommit() -> None:
    config = Path(".pre-commit-config.yaml")
    if not config.is_file():
        return
    try:
        data = yaml.safe_load(config.read_text()) or {}
    except yaml.YAMLError as err:
        report("UNREADABLE", str(config), str(err).splitlines()[0])
        return
    for repo in data.get("repos") or []:
        url = str(repo.get("repo", ""))
        if TOOL in url:
            report("MISALIGNED", "pre-commit",
                   f"repo {url} pins rev {repo.get('rev')}, a second copy of the version")
            continue
        if url != "local":
            continue
        for hook in repo.get("hooks") or []:
            entry = str(hook.get("entry", ""))
            if TOOL not in entry and TOOL not in str(hook.get("id", "")):
                continue
            if resolves_through_lockfile(entry):
                report("ALIGNED", "pre-commit", entry)
            else:
                report("MISALIGNED", "pre-commit",
                       f"hook {hook.get('id')} runs {entry!r}, not the locked copy")


def check_workflow(path: Path) -> None:
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as err:
        report("UNREADABLE", str(path), str(err).splitlines()[0])
        return
    for job_name, job in (data.get("jobs") or {}).items():
        steps = (job or {}).get("steps") or []
        installed = False  # an `npm ci` seen in this job so far
        for index, step in enumerate(steps):
            run = str(step.get("run", ""))
            uses = str(step.get("uses", ""))
            name = step.get("name") or f"step {index + 1}"
            locus = f"ci {path.name}:{job_name}:{name}"
            installed = installed or bool(re.search(r"\bnpm\s+ci\b", run))
            if f"{TOOL}-action" in uses:
                report("MISALIGNED", locus, f"{uses} brings its own {TOOL}, not the locked one")
                continue
            if TOOL not in run:
                continue
            if GLOBAL_INSTALL.search(run) or PINNED_SPEC.search(run):
                report("MISALIGNED", locus, f"installs {TOOL} outside the lockfile")
                continue
            calls = bare_calls(run)
            if calls:
                report("MISALIGNED", locus, f"runs {TOOL} from PATH, not the locked copy")
            elif not resolves_through_lockfile(run):
                continue  # names the tool without running it
            elif not installed:
                report("MISALIGNED", locus,
                       "no `npm ci` before it in this job, so the locked copy is absent")
            else:
                report("ALIGNED", locus, "npm ci, then the locked copy")


def check_devcontainer() -> None:
    setup = Path(".devcontainer/setup.sh")
    if not setup.is_file():
        return
    text = setup.read_text()
    if GLOBAL_INSTALL.search(text) or PINNED_SPEC.search(text):
        report("MISALIGNED", "devcontainer", f"{setup} installs {TOOL} outside the lockfile")
    elif re.search(r"\bnpm\s+ci\b", text):
        report("ALIGNED", "devcontainer", f"{setup} runs npm ci")


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit("usage: check-alignment.py <CLI2_INVOCATION>")
    check_lockfile()
    check_invocation(sys.argv[1])
    check_claude_hook()
    check_precommit()
    workflows = Path(".github/workflows")
    if workflows.is_dir():
        for path in sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")]):
            check_workflow(path)
    check_devcontainer()
    for state, locus, detail in results:
        print(f"{state} {locus}: {detail}")
    misaligned = sum(1 for state, _, _ in results if state == "MISALIGNED")
    print("ALIGNMENT: ALIGNED" if misaligned == 0 else f"ALIGNMENT: MISALIGNED {misaligned}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
