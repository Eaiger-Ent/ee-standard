"""The shipped devcontainer template satisfies the controls that judge it.

Phase 2's criterion is *"the devcontainer template builds, and DEV-001 passes
against it"*, and the two halves are verified in different places. **Building it
is not verified here and cannot be**: this devcontainer has no Docker, so a test
claiming a successful build would be claiming something nothing ran. That half
is recorded in `docs/10-phase-2-review.md` from an operator's own build, and the
criterion stays open until it is.

What *is* verified here is everything a checker can decide from files: that
BLD-001 and DEV-001 pass against a repository whose `.devcontainer/` is a copy
of the template, and that the second exit criterion holds —

    The template pins no tool version by hand. Every tool it installs is either
    sourced from a lockfile the consumer repo already commits, or from a single
    toolchain file — never a literal inside `setup.sh`.

That one is worth a test rather than a review, because it is the criterion
[ADR 0020](../docs/adr/0020-a-locus-reaches-the-pinned-artefact.md) singled out
as *"met in letter"* by a template with a resolution hole in it. A grep is
harder to talk past than a reading.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import REPO_ROOT, make_repo
from register_check.cli import main
from register_check.repo import load_jsonc

TEMPLATE = REPO_ROOT / "plugins/control-register/templates/devcontainer"
REGISTER_PATH = REPO_ROOT / "controls.yaml"
PROJECT = "probe-app"


def _copied(root: Path) -> Path:
    """A repository whose `.devcontainer/` is the template, placeholders filled."""
    target = root / ".devcontainer"
    shutil.copytree(TEMPLATE, target)
    # The README ships with the template for a reader; it is not part of the
    # container, and a copy that carried it would have `{{PROJECT_NAME}}` in a
    # file nothing substitutes.
    (target / "README.md").unlink()
    for path in target.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            if "{{" in text:
                path.write_text(text.replace("{{PROJECT_NAME}}", PROJECT), encoding="utf-8")
    make_repo(root, {"README.md": f"# {PROJECT}\n"})
    return root


def _verdict(root: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = main(
        [
            "--repo",
            str(root),
            "--register",
            str(REGISTER_PATH),
            "run",
            "--control",
            "BLD-001",
            "--control",
            "DEV-001",
        ]
    )
    return code, capsys.readouterr().out


def test_every_placeholder_is_named_in_the_readme() -> None:
    """A placeholder nobody documents is one nobody replaces.

    `grep -rl '{{'` is the instruction the README gives, so what it finds has to
    be what the README explains.
    """
    placeholders = set()
    for path in TEMPLATE.rglob("*"):
        if path.is_file() and path.name != "README.md":
            # `[A-Z0-9_]`, not `[A-Z_]`: the narrower class silently skipped
            # `{{UV_SHA256_X86_64}}` and `{{UV_SHA256_AARCH64}}`, so the two
            # placeholders most likely to be left unsubstituted were the two
            # this check could not see.
            placeholders |= set(
                re.findall(r"\{\{([A-Z0-9_]+)\}\}", path.read_text(encoding="utf-8"))
            )
    readme = (TEMPLATE / "README.md").read_text(encoding="utf-8")
    assert placeholders, "the template carries no placeholders at all"
    for name in placeholders:
        assert name in readme, f"{{{{{name}}}}} is not explained in the template README"


def test_the_copied_template_passes_the_controls_that_judge_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The half of the criterion a checker can decide.

    BLD-001 and DEV-001 both apply to a repository with a `.devcontainer/`, and
    both pass here on their *property* blocks. Their locus and stamp blocks fail,
    correctly and by design: this repository has not run `gate-build`, which is
    the next step the README tells an adopter to take. So the assertions below
    are per block rather than on the exit code.
    """
    root = _copied(tmp_path / "copied")
    _, out = _verdict(root, capsys)
    assert "✓ file: devcontainer_user_is_non_root" in out
    assert "✓ file: devcontainer_image_digest_pinned" in out
    assert "✓ file: devcontainer_lock_covers_all_features" in out
    # And what a fresh copy has not yet done, said rather than hidden.
    assert "pre-commit locus" in out
    assert "no tracked file carries a provenance stamp" in out


