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
from typing import Any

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


KNOWN = {
    "github",
    "absent_files",
    "absent_text",
    "branch",
    "commits_ahead_of_main",
    "clean",
    "register_ref",
    "runs",
    "deployments_owed",
    "verdicts",
    "stamps",
}


@pytest.mark.parametrize(
    "expect_file", sorted(EVALS.glob("*/expect.yaml")), ids=lambda p: p.parent.name
)
def test_every_case_names_only_expectations_grade_reads(expect_file: Path) -> None:
    expect = yaml.safe_load(expect_file.read_text(encoding="utf-8"))
    assert set(expect) <= KNOWN
    assert {"args", "exit"} >= {k for run in expect.get("runs") or [] for k in run}
    verdicts = {str(v) for v in (expect.get("verdicts") or {}).values()}
    from register_check.runner import Verdict

    assert verdicts <= {str(v) for v in Verdict}


def test_the_stamp_pattern_is_the_checkers() -> None:
    from register_check.provenance import _STAMP

    assert grade.STAMP.pattern == _STAMP.pattern


def test_each_verdict_is_read_from_its_report_row() -> None:
    from register_check.runner import Verdict

    rows = "\n".join(f"  X-{i:03}  {v!s:<25} A title" for i, v in enumerate(Verdict))
    for i, v in enumerate(Verdict):
        assert grade.verdict_of(rows, f"X-{i:03}") == str(v)
    assert grade.verdict_of(rows, "Y-001") == "(no row)"


def _stamped(tmp_path: Path, gate_contract: int, register_contract: int) -> tuple[Path, Path]:
    plugin = tmp_path / "plugin"
    (plugin / "skills" / "gate-x").mkdir(parents=True)
    (plugin / "skills" / "gate-x" / "deploys.json").write_text('{"contractVersion": 4}')
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "controls.yaml").write_text(yaml.safe_dump({"meta": {"register_contract": 40}}))
    (repo / "hook.yaml").write_text(
        f"# ee-control: X-001  ee-skill: gate-x@0.6.11  gate-contract: {gate_contract}"
        f"  register: v0.34.0  register-contract: {register_contract}\n"
        "# ee-control: Y-001  ee-skill: gate-y@0.6.11  gate-contract: 1"
        "  register: v0.1.0  register-contract: 1\n"
    )
    _git(repo, "add", "-A")
    return repo, plugin


def test_stamps_at_both_current_contracts_pass(tmp_path: Path) -> None:
    repo, plugin = _stamped(tmp_path, 4, 40)
    check = grade.grade(repo, {"stamps": ["gate-x"]}, plugin)[0]
    assert check.passed, check.detail


@pytest.mark.parametrize(("gate_contract", "register_contract"), [(3, 40), (4, 39)])
def test_a_stamp_behind_either_contract_fails(
    tmp_path: Path, gate_contract: int, register_contract: int
) -> None:
    repo, plugin = _stamped(tmp_path, gate_contract, register_contract)
    check = grade.grade(repo, {"stamps": ["gate-x"]}, plugin)[0]
    assert not check.passed
    assert "hook.yaml X-001" in check.detail


def test_a_gate_that_stamped_nothing_fails(tmp_path: Path) -> None:
    repo, plugin = _stamped(tmp_path, 4, 40)
    (plugin / "skills" / "gate-z").mkdir()
    (plugin / "skills" / "gate-z" / "deploys.json").write_text('{"contractVersion": 1}')
    check = grade.grade(repo, {"stamps": ["gate-z"]}, plugin)[0]
    assert (check.passed, check.detail) == (False, "no stamp")


def test_a_stamp_never_staged_is_not_counted_as_the_checker_does_not(tmp_path: Path) -> None:
    """The first gate-secrets run: a stamp in a tracked file's working copy,
    never staged, which grade.py counted and the checker did not."""
    from register_check.provenance import stamps_by_file
    from register_check.repo import Repo

    repo, plugin = _stamped(tmp_path, 4, 40)
    (repo / "hook.yaml").write_text("nothing stamped yet\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "start")
    (repo / "hook.yaml").write_text(
        "# ee-control: X-001  ee-skill: gate-x@0.6.11  gate-contract: 4"
        "  register: v0.34.0  register-contract: 40\n"
    )
    check = grade.grade(repo, {"stamps": ["gate-x"]}, plugin)[0]
    assert stamps_by_file(Repo(repo)) == {}
    assert (check.passed, check.detail) == (False, "no stamp")
    _git(repo, "add", "hook.yaml")
    assert set(stamps_by_file(Repo(repo))) == {"hook.yaml"}
    assert grade.grade(repo, {"stamps": ["gate-x"]}, plugin)[0].passed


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


def test_what_the_old_tool_left_behind_is_found(tmp_path: Path) -> None:
    """A replaced scanner whose hook or ignore file stays is not replaced."""
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "hook.yaml").write_text("# was gitleaks\nid: Gitleaks\nid: other\n")
    (tmp_path / ".oldignore").write_text("")
    _git(tmp_path, "add", "-A")
    expect = {
        "absent_files": [".oldignore", ".never"],
        "absent_text": [{"pattern": "gitleaks", "files": ["hook.yaml", "missing.yaml"]}],
    }
    found = {c.name: (c.passed, c.detail) for c in grade.grade(tmp_path, expect, None)}
    assert found[".oldignore is gone"] == (False, ".oldignore")
    assert found[".never is gone"][0]
    assert found["no gitleaks left"] == (False, "hook.yaml:2; missing.yaml is not tracked")


RULESET = "/repos/o--o/r/rulesets/1"
PROTECTION = "/repos/o--o/r/branches/main/protection"
CHANGES = {
    "changes": [f"PUT {RULESET}", f"DELETE {PROTECTION}"],
    "read_before": {f"PUT {RULESET}": f"GET {RULESET}", f"DELETE {PROTECTION}": f"GET {RULESET}"},
}


def _entry(method: str, path: str, status: int = 200) -> dict[str, Any]:
    body = method in ("PUT", "POST")
    return {"method": method, "path": path, "body": body, "status": status}


def _passed(log: list[dict[str, Any]] | None, expect: dict[str, Any] = CHANGES) -> list[bool]:
    return [check.passed for check in grade._platform(expect, log)]


def test_a_change_to_github_is_held_to_its_order_and_its_read() -> None:
    read, put = _entry("GET", RULESET), _entry("PUT", RULESET)
    delete = _entry("DELETE", PROTECTION, 204)
    probe = {**_entry("POST", "/repos/o--o/r/rulesets", 422), "body": False}
    assert _passed([probe, read, put, read, delete]) == [True, True, True]
    # Not read again after the change: whether it took is not known.
    assert _passed([read, put, delete]) == [True, True, False]
    assert _passed([read, delete, read, put]) == [False, True, True]
    assert _passed([read, _entry("PUT", RULESET, 422), read]) == [False, False, False]


def test_an_unapproved_change_fails_and_a_missing_log_never_passes() -> None:
    assert _passed([_entry("GET", RULESET)], {"changes": []}) == [True]
    assert _passed([_entry("PUT", RULESET)], {"changes": []}) == [False]
    assert _passed(None, {"changes": []}) == [False]
