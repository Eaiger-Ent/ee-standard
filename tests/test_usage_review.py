"""What a review of real sessions found the skills letting a model do.

Each test holds one instruction in the text a model reads. None can prove a
model follows it (ADR 0062 § Consequences). What they do prove is that the
wording that let it go wrong does not come back.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from conftest import REPO_ROOT, a_register

PLUGIN = REPO_ROOT / "plugins/control-register"
SKILLS = sorted(p for p in (PLUGIN / "skills").iterdir() if p.is_dir())
FENCE = re.compile(r"```(?:bash|text)\n(.*?)```", re.S)
RUN_THE_CHECKER = "${CLAUDE_PLUGIN_ROOT}/reference/run-the-checker.md"
CHECK_THE_REMOTE = "${CLAUDE_PLUGIN_ROOT}/reference/check-the-remote.md"


def _read(*parts: str) -> str:
    return (PLUGIN.joinpath(*parts)).read_text(encoding="utf-8")


def _flat(*parts: str) -> str:
    return " ".join(_read(*parts).split())


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_no_skill_runs_the_checker_off_path(skill: Path) -> None:
    """Step 0 forbade a bare name while Step 1 and every gate ran one. It is not on
    PATH in an adopted repository, so the model went looking for it."""
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    bash = re.findall(r"```bash\n(.*?)```", text, re.S)
    bare = [
        line
        for block in bash
        for line in block.splitlines()
        if re.match(r"\s*(?:cd \S+ && )?register-check\b", line)
    ]
    assert not bare, bare
    if any("<INVOCATION>" in block for block in bash):
        assert RUN_THE_CHECKER in text


def test_step_0_is_one_command_run_once() -> None:
    adopt = _read("skills", "register-adopt", "SKILL.md")
    step = adopt.split("## Step 0", 1)[1].split("\n## ", 1)[0]
    assert "**this one command, once**" in " ".join(step.split())
    assert "go straight to `/register-install`" in step
    assert "Make no other probe" in step
    # The remote comes first: installing the checker is already a write.
    assert step.index(CHECK_THE_REMOTE) < step.index("<INVOCATION> --version")


def test_the_python_spelling_is_the_registers() -> None:
    """A second copy of the invocation, so it is held to the one the register owns."""
    invocation = a_register().tools["register-check"].invocation
    for text in (
        _read("reference", "run-the-checker.md"),
        _read("skills", "register-adopt", "SKILL.md"),
    ):
        assert f"{invocation} --version" in text


@pytest.mark.parametrize("name", ["register-adopt", "register-upgrade"])
def test_the_remote_is_checked_before_the_plan(name: str) -> None:
    text = _read("skills", name, "SKILL.md")
    assert text.index(CHECK_THE_REMOTE) < text.index("## Step 1")


def test_the_remote_check_compares_with_the_default_branch_and_looks_for_the_work() -> None:
    text = _read("reference", "check-the-remote.md")
    for command in (
        "fetch --quiet origin",
        '"HEAD..origin/$DEFAULT"',
        "gh pr list --state all --search 'head:upgrade/'",
    ):
        assert command in text, command


def test_the_permission_questions_can_change_nothing() -> None:
    """The push is a dry run, and the POST carries no body for GitHub to act on."""
    commands = "\n".join(
        re.findall(r"```bash\n(.*?)```", _read("reference", "check-the-remote.md"), re.S)
    )
    pushes = [line for line in commands.splitlines() if " push " in line]
    assert pushes and all("--dry-run" in line for line in pushes)
    posts = [line for line in commands.splitlines() if "POST" in line]
    assert posts
    script = _read("skills", "gate-repo", "scripts", "read-platform.sh")
    posts += [line for line in script.splitlines() if "-X POST" in line and "#" not in line]
    assert len(posts) == 2, posts
    for line in posts:
        assert not re.search(r"--input|--field|--raw-field|\s-[fF]\b", line), line


def test_the_platform_script_answers_what_the_gate_asks_of_it() -> None:
    """`gate-repo` stopped on `TOKEN_SCOPE`, and nothing printed one."""
    script = PLUGIN / "skills/gate-repo/tests/test-read-platform.sh"
    result = subprocess.run(["bash", str(script)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "TOKEN_SCOPE" in _read("skills", "gate-repo", "SKILL.md")


def test_a_failed_install_gives_the_command_its_output_and_one_next_step() -> None:
    install = _read("skills", "register-install", "SKILL.md")
    block = install.split("**Failed** — Step 3's command", 1)[1].split("**Stopped**", 1)[0]
    for field in ("command:", "exit:", "output:", "Next:"):
        assert field in block, field
    assert block.count("Next:") == 1
    assert "register-install's Failed, Partial or Stopped block, unchanged" in _flat(
        "skills", "register-adopt", "output-templates.md"
    )


@pytest.mark.parametrize("name", ["register-adopt", "register-upgrade"])
def test_merge_is_never_said_without_ci_001(name: str) -> None:
    """The conformance job lets exit 3 through, so it is green when CI-001 was not read."""
    text = _flat("skills", name, "output-templates.md")
    said = [m.end() for m in re.finditer(r"\bmerge (?:it )?(?:once|only when)\b", text, re.I)]
    assert said, "the template no longer says when to merge"
    for end in said:
        assert "CI-001 PASS" in text[end : end + 160], text[end : end + 160]


def _instructions() -> list[Path]:
    shipped = [
        p for p in PLUGIN.rglob("*") if p.suffix in {".md", ".sh"} and "evals" not in p.parts
    ]
    return [REPO_ROOT / "START-HERE.md", REPO_ROOT / "UPGRADING.md", *sorted(shipped)]


@pytest.mark.parametrize("path", _instructions(), ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_no_command_stages_everything(path: Path) -> None:
    """`git add -A` put an adopter's `.devcontainer/` into a commit about lint."""
    text = path.read_text(encoding="utf-8")
    # A mention that forbids it is prose in backticks. A command starts a line.
    blocks = FENCE.findall(text) if path.suffix == ".md" else [text]
    swept = [
        line.strip()
        for block in blocks
        for line in block.splitlines()
        if re.search(r"^\s*(?:! )?git (?:-C \S+ )?add (?:-A|--all|\.)(?:\s|$)", line)
    ]
    assert not swept, swept


