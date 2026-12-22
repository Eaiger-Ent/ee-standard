"""`gh-ee-skills` scopes one EqualExperts token to one `gh` call, and which one is explicit.

Without a flag it is the read token, as it always was. `--incubator` first is the
write token, because ee-skills-contribute's submit scripts call
`gh-ee-skills --incubator` for every incubator call and as git's credential
helper (#436, option A). The write token must never reach a call that did not ask
for it, and the Eaiger-Ent token must never shadow either.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WRAPPER = REPO_ROOT / ".devcontainer/bin/gh-ee-skills"
READ = "read-token"
WRITE = "write-token"

# A `gh` that reports the credentials it was given and the arguments it got.
_STUB = """#!/bin/sh
printf '%s|%s|%s' "${GH_TOKEN-}" "${GITHUB_TOKEN-unset}" "$*"
exit "${STUB_EXIT:-0}"
"""


def _run(
    tmp_path: Path, args: list[str], tokens: dict[str, str], stub_exit: int = 0
) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    stub = bin_dir / "gh"
    stub.write_text(_STUB, encoding="utf-8")
    stub.chmod(0o755)
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "EE_SKILLS_GITHUB_TOKEN",
            "EE_SKILLS_INCUBATOR_AMEND_TOKEN",
        }
    }
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    env["GITHUB_TOKEN"] = "eaiger-ent-token"
    env["STUB_EXIT"] = str(stub_exit)
    env.update(tokens)
    return subprocess.run(
        [str(WRAPPER), *args], capture_output=True, text=True, env=env, check=False
    )


BOTH = {"EE_SKILLS_GITHUB_TOKEN": READ, "EE_SKILLS_INCUBATOR_AMEND_TOKEN": WRITE}


def test_wrapper_is_executable_and_parses() -> None:
    assert WRAPPER.stat().st_mode & 0o111
    result = subprocess.run(
        ["bash", "-n", str(WRAPPER)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_without_the_flag_it_is_the_read_token(tmp_path: Path) -> None:
    result = _run(tmp_path, ["api", "user"], BOTH)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{READ}|unset|api user"


def test_the_flag_is_the_write_token_and_is_not_passed_to_gh(tmp_path: Path) -> None:
    result = _run(tmp_path, ["--incubator", "auth", "git-credential"], BOTH)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{WRITE}|unset|auth git-credential"


def test_the_flag_only_counts_first(tmp_path: Path) -> None:
    """A `--incubator` later in the arguments belongs to gh, not to the wrapper."""
    result = _run(tmp_path, ["api", "--incubator"], BOTH)
    assert result.stdout == f"{READ}|unset|api --incubator"


def test_the_flag_refuses_without_the_write_token(tmp_path: Path) -> None:
    """It does not fall back to the read token, nor to the ambient one."""
    result = _run(tmp_path, ["--incubator", "api", "user"], {"EE_SKILLS_GITHUB_TOKEN": READ})
    assert result.returncode == 1
    assert result.stdout == ""
    assert "EE_SKILLS_INCUBATOR_AMEND_TOKEN" in result.stderr


def test_without_the_flag_it_refuses_without_the_read_token(tmp_path: Path) -> None:
    result = _run(tmp_path, ["api", "user"], {"EE_SKILLS_INCUBATOR_AMEND_TOKEN": WRITE})
    assert result.returncode == 1
    assert result.stdout == ""
    assert "EE_SKILLS_GITHUB_TOKEN" in result.stderr


def test_a_failed_incubator_call_keeps_its_exit_and_says_where_to_look(tmp_path: Path) -> None:
    result = _run(tmp_path, ["--incubator", "api", "repos/x"], BOTH, stub_exit=4)
    assert result.returncode == 4
    assert "docs/06-devcontainer-setup.md" in result.stderr
