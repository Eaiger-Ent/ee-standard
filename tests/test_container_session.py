"""The Apple `container` launcher refuses what it cannot reproduce.

ADR 0063 accepted a host launcher that maps the `devcontainer` CLI's resolved
output to `container` flags. Its one safety property is that the mapping is a
closed set: a key, flag, mount type or runtime call it does not handle is
refused by name. Silently dropping one would run a container that differs from
the one Docker runs, which is the declared-but-unreachable shape this register
exists to catch.

These tests drive the launcher's `check` subcommand, which applies the same
validation `up` does to files instead of live CLI output. They need `node`,
which every locus that runs pytest already has for markdownlint-cli2. They do
not need Apple `container` or macOS. The end-to-end run on a Mac is recorded in
`docs/20-apple-container-spike.md`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from conftest import REPO_ROOT

LAUNCHER = REPO_ROOT / ".devcontainer" / "bin" / "container-session.mjs"
CLI = REPO_ROOT / ".devcontainer" / "node_modules" / ".bin" / "devcontainer"

NODE = shutil.which("node")


def _config(**overrides: Any) -> dict[str, Any]:
    """A `read-configuration` output shaped like this repository's own."""
    configuration: dict[str, Any] = {
        "name": "probe",
        "image": "mcr.microsoft.com/devcontainers/base:trixie@sha256:" + "0" * 64,
        "features": {},
        "containerEnv": {"A": "1"},
        "initializeCommand": "bash .devcontainer/fetch-secrets.sh",
        "runArgs": ["--env-file", ".devcontainer/.env.docker", "--cpus", "8", "--memory", "8g"],
        "postCreateCommand": "bash .devcontainer/setup.sh",
        "postStartCommand": "bash .devcontainer/check-auth.sh",
        "remoteUser": "vscode",
        "mounts": ["source=probe-home,target=/home/vscode/.claude,type=volume"],
        "customizations": {"vscode": {}},
        "configFilePath": {"path": "/x/.devcontainer/devcontainer.json"},
    }
    configuration.update(overrides)
    return {
        "configuration": configuration,
        "workspace": {"workspaceFolder": "/workspaces/probe"},
    }


def _label(config: dict[str, Any], **last_overrides: Any) -> list[dict[str, Any]]:
    """A metadata label whose last entry is the config's build-time snapshot."""
    c = config["configuration"]
    last = {
        key: c[key]
        for key in ("postCreateCommand", "postStartCommand", "mounts", "containerEnv", "remoteUser")
    }
    last["customizations"] = {"vscode": {}}
    last.update(last_overrides)
    return [
        {"id": "ghcr.io/devcontainers/features/common-utils:2"},
        {"remoteUser": "vscode"},
        {"id": "ghcr.io/devcontainers/features/node:2", "customizations": {}},
        last,
    ]


_BASE = "mcr.microsoft.com/devcontainers/base:trixie@sha256:" + "0" * 64
_CALLS = [
    ["buildx", "version"],
    ["-v"],
    ["version", "--format", "{{.Server.Version}}"],
    ["inspect", "--type", "image", _BASE],
    ["build", "-t", "dev_container_feature_content_temp", "-f", "/c/Dockerfile.buildContent", "/c"],
    [
        "buildx",
        "build",
        "--platform",
        "linux/arm64",
        "--load",
        "--build-arg",
        "BUILDKIT_INLINE_CACHE=1",
        "--build-arg",
        f"_DEV_CONTAINERS_BASE_IMAGE={_BASE}",
        "--target",
        "dev_containers_target_stage",
        "-f",
        "/c/Dockerfile.extended",
        "-t",
        "probe-dev:local",
        "/c/empty-folder",
    ],
]


