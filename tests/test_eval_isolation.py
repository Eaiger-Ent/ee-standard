"""The eval suite stays outside conformance, and every run it records is complete.

ADR 0067: a suite run is evidence for a decision, never a verdict, so nothing in
CI runs it, CI carries no model credential, and the register names no case
(Phase 16, "Nothing reaches a conformance run"). Rule 6: a recorded run names
what a class floor would be argued from, or it is not a result.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALS = REPO_ROOT / "plugins" / "control-register" / "evals"
WORKFLOWS = sorted((REPO_ROOT / ".github" / "workflows").glob("*.y*ml"))
CASES = sorted(
    p for p in EVALS.iterdir() if (p / "case.yaml").is_file() or (p / "prompt.md").is_file()
)

#: Rule 6's facts, plus how the run was made (rule 8).
RUN_FACTS = ("Date", "Runner", "Plugin", "Model", "Claude Code", "Runs", "Cost")


def test_there_is_a_case_to_hold() -> None:
    assert WORKFLOWS and CASES


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_no_workflow_runs_the_suite(workflow: Path) -> None:
    text = workflow.read_text(encoding="utf-8")
    assert not re.search(r"plugin\s+eval|evals/grade\.py", text)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_no_workflow_carries_a_model_credential(workflow: Path) -> None:
    text = workflow.read_text(encoding="utf-8")
    assert not re.search(r"ANTHROPIC|CLAUDE_CODE_OAUTH", text, re.IGNORECASE)
    secrets = set(re.findall(r"secrets\.(\w+)", text))
    assert not {s for s in secrets if re.search(r"anthropic|claude", s, re.IGNORECASE)}


def test_the_register_names_no_eval_case() -> None:
    for register in ("controls.yaml", "controls.published.yaml"):
        text = (REPO_ROOT / register).read_text(encoding="utf-8")
        assert "evals/" not in text, register
        for case in CASES:
            assert case.name not in text, (register, case.name)


def _runs(readme: Path) -> list[dict[str, str]]:
    """The rows of the table under `## Runs`."""
    section = readme.read_text(encoding="utf-8").split("## Runs", 1)[1]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in lines[2:]]
    return [dict(zip(header, row, strict=True)) for row in rows]


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_every_recorded_run_names_what_rule_6_asks(case: Path) -> None:
    runs = _runs(case / "README.md")
    if not runs:
        # A case built and not yet run says so, rather than carrying no table.
        assert "Not yet run." in (case / "README.md").read_text(encoding="utf-8")
        return
    for run in runs:
        missing = [fact for fact in RUN_FACTS if not run.get(fact)]
        assert not missing, (run.get("Date"), missing)


def test_promotion_names_a_full_suite_run_before_every_submission() -> None:
    """Rules 4 and 6: the step is written where a submission can be checked
    against it."""
    text = (REPO_ROOT / "docs" / "05-promotion.md").read_text(encoding="utf-8")
    section = text.split("### A suite run, before every submission", 1)
    assert len(section) == 2, "docs/05-promotion.md has no suite-run step"
    step = section[1].split("\n### ", 1)[0]
    assert "plugins/control-register/evals/" in step
    assert "held-out cases included" in step.replace("**", "")
    assert "names the run" in step


def test_nothing_in_the_plugin_reads_the_suite() -> None:
    """`08-adopting.md` owes nothing from Phase 16 because the suite arrives with
    the plugin but nothing an adopter runs reads it."""
    plugin = EVALS.parent
    readers = [
        p.relative_to(plugin)
        for p in plugin.rglob("*")
        if p.is_file()
        and EVALS not in p.parents
        and "evals" in p.read_text(encoding="utf-8", errors="replace")
    ]
    assert readers == []
    guide = (REPO_ROOT / "docs" / "08-adopting.md").read_text(encoding="utf-8")
    row = next(line for line in guide.splitlines() if line.startswith("| The eval suite"))
    assert "Nothing for you to do" in row and "plugins/control-register/evals/" in row


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_a_committed_bundle_is_the_one_its_readme_records(case: Path) -> None:
    """Rule 2: a case's inputs are frozen, so the bundle is the one recorded."""
    import hashlib

    bundle = case / "fixture.bundle"
    if not bundle.is_file():
        pytest.skip("no bundle yet")
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    assert f"`{digest}`" in (case / "README.md").read_text(encoding="utf-8")
