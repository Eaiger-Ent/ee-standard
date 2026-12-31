"""`scripts/run_evals.py` and the hook that asks it, ADR 0067 rule 9.

A submission of a `control-register` skill needs a recorded eval run or an
approved waiver, for the files as they stand. What these hold: the digest moves
when a skill does and not when the suite does, a failed run still counts as a
run, and the hook tells a submission from everything that only looks like one.
No test here runs a model.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK = REPO_ROOT / ".claude" / "hooks" / "require-evals.py"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


evals = _load("run_evals", REPO_ROOT / "scripts" / "run_evals.py")
hook = _load("require_evals", HOOK)

README = """# case

## Runs

| Date | Model | `grade.py` | Files tested |
| --- | --- | --- | --- |
| 2026-12-18 | Opus | 5/5, passed | not recorded |

After the table.
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    plugin = tmp_path / evals.PLUGIN
    for name in ("one", "two"):
        case = plugin / "evals" / name
        case.mkdir(parents=True)
        (case / "case.yaml").write_text("name: x\n", encoding="utf-8")
        (case / "README.md").write_text(README, encoding="utf-8")
    (plugin / "skills" / "gate-x").mkdir(parents=True)
    (plugin / "skills" / "gate-x" / "SKILL.md").write_text("Do it.\n", encoding="utf-8")
    (plugin / ".claude-plugin").mkdir()
    (plugin / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    waivers = tmp_path / evals.WAIVERS
    waivers.parent.mkdir(parents=True)
    waivers.write_text(
        (REPO_ROOT / evals.WAIVERS).read_text(encoding="utf-8").split("\nwaivers:")[0]
        + "\nwaivers: []\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def _row(tested: str, grade: str = "5/5, passed") -> dict[str, str]:
    return {"Date": "2027-01-02", "Model": "m", "`grade.py`": grade, "Files tested": f"`{tested}`"}


def test_the_digest_follows_the_skills_and_nothing_else(repo: Path) -> None:
    before = evals.digest(repo)
    plugin = repo / evals.PLUGIN
    (plugin / "evals" / "one" / "README.md").write_text("changed", encoding="utf-8")
    (plugin / ".claude-plugin" / "plugin.json").write_text('{"version": "9"}', encoding="utf-8")
    assert evals.digest(repo) == before
    (plugin / "skills" / "gate-x" / "SKILL.md").write_text("Do it twice.\n", encoding="utf-8")
    assert evals.digest(repo) != before


def test_a_record_needs_every_case_and_counts_a_failed_run(repo: Path) -> None:
    tested = evals.digest(repo)
    one, two = evals.cases(repo)
    assert evals.record_for(tested, repo) is None
    evals.add_run(one, _row(tested))
    assert evals.record_for(tested, repo) is None
    evals.add_run(two, _row(tested, "2/5, failed"))
    assert "2/5, failed" in (evals.record_for(tested, repo) or "")
    assert evals.record_for("0" * 12, repo) is None


def test_a_row_is_added_inside_the_table_and_nothing_else_moves(repo: Path) -> None:
    case = evals.cases(repo)[0]
    evals.add_run(case, _row("abc", "a | b"))
    text = (case / "README.md").read_text(encoding="utf-8")
    assert text.endswith("| 2027-01-02 | m | a / b | `abc` |\n\nAfter the table.\n")
    assert [run["Date"] for run in evals.runs(case)] == ["2026-12-18", "2027-01-02"]


def test_a_waiver_covers_the_files_it_names_and_no_later_ones(repo: Path) -> None:
    assert evals.waive("too short", "someone", repo) == 2
    assert evals.waive("wording only, no step has changed", "", repo) == 2
    assert evals.waive("wording only, no step has changed", "someone", repo) == 0
    assert evals.waive("a second one, to keep the first", "someone", repo) == 0
    assert len(evals.waivers(repo)) == 2
    assert "waived by someone" in (evals.record_for(evals.digest(repo), repo) or "")
    (repo / evals.PLUGIN / "skills" / "gate-x" / "SKILL.md").write_text("New.\n", encoding="utf-8")
    assert evals.record_for(evals.digest(repo), repo) is None


def test_a_run_holds_no_other_token_and_shares_no_environment() -> None:
    env = evals.environment(
        {
            "PATH": "/bin",
            "GITHUB_TOKEN": "g",
            "EE_SKILLS_INCUBATOR_AMEND_TOKEN": "w",
            "EE_SKILLS_GITHUB_TOKEN": "r",
            "CLAUDECODE": "1",
            "UV_PROJECT_ENVIRONMENT": "/shared",
            "CLAUDE_CODE_SESSION_ID": "s",
            "CLAUDE_CODE_OAUTH_TOKEN": "o",
        }
    )
    assert set(env) == {"PATH", "GITHUB_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"}


@pytest.mark.parametrize(
    ("env", "mounts", "inside"),
    [
        ({}, "virtiofs /workspaces virtiofs rw 0 0\n", True),
        ({}, "x /workspaces/repo virtiofs rw 0 0\n", True),
        ({"REMOTE_CONTAINERS": "true"}, "", True),
        ({}, "/dev/sda / ext4 rw 0 0\nx /home/me/workspaces ext4 rw 0 0\n", False),
        ({}, None, False),
    ],
)
def test_a_run_knows_a_container_from_a_host(
    tmp_path: Path, env: dict[str, str], mounts: str | None, inside: bool
) -> None:
    """A run is never asked for approval, so this is what keeps it off a host."""
    table = tmp_path / "mounts"
    if mounts is not None:
        table.write_text(mounts, encoding="utf-8")
    assert evals.in_container(env, tmp_path / "absent", table) is inside


def test_a_run_cannot_see_the_answers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The first isolated case: a run read this repository's finished `setup.sh`."""
    monkeypatch.setenv("HOME", str(tmp_path))
    sessions = tmp_path / ".claude" / "projects"
    sessions.mkdir(parents=True)
    (sessions / "earlier.jsonl").write_text("an answer", encoding="utf-8")
    root = evals.prepare(evals.cases()[0])
    try:
        look = 'ls -A "$1" "$2"; ls /tmp /tmp/plugin; umount "$1" 2>&1 || echo still-hidden'
        command = ["bash", "-c", look, "_", str(REPO_ROOT), str(sessions)]
        done = subprocess.run(
            evals.isolated(root, command), capture_output=True, text=True, check=False
        )
        if "unshare" in done.stderr or "mount" in done.stderr:
            pytest.skip(f"no user namespaces here: {done.stderr.strip()}")
        assert "controls.yaml" not in done.stdout
        assert "earlier.jsonl" not in done.stdout
        assert "skills" in done.stdout
        assert "evals" not in done.stdout.split()
        assert "still-hidden" in done.stdout
    finally:
        shutil.rmtree(root)


def test_several_runs_make_one_row() -> None:
    done = [evals.Run("m", 0.8, 17, "5/5, passed", "", ok) for ok in (True, True, False)]
    cells = evals.summary(done)
    assert (cells["Runs"], cells["Cost"]) == ("3", "$2.40")
    assert cells["`grade.py`"] == "2 of 3 runs passed"


def test_every_case_records_the_files_it_tested() -> None:
    for case in evals.cases():
        assert all(evals.TESTED in run for run in evals.runs(case)), case.name


@pytest.mark.parametrize(
    ("command", "submits"),
    [
        ('bash "$D/scripts/submit-branch.sh" gate-secrets "why; and so" ee-standard "$D"', True),
        ("bash /x/submit-branch.sh gate-iac why p d; echo --check", True),
        ("bash /x/submit-branch.sh gate-iac why p d\necho --check", True),
        ("cd /x && A=1 ./submit-branch.sh register-install why p d", True),
        ("ee-skills-submit bash /x/submit-branch.sh gate-iac why p d", True),
        ('bash x/submit-branch.sh \\\n  "gate-iac" \\\n  "why" p d', True),
        ('bash x/submit-branch.sh "$NAME" why p d', True),
        ('bash x/submit-branch.sh gate-iac "it says --check here" p d', True),
        ('bash x/submit-branch.sh gate-iac "why; and so" p d --check', False),
        ("bash x/submit-branch.sh --verify gate-iac", False),
        ("bash x/submit-branch.sh lint-yaml why p d", False),
        ("cat x/submit-branch.sh gate-iac", False),
        ("grep -n gate-iac x/submit-branch.sh", False),
        ("git status", False),
    ],
)
def test_the_hook_knows_a_submission_from_a_mention(command: str, submits: bool) -> None:
    assert hook.submits_ours(command) is submits


@pytest.mark.parametrize(
    ("command", "code"),
    [("bash x/submit-branch.sh gate-iac why p d", 2), ("cat submit-branch.sh", 0), ("ls", 0)],
)
def test_the_registered_hook_blocks_without_a_record(repo: Path, command: str, code: int) -> None:
    """The command in `.claude/settings.json`, run as Claude Code runs it, from
    another directory, over a repository with no record."""
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    [entry] = settings["hooks"]["PreToolUse"]
    assert entry["matcher"] == "Bash"
    fake = f"{evals.PLUGIN}/evals/fake_github.py"
    for rel in (".claude/hooks/require-evals.py", "scripts/run_evals.py", fake):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text((REPO_ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    (repo / evals.PLUGIN / "skills" / "gate-iac").mkdir()
    # `uv run python`, which this throwaway repository has no project for.
    run = entry["hooks"][0]["command"].replace("uv run python", sys.executable)
    done = subprocess.run(
        ["bash", "-c", run],
        input=json.dumps({"tool_input": {"command": command}}),
        cwd=repo.parent,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == code, done.stderr
    assert ("no eval run is recorded" in done.stderr) is (code == 2)