def _check(
    tmp_path: Path,
    config: dict[str, Any],
    label: list[dict[str, Any]] | None = None,
    calls: list[list[str]] | None = None,
    container_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    assert NODE, "node is not on PATH; every locus that runs pytest installs it"
    args = [NODE, str(LAUNCHER), "check", "--config", str(_write(tmp_path / "config.json", config))]
    if label is not None:
        args += ["--label", str(_write(tmp_path / "label.json", label))]
    if calls is not None:
        args += ["--calls", str(_write(tmp_path / "calls.json", calls))]
    if container_env is not None:
        args += ["--container-env", str(_write(tmp_path / "env.json", container_env))]
    return subprocess.run(args, capture_output=True, text=True, check=False)


def _write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data))
    return path


def _refused(result: subprocess.CompletedProcess[str], *names: str) -> None:
    assert result.returncode == 2, (
        f"expected a refusal (exit 2), got {result.returncode}\n{result.stdout}{result.stderr}"
    )
    for name in names:
        assert name in result.stderr, f"the refusal does not name {name!r}:\n{result.stderr}"


def test_the_shape_this_repository_uses_is_accepted(tmp_path: Path) -> None:
    config = _config()
    result = _check(tmp_path, config, _label(config), _CALLS)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("key", ["appPort", "containerUser", "overrideCommand", "workspaceMount"])
def test_an_unhandled_config_key_is_refused_by_name(tmp_path: Path, key: str) -> None:
    _refused(_check(tmp_path, _config(**{key: "x"})), key)


def _incubator_shaped(**overrides: Any) -> dict[str, Any]:
    """An adopter's shape: remoteEnv extending the container's PATH, and an
    empty forwardPorts."""
    return _config(
        remoteEnv={"PATH": "/home/node/.local/bin:${containerEnv:PATH}"},
        forwardPorts=[],
        **overrides,
    )


def _incubator_label(config: dict[str, Any]) -> list[dict[str, Any]]:
    c = config["configuration"]
    return _label(config, remoteEnv=c["remoteEnv"], forwardPorts=c["forwardPorts"])


def _resolved(
    tmp_path: Path,
    config: dict[str, Any],
    label: list[dict[str, Any]] | None,
    container_env: dict[str, str],
) -> dict[str, str]:
    result = _check(tmp_path, config, label, container_env=container_env)
    assert result.returncode == 0, result.stderr
    resolved: dict[str, str] = json.loads(result.stdout)["remoteEnv"]
    return resolved


def test_remote_env_and_an_empty_forward_ports_are_accepted(tmp_path: Path) -> None:
    config = _incubator_shaped()
    result = _check(tmp_path, config, _incubator_label(config), _CALLS)
    assert result.returncode == 0, result.stderr


def test_a_forwarded_port_is_refused(tmp_path: Path) -> None:
    """The CLI publishes nothing from forwardPorts; the editor forwards them.
    With no editor, a listed port would silently not be reachable."""
    _refused(_check(tmp_path, _config(forwardPorts=[3000])), "forwardPorts", "3000")


def test_a_forwarded_port_from_a_feature_is_refused(tmp_path: Path) -> None:
    config = _config()
    label = _label(config)
    label[2]["forwardPorts"] = [8080]
    _refused(_check(tmp_path, config, label), "forwardPorts")


@pytest.mark.parametrize(
    "value",
    ["${localEnv:HOME}", "${containerWorkspaceFolder}", "${env:X}"],
)
def test_a_remote_env_variable_the_cli_left_unresolved_is_refused(
    tmp_path: Path, value: str
) -> None:
    """read-configuration resolves everything but `${containerEnv:...}`.
    Anything else surviving means the CLI changed, and passing it on would
    put a literal `${...}` in the session's environment."""
    _refused(_check(tmp_path, _config(remoteEnv={"X": value})), "remoteEnv.X")


def test_a_non_string_remote_env_value_is_refused(tmp_path: Path) -> None:
    _refused(_check(tmp_path, _config(remoteEnv={"X": None})), "remoteEnv.X")


def test_remote_env_resolves_against_the_container_env(tmp_path: Path) -> None:
    config = _config(
        remoteEnv={
            "PATH": "/home/node/.local/bin:${containerEnv:PATH}",
            "SET": "${containerEnv:A:fallback}",
            "DEFAULTED": "${containerEnv:MISSING:fallback}",
            "EMPTY": "[${containerEnv:MISSING}]",
        }
    )
    resolved = _resolved(tmp_path, config, None, {"PATH": "/usr/bin:/bin", "A": "1"})
    assert resolved == {
        "PATH": "/home/node/.local/bin:/usr/bin:/bin",
        "SET": "1",
        "DEFAULTED": "fallback",
        "EMPTY": "[]",
    }


