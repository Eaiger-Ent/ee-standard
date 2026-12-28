"""SUP-004 — a pinned digest is the one the project published.

[ADR 0041](../docs/adr/0041-a-pinned-digest-is-checked-against-what-was-published.md).
Renovate's uv bump ([#74](https://github.com/Eaiger-Ent/ee-standard/pull/74))
moved the version at all four sites the register names and left all three sha256
digests at the previous release's values. Every check passed, and what it would
have merged is a container that cannot build.

**Neither half catches that alone**, which is why there are two. #74's two sites
agreed with each other, so the offline reconciliation passes it; only the
comparison against what the project published fails it. The offline half catches
the opposite mistake — one site edited and not the other — which the network
half would pass whenever the edited site happened to be right.

The network here is stubbed. `tests/conftest.py` strips ambient tokens and a
test that reached github.com would be reporting on the internet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from conftest import REPO_ROOT, a_register, make_repo, register_with
from register_check.asserts_command import tool_digests_match_register
from register_check.asserts_remote import (
    PUBLIC_REMOTE_ASSERTS,
    release_checksums_match_register,
)
from register_check.repo import Repo

#: uv 0.12.5's x86_64 digest — the value #74 left behind. This one **is** a
#: literal and should stay one: it is a dated fact about a pull request, not a
#: pin the register holds, so nothing moves it when uv releases.
UV_X86_PREVIOUS = "68a509da24b06b4223a1c0175fb5eb5bc79342b76cbeff0cfe51ac3f5b17b6b2"


def _pinned_digest() -> str:
    """uv's current x86_64 digest, from the register rather than from a copy."""
    digest = a_register().tools["uv"].sha256
    assert digest is not None
    return digest


def _manifest(**digests: str) -> str:
    """A `sha256sum`-style manifest, in uv's spelling (the binary `*` marker)."""
    return "".join(f"{digest} *{asset}\n" for asset, digest in digests.items())


