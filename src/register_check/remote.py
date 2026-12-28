"""Reading platform state, and refusing to guess when it cannot be read.

A `kind: remote` block asks GitHub a question no file can answer: not what the
repository *records*, but what the platform *enforces*. Everything specific to
getting that answer lives here, so the asserts beside it read an API response
rather than a transport.

Three refusals are distinguished, because they call for different acts by
different people (ADR 0021):

- **No token at all.** Nobody asked, so nothing is known. The block reports
  SKIPPED (no credentials), which is what the operator sees when remote
  verification was never configured.
- **A token that was rejected, or an answer that does not settle the
  question.** Somebody asked and did not get an answer. That is UNCLASSIFIED —
  a distinct fact, and one an operator has to act on rather than configure.
- **An answer.** PASS or FAIL, and only then.

Both refusals deny the run a `0` exit (ADR 0016), so neither can be mistaken
for a pass. The distinction is for the reader, not for the exit code.

Transport is the standard library against a bearer token, not `gh`: an adopter's
CI runner has `GITHUB_TOKEN` in the environment, and requiring a binary as well
would make Tier-1 verification unanswerable on a machine that could answer it.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from register_check.repo import Repo

GITHUB_API = "https://api.github.com"

#: Where a token is looked for, in order. `GITHUB_TOKEN` is what GitHub Actions
#: injects and what `gh` exports; `GH_TOKEN` is the other spelling `gh` accepts.
#: Reading both means an adopter authenticated either way needs no extra step.
TOKEN_VARIABLES = ("GITHUB_TOKEN", "GH_TOKEN")

#: How long to wait for the API before treating silence as unreadable. A remote
#: block that hangs would stall an audit that has verdicts for everything else.
TIMEOUT_SECONDS = 15

#: The endpoint asked when the question is about the **credential** rather than
#: about the repository. `/rate_limit` answers for any valid token, is exempt
#: from rate limiting itself, and needs no permission on the repository — so a
#: token that cannot see this repository can still be asked when it expires,
#: which is a fact about the token and not about what it may read.
CREDENTIAL_PROBE_PATH = "/rate_limit"

#: When the presented token expires, as GitHub reports it. Absent when the
#: credential does not expire at all — which is a fact about the credential
#: only when the instrument is one that would otherwise say (see
#: `OAUTH_SCOPES_HEADER`).
TOKEN_EXPIRY_HEADER = "github-authentication-token-expiration"

#: Present on responses to a **classic** personal access token, and absent for
#: fine-grained tokens and app installation tokens. The header's presence
#: therefore identifies the instrument (ADR 0022 requirement 4).
OAUTH_SCOPES_HEADER = "x-oauth-scopes"

#: How GitHub Actions announces itself to everything running in a job. Read
#: rather than inferred: SEC-003 is a `locus: [ci]` control, and the credential
#: a developer's shell holds is not the credential CI carries — answering the
#: control from it would report on the wrong token (ADR 0018: a platform's own
#: variable is not a rule a repository could reasonably need to differ).
CI_VARIABLE = "GITHUB_ACTIONS"


def runs_in_github_actions(environ: Mapping[str, str] | None = None) -> bool:
    environ = os.environ if environ is None else environ
    return environ.get(CI_VARIABLE, "").strip().lower() == "true"


class Unreadable(RuntimeError):
    """The platform was asked and did not settle the question.

    Raised for a rejected token, an invisible repository, a network failure, and
    for an answer that is well-formed but says nothing about the control — a
    repository whose `security_and_analysis` is `null` because the caller is not
    an administrator has not told us push protection is off. Reporting FAIL
    there would assert a violation on the strength of not having looked.

    `status` carries the HTTP code where there was one, and is `None` for the
    failures that never reached a status — a timeout, a name that would not
    resolve, a body that was not JSON. One caller reads it: a recorded platform
    limit covers a `403` and nothing else
    ([ADR 0047](../../docs/adr/0047-a-plan-limit-is-recorded-not-tolerated.md)
    revision 2). Everything else treats an `Unreadable` as the single fact that
    the question was not settled.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class NoCredentials:
    """No token was offered, so no remote question was asked."""

    message: str


