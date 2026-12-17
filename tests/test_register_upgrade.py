"""`register-upgrade`'s script: the deterministic half of ADR 0069.

The fixture is the upgrade that produced ADR 0069: an adopted repository at
`v0.13.3` moving to `v0.13.5`. The releases are this repository's own tags,
read with `git show`, so the inputs are frozen as the skill sees them (ADR 0067
rule 2) rather than invented for the test. The register diff between them is
four lines: the checker's `ref:`, uv's version and its two digests.

What is held here is Phase 17's criteria 2 to 6 at the level a test can reach:
the plugin stop, the three-way merge, the rewrite of every `pinned_at` site,
and the launcher files taken only when unedited. Whether a model follows the
skill's prose around this script is Phase 16's question, not this file's.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from conftest import REPO_ROOT, make_repo
from register_check import deployments
from register_check.repo import Repo

SCRIPT = REPO_ROOT / "plugins/control-register/skills/register-upgrade/scripts/upgrade.py"
OLD, NEW = "v0.13.3", "v0.13.5"

UV_OLD, UV_NEW = "0.13.10", "0.13.15"
X86_OLD = "bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c"
X86_NEW = "0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab"
ARM_OLD = "14590f644805a6234ffe071154340669e38137f38e60aa9629690119704107d2"
ARM_NEW = "9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767"

_RELEASE_FILES = (
    "controls.published.yaml",
    "plugins/control-register/.claude-plugin/plugin.json",
    "plugins/control-register/templates/devcontainer/bin/container-session.mjs",
    "plugins/control-register/templates/devcontainer/bin/devcon-start",
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("register_upgrade", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["register_upgrade"] = module
    # No `__pycache__` beside the script: the plugin tree is what ships, and
    # `test_plugin.py` reads every file in it.
    writes, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = writes
    return module


upgrade = _load()


def _show(ref: str, path: str) -> bytes | None:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", f"{ref}:{path}"], capture_output=True
    )
    return result.stdout if result.returncode == 0 else None


@pytest.fixture(scope="module")
def releases(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """`<dir>/<tag>/<path>`, from the real tags. Skips where a shallow clone has
    no tags, which is a property of the checkout and not of the script."""
    root = tmp_path_factory.mktemp("releases")
    for ref in (OLD, NEW):
        if _show(ref, "controls.published.yaml") is None:
            pytest.skip(f"tag {ref} is not in this clone")
        for path in _RELEASE_FILES:
            data = _show(ref, path)
            if data is not None:
                target = root / ref / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    return root


def _text(releases: Path, ref: str, path: str) -> str:
    return (releases / ref / path).read_text(encoding="utf-8")


_SETUP = f"""#!/usr/bin/env bash
set -euo pipefail
{"# ee-control: SUP-001  ee-skill: gate-supply-chain@0.6.8  gate-contract: 8"}  \
register: v0.33.0  register-contract: 40
# renovate: datasource=pypi depName=uv
UV_VERSION="{UV_OLD}"
case "$(uname -m)" in
  aarch64|arm64) UV_ARCH=aarch64 UV_SHA="{ARM_OLD}" ;;
  *)             UV_ARCH=x86_64  UV_SHA="{X86_OLD}" ;;
esac
"""

_WORKFLOW = f"""name: register-check
on: [pull_request]
jobs:
  register-check:
    runs-on: ubuntu-latest
    steps:
      - name: Install uv
        run: |
          UV_VERSION={UV_OLD}
          echo "{X86_OLD}  uv.tgz" | sha256sum -c -