def test_remote_env_merges_across_the_label_with_the_config_last(tmp_path: Path) -> None:
    """The spec's merge: every entry's remoteEnv, later entries winning."""
    config = _config(remoteEnv={"B": "config"})
    label = _label(config, remoteEnv={"B": "config"})
    label[2]["remoteEnv"] = {"A": "feature", "B": "feature"}
    assert _resolved(tmp_path, config, label, {}) == {"A": "feature", "B": "config"}


def test_an_image_built_before_remote_env_changed_is_stale(tmp_path: Path) -> None:
    config = _incubator_shaped()
    label = _label(config, remoteEnv={"PATH": "/older"}, forwardPorts=[])
    _refused(_check(tmp_path, config, label), "remoteEnv", "stale")


@pytest.mark.parametrize("key, empty", [("remoteEnv", {}), ("forwardPorts", [])])
def test_an_empty_new_key_on_either_side_is_not_staleness(
    tmp_path: Path, key: str, empty: object
) -> None:
    """An image built before the launcher read these keys must not be refused
    as stale over a key that cannot change the session."""
    config = _config()
    assert _check(tmp_path, config, _label(config, **{key: empty})).returncode == 0
    config = _config(**{key: empty})
    assert _check(tmp_path, config, _label(_config())).returncode == 0


def test_a_dockerfile_configuration_is_refused(tmp_path: Path) -> None:
    config = _config()
    del config["configuration"]["image"]
    _refused(_check(tmp_path, config), "image")


@pytest.mark.parametrize("flag", ["--privileged", "--cap-add", "-e", "--network"])
def test_an_unhandled_run_arg_is_refused_by_name(tmp_path: Path, flag: str) -> None:
    config = _config(runArgs=["--env-file", ".devcontainer/.env.docker", flag, "x"])
    _refused(_check(tmp_path, config), flag)


def test_a_run_arg_given_twice_is_refused(tmp_path: Path) -> None:
    _refused(_check(tmp_path, _config(runArgs=["--cpus", "8", "--cpus=4"])), "--cpus")


def test_a_bind_mount_is_refused(tmp_path: Path) -> None:
    config = _config(mounts=["source=/Users/x,target=/x,type=bind"])
    _refused(_check(tmp_path, config), "type=volume")


def test_a_mount_field_beyond_type_source_target_is_refused(tmp_path: Path) -> None:
    config = _config(mounts=["source=v,target=/x,type=volume,readonly"])
    _refused(_check(tmp_path, config), "readonly")


def test_an_object_form_lifecycle_command_is_refused(tmp_path: Path) -> None:
    config = _config(postCreateCommand={"a": "x", "b": "y"})
    _refused(_check(tmp_path, config), "postCreateCommand")


def test_a_workspace_not_directly_under_workspaces_is_refused(tmp_path: Path) -> None:
    """F5: the launcher mounts the checkout's parent at /workspaces."""
    config = _config()
    config["workspace"]["workspaceFolder"] = "/src/probe"
    _refused(_check(tmp_path, config), "one level below /workspaces")


@pytest.mark.parametrize("key", ["entrypoint", "privileged", "init", "capAdd", "securityOpt"])
def test_an_unhandled_label_key_is_refused_by_name(tmp_path: Path, key: str) -> None:
    """A feature can contribute these. A launcher that ignored them would run
    a feature whose entrypoint never starts, or without the capability it
    declared."""
    config = _config()
    label = _label(config)
    label[2][key] = True
    _refused(_check(tmp_path, config, label), key)


def test_a_stale_image_is_refused(tmp_path: Path) -> None:
    config = _config()
    label = _label(config, postCreateCommand="bash an-older-setup.sh")
    _refused(_check(tmp_path, config, label), "stale", "--rebuild")