@dataclass(frozen=True)
class Unresolvable:
    """A token was offered, and there is no repository to ask it about.

    Distinct from `NoCredentials` because the remedy differs: this one needs a
    repository named, not a token supplied. It is UNCLASSIFIED rather than a
    skip, for the same reason `Unreadable` is — somebody asked.
    """

    message: str


@dataclass(frozen=True)
class GitHub:
    """One repository's platform state, as the API will answer for it."""

    slug: str
    token: str
    api: str = GITHUB_API

    def get(self, path: str) -> Any:
        """A GET against the API, or `Unreadable` if it does not answer.

        Every failure mode collapses here rather than at the call sites: an
        assert's job is to decide a control, and it can only do that once there
        is something to decide from.
        """
        return self._fetch(path)[0]

    def headers(self, path: str) -> Mapping[str, str]:
        """The response headers of a GET, keyed in lower case.

        A few of GitHub's answers are about the **credential** rather than about
        the repository, and they arrive in headers rather than in the body:
        when the token expires, and whether it is a classic personal access
        token. The body is discarded here for the same reason `get` discards
        the headers — a caller should read one thing.

        HTTP header names are case-insensitive and GitHub has shipped more than
        one casing of the expiry header, so they are lower-cased on the way in
        rather than matched as sent.
        """
        return self._fetch(path)[1]

    def _fetch(self, path: str) -> tuple[Any, Mapping[str, str]]:
        request = urllib.request.Request(
            f"{self.api}{path}",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "register-check",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read().decode("utf-8")
                received = {str(k).lower(): str(v) for k, v in response.headers.items()}
        except urllib.error.HTTPError as exc:
            raise Unreadable(
                _http_explanation(
                    exc.code,
                    path,
                    self.slug,
                    _api_message(exc),
                    _accepted_permissions(exc),
                ),
                status=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise Unreadable(f"could not reach {self.api}{path}: {exc.reason}") from exc
        except TimeoutError as exc:
            raise Unreadable(
                f"{self.api}{path} did not answer within {TIMEOUT_SECONDS}s"
            ) from exc
        try:
            return json.loads(body), received
        except ValueError as exc:
            raise Unreadable(f"{path} returned a body that is not JSON: {exc}") from exc


#: How many times a release manifest is asked for, and how long to wait between
#: asks. On 2026-12-01 github.com answered gitleaks' manifest with a non-standard
#: `618` on two consecutive CI runs of an adopter, and a re-run with no change
#: passed. One unanswered request is not evidence about the repository, and
#: neither is a second; four over fourteen seconds is the point where an outage
#: is more likely than a blip, and the block reports UNCLASSIFIED as it always
#: did. Never a pass: retrying changes how hard the checker asks, not what an
#: unanswered question means.
FETCH_RETRY_DELAYS = (2.0, 4.0, 8.0)

#: Answers worth asking again. A `404` is the release saying the file is not
#: there, which asking again will not change; a `403`, a `429` or anything at or
#: above `500` is the server declining to answer just now, and so is a status no
#: standard defines — the `618` that prompted the retry is one.
_RETRYABLE_STATUS = frozenset({403, 429})

#: The one host a token is offered to. Release downloads redirect to a signed
#: URL on another host (`release-assets.githubusercontent.com`), and urllib
#: copies a request's headers onto the redirect, so the token is attached with
#: `add_unredirected_header`, which stays behind.
_TOKEN_HOST = "github.com"

#: Answers that may be about the **token** rather than the file: expired,
#: revoked, or a fine-grained token scoped away from the project's repository.
#: Any of them drops the token and asks anonymously, so offering one can never
#: make the answer worse than not offering it.
_TOKEN_REFUSED_STATUS = frozenset({401, 403, 404})


def fetch_text(
    url: str,
    environ: Mapping[str, str] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> str:
    """A public URL's body, or `Unreadable` if it does not answer.

    What this reads is public: a project's release checksum manifest (ADR
    0041), and the block that reads it answers without a credential, so it is
    never SKIPPED for want of one. **A token is offered when there is one**, to
    github.com only, because an anonymous request shares the runner's address
    with every other job on it and is the first to be refused. The answer does
    not depend on it: the same manifest comes back either way, and a token the
    host refuses is dropped and the question asked anonymously.

    A request that does not answer is asked again, `FETCH_RETRY_DELAYS` apart.
    Failure after the last is `Unreadable` rather than an empty string for the
    reason every other reader here uses it: not reaching the network teaches
    nothing about the repository, and a verdict from it would be invented.
    """
    environ = os.environ if environ is None else environ
    sleep = time.sleep if sleep is None else sleep
    token = _offered_token(url, environ)
    failure, attempts = "", 0
    for delay in (*FETCH_RETRY_DELAYS, None):
        attempts += 1
        request = urllib.request.Request(url, headers={"User-Agent": "register-check"})
        if token:
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body: str = response.read().decode("utf-8")
            return body
        except urllib.error.HTTPError as exc:
            failure = f"{url} answered {exc.code}"
            if token and exc.code in _TOKEN_REFUSED_STATUS:
                token = ""  # ask as anyone would, at once: no outage to wait out
                continue
            if exc.code not in _RETRYABLE_STATUS and exc.code < 500:
                break
        except urllib.error.URLError as exc:
            failure = f"could not reach {url}: {exc.reason}"
        except TimeoutError:
            failure = f"{url} did not answer within {TIMEOUT_SECONDS}s"
        if delay is not None:
            sleep(delay)
    tries = f" (after {attempts} attempts)" if attempts > 1 else ""
    raise Unreadable(f"{failure}{tries}")


def _offered_token(url: str, environ: Mapping[str, str]) -> str:
    """The ambient token, if `url` is on github.com over https; otherwise empty."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != _TOKEN_HOST:
        return ""
    for name in TOKEN_VARIABLES:
        value = environ.get(name, "").strip()
        if value:
            return value
    return ""


#: Enough of an error body to carry GitHub's sentence, and not enough for a
#: server having a bad day to fill a report with.
_MESSAGE_LIMIT = 400


def _api_message(exc: urllib.error.HTTPError) -> str:
    """GitHub's own `message` for a failed request, or an empty string.

    Read because **the checker cannot tell a plan limit from a scope problem
    and GitHub can**. Both answer `403` on the rulesets endpoints: a repository
    whose token lacks administration access, and a private repository on a plan
    that does not sell rulesets at all. Only the body distinguishes them, and it
    says so in as many words — *"Upgrade to GitHub Pro or make this repository
    public to enable this feature."*

    This is quoted rather than matched. A substring test would be the checker
    deciding which cause it was, and
    [ADR 0047](../../docs/adr/0047-a-plan-limit-is-recorded-not-tolerated.md) is
    explicit that a `403` saying *upgrade* is **evidence** an operator records,
    not a verdict the checker reaches on its own. Reading the body off a failure
    never raises: an error path that can fail is one that hides the error it
    came to report.
    """
    try:
        body = exc.read().decode("utf-8", errors="replace")
        message = json.loads(body).get("message", "")
    except Exception:
        # See the docstring: an error path that can fail hides the error it
        # came to report, so every way a body can disappoint returns "".
        return ""
    if not isinstance(message, str):
        return ""
    return " ".join(message.split())[:_MESSAGE_LIMIT]


def _accepted_permissions(exc: urllib.error.HTTPError) -> str:
    """The permission GitHub says the endpoint accepts, if it said.

    `x-accepted-github-permissions` is the header `08-adopting.md` § 1 derives
    the whole permissions table from, and on a refusal it settles the question
    the body only implies. The effective-rules endpoint answers
    `metadata=read` — a permission **every** token has, including the one being
    refused — so a `403` carrying it cannot be a scope problem, and saying so
    needs no guess about the plan.

    Absent on many responses, and never required: an empty string simply drops
    the sentence that would have quoted it.
    """
    try:
        value = exc.headers.get("x-accepted-github-permissions", "")
    except Exception:
        return ""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:_MESSAGE_LIMIT]


def _http_explanation(
    code: int, path: str, slug: str, message: str = "", accepts: str = ""
) -> str:
    """What an operator has to do about this status, not merely what it was.

    401 and 403 are UNCLASSIFIED rather than SKIPPED (no credentials) on
    purpose. A token that was presented and rejected is a different fact from no
    token: the first needs the token fixed, the second needs one supplied, and
    collapsing them tells the operator to do the wrong thing.

    A `403` has **two** causes — a token without the scope, and a plan that does
    not sell the feature — and this quotes GitHub rather than choosing. Asserting
    the scope was the whole answer sent a real adopter after a token that was
    already correct, on a private repository whose plan does not sell rulesets at
    all; the header naming the permission the endpoint *does* accept was on that
    same response, unread.
    """
    quoted = f' — GitHub says: "{message}"' if message else ""
    #: With the header, the operator can settle it themselves and needs no
    #: speculation from here: they know what their token holds and the endpoint
    #: has just said what it wanted. Without it, both causes have to be named.
    cause = (
        f" The endpoint accepts {accepts}. If your token holds that, the plan is "
        "refusing rather than the scope"
        if accepts
        else " Either the token lacks the permission, or the plan does not offer the "
        "feature — a private repository has neither rulesets nor push protection below "
        "a paid tier"
    )
    if code == 401:
        return (
            f"the token was rejected for {path} (401) — it is invalid or expired; "
            "this is a token to fix rather than one to supply"
        )
    if code == 403:
        return (
            f"{path} answered 403 for {slug}{quoted}.{cause}; a plan limit is recorded "
            "in deployment-decisions.yaml (ADR 0047), never fixed with a bigger token"
        )
    if code == 404:
        return (
            f"{path} is not visible to this token (404) — either {slug} does not exist "
            "or the token cannot see it, and neither says anything about the control"
        )
    return f"{path} returned HTTP {code}"


def resolve(
    repo: Repo,
    override: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> GitHub | NoCredentials | Unresolvable:
    """The GitHub repository a remote block asks about, and the token to ask with.

    Identity comes from the origin remote, because git already holds it and a
    second copy in configuration would drift the day a repository moves
    (ADR 0018). `--github-repo` overrides it for the cases inference cannot
    serve: a fork, a mirror, and a checkout being audited on behalf of another
    repository.
    """
    environ = os.environ if environ is None else environ
    slug = override or repo.github_slug()
    token = next((environ[name] for name in TOKEN_VARIABLES if environ.get(name)), None)
    no_target = (
        "cannot tell which GitHub repository to ask about — the origin remote is "
        "absent or is not a GitHub URL; name one with --github-repo owner/name"
    )
    if token is None:
        # Both reasons when both hold. The token alone sends the reader after a
        # credential that would change nothing.
        return NoCredentials(
            "no GitHub token in the environment (looked for "
            + ", ".join(TOKEN_VARIABLES)
            + ") — platform state was not read, and nothing here claims it was"
            + (f". A token alone would not help: {no_target}" if slug is None else "")
        )
    if slug is None:
        # A token with nothing to ask about. Not "no credentials": credentials
        # were offered, and the question could not be formed.
        return Unresolvable(no_target)
    if not valid_slug(slug):
        return Unresolvable(
            f"{slug!r} is not a GitHub owner/name — a malformed target would send this "
            "repository's question to some other URL"
        )
    return GitHub(slug=slug, token=token)


SLUG = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


def valid_slug(value: str) -> bool:
    return bool(SLUG.match(value))
