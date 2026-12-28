"""SEC-001's CI install step, run against a local server rather than github.com.

ee-skills-pat#57. On 2026-12-01 GitHub-hosted runners got a non-standard HTTP
618 for anonymous release downloads, and the step `gate-secrets` writes failed
the job on the first one: a bare `curl -sSfL` treats any status of 400 or more
as fatal, and `--retry` alone does not cover a 618. register-check's own fetch
was fixed in v0.13.1; this step never reaches register-check.

Each test renders the shipped template with the register's values, exactly as
`test_gate_secrets_deploy` does, then points it at two local servers. Only two
things are swapped: the github.com prefix becomes the first server's address,
and the register's digest becomes the fake archive's, because the archive is
not gitleaks. `sudo` is a stub that records what it was asked to install.

No real token appears here. The value is a marker string, and what is checked
is that it goes to the first host, not to the redirect target, and never into
the step's output.
"""

from __future__ import annotations

import hashlib
import http.server
import io
import os
import subprocess
import tarfile
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
import yaml

from conftest import requires_tool, template_payload
from test_gate_secrets_deploy import SKILL, _register, _render

TOOL = "betterleaks"
FAKE_TOKEN = "fake-token-marker-not-a-credential"


def _archive() -> bytes:
    """A tar.gz holding one file named like the tool, as the release does."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        payload = b"#!/bin/sh\necho fake scanner\n"
        info = tarfile.TarInfo(TOOL)
        info.size = len(payload)
        info.mode = 0o755
        tar.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


ARCHIVE = _archive()


@dataclass
class Release:
    """What the first server answers, and every request either server saw.

    `refusals` are statuses the first host answers in turn before it redirects,
    and `always` is one it answers to every request, a host that never
    recovers. `refuse_token` answers 401 to any request carrying an
    Authorization header.
    """

    refusals: list[int] = field(default_factory=list)
    always: int | None = None
    refuse_token: bool = False
    seen: list[tuple[str, str | None]] = field(default_factory=list)


@pytest.fixture
def release() -> Iterator[tuple[Release, str]]:
    state = Release()

    class Asset(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            return None

        def do_GET(self) -> None:
            state.seen.append(("asset", self.headers.get("Authorization")))
            self.send_response(200)
            self.send_header("Content-Length", str(len(ARCHIVE)))
            self.end_headers()
            self.wfile.write(ARCHIVE)

    asset = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Asset)

    class GitHub(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            return None

        def do_GET(self) -> None:
            auth = self.headers.get("Authorization")
            state.seen.append(("github", auth))
            if state.refuse_token and auth:
                self._status(401)
            elif state.always is not None:
                self._status(state.always)
            elif state.refusals:
                self._status(state.refusals.pop(0))
            else:
                # Another host *and* port, as the signed asset URL is.
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{asset.server_port}/asset")
                self.end_headers()

        def _status(self, code: int) -> None:
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.end_headers()

    github = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
    for server in (asset, github):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield state, f"http://127.0.0.1:{github.server_port}/"
    finally:
        for server in (asset, github):
            server.shutdown()
            server.server_close()


def _install_step() -> dict[str, object]:
    rendered = _render(
        template_payload((SKILL / "templates/ci-steps.yaml").read_text(), 0),
        _register(),
        TOOL,
    )
    steps = yaml.safe_load(rendered)
    (step,) = [s for s in steps if s["name"] == f"Install {TOOL}"]
    return dict(step)


@dataclass
class Ran:
    code: int
    output: str
    installed: bool


def _run(tmp_path: Path, base: str, token: str | None) -> Ran:
    """The step's `run:` under the shell Actions uses, against the local servers."""
    register = _register()
    script = str(_install_step()["run"])
    real_digest = register.tools[TOOL].sha256
    assert real_digest and real_digest in script
    script = script.replace(real_digest, hashlib.sha256(ARCHIVE).hexdigest())
    assert script.count("https://github.com/") == 1
    script = script.replace("https://github.com/", base)

    stubs = tmp_path / "bin"
    stubs.mkdir()
    record = tmp_path / "sudo.log"
    sudo = stubs / "sudo"
    sudo.write_text(f'#!/bin/sh\necho "$@" >> "{record}"\n', encoding="utf-8")
    sudo.chmod(0o755)
    work = tmp_path / "work"
    work.mkdir()

    env = {k: v for k, v in os.environ.items() if k not in {"GITHUB_TOKEN", "GH_TOKEN"}}
    env["PATH"] = f"{stubs}{os.pathsep}{env['PATH']}"
    if token is not None:
        env["GITHUB_TOKEN"] = token
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return Ran(result.returncode, result.stdout + result.stderr, record.exists())


