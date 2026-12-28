"""Every gate writes CI into the one job the register requires, and creates it.

The published register records `.github/workflows/register-check.yml` as a pin
site for `betterleaks` and `uv`, and requires a job `register-check` before a merge.
ADR 0048 rule 3 assumed every adopter has that file "because four gates write
it", and every gate's `deploys.json` declared it. Their prose said to write into
*any* gating job and create `register-check.yml` only when no workflow existed.
`START-HERE.md` has an adopter run `/lint-md` first, and `lint-md` writes
`.github/workflows/lint.yml` with a job `lint-md`. So on the documented route the
gates wrote into `lint-md`, and the register failed the repository on a pin site
it never had and a required check no job reports.

`plugins/control-register/reference/gating-job.md` is now the one rule. What is
checked here: the register, the gates' declarations and the rule's skeleton
agree on one job and one file; every skill that writes a CI step reaches the
rule and none keeps the old one; and the documented route — `lint-md`'s workflow
already present — ends with SUP-001 able to read both pins. What is *not*
proved is that a model follows the prose; no test can establish that.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from conftest import REPO_ROOT, UNFILLED, gate_contract, make_repo, template_payload
from register_check.asserts_file import tool_versions_match_register
from register_check.register import Register, load_register
from register_check.repo import Repo

PLUGIN = REPO_ROOT / "plugins/control-register"
RULE = PLUGIN / "reference/gating-job.md"
PUBLISHED = REPO_ROOT / "controls.published.yaml"
SKILLS = sorted(p for p in (PLUGIN / "skills").iterdir() if p.is_dir())
WRITERS = [s for s in SKILLS if (s / "templates/ci-steps.yaml").is_file()]
LOCKFILE = "uv.lock"

#: What `lint-md` writes into a repository with no workflow (its Step 5b), with
#: the markdown step it adds. The job is not the one the register requires.
LINT_MD_WORKFLOW = (
    "name: Lint\n\non:\n  push:\n    branches: [main]\n  pull_request:\n\n"
    "jobs:\n  lint-md:\n    runs-on: ubuntu-latest\n    steps:\n"
    "      - uses: actions/checkout@" + "a" * 40 + " # v6\n"
    "      - name: Lint Markdown\n        run: |\n          npm ci\n"
    '          node_modules/.bin/markdownlint-cli2 "**/*.md"\n'
)

#: Sentences of the rule this replaced. Each told a gate to write into whatever
#: gating workflow it found, which is how the steps reached `lint-md`.
OLD_RULE = (
    "a job that runs on `push` or `pull_request`",
    "A gating workflow exists",
    "create `.github/workflows/register-check.yml`",
)


def _published() -> Register:
    register, errors = load_register(PUBLISHED)
    assert register is not None, errors
    return register


def _gating_job(register: Register) -> str:
    """CI-001's `required_checks`, first entry, as the rule reads it."""
    control = next(c for c in register.controls if c.id == "CI-001")
    block = next(b for b in control.verify if b.assert_name == "ruleset_recorded_matches_register")
    checks = block.args["required_checks"]
    assert isinstance(checks, list) and checks, checks
    return str(checks[0])


def _skeleton(job: str) -> str:
    """The rule's skeleton, filled as a gate fills it."""
    text = RULE.read_text(encoding="utf-8")
    blocks: list[str] = re.findall(r"```yaml\n(.*?)```", text, re.DOTALL)
    assert len(blocks) == 1, "the rule should carry exactly one YAML skeleton"
    filled = (
        blocks[0]
        .replace("<GATING_JOB>", job)
        .replace("<DEFAULT_BRANCH>", "main")
        .replace("<CHECKOUT_SHA>", "b" * 40)
        .replace("<CHECKOUT_TAG>", "v7.0.1")
    )
    assert not re.search(r"<[A-Z_]+>", filled), filled
    return filled


def _stamp_values(register: Register, gate: str) -> dict[str, str]:
    return {
        "<<SKILL_VERSION>>": "0.1.0",
        "<<GATE_CONTRACT>>": gate_contract(gate),
        "<<REGISTER_VERSION>>": register.version,
        "<<REGISTER_CONTRACT>>": str(register.register_contract),
    }