@pytest.fixture
def published(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """What the projects publish, keyed by URL, replacing the network."""
    served: dict[str, str] = {}

    def fetch(url: str) -> str:
        if url not in served:
            from register_check.remote import Unreadable

            raise Unreadable(f"{url} answered 404")
        return served[url]

    monkeypatch.setattr("register_check.asserts_remote.fetch_text", fetch)
    return served


def _pinned(tool: str) -> str:
    """The version the register pins, which is the one the assert will request.

    **Never a literal.** These helpers defaulted to `"0.12.6"` and `"8.30.1"`,
    which is a second copy of a pin the register already holds — the duplication
    this repository exists to prevent, in the test module that guards against
    exactly that. Renovate's 0.12.7 bump
    ([#98](https://github.com/Eaiger-Ent/ee-standard/pull/98)) is what found it:
    the assert asked for the new version's manifest, the fixture had seeded the
    old version's URL, and four tests failed with a stubbed 404 for a reason
    that had nothing to do with what any of them checks.
    """
    return str(a_register().tools[tool].version)


def _uv_url(version: str | None = None) -> str:
    version = version or _pinned("uv")
    return f"https://github.com/astral-sh/uv/releases/download/{version}/sha256.sum"


def _betterleaks_url(version: str | None = None) -> str:
    version = version or _pinned("betterleaks")
    return (
        f"https://github.com/betterleaks/betterleaks/releases/download/v{version}/"
        "checksums.txt"
    )


def _serve(served: dict[str, str], register: Any, name: str, url: str) -> None:
    tool = register.tools[name]
    served[url] = _manifest(**tool.checksums.digests(str(tool.version), tool.sha256))


def _serve_both(served: dict[str, str], register: Any) -> None:
    """Both projects' real manifests, for the digests the register pins."""
    _serve(served, register, "uv", _uv_url(str(register.tools["uv"].version)))
    _serve(
        served,
        register,
        "betterleaks",
        _betterleaks_url(str(register.tools["betterleaks"].version)),
    )


# --- the network half ------------------------------------------------------


def test_matching_digests_pass(published: dict[str, str]) -> None:
    register = a_register()
    _serve_both(published, register)
    result = release_checksums_match_register(None, register, {})
    assert result.passed, result.message
    assert "4 pinned digest(s) match" in result.message


def test_the_renovate_case_fails(published: dict[str, str], tmp_path: Path) -> None:
    """#74's exact shape: the version moved and the digest did not.

    The register and every locus agree with each other — which is why the
    offline half passes it, and why this half has to exist.
    """
    def leave_the_digest(document: dict[str, Any]) -> None:
        document["tools"]["uv"]["sha256"] = UV_X86_PREVIOUS

    register = register_with(tmp_path, leave_the_digest)
    _serve_both(published, a_register())  # the release publishes the *current* digest
    result = release_checksums_match_register(None, register, {})
    assert not result.passed
    assert "names a different artefact" in result.message
    assert UV_X86_PREVIOUS[:12] in result.message and _pinned_digest()[:12] in result.message


def test_a_digest_the_release_does_not_have_is_named(
    published: dict[str, str], tmp_path: Path
) -> None:
    """The register naming an asset that release never shipped."""
    register = a_register()
    published[_uv_url()] = _manifest(**{"uv-some-other-target.tar.gz": _pinned_digest()})
    published[_betterleaks_url()] = _manifest()
    result = release_checksums_match_register(None, register, {})
    assert not result.passed
    assert "publishes no digest for" in result.message


def test_an_unreachable_manifest_declines_rather_than_failing(
    published: dict[str, str],
) -> None:
    """No network is not a violation — it is a check that could not be made.

    `Unreadable` propagates to the runner, which reports UNCLASSIFIED. Returning
    `False` here would assert a mismatch the run never observed, which is the
    substitution ADR 0016 refuses.

    The `published` fixture is taken and left empty on purpose: without it this
    test reached github.com and passed for the wrong reason, which is the whole
    hazard the module docstring names.
    """
    from register_check.remote import Unreadable

    assert published == {}
    with pytest.raises(Unreadable):
        release_checksums_match_register(None, a_register(), {})


def test_a_tool_with_no_manifest_passes_and_says_so(
    published: dict[str, str], tmp_path: Path
) -> None:
    """Whether a project publishes checksums is a fact about that project.

    betterleaks publishes a manifest and uv publishes both forms, but a register
    could reasonably pin a tool that publishes neither — and failing the
    conformance run for someone else's release process would make it unpassable
    for a reason nobody in it could fix.
    """
    def drop_the_manifest(document: dict[str, Any]) -> None:
        del document["tools"]["betterleaks"]["checksums"]

    register = register_with(tmp_path, drop_the_manifest)
    # The register's own digests, for the same reason the URL is: uv's pin is
    # the register's to move, and a literal here goes stale the next time it does.
    _serve(published, register, "uv", _uv_url())
    result = release_checksums_match_register(None, register, {})
    assert result.passed, result.message
    assert "publish no manifest and were not compared" in result.message


def test_both_manifest_spellings_are_read(published: dict[str, str]) -> None:
    """betterleaks writes `<digest>  <file>`; uv writes `<digest> *<file>`.

    Reading only one spelling would have covered one pinned tool of two, which
    is the failure mode this whole design was chosen to avoid.
    """
    register = a_register()
    uv, betterleaks = register.tools["uv"], register.tools["betterleaks"]
    assert uv.checksums is not None and betterleaks.checksums is not None
    published[_uv_url()] = "".join(
        f"{d} *{a}\n" for a, d in uv.checksums.digests(str(uv.version), uv.sha256).items()
    )
    published[_betterleaks_url()] = "".join(
        f"{d}  {a}\n"
        for a, d in betterleaks.checksums.digests(
            str(betterleaks.version), betterleaks.sha256
        ).items()
    )
    assert release_checksums_match_register(None, register, {}).passed


def test_the_assert_needs_no_credential() -> None:
    """Declared, so the runner does not short-circuit it to SKIPPED.

    Every other remote assert reads a repository's own platform state and cannot
    answer without a token. This one reads something the platform serves to
    anyone, and reporting SKIPPED (no credentials) over it would be the checker
    declining a question it could have answered.
    """
    assert "release_checksums_match_register" in PUBLIC_REMOTE_ASSERTS


# --- the offline half ------------------------------------------------------


def _repo_with(tmp_path: Path, setup: str) -> Repo:
    return make_repo(tmp_path, {".devcontainer/setup.sh": setup})


def test_this_repository_reconciles() -> None:
    result = tool_digests_match_register(Repo(REPO_ROOT), a_register(), {})
    assert result.passed, result.message
    assert "4 pinned digest(s) reconcile" in result.message


def test_a_digest_no_locus_repeats_is_caught(tmp_path: Path) -> None:
    """The register edited without its loci."""
    result = tool_digests_match_register(
        _repo_with(tmp_path, "# nothing here\n"), a_register(), {}
    )
    assert not result.passed
    assert "no locus repeats" in result.message


def test_a_digest_the_register_does_not_name_is_caught(tmp_path: Path) -> None:
    """A locus edited without the register — the half that catches a bot.

    Both directions are reported in one verdict rather than the first found, so
    fixing one does not reveal the other as a fresh failure.
    """
    stray = "1" * 64
    result = tool_digests_match_register(
        _repo_with(tmp_path, f"UV_SHA={stray}\n"), a_register(), {}
    )
    assert not result.passed
    assert "does not name" in result.message and stray[:12] in result.message
    assert "no locus repeats" in result.message


def test_a_register_pinning_no_manifest_has_nothing_to_reconcile(tmp_path: Path) -> None:
    def drop_them_all(document: dict[str, Any]) -> None:
        for tool in document["tools"].values():
            tool.pop("checksums", None)

    register = register_with(tmp_path, drop_them_all)
    result = tool_digests_match_register(Repo(REPO_ROOT), register, {})
    assert result.passed
    assert "no digest to reconcile" in result.message


def test_the_fixture_urls_track_the_register() -> None:
    """The guard for the defect above, rather than a second reading of it.

    A version literal here is invisible until a bump moves the register past
    it, and then it fails four tests that check something else — so the symptom
    (a stubbed 404) points nowhere near the cause. Asserting the URLs carry the
    pinned version makes the next bump fail *this* test, by name.
    """
    register = a_register()
    assert f"/{register.tools['uv'].version}/" in _uv_url()
    assert f"/v{register.tools['betterleaks'].version}/" in _betterleaks_url()


# --- the transport ---------------------------------------------------------
#
# On 2026-12-01 github.com answered gitleaks' manifest with HTTP 618 on two
# consecutive runs of an adopter's CI, and a re-run with no change passed. These
# replace `urlopen` rather than `fetch_text`, because the retry and the token
# are what is under test.


class _Answer:
    """A response `urlopen` hands back, enough of one for `fetch_text`."""

    def __init__(self, body: str) -> None:
        self._body = body.encode("utf-8")

    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def _refusal(url: str, status: int) -> Exception:
    import urllib.error
    from email.message import Message

    return urllib.error.HTTPError(url, status, "refused", Message(), None)


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A scripted network: each request takes the next answer, and is recorded.

    An answer is a body or an HTTP status. When the script runs out, the last
    answer repeats — a server that never recovers is a script of one refusal.
    """
    state: dict[str, Any] = {"script": [], "requests": [], "slept": []}

    def urlopen(request: Any, timeout: float) -> _Answer:
        state["requests"].append(request)
        script = state["script"]
        answer = script.pop(0) if len(script) > 1 else script[0]
        if isinstance(answer, int):
            raise _refusal(request.full_url, answer)
        return _Answer(answer)

    monkeypatch.setattr("register_check.remote.urllib.request.urlopen", urlopen)
    monkeypatch.setattr("register_check.remote.time.sleep", state["slept"].append)
    return state


def test_a_refused_manifest_recovers_on_retry(network: dict[str, Any]) -> None:
    """The 2026-12-01 case: two non-standard refusals, then the manifest."""
    from register_check.remote import fetch_text

    network["script"] = [618, 618, "the manifest"]
    assert fetch_text(_betterleaks_url(), environ={}) == "the manifest"
    assert len(network["requests"]) == 3
    assert len(network["slept"]) == 2
    assert network["slept"] == sorted(network["slept"]), "the waits back off"


def test_a_manifest_that_never_answers_stays_unverified(
    network: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """Retrying changes how hard the checker asks, never what no answer means.

    Through the whole runner rather than the assert, so what is checked is the
    verdict a CI step sees: exit 3 and UNCLASSIFIED, not a pass.
    """
    from register_check.cli import main
    from register_check.remote import FETCH_RETRY_DELAYS

    network["script"] = [618]
    code = main(["--repo", str(REPO_ROOT), "run", "--control", "SUP-004"])
    out = capsys.readouterr().out
    assert code == 3, out
    assert "UNCLASSIFIED" in out
    assert "answered 618" in out
    assert f"after {len(FETCH_RETRY_DELAYS) + 1} attempts" in out, "the report names the count"
    assert "SUP-004  PASS" not in out
    assert "SUP-004  FAIL" not in out, "an unanswered question is not a violation"
    assert len(network["slept"]) == len(FETCH_RETRY_DELAYS)


def test_a_missing_manifest_is_not_asked_for_again(network: dict[str, Any]) -> None:
    """A 404 is the release saying so, and asking again will not change it."""
    from register_check.remote import Unreadable, fetch_text

    network["script"] = [404]
    with pytest.raises(Unreadable, match=r"answered 404$"):
        fetch_text(_betterleaks_url(), environ={})
    assert len(network["requests"]) == 1
    assert network["slept"] == []


def test_a_token_is_offered_to_github_and_kept_off_the_redirect(
    network: dict[str, Any],
) -> None:
    """Sent to github.com, and only there.

    Release downloads redirect to a signed URL on another host, and urllib copies
    a request's ordinary headers onto the redirect. An unredirected header stays
    behind.
    """
    from register_check.remote import fetch_text

    network["script"] = ["the manifest"]
    fetch_text(_betterleaks_url(), environ={"GITHUB_TOKEN": "t0ken"})
    (request,) = network["requests"]
    assert request.unredirected_hdrs.get("Authorization") == "Bearer t0ken"
    assert "Authorization" not in request.headers


def test_a_token_is_not_offered_to_any_other_host(network: dict[str, Any]) -> None:
    from register_check.remote import fetch_text

    network["script"] = ["the manifest"]
    fetch_text("https://example.com/sha256.sum", environ={"GITHUB_TOKEN": "t0ken"})
    (request,) = network["requests"]
    assert not request.has_header("Authorization")


def test_a_refused_token_is_dropped_rather_than_costing_the_answer(
    network: dict[str, Any],
) -> None:
    """An expired or narrowly scoped token must not do worse than none."""
    from register_check.remote import fetch_text

    network["script"] = [401, "the manifest"]
    assert fetch_text(_betterleaks_url(), environ={"GITHUB_TOKEN": "exp1red"}) == "the manifest"
    first, second = network["requests"]
    assert first.has_header("Authorization")
    assert not second.has_header("Authorization")
    assert network["slept"] == []


def test_a_control_whose_manifest_recovers_on_retry_verifies(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """ee-skills-pat#57: one 618 per manifest, then the manifest, and SUP-004 passes.

    Keyed by URL rather than scripted in order, because the control reads two
    manifests and each must be refused once before it is served.
    """
    from register_check.cli import main

    register = a_register()
    served: dict[str, str] = {}
    _serve_both(served, register)
    refused: set[str] = set()

    def urlopen(request: Any, timeout: float) -> _Answer:
        url = request.full_url
        if url not in refused:
            refused.add(url)
            raise _refusal(url, 618)
        return _Answer(served[url])

    monkeypatch.setattr("register_check.remote.urllib.request.urlopen", urlopen)
    monkeypatch.setattr("register_check.remote.time.sleep", lambda _: None)
    code = main(["--repo", str(REPO_ROOT), "run", "--control", "SUP-004"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "SUP-004  PASS" in out
    assert refused == set(served), "every manifest was refused once and asked again"


def test_the_token_appears_in_no_report_or_error(
    network: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A token offered on every attempt, and refused on every one, is never echoed.

    The value is a made-up marker, not a credential: what is checked is that the
    string handed in never comes back out, in the exception or in the report.
    """
    from register_check.cli import main
    from register_check.remote import Unreadable, fetch_text

    marker = "not-a-real-token-marker"
    network["script"] = [618]
    with pytest.raises(Unreadable) as raised:
        fetch_text(_betterleaks_url(), environ={"GITHUB_TOKEN": marker})
    assert marker not in str(raised.value)
    assert network["requests"][0].unredirected_hdrs["Authorization"] == f"Bearer {marker}"

    monkeypatch.setenv("GITHUB_TOKEN", marker)
    main(["--repo", str(REPO_ROOT), "run", "--control", "SUP-004"])
    captured = capsys.readouterr()
    assert marker not in captured.out
    assert marker not in captured.err