# --- the rendered text ---------------------------------------------------------


def test_the_step_retries_every_error_and_still_checks_the_digest() -> None:
    step = _install_step()
    script = str(step["run"])
    assert "--retry 3 --retry-all-errors" in script, "--retry alone does not cover a 618"
    assert "-sSfL" in script
    assert "--location-trusted" not in script
    assert "set -x" not in script
    assert "| sha256sum -c -" in script, "the integrity check is unchanged"
    assert script.index("fetch") < script.index("sha256sum -c")


def test_the_step_is_handed_the_job_token_and_nothing_wider() -> None:
    step = _install_step()
    assert step["env"] == {"GITHUB_TOKEN": "${{ github.token }}"}


# --- the step, run --------------------------------------------------------------


@requires_tool("curl")
def test_one_refusal_then_the_archive_installs(
    release: tuple[Release, str], tmp_path: Path
) -> None:
    """The 2026-12-01 case: a 618, then the release."""
    state, base = release
    state.refusals = [618]
    ran = _run(tmp_path, base, token=None)
    assert ran.code == 0, ran.output
    assert ran.installed
    assert [host for host, _ in state.seen] == ["github", "github", "asset"]


@requires_tool("curl")
def test_a_host_that_never_answers_fails_the_step_and_installs_nothing(
    release: tuple[Release, str], tmp_path: Path
) -> None:
    state, base = release
    state.always = 618
    ran = _run(tmp_path, base, token=FAKE_TOKEN)
    assert ran.code != 0, ran.output
    assert not ran.installed, "a failed download must never reach install"
    assert not (tmp_path / "work" / TOOL).exists(), "nothing was extracted"
    assert [host for host, _ in state.seen] == ["github"] * 4, "four attempts, then stop"
    assert "answered 618 after 4 attempts" in ran.output


@requires_tool("curl")
def test_the_token_goes_to_github_and_not_to_the_redirect(
    release: tuple[Release, str], tmp_path: Path
) -> None:
    state, base = release
    ran = _run(tmp_path, base, token=FAKE_TOKEN)
    assert ran.code == 0, ran.output
    assert state.seen == [("github", f"Bearer {FAKE_TOKEN}"), ("asset", None)]
    assert FAKE_TOKEN not in ran.output


@requires_tool("curl")
def test_a_refused_token_falls_back_to_asking_anonymously(
    release: tuple[Release, str], tmp_path: Path
) -> None:
    state, base = release
    state.refuse_token = True
    ran = _run(tmp_path, base, token=FAKE_TOKEN)
    assert ran.code == 0, ran.output
    assert ran.installed
    assert state.seen[-2:] == [("github", None), ("asset", None)]
    assert FAKE_TOKEN not in ran.output


@requires_tool("curl")
def test_a_wrong_archive_still_fails_the_digest_check(
    release: tuple[Release, str], tmp_path: Path
) -> None:
    """Retrying changes how hard the step asks, never what it accepts.

    The step left with the register's real digest, which the fake archive fails.
    """
    _, base = release
    register = _register()
    script = str(_install_step()["run"]).replace("https://github.com/", base)
    digest = register.tools[TOOL].sha256
    assert digest and digest in script
    work = tmp_path / "work"
    work.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in {"GITHUB_TOKEN", "GH_TOKEN"}}
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode != 0
    assert "FAILED" in result.stdout + result.stderr
    assert not (work / TOOL).exists()
