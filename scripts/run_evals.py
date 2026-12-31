#!/usr/bin/env -S uv run python
"""Run the skill evals, record each result, and say whether these files have one.

**The problem.** ADR 0067 asks for a suite run before every `control-register`
submission. It was a written step, and three submissions in a row (rows 25 to
27 of `docs/05-promotion.md`) named neither a run nor a reason for having none.

**The record.** Each case's `README.md` has a Runs table. This writes one row
per case and model, with a digest of the plugin files the run tested. A run
counts for the files it tested and no others: change a skill and the digest
moves. Where the maintainer waives a run, `docs/promotion/suite-waivers.yaml`
holds the digest, the reason and who approved it.

    uv run python scripts/run_evals.py            # run every case, record each
    uv run python scripts/run_evals.py --case gate-secrets-replaces-gitleaks --model sonnet --runs 5
    uv run python scripts/run_evals.py --check    # is there a record for these files?
    uv run python scripts/run_evals.py --waive "<reason>" --approved-by <login>

**A run is never asked for approval.** Two files a gate writes are protected
paths, which always ask, and an unattended run cannot answer. So each run uses
`bypassPermissions`, in a throwaway directory, only inside a container, and
without the `EE_SKILLS_*` tokens. It does hold `GITHUB_TOKEN`, which the gates
read releases with.

**A run sees its own files and no answers.** It gets a copy of the plugin without
the evals, a private `/tmp`, and an empty directory in place of this checkout and
of every earlier session (`ISOLATE`). Loaded from inside the checkout, the first
run of a case read this repository's own finished `setup.sh`, and passed.

**A case that names a `github.json` never meets GitHub.** `fake_github.py` answers
in its place, and the run's token is not one.

`.claude/hooks/require-evals.py` asks `--check` before a submission. A missing
record stops one. A failed run does not (ADR 0067 rule 9): it is evidence, and
what to do about it is a person's decision.

Never write a Runs row or a waiver by hand. A row nobody ran is the
provenance-stamp failure under another name.

Exit 0 when every run passed, or the record exists. 1 when a recorded run
failed, or no record exists. 2 when something stopped a run being recorded.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN = Path("plugins/control-register")
sys.path.insert(0, str(REPO_ROOT / PLUGIN / "evals"))

import fake_github  # noqa: E402

WAIVERS = Path("docs/promotion/suite-waivers.yaml")
#: Not what a skill does: the suite itself, and the manifest, whose version
#: moves at a release without any skill changing.
NOT_TESTED = ("evals/", ".claude-plugin/")
#: The column that ties a row to the files it tested.
TESTED = "Files tested"
#: One run's ceiling, in dollars. The dearest recorded run cost $2.64.
BUDGET = "25"
TIMEOUT_SECONDS = 3600
#: Runs at once. Each is a Claude session with its own checker environment.
WORKERS = 3


#: Runs a command where `$1` is `/tmp`, and this checkout (`$2`) and the operator's
#: sessions (`$3`) are empty. `setpriv` then drops the right to undo that. The
#: run's own transcript lands in `$1/sessions`.
ISOLATE = """set -euo pipefail
root=$1 checkout=$2 sessions=$3; shift 3
mount --bind "$root/empty" "$checkout"
mount --bind "$root/sessions" "$sessions"
[ ! -f "$root/hosts" ] || mount --bind "$root/hosts" /etc/hosts
mount --bind "$root" /tmp
cd /tmp/repo
exec setpriv --inh-caps=-all --ambient-caps=-all "$@"
"""


class NotRecorded(Exception):
    """A run that produced nothing worth recording."""


@dataclass
class Run:
    model: str
    cost: float
    turns: int
    score: str
    report: str
    passed: bool


def digest(root: Path = REPO_ROOT) -> str:
    """The plugin's files as they stand, tracked or not yet, as one short digest."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
        cwd=root / PLUGIN,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    total = hashlib.sha256()
    for name in sorted({n for n in listed.split("\0") if n}):
        path = root / PLUGIN / name
        if name.startswith(NOT_TESTED) or not path.is_file():
            continue
        total.update(f"{name}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return total.hexdigest()[:12]


def cases(root: Path = REPO_ROOT) -> list[Path]:
    return sorted(p.parent for p in (root / PLUGIN / "evals").glob("*/case.yaml"))


def _table(readme: str) -> tuple[list[str], int, int]:
    """The README's lines, and the first and last line of its Runs table."""
    lines = readme.splitlines()
    start = next(i for i in range(lines.index("## Runs"), len(lines)) if lines[i].startswith("|"))
    end = start
    while end + 1 < len(lines) and lines[end + 1].startswith("|"):
        end += 1
    return lines, start, end


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def runs(case: Path) -> list[dict[str, str]]:
    lines, start, end = _table((case / "README.md").read_text(encoding="utf-8"))
    header = _cells(lines[start])
    return [dict(zip(header, _cells(x), strict=True)) for x in lines[start + 2 : end + 1]]


def add_run(case: Path, row: dict[str, str]) -> None:
    readme = case / "README.md"
    lines, start, end = _table(readme.read_text(encoding="utf-8"))
    cells = [row[column].replace("|", "/").replace("\n", " ") for column in _cells(lines[start])]
    lines.insert(end + 1, "| " + " | ".join(cells) + " |")
    readme.write_text("\n".join(lines) + "\n", encoding="utf-8")


def waivers(root: Path = REPO_ROOT) -> list[dict[str, str]]:
    path = root / WAIVERS
    if not path.is_file():
        return []
    return list((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("waivers") or [])


def record_for(tested: str, root: Path = REPO_ROOT) -> str | None:
    """What the record says about these files, or None when it says nothing."""
    for waiver in waivers(root):
        if waiver["files_tested"] == tested:
            return f"waived by {waiver['approved_by']} on {waiver['date']}: {waiver['reason']}"
    found = []
    for case in cases(root):
        matching = [r for r in runs(case) if r.get(TESTED, "").strip("`") == tested]
        if not matching:
            return None
        last = matching[-1]
        found.append(f"{case.name} {last['Date']}, {last['Model']}: {last['`grade.py`']}")
    return "; ".join(found) or None


def in_container(
    env: dict[str, str], dockerenv: Path = Path("/.dockerenv"), mounts: Path = Path("/proc/mounts")
) -> bool:
    """Whether this is a devcontainer. Docker and the editors leave a mark.
    Apple's `container` leaves none, so there it is the workspace mounted at
    `/workspaces`, read from a file only Linux has: a Mac host has neither."""
    if dockerenv.exists() or env.get("REMOTE_CONTAINERS") or env.get("CODESPACES"):
        return True
    if not mounts.is_file():
        return False
    points = [line.split()[1] for line in mounts.read_text(encoding="utf-8").splitlines() if line]
    return any(point == "/workspaces" or point.startswith("/workspaces/") for point in points)


def environment(current: dict[str, str]) -> dict[str, str]:
    """`current` without the other organisation's tokens, which no case needs and
    a run nobody approves must not hold, without the marks that would make the
    run a child of the session that started it, and without the devcontainer's
    `UV_PROJECT_ENVIRONMENT`, which would have every run install its checker
    over this repository's own environment and over each other's."""
    keep = {"CLAUDE_CODE_OAUTH_TOKEN"}
    dropped = ("EE_SKILLS_", "CLAUDE_CODE_", "CLAUDECODE", "VIRTUAL_ENV", "UV_PROJECT_")
    return {k: v for k, v in current.items() if k in keep or not k.startswith(dropped)}


def _logged_in(env: dict[str, str]) -> bool:
    if env.get("ANTHROPIC_API_KEY") or env.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return True
    out = subprocess.run(
        ["claude", "auth", "status"], env=env, capture_output=True, text=True, check=False
    ).stdout
    try:
        return bool(json.loads(out).get("loggedIn"))
    except ValueError:
        return False


def _out(*command: str) -> str:
    done = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def model_of(answer: dict[str, Any]) -> str:
    """The model that did most of the run, by cost: a run may also use a small one."""
    usage = answer.get("modelUsage") or {}
    if not usage:
        raise NotRecorded("the run did not say which model it used")
    return str(max(usage, key=lambda name: usage[name].get("costUSD") or 0))


def isolated(root: Path, command: list[str]) -> list[str]:
    """`command`, run where it can see `root` as `/tmp` and none of the answers."""
    sessions = Path.home() / ".claude" / "projects"
    sessions.mkdir(parents=True, exist_ok=True)
    unshare = ["unshare", "--user", "--map-current-user", "--mount", "--keep-caps"]
    where = [str(root), str(REPO_ROOT), str(sessions)]
    return [*unshare, "bash", "-c", ISOLATE, "isolate", *where, *command]


def prepare(case: Path) -> Path:
    """A run's private `/tmp`: the plugin without its evals, which hold what a run
    is graded on, and the case's scaffold beside the repository it builds."""
    root = Path(tempfile.mkdtemp(prefix=f"eval-{case.name}-"))
    for name in ("repo", "empty", "sessions", "origin"):
        (root / name).mkdir()
    shutil.copytree(REPO_ROOT / PLUGIN, root / "plugin", ignore=shutil.ignore_patterns("evals"))
    for name in ("scaffold.sh", "fixture.bundle"):
        shutil.copy2(case / name, root / "origin" / name)
    return root


def run_once(case: Path, env: dict[str, str], model: str | None) -> Run:
    root = prepare(case)
    state = case / "github.json"
    if not state.is_file():
        return _run(case, root, env, model, None)
    given = json.loads(state.read_text(encoding="utf-8"))
    with (
        tempfile.TemporaryDirectory(prefix="fake-github-") as private,
        fake_github.serve(given, Path(private), root) as (platform, reach),
    ):
        return _run(case, root, {**env, **reach}, model, platform)


def _run(
    case: Path,
    root: Path,
    env: dict[str, str],
    model: str | None,
    platform: fake_github.Platform | None,
) -> Run:
    prompt = yaml.safe_load((case / "case.yaml").read_text(encoding="utf-8"))["execution"]["prompt"]
    env = {**env, "TMPDIR": "/tmp"}
    subprocess.run(isolated(root, ["/tmp/origin/scaffold.sh"]), env=env, check=True)
    print(f"{case.name}: running in {root}", flush=True)
    command = ["claude", "-p", prompt, "--plugin-dir", "/tmp/plugin"]
    command += ["--max-budget-usd", BUDGET, "--output-format", "json"]
    command += ["--permission-mode", "bypassPermissions"]
    if model:
        command += ["--model", model]
    done = subprocess.run(
        isolated(root, command),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )
    # Beside its transcript, and never in this checkout, where the tests read every
    # file and a transcript repeats what the register pins.
    (root / "result.json").write_text(done.stdout, encoding="utf-8")
    try:
        answer = json.loads(done.stdout)
        cost = float(answer["total_cost_usd"])
    except (ValueError, KeyError, TypeError) as err:
        raise NotRecorded(f"no result from claude: {(done.stderr or done.stdout)[-400:]}") from err
    if answer.get("is_error"):
        raise NotRecorded(f"claude stopped: {str(answer.get('result'))[:400]}")
    # Graded where it ran, so that the checker asks the same GitHub the run did.
    # The answers go in only now, when the run is over.
    grader = root / "grader"
    shutil.copytree(case, grader / case.name, ignore=shutil.ignore_patterns("fixture.bundle"))
    shutil.copy2(REPO_ROOT / PLUGIN / "evals" / "grade.py", grader / "grade.py")
    asked = ["/tmp/grader/grade.py", "/tmp/repo", "--case", f"/tmp/grader/{case.name}"]
    asked += ["--plugin", "/tmp/plugin"]
    if platform:
        (grader / "github.json").write_text(json.dumps(platform.log), encoding="utf-8")
        asked += ["--github", "/tmp/grader/github.json"]
    grade = subprocess.run(
        isolated(root, asked),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    report = grade.stdout.strip()
    if grade.returncode not in (0, 1) or not report:
        raise NotRecorded(f"grade.py could not grade it: {grade.stderr[-400:]}")
    score = report.splitlines()[-1].split(": ", 1)[1]
    turns = int(answer.get("num_turns") or 0)
    return Run(model_of(answer), cost, turns, score, report, grade.returncode == 0)


def summary(done: list[Run]) -> dict[str, str]:
    """The cells of a row that come from its runs."""
    passed = sum(run.passed for run in done)
    score = done[0].score if len(done) == 1 else f"{passed} of {len(done)} runs passed"
    return {
        "Model": ", ".join(sorted({run.model for run in done})),
        "Runs": str(len(done)),
        "Cost": f"${sum(run.cost for run in done):.2f}",
        "`grade.py`": score,
    }


def run_all(chosen: list[Path], model: str | None, count: int) -> int:
    env = environment(dict(os.environ))
    if not in_container(dict(os.environ)):
        print("run_evals: a run is never asked for approval, so run it in the devcontainer.")
        return 2
    if not _logged_in(env):
        print("run_evals: claude is not logged in here. Run `claude auth login`, then try again.")
        return 2
    before = digest()
    manifest = (REPO_ROOT / PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8")
    plugin = f"{json.loads(manifest)['version']} at `{_out('git', 'rev-parse', '--short', 'HEAD')}`"
    if _out("git", "status", "--porcelain", "--", str(PLUGIN)):
        plugin += ", with uncommitted changes"
    facts = {
        "Date": datetime.date.today().isoformat(),
        "Runner": "headless and isolated, in a devcontainer, `run_evals.py`",
        "Plugin": plugin,
        "Claude Code": _out("claude", "--version").split()[0],
        "Harness graders": "none (headless)",
        TESTED: f"`{before}`",
    }
    exit_code = 0
    finished: dict[Path, list[Run]] = {case: [] for case in chosen}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        started = [(c, pool.submit(run_once, c, env, model)) for c in chosen for _ in range(count)]
        for case, future in started:
            try:
                finished[case].append(future.result())
            except (NotRecorded, subprocess.SubprocessError, OSError) as err:
                print(f"{case.name}: NOT RECORDED: {err}")
                exit_code = 2
    if digest() != before:
        print("run_evals: the plugin changed during the run, so nothing was recorded.")
        return 2
    for case, done in finished.items():
        if not done:
            continue
        add_run(case, {**facts, **summary(done)})
        for run in done:
            print(f"\n{run.report}\n  {run.model}, ${run.cost:.2f}, {run.turns} turns")
        print(f"recorded in {case.name}/README.md")
        if not all(run.passed for run in done):
            exit_code = max(exit_code, 1)
    print(f"\nFiles tested: {before}")
    return exit_code


def waive(reason: str, approved_by: str, root: Path = REPO_ROOT) -> int:
    if len(reason.split()) < 5 or not approved_by.strip():
        print("run_evals: a waiver needs a reason of five words or more, and who approved it.")
        return 2
    path = root / WAIVERS
    entry = {
        "files_tested": digest(root),
        "date": datetime.date.today().isoformat(),
        "approved_by": approved_by.strip(),
        "reason": reason,
    }
    head = path.read_text(encoding="utf-8").split("\nwaivers:", 1)[0]
    body = yaml.safe_dump({"waivers": [*waivers(root), entry]}, sort_keys=False, width=88)
    path.write_text(f"{head}\n{body}", encoding="utf-8")
    print(f"waived {entry['files_tested']} in {WAIVERS}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="run_evals.py", description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="say whether a record exists")
    mode.add_argument("--waive", metavar="REASON", help="record that a run was waived, and why")
    parser.add_argument("--approved-by", default="", help="who approved the waiver")
    names = [case.name for case in cases()]
    parser.add_argument("--case", action="append", choices=names, help="only this case")
    parser.add_argument("--model", help="the model to run on (default: the operator's own)")
    parser.add_argument("--runs", type=int, default=1, help="runs of each case")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.waive is not None:
        return waive(args.waive, args.approved_by)
    if args.check:
        tested = digest()
        found = record_for(tested)
        print(f"{tested}: {found or 'no run recorded for these files, and no waiver'}")
        return 0 if found else 1
    chosen = [case for case in cases() if not args.case or case.name in args.case]
    return run_all(chosen, args.model, args.runs)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