def _fill(template: str, values: dict[str, str]) -> str:
    for placeholder, value in values.items():
        template = template.replace(placeholder, value)
    assert not UNFILLED.search(template), f"a placeholder was not filled: {template}"
    return template


def _package_manager(register: Register) -> str:
    """The first word of the frozen install, which the skill installs when literal."""
    command = register.ecosystems["python"].frozen_install_command[LOCKFILE]
    pm = command.split()[0]
    assert register.tools[pm].source == "literal", f"{pm} is not a literal tool"
    return pm


def _package_manager_step(register: Register) -> str:
    pm = _package_manager(register)
    tool = register.tools[pm]
    assert tool.checksums is not None
    env = re.sub(r"[^A-Z0-9]", "_", pm.upper())
    as_variable = "${" + env + "_VERSION}"
    template = template_payload(
        (PLUGIN / "skills/gate-supply-chain/templates/package-manager-step.yaml").read_text(), 6
    )
    return _fill(
        template,
        {
            "<<PM_ENV>>": env,
            "<<PM_VERSION>>": tool.version or "",
            "<<PM_REPO>>": tool.release_repo or "",
            "<<PM_TAG>>": tool.checksums.tag.replace("{version}", as_variable),
            "<<PM_ASSET>>": tool.checksums.asset.replace("{version}", as_variable),
            "<<PM_SHA256>>": tool.sha256 or "",
            "<<PM>>": pm,
            **_stamp_values(register, "gate-supply-chain"),
        },
    )


def _supply_chain_steps(register: Register) -> str:
    template = template_payload(
        (PLUGIN / "skills/gate-supply-chain/templates/ci-steps.yaml").read_text(), 6
    )
    return _fill(
        template,
        {
            "<<FROZEN_INSTALL>>": register.ecosystems["python"].frozen_install_command[LOCKFILE],
            "<<ECOSYSTEM>>": "python",
            "<<TOOL_INVOCATION>>": register.tools["register-check"].invocation or "",
            "<<TOOL>>": "register-check",
            **_stamp_values(register, "gate-supply-chain"),
        },
    )


def _scan_commands(register: Register) -> dict[str, str]:
    control = next(c for c in register.controls if c.id == "SEC-001")
    block = next(b for b in control.verify if b.assert_name == "secrets_gate_wired_at_all_loci")
    commands = block.args["commands"]
    assert isinstance(commands, dict)
    return {str(k): str(v) for k, v in commands.items()}


def _secrets_steps(register: Register) -> str:
    betterleaks = register.tools["betterleaks"]
    template = template_payload(
        (PLUGIN / "skills/gate-secrets/templates/ci-steps.yaml").read_text(), 6
    )
    return _fill(
        template,
        {
            "<<TOOL_VERSION>>": betterleaks.version or "",
            "<<TOOL_SHA256>>": betterleaks.sha256 or "",
            "<<TOOL_REPO>>": betterleaks.release_repo or "",
            "<<TOOL_ENV>>": "BETTERLEAKS",
            "<<TOOL>>": "betterleaks",
            "<<CI_COMMAND>>": _scan_commands(register)["ci"],
            "<<CHECKER_INVOCATION>>": register.tools["register-check"].invocation or "",
            **_stamp_values(register, "gate-secrets"),
        },
    )


def test_the_register_the_gates_and_the_rule_name_one_workflow() -> None:
    """The job a merge requires, the file the register pins in, and the gates' path.

    Three places that must say the same thing, and until gate contract 4 to 10
    the gates' prose said a fourth. A published `pinned_at` workflow that is not
    the required job's file, or a gate declaring a workflow artefact elsewhere,
    is the defect this rule closes coming back.
    """
    register = _published()
    workflow = f".github/workflows/{_gating_job(register)}.yml"

    sites = {
        site
        for tool in register.tools.values()
        if tool.source == "literal"
        for site in tool.pinned_at
        if site.startswith(".github/workflows/")
    }
    assert sites == {workflow}

    for skill in SKILLS:
        declared = skill / "deploys.json"
        if not declared.is_file():
            continue
        artifacts = json.loads(declared.read_text(encoding="utf-8"))["artifacts"]
        paths = {a.split("#")[0] for a in artifacts if a.startswith(".github/workflows/")}
        assert paths <= {workflow}, f"{skill.name} declares {paths}, not {workflow}"