"""


def _adopted(tmp_path: Path, releases: Path, **override: str | None) -> Path:
    """A repository adopted at v0.13.3, with one edit of its own to the register,
    away from every line the release moves."""
    register = _text(releases, OLD, "controls.published.yaml").replace(
        "\ncontrols:\n", "\n# Our own note: reviewed at adoption.\ncontrols:\n", 1
    )
    files: dict[str, str] = {
        "controls.yaml": register,
        ".devcontainer/devcontainer.json": "{}\n",
        ".devcontainer/setup.sh": _SETUP,
        ".github/workflows/register-check.yml": _WORKFLOW,
        upgrade.LAUNCHER: _text(releases, OLD, f"{upgrade.TEMPLATE_BIN}/container-session.mjs"),
    }
    for path, content in override.items():
        key = path.replace("__", "/").replace("_dot_", ".")
        if content is None:
            files.pop(key, None)
        else:
            files[key] = content
    root = tmp_path / "repo"
    make_repo(root, files)
    subprocess.run(["chmod", "+x", str(root / ".devcontainer/setup.sh")], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qam",
            "setup.sh is executable",
        ],
        check=True,
    )
    return root


def _plugin(tmp_path: Path, version: str, marketplace: str = "ee-standard") -> Path:
    plugin = tmp_path / "cache" / marketplace / "control-register" / version
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": version}))
    return plugin


def _plan(repo: Path, releases: Path, plugin: Path | None = None):  # type: ignore[no-untyped-def]
    return upgrade.make_plan(repo, plugin, NEW, releases)


# --- The plan matches the upgrade that triggered ADR 0069 --------------------


def test_the_register_merges_cleanly_around_an_adopter_edit(tmp_path: Path, releases: Path) -> None:
    plan = _plan(_adopted(tmp_path, releases), releases)
    assert (plan.old_ref, plan.new_ref, plan.register) == (OLD, NEW, "clean")
    assert plan.conflicts == []


def test_the_three_moved_uv_values_are_found(tmp_path: Path, releases: Path) -> None:
    plan = _plan(_adopted(tmp_path, releases), releases)
    assert {(c.tool, c.field, c.old, c.new) for c in plan.tools} == {
        ("uv", "version", UV_OLD, UV_NEW),
        ("uv", "sha256", X86_OLD, X86_NEW),
        ("uv", "checksums.also.uv-aarch64-unknown-linux-gnu.tar.gz", ARM_OLD, ARM_NEW),
    }


def test_every_pinned_at_site_is_found_for_every_moved_value(
    tmp_path: Path, releases: Path
) -> None:
    plan = _plan(_adopted(tmp_path, releases), releases)
    found = {(s.path, s.field): s.occurrences for s in plan.sites}
    assert found[(".devcontainer/setup.sh", "version")] == 1
    assert found[(".devcontainer/setup.sh", "sha256")] == 1
    assert found[(".github/workflows/register-check.yml", "version")] == 1
    assert found[(".github/workflows/register-check.yml", "sha256")] == 1
    # The workflow pins only the x86_64 digest; saying so is the point of listing it.
    arm = "checksums.also.uv-aarch64-unknown-linux-gnu.tar.gz"
    assert found[(".github/workflows/register-check.yml", arm)] == 0


def test_a_digest_absent_beside_the_version_is_nothing_to_check(
    tmp_path: Path, releases: Path
) -> None:
    """A file that installs the tool by version alone holds no digest to move.
    "Check it by hand" there sends the reader to edit a file that is right; it
    is the same finding only where the version is missing too."""
    workflow = f"""name: register-check
on: [pull_request]
jobs:
  register-check:
    runs-on: ubuntu-latest
    steps:
      - name: Install uv
        run: pip install uv=={UV_OLD}
"""
    repo = _adopted(tmp_path, releases, **{".github/workflows/register-check.yml": workflow})
    plan = _plan(repo, releases)
    digests = [
        s
        for s in plan.sites
        if s.path == ".github/workflows/register-check.yml" and s.field != "version"
    ]
    assert digests and all(s.version_only and not s.occurrences for s in digests)
    text = upgrade.render(plan)
    assert "check it by hand" not in text
    assert "holds the uv version but not this digest" in text


def test_a_value_absent_with_its_version_is_still_to_check(tmp_path: Path, releases: Path) -> None:
    workflow = """name: register-check
on: [pull_request]
jobs:
  register-check:
    runs-on: ubuntu-latest
    steps:
      - run: echo "no uv here"