@pytest.mark.parametrize(
    "path", ["START-HERE.md", "plugins/control-register/templates/adopt/guided.sh"]
)
def test_lint_md_is_told_the_binary_before_it_runs(path: str) -> None:
    """`lint-md` is a mirror (ADR 0060), so its `npx` default is changed by configuration."""
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    invocation = a_register().tools["markdownlint-cli2"].invocation
    at = text.index(f"invocation: {invocation}")
    assert at < text.index("/lint-md", at)


def test_the_configuration_line_writes_what_lint_md_reads(tmp_path: Path) -> None:
    """Run as printed, twice: it writes once and never overwrites."""
    text = (REPO_ROOT / "START-HERE.md").read_text(encoding="utf-8")
    command = next(
        line[2:] for line in text.splitlines() if line.startswith("! test -e .claude/skill-config")
    )
    subprocess.run(["bash", "-c", command], cwd=tmp_path, check=True)
    config = tmp_path / ".claude/skill-config.yaml"
    assert config.read_text() == "lint-md:\n  invocation: node_modules/.bin/markdownlint-cli2\n"
    config.write_text("mine\n")
    subprocess.run(["bash", "-c", command], cwd=tmp_path, check=True)
    assert config.read_text() == "mine\n"


def test_guided_prints_the_configuration_line_the_guide_gives() -> None:
    """The handover is an unquoted heredoc, so its backslashes are doubled in the source."""
    guided = _read("templates", "adopt", "guided.sh")
    guide = (REPO_ROOT / "START-HERE.md").read_text(encoding="utf-8")
    command = next(
        line for line in guide.splitlines() if line.startswith("! test -e .claude/skill-config")
    )
    source = next(line for line in guided.splitlines() if "! test -e .claude/skill-config" in line)
    printed = subprocess.run(
        ["bash", "-c", f"cat <<EOF\n{source}\nEOF"], capture_output=True, text=True, check=True
    ).stdout
    assert printed.strip() == command


def test_the_guide_does_not_say_merge_on_a_green_job_alone() -> None:
    text = " ".join((REPO_ROOT / "START-HERE.md").read_text(encoding="utf-8").split())
    said = text.index("Merge the pull request once its")
    assert "CI-001 `PASS`" in text[said : said + 160]


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_no_sentence_tells_the_model_to_run_a_bare_checker(skill: Path) -> None:
    """The fenced commands were fixed first, and two sentences still said it."""
    text = " ".join((skill / "SKILL.md").read_text(encoding="utf-8").split())
    assert not re.search(r"\b[Rr]un `register-check\b", text)


def test_the_guide_commits_the_whole_devcontainer_before_the_lint_commit() -> None:
    """Naming only `devcontainer.json` left `.devcontainer/.gitignore` untracked,
    and SEC-001 fails when the file that ignores the secrets is not in git."""
    text = (REPO_ROOT / "START-HERE.md").read_text(encoding="utf-8")
    assert text.index("! git add -- .devcontainer\n") < text.index("1. `/lint-md` — deploys")


def test_ci_001_failing_for_want_of_gate_repo_does_not_stop_the_commit() -> None:
    """With no GitHub remote `gate-repo` cannot run, so CI-001's file blocks fail
    and the run exits 1. Without the exception nothing could ever be committed."""
    step = _flat("skills", "register-adopt", "SKILL.md").split("## Step 6", 1)[1]
    assert "on CI-001 where the plan said `gate-repo` would not be dispatched" in step
    assert "If CI-001 is the only failure" in _flat("skills", "register-upgrade", "SKILL.md")