def test_the_skeleton_is_a_gating_workflow_holding_only_that_job() -> None:
    job = _gating_job(_published())
    doc = yaml.safe_load(_skeleton(job))
    triggers = doc["on"] if "on" in doc else doc[True]
    assert set(triggers) == {"push", "pull_request"}
    assert doc["permissions"] == {"contents": "read"}
    assert list(doc["jobs"]) == [job]
    (checkout,) = doc["jobs"][job]["steps"]
    assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", checkout["uses"])
    # The scanner reads commits; a shallow clone scans a fraction of them.
    assert checkout["with"] == {"fetch-depth": 0}


@pytest.mark.parametrize(
    "skill", [*WRITERS, PLUGIN / "skills/register-install"], ids=lambda p: p.name
)
def test_every_skill_that_writes_ci_reaches_the_rule(skill: Path) -> None:
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    assert "${CLAUDE_PLUGIN_ROOT}/reference/gating-job.md" in text, (
        f"{skill.name} writes a CI step without the rule that says which job"
    )


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_no_skill_keeps_the_rule_it_replaced(skill: Path) -> None:
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    kept = [phrase for phrase in OLD_RULE if phrase in text]
    assert not kept, f"{skill.name} still says {kept}, which writes into whichever job it finds"


def test_the_writers_are_the_gates_that_ship_a_ci_template() -> None:
    """A glob that matched nothing would pass the parametrized test vacuously."""
    assert {s.name for s in WRITERS} == {
        "gate-build",
        "gate-iac",
        "gate-quality",
        "gate-secrets",
        "gate-supply-chain",
    }


def test_the_package_manager_step_is_valid_shell() -> None:
    doc = yaml.safe_load(_package_manager_step(_published()).replace("\n      ", "\n"))
    (step,) = doc
    result = subprocess.run(["bash", "-n"], input=step["run"], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("with_package_manager", [True, False], ids=["installs-uv", "no-uv-step"])
def test_the_documented_route_ends_with_both_pins_readable(
    tmp_path: Path, with_package_manager: bool
) -> None:
    """`lint-md` first, then the gates: SUP-001 reads uv and betterleaks in the right file.

    The register is the published one, narrowed to the two literal tools pinned
    in the workflow alone: `.devcontainer/setup.sh` is the other site, and a
    throwaway repository without a devcontainer would fail on it and hide the
    one under test. Without the package-manager step the workflow runs
    `uv sync --frozen` on a runner with no uv, and SUP-001 says so.
    """
    register = _published()
    workflow = f".github/workflows/{_gating_job(register)}.yml"
    steps = _supply_chain_steps(register) + "\n" + _secrets_steps(register)
    if with_package_manager:
        steps = _package_manager_step(register) + "\n" + steps
    make_repo(
        tmp_path,
        {
            "pyproject.toml": '[project]\nname = "adopter"\nversion = "0.1.0"\n',
            LOCKFILE: 'version = 1\nrequires-python = ">=3.13"\n',
            ".github/workflows/lint.yml": LINT_MD_WORKFLOW,
            workflow: _skeleton(_gating_job(register)) + steps,
        },
    )

    doc = yaml.safe_load((tmp_path / workflow).read_text(encoding="utf-8"))
    names = [s.get("name") for s in doc["jobs"][_gating_job(register)]["steps"]]
    assert names.index("Install dependencies (frozen)") < names.index("Install betterleaks")
    if with_package_manager:
        assert names.index("Install uv") < names.index("Install dependencies (frozen)")
    assert (tmp_path / ".github/workflows/lint.yml").read_text() == LINT_MD_WORKFLOW

    narrowed = replace(
        register,
        tools={
            name: replace(register.tools[name], pinned_at=(workflow,))
            for name in ("betterleaks", _package_manager(register))
        },
    )
    result = tool_versions_match_register(Repo(tmp_path), narrowed, {})
    if with_package_manager:
        assert result.passed, result.message
        assert "2 version pin(s)" in result.message, result.message
    else:
        assert not result.passed
        assert result.message == (
            f"{workflow}: no uv version pin found, though the register records one here"
        )