def test_the_lock_file_covers_every_feature_declared(tmp_path: Path) -> None:
    """A lock file covering some features reads as solved and is not.

    Phase 0.5's own exit criterion was re-opened over a lock file pinning three
    of four features. Checked directly as well as through DEV-001, because this
    is the shipped artefact rather than a fixture.
    """
    config = load_jsonc(TEMPLATE / "devcontainer.json")
    assert isinstance(config, dict)
    declared = set(config.get("features", {}))
    locked = json.loads((TEMPLATE / "devcontainer-lock.json").read_text(encoding="utf-8"))
    assert declared, "the template declares no features"
    assert declared <= set(locked["features"])
    for entry in locked["features"].values():
        assert re.search(r"@sha256:[0-9a-f]{64}$", entry["resolved"]), entry


def test_the_image_is_pinned_by_digest(tmp_path: Path) -> None:
    config = load_jsonc(TEMPLATE / "devcontainer.json")
    assert isinstance(config, dict)
    assert re.search(r"@sha256:[0-9a-f]{64}$", config["image"]), config["image"]


def test_the_container_states_a_non_root_user() -> None:
    """Absent counts as root.

    A devcontainer naming neither `containerUser` nor `remoteUser` runs as
    whatever its base image uses, which may be root today and may become root on
    any digest bump. Non-root by luck is not the property BLD-001 states, and
    this was a JSON key nothing verified until register contract 7.
    """
    config = load_jsonc(TEMPLATE / "devcontainer.json")
    assert isinstance(config, dict)
    user = config.get("containerUser") or config.get("remoteUser")
    assert user and user != "root", config


# The exit criterion, as a grep. Each pattern is a version literal in one of the
# shapes a setup script actually uses.
_VERSION_LITERAL = re.compile(
    r"""
    (?:==|@|=v?|\s-v\s|:|/v?)\d+\.\d+\.\d+  # pip==1.2.3, tool@1.2.3, VER=1.2.3, /v1.2.3/
    | \b[A-Z_]*VERSION[A-Z_]*=(?!["\']?\{\{)\S  # any FOO_VERSION= assignment whose
                                           # value is not a `{{PLACEHOLDER}}`.
                                           # A placeholder is by construction
                                           # not a hand-written literal: it
                                           # carries no version at all until an
                                           # adopter substitutes one out of the
                                           # register, which is the criterion's
                                           # own "sourced from" rather than
                                           # "typed here" (ADR 0034).
    | sha256:[0-9a-f]{64}                  # a checksum, which pins an artefact
    | \b[0-9a-f]{64}\b                      # the same checksum, bare, as
                                           # `echo "<hex>  f" | sha256sum -c -`
                                           # writes it — the shape this repo's
                                           # own setup.sh uses
    """,
    re.VERBOSE,
)


def test_setup_pins_no_tool_version_by_hand() -> None:
    """Phase 2's second template criterion, checked rather than reviewed.

    ADR 0020 singled this criterion out as one a template could meet *in
    letter*: it is about the **source** of a version, and a template with a
    resolution hole satisfies it. A grep is harder to talk past than a reading,
    so the literal shapes are enumerated here and the file must contain none.

    Comments are stripped first. The file explains at length *why* it pins
    nothing, and a rule that fired on its own rationale would push the
    explanation out of the file — which is the opposite of what this is for.
    """
    lines = [
        line
        for line in (TEMPLATE / "setup.sh").read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    ]
    offences = [line for line in lines if _VERSION_LITERAL.search(line)]
    assert not offences, offences


def test_the_grep_would_catch_a_pin_if_one_appeared() -> None:
    """The half that makes the other half mean something.

    A pattern loose enough to match nothing would pass the test above while
    verifying nothing at all — the vacuous-pass shape this repository keeps
    finding. Each spelling a real setup script uses is checked to fail.
    """
    for line in (
        "pip install --quiet uv==0.12.5",
        "GITLEAKS_VERSION=8.30.1",
        "curl -o t.tgz https://example.test/tool/v1.2.3/tool.tgz",
        'echo "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb  t"'
        " | sha256sum -c -",
        "npm install -g markdownlint-cli2@0.18.1",
        'UV_VERSION="0.12.5"',
    ):
        assert _VERSION_LITERAL.search(line), line


def test_the_grep_passes_a_placeholder_that_carries_no_version() -> None:
    """The other half of ADR 0034, and the one that could go wrong quietly.

    Widening a rule to admit a placeholder is one edit away from admitting the
    literal it was written to catch, so both directions are checked: the lines
    below carry no version and must pass, and `UV_VERSION="0.12.5"` above
    carries one and must still fail.
    """
    for line in (
        'uv_version="{{UV_VERSION}}"',
        'UV_VERSION="{{UV_VERSION}}"',
        'uv_sha="{{UV_SHA256_AARCH64}}"',
    ):
        assert not _VERSION_LITERAL.search(line), line