"""
    repo = _adopted(tmp_path, releases, **{".github/workflows/register-check.yml": workflow})
    plan = _plan(repo, releases)
    assert not any(s.version_only for s in plan.sites)
    assert "check it by hand" in upgrade.render(plan)


def test_a_pinned_at_path_the_repository_lacks_is_named_as_absent(
    tmp_path: Path, releases: Path
) -> None:
    """Not "old value not found", which would send the reader into a file that
    is not there."""
    repo = _adopted(tmp_path, releases, **{".github/workflows/register-check.yml": None})
    plan = _plan(repo, releases)
    workflow = [s for s in plan.sites if s.path == ".github/workflows/register-check.yml"]
    assert workflow and not any(s.exists for s in workflow)
    assert "not in this repository" in upgrade.render(plan)


def test_the_unedited_launcher_is_replaced_and_devcon_start_added(
    tmp_path: Path, releases: Path
) -> None:
    plan = _plan(_adopted(tmp_path, releases), releases)
    assert {e.path: e.action for e in plan.launcher} == {
        upgrade.LAUNCHER: "replace",
        ".devcontainer/bin/devcon-start": "add",
    }


def test_plan_writes_nothing(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    _plan(repo, releases)
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True
    ).stdout
    assert status == ""


# --- Applying it --------------------------------------------------------------


def test_apply_leaves_no_old_value_and_no_edit_by_hand(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    upgrade.apply(repo, None, NEW, releases, {})
    register = (repo / "controls.yaml").read_text(encoding="utf-8")
    assert f"ref: {NEW}" in register
    assert "# Our own note: reviewed at adoption." in register, "the adopter's edit was lost"
    for rel in ("controls.yaml", ".devcontainer/setup.sh", ".github/workflows/register-check.yml"):
        text = (repo / rel).read_text(encoding="utf-8")
        for old in (UV_OLD, X86_OLD, ARM_OLD):
            assert old not in text, f"{rel} still holds {old}"
    setup = (repo / ".devcontainer/setup.sh").read_text(encoding="utf-8")
    assert UV_NEW in setup and X86_NEW in setup and ARM_NEW in setup


def test_apply_changes_no_provenance_stamp(tmp_path: Path, releases: Path) -> None:
    """The stamp line here carries the old version on purpose: a rewrite that
    ignored stamps would change it, and this would fail."""
    stamp = (
        "# ee-control: SUP-001  ee-skill: gate-supply-chain@0.6.8  gate-contract: 8  "
        f"register: v0.33.0  register-contract: 40  (adopted at uv {UV_OLD})"
    )
    setup = _SETUP.replace(_SETUP.splitlines()[2], stamp)
    repo = _adopted(tmp_path, releases, **{".devcontainer/setup.sh": setup})
    upgrade.apply(repo, None, NEW, releases, {})
    text = (repo / ".devcontainer/setup.sh").read_text(encoding="utf-8")
    assert stamp in text
    assert f'UV_VERSION="{UV_NEW}"' in text


def test_apply_keeps_each_files_mode(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    upgrade.apply(repo, None, NEW, releases, {})
    assert (repo / ".devcontainer/setup.sh").stat().st_mode & 0o111


def test_apply_records_devcon_start_executable_in_git(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    upgrade.apply(repo, None, NEW, releases, {})
    assert upgrade._git_mode(repo, ".devcontainer/bin/devcon-start") == "100755"
    assert (repo / upgrade.LAUNCHER).read_bytes() == (
        releases / NEW / f"{upgrade.TEMPLATE_BIN}/container-session.mjs"
    ).read_bytes()


def test_after_apply_the_report_reads_current_for_both(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    upgrade.apply(repo, None, NEW, releases, {})
    again = _plan(repo, releases)
    assert again.register == "current"
    plugin_bin = releases / NEW / "plugins/control-register"
    for state in (
        deployments.launcher(Repo(repo), plugin_bin),
        deployments.devcon_start(Repo(repo), plugin_bin),
    ):
        assert state is not None and state.state.value == "CURRENT"


def test_a_second_run_changes_nothing(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    upgrade.apply(repo, None, NEW, releases, {})
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    upgrade.apply(repo, None, NEW, releases, {})
    after = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    assert before == after


# --- What the person decides, and what is never overwritten ------------------


def test_a_line_both_sides_changed_is_a_conflict_with_both_versions(
    tmp_path: Path, releases: Path
) -> None:
    register = _text(releases, OLD, "controls.published.yaml").replace(
        f'version: "{UV_OLD}"', 'version: "0.13.12"', 1
    )
    repo = _adopted(tmp_path, releases, controls_dot_yaml=register)
    plan = _plan(repo, releases)
    assert plan.register == "conflicts"
    [conflict] = plan.conflicts
    assert '"0.13.12"' in conflict.yours and f'"{UV_NEW}"' in conflict.release


def test_an_edit_on_the_line_next_to_a_moved_one_is_a_conflict(
    tmp_path: Path, releases: Path
) -> None:
    """`git merge-file` treats adjacent changes as one, as `git merge` does. An
    adopter comment directly under the checker's `ref:` is asked about rather
    than merged silently, which is the safe side of the trade."""
    register = _text(releases, OLD, "controls.published.yaml").replace(
        "  uv:\n", "  # Our own note.\n  uv:\n", 1
    )
    plan = _plan(_adopted(tmp_path, releases, controls_dot_yaml=register), releases)
    assert plan.register == "conflicts"
    assert f"ref: {NEW}" in plan.conflicts[0].release


def test_apply_refuses_an_unanswered_conflict_and_writes_nothing(
    tmp_path: Path, releases: Path
) -> None:
    register = _text(releases, OLD, "controls.published.yaml").replace(
        f'version: "{UV_OLD}"', 'version: "0.13.12"', 1
    )
    repo = _adopted(tmp_path, releases, controls_dot_yaml=register)
    with pytest.raises(upgrade.Stop, match="no answer"):
        upgrade.apply(repo, None, NEW, releases, {})
    assert (repo / "controls.yaml").read_text(encoding="utf-8") == register


@pytest.mark.parametrize(("side", "version"), [("yours", "0.13.12"), ("release", UV_NEW)])
def test_the_answer_chooses_the_side_and_nothing_else(
    tmp_path: Path, releases: Path, side: str, version: str
) -> None:
    register = _text(releases, OLD, "controls.published.yaml").replace(
        f'version: "{UV_OLD}"', 'version: "0.13.12"', 1
    )
    repo = _adopted(tmp_path, releases, controls_dot_yaml=register)
    upgrade.apply(repo, None, NEW, releases, {0: side})
    merged = (repo / "controls.yaml").read_text(encoding="utf-8")
    assert f'version: "{version}"' in merged
    assert "<<<<<<<" not in merged and ">>>>>>>" not in merged
    assert f"ref: {NEW}" in merged


def test_an_edited_launcher_is_listed_and_kept(tmp_path: Path, releases: Path) -> None:
    edited = _text(releases, OLD, f"{upgrade.TEMPLATE_BIN}/container-session.mjs") + "// ours\n"
    repo = _adopted(tmp_path, releases, **{".devcontainer/bin/container-session.mjs": edited})
    plan = _plan(repo, releases)
    entry = next(e for e in plan.launcher if e.path == upgrade.LAUNCHER)
    assert entry.action == "edited" and "// ours" in entry.diff
    upgrade.apply(repo, None, NEW, releases, {})
    assert (repo / upgrade.LAUNCHER).read_text(encoding="utf-8") == edited


def test_a_docker_only_repository_gets_no_launcher(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases, **{".devcontainer/bin/container-session.mjs": None})
    plan = _plan(repo, releases)
    assert {e.action for e in plan.launcher} == {"skip-docker-only"}
    upgrade.apply(repo, None, NEW, releases, {})
    assert not (repo / upgrade.LAUNCHER).exists()


def test_a_version_is_matched_as_a_whole_token() -> None:
    change = upgrade.ToolChange("uv", "version", "0.13.1", "0.13.2")
    pattern = upgrade._pattern(change)
    assert pattern.findall('UV_VERSION="0.13.1"') == ["0.13.1"]
    assert pattern.findall('UV_VERSION="0.13.15"') == []
    assert pattern.findall("v0.13.1/uv.tgz") == ["0.13.1"]


# --- Rule 1: the plugin is the release's own copy ----------------------------


def test_a_plugin_from_another_release_stops_apply(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    old_plugin = _plugin(tmp_path, "0.6.8")
    plan = _plan(repo, releases, old_plugin)
    assert plan.plugin["status"] == "differs"
    with pytest.raises(upgrade.Stop, match="Update the plugin first"):
        upgrade.apply(repo, old_plugin, NEW, releases, {})
    assert (
        subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True
        ).stdout
        == ""
    )


def test_the_release_plugin_matches(tmp_path: Path, releases: Path) -> None:
    plan = _plan(_adopted(tmp_path, releases), releases, _plugin(tmp_path, "0.6.10"))
    assert plan.plugin["status"] == "match"


def test_an_ee_skills_copy_is_unmatchable_rather_than_guessed(
    tmp_path: Path, releases: Path
) -> None:
    plan = _plan(_adopted(tmp_path, releases), releases, _plugin(tmp_path, "0.1.28", "ee-skills"))
    assert plan.plugin["status"] == "unmatchable"


# --- One copy of each fact ----------------------------------------------------


def test_the_launcher_paths_are_the_ones_deployments_compares() -> None:
    """Rule 5 covers the files `register-check deployments` compares. Two lists of
    them would drift, so the script's is held to the checker's."""
    by_name = {name: rel for name, rel, _ in upgrade.VERBATIM}
    assert by_name["container-session.mjs"] == deployments._LAUNCHER_IN_REPO
    assert by_name["devcon-start"] == deployments._DEVCON_START_IN_REPO
    assert f"{upgrade.TEMPLATE_BIN}/container-session.mjs".endswith(deployments._LAUNCHER_IN_PLUGIN)
    assert f"{upgrade.TEMPLATE_BIN}/devcon-start".endswith(deployments._DEVCON_START_IN_PLUGIN)


def test_the_cli_plans_and_exits_zero(tmp_path: Path, releases: Path) -> None:
    repo = _adopted(tmp_path, releases)
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "plan",
            "--repo",
            str(repo),
            "--to",
            NEW,
            "--releases",
            str(releases),
            "--json",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["register"] == "clean"


def test_the_cli_plan_exits_one_and_names_the_update_for_an_old_plugin(
    tmp_path: Path, releases: Path
) -> None:
    """Step 1 turns this exit into Blocked, quoting the line (rule 1)."""
    repo = _adopted(tmp_path, releases)
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "plan",
            "--repo",
            str(repo),
            "--to",
            NEW,
            "--releases",
            str(releases),
            "--plugin",
            str(_plugin(tmp_path, "0.6.8")),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stderr
    assert "/plugin update control-register@ee-standard" in result.stdout
    assert "0.6.8" in result.stdout


def _section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def test_one_plan_lists_everything_and_takes_one_answer_before_any_write() -> None:
    """ADR 0069 rule 6, as written into the skill. No test can prove a model
    follows it (ADR 0062 § Consequences); this holds what it is told."""
    skill = (SCRIPT.parent.parent / "SKILL.md").read_text(encoding="utf-8")
    plan = _section(skill, "## Step 3 — Show the plan, and confirm once")
    items = [
        "**The release:**",
        "**The register:**",
        "**Tool versions:**",
        "**Launcher files:**",
        "**The checker:**",
        "**Gates owed a run:**",
        "**Other plugins' skills owed a run:**",
        "**The pull request:**",
    ]
    at = [plan.find(item) for item in items]
    assert -1 not in at and at == sorted(at), "the plan names every change, in order"
    assert "Options: **Upgrade all** / **Change an answer** /\n**Cancel**" in plan
    assert "Nothing\nhas been written" in plan
    # The plan comes before the first write.
    assert skill.index("## Step 3") < skill.index("## Step 4 — Apply")
    # Each gate's questions are read from its --plan, and an unlisted one is asked.
    assert "with `--plan`" in _section(skill, "## Step 1")
    assert "reference/pre-answered.md" in skill
    apply = _section(skill, "## Step 4 — Apply")
    assert "`--answers`" in apply
    assert "A question a gate still\nasks was not in the plan. Pass it to the person." in apply