def test_an_unknown_runtime_call_is_refused(tmp_path: Path) -> None:
    """The CLI should only probe and build. Anything else means its call
    pattern moved, and replaying around the gap would be guessing."""
    calls = [*_CALLS, ["run", "-d", "probe-dev:local"]]
    _refused(_check(tmp_path, _config(), calls=calls), '"run"')


def test_an_unhandled_build_flag_is_refused(tmp_path: Path) -> None:
    calls = [["buildx", "build", "--secret", "id=x", "-t", "probe-dev:local", "/c"]]
    _refused(_check(tmp_path, _config(), calls=calls), "--secret")


def test_builds_are_replayed_with_only_the_docker_tokens_removed(tmp_path: Path) -> None:
    """F4: exactly `buildx` and `--load` are dropped. Everything else is kept
    as the CLI logged it, so the base image digest has one source."""
    result = _check(tmp_path, _config(), calls=_CALLS)
    assert result.returncode == 0, result.stderr
    builds = json.loads(result.stdout)["builds"]
    assert builds[0] == ["build", *_CALLS[4][1:]]
    expected = [token for token in _CALLS[5][1:] if token != "--load"]
    assert builds[1] == expected
    assert all("buildx" not in b and "--load" not in b for b in builds)


def test_no_build_call_is_refused(tmp_path: Path) -> None:
    _refused(_check(tmp_path, _config(), calls=_CALLS[:4]), "no build call")


def test_the_base_image_is_pulled_first_by_the_digest_the_cli_logged(tmp_path: Path) -> None:
    """A pull inside a build stalls silently, so the launcher pulls the base
    image beforehand, where a stall shows and can be retried. It is the
    reference the CLI logged, so DEV-001's digest still has one source."""
    result = _check(tmp_path, _config(), calls=_CALLS)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["pulls"] == [_BASE]


def _marks(*lines: str) -> list[str | None]:
    assert NODE, "node is not on PATH; every locus that runs pytest installs it"
    script = (
        f"import {{ progressMark }} from {json.dumps(LAUNCHER.as_uri())};"
        f"process.stdout.write(JSON.stringify({json.dumps(list(lines))}.map(progressMark)));"
    )
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    marks: list[str | None] = json.loads(result.stdout)
    return marks


def test_a_pull_that_only_counts_time_is_stalled() -> None:
    """The stall seen on 2026-11-09: bytes and blobs frozen, the elapsed-time
    counter still moving. Progress must be read from what was fetched, or a
    stalled pull looks alive forever."""
    a, b = _marks(
        "[1/2] Fetching image 3% (6 of 16 blobs, 3.6/108.7 MB, Zero KB/s) [10m 4s]",
        "[1/2] Fetching image 3% (6 of 16 blobs, 3.6/108.7 MB, Zero KB/s) [10m 5s]",
    )
    assert a is not None and a == b


def test_a_pull_that_fetches_bytes_or_moves_phase_is_progressing() -> None:
    base, more_bytes, more_blobs, next_phase = _marks(
        "[1/2] Fetching image 3% (6 of 16 blobs, 3.6/108.7 MB, 1.2 MB/s) [4s]",
        "[1/2] Fetching image 5% (6 of 16 blobs, 5.8/108.7 MB, 1.2 MB/s) [6s]",
        "[1/2] Fetching image 5% (7 of 16 blobs, 3.6/108.7 MB, 1.2 MB/s) [6s]",
        "[2/2] Unpacking image for platform linux/arm64 [7s]",
    )
    assert len({base, more_bytes, more_blobs, next_phase}) == 4