def test_setup_installs_only_from_a_lockfile_the_repo_commits() -> None:
    """Every install in the template is guarded by a lockfile's presence.

    Not a restatement of the grep above: a script could pin nothing and still
    install something unpinned — `pip install uv`, `npm install -g` — which is
    worse, because the version is then whatever the registry served that day.
    """
    text = (TEMPLATE / "setup.sh").read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    installs = re.findall(
        r"^\s*(?:npm|uv|poetry|pip3?|pnpm|yarn)\s+(?:\S+\s+)*?(?:ci|sync|install|add)\b[^\n]*",
        body,
        re.MULTILINE,
    )
    assert installs, "the template installs nothing at all — check this test still applies"
    for install in installs:
        # `uv run pre-commit install` installs a git hook, not a package, and is
        # the one shape that reads like a package install and is not.
        if "pre-commit install" in install:
            continue
        assert re.search(r"(npm ci|--frozen|--sync|--frozen-lockfile)", install), install
    # And each is frozen: nothing here may re-resolve.
    assert "npm ci" in body
    assert "uv sync --frozen" in body
    assert not re.search(r"^\s*npm install\b", body, re.MULTILINE)
    assert not re.search(r"^\s*pip3? install\b", body, re.MULTILINE)


@pytest.mark.parametrize(
    "script", ["setup.sh", "fetch-secrets.sh", "check-auth.sh", "bin/devcon-start"]
)
def test_every_shipped_script_parses(script: str) -> None:
    """A template whose scripts do not parse fails at container-create time.

    That is the worst place to find it: the container is half-built, and the
    error arrives without the file in front of you.
    """
    result = subprocess.run(
        ["bash", "-n", str(TEMPLATE / script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "script", ["setup.sh", "fetch-secrets.sh", "check-auth.sh", "bin/devcon-start"]
)
def test_every_shipped_script_is_executable(script: str) -> None:
    assert (TEMPLATE / script).stat().st_mode & 0o111, script


def test_the_secrets_files_are_gitignored_by_the_template_itself() -> None:
    """SEC-001 depends on these two lines, so they travel with the directory.

    A `.gitignore` the adopter has to remember to add is one that gets added
    after the first commit — which is one commit too late, and a secret that
    reaches a remote is not undone by removing it.
    """
    ignored = (TEMPLATE / ".gitignore").read_text(encoding="utf-8").split()
    assert ".env" in ignored
    assert ".env.docker" in ignored


def test_a_copied_template_does_not_track_the_secrets_files(tmp_path: Path) -> None:
    """The line above, exercised by git rather than read.

    `.gitignore` semantics are subtle enough — a nested file, a leading slash,
    a negation — that asserting the file's contents is not the same as asserting
    the behaviour.
    """
    root = _copied(tmp_path / "secrets")
    (root / ".devcontainer/.env").write_text("TOKEN=sk-not-a-real-secret\n", encoding="utf-8")
    (root / ".devcontainer/.env.docker").write_text(
        "TOKEN=sk-not-a-real-secret\n", encoding="utf-8"
    )
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=True
    ).stdout.split()
    assert ".devcontainer/.env" not in tracked
    assert ".devcontainer/.env.docker" not in tracked


@pytest.mark.parametrize(
    "script",
    [TEMPLATE / "fetch-secrets.sh", REPO_ROOT / ".devcontainer/fetch-secrets.sh"],
    ids=["template", "this-repo"],
)
def test_the_secrets_files_are_readable_by_their_owner_only(script: Path, tmp_path: Path) -> None:
    """Both files hold a live OAuth token and PATs, so both end at `0600`.

    Phase 11 found `.env` left at whatever mode the umask gave it, `0644` here,
    while the docs present it as the credential boundary. The run starts from a
    `.env` an earlier run left world-readable, because truncating a file keeps
    its mode and that is the case a fresh-file test would miss. A stub stands in
    for macOS's `security`, so the script runs on the host that ships it and in
    this container alike.
    """
    stubs = tmp_path / "bin"
    stubs.mkdir()
    security = stubs / "security"
    security.write_text("#!/usr/bin/env bash\necho sk-not-a-real-secret\n", encoding="utf-8")
    security.chmod(0o755)
    work = tmp_path / "probe-app"
    (work / ".devcontainer").mkdir(parents=True)
    stale = work / ".devcontainer/.env"
    stale.write_text("STALE=1\n", encoding="utf-8")
    stale.chmod(0o644)
    result = subprocess.run(
        ["bash", str(script)],
        cwd=work,
        env={"PATH": f"{stubs}:/usr/bin:/bin", "USER": "probe", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    for name in (".env", ".env.docker"):
        mode = (work / ".devcontainer" / name).stat().st_mode & 0o777
        assert mode == 0o600, f"{name} is {mode:o}"


def test_the_template_carries_no_value_the_register_pins() -> None:
    """The same rule `tests/test_plugin.py` holds over the skills.

    A template repeating a version the register owns would be a second source of
    truth for it, free to drift — the failure this repository exists to prevent,
    reproduced in the artefact meant to spread the prevention.
    """
    from conftest import a_register

    register = a_register()
    pinned = {tool.version for tool in register.tools.values() if tool.version}
    assert pinned, "the register pins no versions — check this test still applies"
    for path in TEMPLATE.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for version in pinned:
            assert version not in text, f"{path.name} repeats the register's pin {version}"


def test_the_hook_install_is_guarded_by_the_config_not_by_a_lockfile() -> None:
    """A wired locus with no installed hook.

    `.pre-commit-config.yaml` states the intent and `.git/hooks/pre-commit` is
    whether anything runs. The install used to hang off the `uv.lock` arm, so a
    repository that gained a lockfile *after* its container was created never
    got a hook — and Phase 4's consumer repo was exactly that: config deployed,
    stamped, every locus reported wired by the checker, and every commit sailing
    through. Declared and unreachable, in the artefact the standard deploys.
    """
    text = (TEMPLATE / "setup.sh").read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    guard = re.search(r'if \[ -f \.pre-commit-config\.yaml \]; then(.*?)\nfi', body, re.S)
    assert guard is not None, (
        "no `.pre-commit-config.yaml` guard in setup.sh — the hook install must "
        "be on the config's own terms, not a tail of a lockfile branch"
    )
    assert "pre-commit install" in guard.group(1)
    # And nowhere else: an install inside a lockfile arm is the bug returning.
    outside = body.replace(guard.group(0), "")
    assert "pre-commit install" not in outside, (
        "`pre-commit install` still hangs off a lockfile branch in setup.sh"
    )
    # And every arm asks whether the tool is reachable *that way* first. A
    # repository can have `uv.lock` and no pre-commit in it — every repository
    # does, between the gate that writes the config and the gate that adds the
    # dependency — and an unguarded `uv run pre-commit install` then exits
    # non-zero, which under `set -e` aborts container create. A devcontainer
    # that fails to build because a hook is not installed yet is a worse failure
    # than the missing hook, and it happened.
    for arm in re.findall(r"^\s*(?:el)?if (.+?); then$", guard.group(1), re.M):
        assert "--version" in arm or "command -v" in arm, (
            f"the `{arm}` arm runs pre-commit install without first asking "
            "whether pre-commit is reachable that way"
        )


def test_check_auth_reports_a_missing_hook() -> None:
    """Reported, never repaired — this script's own rule.

    It cannot be a control: `.git/hooks/` is untracked, and CI has no hooks
    installed and should not. So the only place that can notice is the start-up
    report, and a report that did not look would leave the gap invisible, which
    is how it survived a whole adoption.
    """
    text = (TEMPLATE / "check-auth.sh").read_text(encoding="utf-8")
    assert ".git/hooks/pre-commit" in text
    assert ".pre-commit-config.yaml" in text


def test_setup_trusts_the_workspace_git_refuses() -> None:
    """Every assert in this standard reads what git tracks.

    On a macOS host the workspace is a bind mount and git inside the container
    refuses it as "dubious ownership" — while the directory and `.git` both stat
    as the container user. The failure is partial, which is worse than total:
    `git status` and `git add` work, `git commit` and `git log` do not, so the
    first commands an adopter tries are the ones that succeed. A repository git
    will not open makes `register-check` report nothing at all rather than
    report a violation.

    Scoped to the workspace, never `*`: the check exists to stop hooks running
    out of somebody else's repository.
    """
    body = "\n".join(
        line
        for line in (TEMPLATE / "setup.sh").read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    match = re.search(r"git config --global --add safe\.directory (\S+)", body)
    assert match is not None, "setup.sh never marks the workspace safe for git"
    assert match.group(1) not in {"'*'", '"*"', "*"}, (
        "safe.directory is set to a wildcard — trust the one directory the "
        "container was created for, not every repository it can reach"
    )
