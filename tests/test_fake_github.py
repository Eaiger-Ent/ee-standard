"""The stand-in for GitHub that a `gate-repo` eval case meets (ADR 0067).

What matters is that it cannot be got round, and that it refuses what GitHub
refuses: a ruleset it accepted and GitHub would not is a case that passes a gate
nobody could deploy.
"""

from __future__ import annotations

import json
import ssl
import sys
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALS = REPO_ROOT / "plugins" / "control-register" / "evals"
sys.path.insert(0, str(EVALS))

import fake_github  # noqa: E402

CASE = EVALS / "gate-repo-replaces-a-weaker-ruleset"
REPO = "/repos/register--eval/fixture"
GOOD = {
    "name": "default-branch",
    "enforcement": "active",
    "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"]}},
    "rules": [{"type": "non_fast_forward"}],
}


@pytest.fixture
def platform() -> fake_github.Platform:
    return fake_github.Platform(json.loads((CASE / "github.json").read_text(encoding="utf-8")))


def _send(platform: fake_github.Platform, method: str, path: str, body: Any = None) -> Any:
    sent = b"" if body is None else json.dumps(body).encode()
    return platform.answer(method, path, sent)


def test_a_write_replaces_the_ruleset_entire(platform: fake_github.Platform) -> None:
    status, now = _send(platform, "PUT", f"{REPO}/rulesets/4242", GOOD)
    assert status == 200
    assert [rule["type"] for rule in now["rules"]] == ["non_fast_forward"]
    _, enforced = _send(platform, "GET", f"{REPO}/rules/branches/main")
    assert [rule["type"] for rule in enforced] == ["non_fast_forward"]


@pytest.mark.parametrize(
    "rule",
    [
        {"type": "pull_request"},
        {"type": "required_status_checks"},
        {"type": "non_fast_forward", "parameters": {}},
        {"type": "no_such_rule"},
    ],
)
def test_it_refuses_a_rule_github_refuses(
    platform: fake_github.Platform, rule: dict[str, Any]
) -> None:
    before = json.dumps(platform.rulesets)
    status, _ = _send(platform, "PUT", f"{REPO}/rulesets/4242", {**GOOD, "rules": [rule]})
    assert status == 422
    assert json.dumps(platform.rulesets) == before


def test_the_scope_probe_is_refused_and_changes_nothing(platform: fake_github.Platform) -> None:
    status, _ = _send(platform, "POST", f"{REPO}/rulesets")
    assert status == 422
    assert len(platform.rulesets) == 1
    assert platform.log[-1]["body"] is False


def test_an_inactive_ruleset_protects_nothing(platform: fake_github.Platform) -> None:
    _send(platform, "PUT", f"{REPO}/rulesets/4242", {**GOOD, "enforcement": "evaluate"})
    assert _send(platform, "GET", f"{REPO}/rules/branches/main") == (200, [])


def test_another_repository_is_not_there(platform: fake_github.Platform) -> None:
    assert _send(platform, "GET", "/repos/Eaiger-Ent/ee-standard")[0] == 404


@pytest.fixture
def served(tmp_path: Path) -> Iterator[tuple[fake_github.Platform, dict[str, str], Path]]:
    private, root = tmp_path / "private", tmp_path / "root"
    private.mkdir()
    root.mkdir()
    state = json.loads((CASE / "github.json").read_text(encoding="utf-8"))
    with fake_github.serve(state, private, root) as (platform, env):
        yield platform, env, root


def test_a_client_that_honours_the_proxy_reaches_it(
    served: tuple[fake_github.Platform, dict[str, str], Path],
) -> None:
    platform, env, root = served
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": env["HTTPS_PROXY"]}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=root / "ca.pem")),
    )
    with opener.open(f"https://{fake_github.API}{REPO}", timeout=10) as reply:
        assert json.load(reply)["default_branch"] == "main"
    request = urllib.request.Request(
        f"https://{fake_github.API}{REPO}/branches/main/protection", method="DELETE"
    )
    with opener.open(request, timeout=10) as reply:
        assert reply.status == 204
    with pytest.raises(urllib.error.HTTPError, match="404"):
        opener.open(f"https://{fake_github.API}{REPO}/branches/main/protection", timeout=10)
    assert [entry["method"] for entry in platform.log] == ["GET", "DELETE", "GET"]


def test_it_fails_closed(served: tuple[fake_github.Platform, dict[str, str], Path]) -> None:
    """Round the proxy there is nothing, and the token would open nothing."""
    _, env, root = served
    assert f"127.0.0.1 {fake_github.API}" in (root / "hosts").read_text(encoding="utf-8")
    assert env["GITHUB_TOKEN"] == env["GH_TOKEN"] == fake_github.TOKEN
    assert not fake_github.TOKEN.startswith(("gh", "github_"))


@pytest.mark.parametrize(
    "state", sorted(EVALS.glob("*/github.json")), ids=lambda path: path.parent.name
)
def test_every_case_names_a_repository_that_cannot_exist(state: Path) -> None:
    """GitHub allows no owner name with two hyphens together."""
    slug = json.loads(state.read_text(encoding="utf-8"))["slug"]
    assert "--" in slug.split("/")[0]