def test_this_repositorys_devcontainer_is_within_the_handled_set(tmp_path: Path) -> None:
    """The refusals above are only half the property. The other half is that
    the configuration this repository actually ships passes, read by the pinned
    CLI exactly as the launcher reads it."""
    assert CLI.exists(), f"{CLI} is missing; `npm ci` installs the pinned CLI"
    stub = tmp_path / "docker"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    read = subprocess.run(
        [
            str(CLI),
            "read-configuration",
            "--workspace-folder",
            str(REPO_ROOT),
            "--docker-path",
            str(stub),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert read.returncode == 0, read.stderr
    output = json.loads(read.stdout)
    # The launcher validates the folder's shape, not this checkout's name.
    output["workspace"]["workspaceFolder"] = "/workspaces/probe"
    result = _check(tmp_path, output)
    assert result.returncode == 0, result.stderr


def _resolve_cli(root: Path) -> subprocess.CompletedProcess[str]:
    assert NODE, "node is not on PATH; every locus that runs pytest installs it"
    script = (
        f"import {{ resolveCli }} from {json.dumps(LAUNCHER.as_uri())};"
        "try { console.log(resolveCli(process.argv[1])); }"
        " catch (e) { console.error(e.message); process.exitCode = 2; }"
    )
    return subprocess.run(
        [NODE, "--input-type=module", "-e", script, str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


def _pin(root: Path, home: str, *, installed: bool) -> Path:
    directory = root / home
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "package.json").write_text(
        json.dumps({"devDependencies": {"@devcontainers/cli": "0.90.0"}})
    )
    cli = directory / "node_modules" / ".bin" / "devcontainer"
    if installed:
        cli.parent.mkdir(parents=True)
        cli.write_text("")
    return cli


@pytest.mark.parametrize("home", [".devcontainer", "."])
def test_the_cli_is_found_under_either_pin(tmp_path: Path, home: str) -> None:
    """ADR 0066 pins the CLI in `.devcontainer/`, here and in every adopter. A
    repository pinned at the root before that, as Phase 15's stand-ins were,
    still resolves."""
    cli = _pin(tmp_path, home, installed=True)
    result = _resolve_cli(tmp_path)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == cli


def test_two_installed_pins_are_refused_naming_both(tmp_path: Path) -> None:
    """Precedence would choose a version silently, so neither is chosen."""
    adopter = _pin(tmp_path, ".devcontainer", installed=True)
    root = _pin(tmp_path, ".", installed=True)
    result = _resolve_cli(tmp_path)
    assert result.returncode == 2
    assert str(adopter) in result.stderr and str(root) in result.stderr


def test_an_uninstalled_pin_names_where_to_run_npm_ci(tmp_path: Path) -> None:
    _pin(tmp_path, ".devcontainer", installed=False)
    result = _resolve_cli(tmp_path)
    assert result.returncode == 2
    assert "npm ci" in result.stderr and str(tmp_path / ".devcontainer") in result.stderr


def test_no_pin_at_all_is_refused(tmp_path: Path) -> None:
    result = _resolve_cli(tmp_path)
    assert result.returncode == 2
    assert "pins @devcontainers/cli" in result.stderr


def _lock(directory: Path, *, install_script: bool = False) -> None:
    entry: dict[str, Any] = {"version": "0.90.0"}
    if install_script:
        entry["hasInstallScript"] = True
    (directory / "package-lock.json").write_text(
        json.dumps({"packages": {"": {}, "node_modules/@devcontainers/cli": entry}})
    )


def _fake_npm(tmp_path: Path) -> tuple[Path, Path]:
    """An `npm` that records its arguments and installs the CLI where `--prefix`
    says, so the offer is exercised without a network."""
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    log = tmp_path / "npm-args"
    npm = bin_dir / "npm"
    npm.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$@\" > '{log}'\n"
        'while [ "$1" != --prefix ]; do shift; done\n'
        'mkdir -p "$2/node_modules/.bin" && : > "$2/node_modules/.bin/devcontainer"\n'
    )
    npm.chmod(0o755)
    return bin_dir, log


def _ensure_cli(
    root: Path, bin_dir: Path, *, install: bool
) -> subprocess.CompletedProcess[str]:
    """Runs ensureCli with no terminal on stdin, so only `install` can say yes."""
    assert NODE, "node is required"
    script = (
        f"import {{ ensureCli }} from {json.dumps(LAUNCHER.as_uri())};"
        f"const options = {{ install: {json.dumps(install)} }};"
        "try { console.log(await ensureCli(process.argv[1], options)); }"
        " catch (e) { console.error(e.message); process.exitCode = 2; }"
    )
    return subprocess.run(
        [NODE, "--input-type=module", "-e", script, str(root)],
        capture_output=True,
        text=True,
        check=False,
        stdin=subprocess.DEVNULL,
        env={"PATH": f"{bin_dir}:/usr/bin:/bin"},
    )


def test_a_missing_cli_is_installed_frozen_and_without_scripts(tmp_path: Path) -> None:
    """`--install-cli` runs the install the refusal names, as `npm ci` with
    install scripts off: it runs on the host, from a checkout just cloned."""
    root = tmp_path / "repo"
    cli = _pin(root, ".devcontainer", installed=False)
    _lock(root / ".devcontainer")
    bin_dir, log = _fake_npm(tmp_path)
    result = _ensure_cli(root, bin_dir, install=True)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip().splitlines()[-1]) == cli
    args = log.read_text().split()
    assert args[0] == "ci" and "--ignore-scripts" in args
    assert args[args.index("--prefix") + 1] == str(root / ".devcontainer")


def test_a_missing_cli_with_no_terminal_and_no_flag_is_still_refused(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _pin(root, ".devcontainer", installed=False)
    _lock(root / ".devcontainer")
    bin_dir, log = _fake_npm(tmp_path)
    result = _ensure_cli(root, bin_dir, install=False)
    assert result.returncode == 2
    assert "npm ci" in result.stderr
    assert not log.exists()


def test_an_install_script_in_the_lock_file_withholds_the_offer(tmp_path: Path) -> None:
    """With an install script recorded, `--ignore-scripts` might leave a CLI
    that does not work, so the install is left to the developer."""
    root = tmp_path / "repo"
    _pin(root, ".devcontainer", installed=False)
    _lock(root / ".devcontainer", install_script=True)
    bin_dir, log = _fake_npm(tmp_path)
    result = _ensure_cli(root, bin_dir, install=True)
    assert result.returncode == 2
    assert "node_modules/@devcontainers/cli" in result.stderr
    assert not log.exists()


def test_two_uninstalled_pins_are_not_installed(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    for home in (".devcontainer", "."):
        _pin(root, home, installed=False)
        _lock(root / home)
    bin_dir, log = _fake_npm(tmp_path)
    result = _ensure_cli(root, bin_dir, install=True)
    assert result.returncode == 2
    assert not log.exists()


@pytest.mark.parametrize(
    "directory",
    [
        REPO_ROOT / ".devcontainer",
        REPO_ROOT / "plugins/control-register/templates/devcontainer",
    ],
)
def test_the_pinned_cli_installs_no_scripts(directory: Path) -> None:
    """The launcher installs the CLI with `--ignore-scripts`, which is only the
    same install while the lock file records no install script. A new pin that
    records one fails here, rather than being installed incomplete."""
    lock = json.loads((directory / "package-lock.json").read_text())
    scripted = [path for path, entry in lock["packages"].items() if entry.get("hasInstallScript")]
    assert scripted == [], f"{directory}/package-lock.json records install scripts: {scripted}"


def test_this_repository_resolves_its_devcontainer_pin() -> None:
    """ADR 0066 moved this repository's pin from the root to `.devcontainer/`,
    the layout the adopter template ships. A second pin here would be refused."""
    result = _resolve_cli(REPO_ROOT)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == CLI


def test_the_launcher_invokes_the_cli_the_lock_file_pins() -> None:
    """ADR 0020 and ADR 0063: the CLI is reached by the path its lock file
    owns, at an exact version no older than 0.90.0 (F1)."""
    source = LAUNCHER.read_text()
    assert '"node_modules", ".bin", "devcontainer"' in source
    manifest = json.loads((REPO_ROOT / ".devcontainer" / "package.json").read_text())
    pinned = manifest["devDependencies"]["@devcontainers/cli"]
    assert pinned[0].isdigit(), f"@devcontainers/cli is {pinned!r}, not an exact version"
    major, minor = (int(part) for part in pinned.split(".")[:2])
    assert (major, minor) >= (0, 90), f"@devcontainers/cli {pinned} is below 0.90.0 (ADR 0063 F1)"


def _claude_args(root: Path, *args: str) -> list[str]:
    assert NODE, "node is required"
    script = (
        f"import {{ claudeArgs }} from {json.dumps(LAUNCHER.as_uri())};"
        "console.log(JSON.stringify(claudeArgs(process.argv[1], process.argv.slice(2))));"
    )
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", script, str(root), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed: list[str] = json.loads(result.stdout)
    return parsed


def test_a_claude_session_is_named_after_the_checkout() -> None:
    """The name START-HERE.md gives, from the checkout rather than the current
    folder, so it is the same from anywhere in the repository."""
    root = Path("/Users/someone/git/my-app")
    assert _claude_args(root, "--resume") == ["-n", "git: my-app", "--resume"]


@pytest.mark.parametrize("given", [["-n", "mine"], ["--name", "mine"], ["--name=mine"]])
def test_a_name_the_caller_gives_wins(given: list[str]) -> None:
    assert _claude_args(Path("/a/b"), *given) == given


def test_devcon_start_is_the_launchers_claude_by_a_short_name(tmp_path: Path) -> None:
    """`bin/devcon-start` passes everything to `claude`, from wherever it is run."""
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    node = bin_dir / "node"
    node.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
    node.chmod(0o755)
    result = subprocess.run(
        [str(LAUNCHER.parent / "devcon-start"), "--rebuild", "--resume"],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
        env={"PATH": f"{bin_dir}:/usr/bin:/bin"},
    )
    assert result.stdout.splitlines() == [str(LAUNCHER), "claude", "--rebuild", "--resume"]


def _reclaim(status: int, stderr: str = "") -> tuple[list[list[str]], str | None]:
    """reclaimDisk against a runner that records its calls and answers `status`."""
    assert NODE, "node is required"
    script = (
        f"import {{ reclaimDisk }} from {json.dumps(LAUNCHER.as_uri())};"
        "const calls = [];"
        "const warning = reclaimDisk('probe-dev', (cmd, args) => {"
        "  calls.push([cmd, ...args]);"
        "  return { status: Number(process.argv[1]), stderr: process.argv[2] };"
        "});"
        "console.log(JSON.stringify({ calls, warning: warning ?? null }));"
    )
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", script, str(status), stderr],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(result.stdout)
    return parsed["calls"], parsed["warning"]


def test_freed_disk_blocks_are_returned_through_the_runtime() -> None:
    """ADR 0070: the guest never trims its sparse disk files, so the launcher
    asks the runtime to, from the host. It is `container clean`, which needs no
    capability inside the container (ADR 0006), and it names only this
    repository's container, never every container on the Mac."""
    calls, warning = _reclaim(0)
    assert calls == [["container", "clean", "probe-dev"]]
    assert warning is None


def test_a_clean_that_fails_warns_and_does_not_refuse() -> None:
    """A clean changes how much of the Mac's disk the container holds, never
    what the container is, so a `container` without the subcommand (before
    1.4.1) still opens a session, and says why the disk did not shrink."""
    calls, warning = _reclaim(64, "Error: Unknown subcommand 'clean'\n")
    assert calls == [["container", "clean", "probe-dev"]]
    assert warning is not None
    assert "container clean" in warning
    assert "64" in warning
    assert "Unknown subcommand 'clean'" in warning


def test_every_session_and_every_stop_reclaims_the_disk() -> None:
    """`up` is where every session starts, and `stop` is the last moment the
    container is running and so can be cleaned. Both are host calls the unit
    tests above cannot reach, so the source holds them."""
    source = LAUNCHER.read_text()
    up = source[source.index("async function up(") : source.index("\nfunction down()")]
    assert "warnUnlessReclaimed(CONTAINER);\n  return { merged, folder, env };" in up
    stop = source[source.index('case "stop":') : source.index('case "down":')]
    assert stop.index("warnUnlessReclaimed(CONTAINER)") < stop.index('["stop", CONTAINER]')
