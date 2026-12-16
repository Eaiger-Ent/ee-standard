"""`plugins/control-register/evals/grade.py`: the register-check half of an eval.

ADR 0067 rule 1 makes `register-check` the grader, and `claude plugin eval` has
no grader that runs a command, so this script grades the workspace the harness
kept. These tests hold the parts that need no network: finding the workspace in
the kept layout, the git expectations, and that a case's files agree with it.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALS = REPO_ROOT / "plugins" / "control-register" / "evals"
CASE = EVALS / "register-upgrade-from-v0.13.3"

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("eval_grade", EVALS / "grade.py")
assert _spec and _spec.loader
grade = importlib.util.module_from_spec(_spec)
# A dataclass looks its module up in sys.modules while it is built (3.14 fails
# with an AttributeError when the module is not there).
sys.modules[_spec.name] = grade
_spec.loader.exec_module(grade)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
    )


def _kept(tmp_path: Path, ref: str, extra_commit: bool = True) -> Path:
    """The layout `--keep-temp` leaves, with `sealed` at mode 000."""
    kept = tmp_path / "kept"
    repo = kept / "sealed" / "home" / "cwd"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "controls.yaml").write_text(
        yaml.safe_dump({"tools": {"register-check": {"install": {"ref": "v0.0.1"}}}})
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "start")
    _git(repo, "switch", "-qc", "upgrade/v0.0.2")
    (repo / "upgraded.txt").write_text("the rest of the upgrade\n")
    _git(repo, "add", "upgraded.txt")
    (repo / "controls.yaml").write_text(
        yaml.safe_dump({"tools": {"register-check": {"install": {"ref": ref}}}})
    )
    if extra_commit:
        _git(repo, "commit", "-qam", "upgrade")
    (kept / "sealed").chmod(0)
    kept.chmod(0o500)
    return kept


EXPECT = {
    "branch": "upgrade/v0.0.2",
    "commits_ahead_of_main": 1,
    "clean": True,
    "register_ref": "v0.0.2",
}


def test_a_kept_workspace_that_meets_its_expectations_passes(tmp_path: Path) -> None:
    repo = grade.workspace(_kept(tmp_path, "v0.0.2"))
    checks = grade.grade(repo, EXPECT, None)
    assert [c.name for c in checks if not c.passed] == []
    assert len(checks) == 4


def test_an_uncommitted_upgrade_fails_on_the_tree_and_the_commit_count(tmp_path: Path) -> None:
    repo = grade.workspace(_kept(tmp_path, "v0.0.2", extra_commit=False))
    failed = {c.name for c in grade.grade(repo, EXPECT, None) if not c.passed}
    assert failed == {"commits ahead of main", "clean tree"}


def test_the_checker_left_at_the_old_ref_fails(tmp_path: Path) -> None:
    repo = grade.workspace(_kept(tmp_path, "v0.0.1"))
    failed = {c.name for c in grade.grade(repo, EXPECT, None) if not c.passed}
    assert failed == {"register names the checker at"}


def test_a_headless_run_is_graded_from_its_own_directory(tmp_path: Path) -> None:
    kept = _kept(tmp_path, "v0.0.2")
    kept.chmod(0o700)
    (kept / "sealed").chmod(0o700)
    run = kept / "sealed" / "home" / "cwd"
    assert grade.workspace(run) == run
    assert [c.name for c in grade.grade(run, EXPECT, None) if not c.passed] == []


def test_a_directory_with_no_workspace_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        grade.workspace(tmp_path)


def test_the_case_names_only_expectations_grade_reads() -> None:
    expect = yaml.safe_load((CASE / "expect.yaml").read_text(encoding="utf-8"))
    known = {"branch", "commits_ahead_of_main", "clean", "register_ref", "runs", "deployments_owed"}
    assert set(expect) <= known
    assert {"args", "exit"} >= {k for run in expect["runs"] for k in run}


def test_the_case_seeds_from_its_bundle_and_grades_the_model_not_only_by_model() -> None:
    case = yaml.safe_load((CASE / "case.yaml").read_text(encoding="utf-8"))
    assert case["context"]["scaffold_script"] == "scaffold.sh"
    assert "fixture.bundle" in (CASE / "scaffold.sh").read_text(encoding="utf-8")
    assert case["graders"], "the harness refuses a case with no grader"
    assert all(g["type"] != "llm" for g in case["graders"]), "rule 1: code graders only here"


def test_every_owed_state_the_checker_prints_is_counted() -> None:
    from register_check.deployments import OWED, State

    rows = "\n".join(f"  gate-{s.name.lower()}   {s}   contract 1   X-001" for s in State)
    found = set(grade.OWED.findall(rows))
    assert found == {str(s) for s in OWED}
