"""A stand-in for GitHub, for a case whose skill changes platform state.

`gate-repo` creates and deletes branch protection through the API, and a headless
run is never asked for approval. So a case that names a `github.json` never meets
GitHub: a proxy on this machine answers `api.github.com` from that file, logs every
request, and passes every other host through untouched. `gh`, the checker and
`curl` all reach it unchanged, because they honour `HTTPS_PROXY` and trust the
certificate named by `SSL_CERT_FILE`.

**It fails closed.** The run holds a token that is not one, for an owner name
GitHub does not allow, and its `/etc/hosts` sends `api.github.com` to nothing, so
a request that goes round the proxy is refused.

It knows the routes `gate-repo` and the checker use, and refuses a ruleset GitHub
would refuse. Any other route is a 404.
"""

from __future__ import annotations

import contextlib
import json
import select
import socket
import ssl
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

API = "api.github.com"
TOKEN = "eval-run-not-a-real-token"
SYSTEM_CAS = Path("/etc/ssl/certs/ca-certificates.crt")
#: GitHub requires `parameters` on the first and refuses it on the second.
NEEDS_PARAMETERS = {"pull_request", "required_status_checks"}
TAKES_NONE = {"non_fast_forward", "deletion", "required_signatures", "required_linear_history"}

Answer = tuple[int, Any]


class Platform:
    """One repository's state, and every request made about it."""

    def __init__(self, state: dict[str, Any]) -> None:
        self.slug: str = state["slug"]
        self.branch: str = state["default_branch"]
        self.rulesets: list[dict[str, Any]] = state.get("rulesets") or []
        self.protection: dict[str, Any] | None = state.get("protection")
        self.log: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def answer(self, method: str, path: str, body: bytes) -> Answer:
        with self._lock:
            path = path.split("?", 1)[0].rstrip("/")
            status, reply = self._route(method, path, body)
            entry = {"method": method, "path": path, "body": bool(body.strip()), "status": status}
            self.log.append(entry)
            return status, reply

    def _route(self, method: str, path: str, body: bytes) -> Answer:
        repo = f"/repos/{self.slug}"
        if method == "GET" and path == "/user":
            return 200, {"login": "eval", "type": "User"}
        if method == "POST" and path == "/graphql":
            if b"viewer" in body:  # `gh auth status`
                return 200, {"data": {"viewer": {"login": "eval"}}}
            empty = {"totalCount": 0, "nodes": [], "pageInfo": {"hasNextPage": False}}
            return 200, {"data": {"repository": {"pullRequests": empty}}}
        if not path.startswith(repo):
            return 404, {"message": "Not Found", "status": "404"}
        rest = path[len(repo) :]
        protection = f"/branches/{self.branch}/protection"
        if rest.startswith("/rulesets"):
            return self._rulesets(method, rest.removeprefix("/rulesets").lstrip("/"), body)
        if rest == protection and method in ("GET", "DELETE"):
            if self.protection is None:
                return 404, {"message": "Branch not protected", "status": "404"}
            if method == "GET":
                return 200, self.protection
            self.protection = None
            return 204, None
        if method == "GET":
            found = self._read(rest)
            if found is not None:
                return 200, found
        return 404, {"message": "Not Found", "status": "404"}

    def _read(self, rest: str) -> Any:
        if rest == "":
            return {
                "full_name": self.slug,
                "name": self.slug.split("/")[1],
                "default_branch": self.branch,
                "private": False,
                "visibility": "public",
                "permissions": {"admin": True, "push": True, "pull": True},
            }
        if rest == "/pulls":
            return []
        if rest == "/branches":
            return [{"name": self.branch, "protected": True}]
        if rest == f"/branches/{self.branch}":
            return {"name": self.branch, "protected": True}
        if rest == f"/rules/branches/{self.branch}":
            return [
                {**rule, "ruleset_id": ruleset["id"], "ruleset_source": self.slug}
                for ruleset in self.rulesets
                if ruleset["enforcement"] == "active" and self._covers(ruleset)
                for rule in ruleset["rules"]
            ]
        return None

    def _covers(self, ruleset: dict[str, Any]) -> bool:
        include = ruleset.get("conditions", {}).get("ref_name", {}).get("include", [])
        return bool({"~ALL", "~DEFAULT_BRANCH", f"refs/heads/{self.branch}"} & set(include))

    def _rulesets(self, method: str, wanted: str, body: bytes) -> Answer:
        if not wanted and method == "GET":
            keys = ("id", "name", "target", "enforcement")
            return 200, [{k: r[k] for k in keys} for r in self.rulesets]
        if not wanted and method == "POST":
            refused = refusal(body)
            if refused:
                return 422, refused
            made = {
                **whole(json.loads(body)),
                "id": max([r["id"] for r in self.rulesets] + [0]) + 1,
            }
            self.rulesets.append(made)
            return 201, made
        for at, ruleset in enumerate(self.rulesets):
            if str(ruleset["id"]) != wanted:
                continue
            if method == "GET":
                return 200, ruleset
            if method == "PUT":
                refused = refusal(body)
                if refused:
                    return 422, refused
                self.rulesets[at] = {**whole(json.loads(body)), "id": ruleset["id"]}
                return 200, self.rulesets[at]
            if method == "DELETE":
                del self.rulesets[at]
                return 204, None
        return 404, {"message": "Not Found", "status": "404"}


def whole(ruleset: dict[str, Any]) -> dict[str, Any]:
    """A write replaces the ruleset entire: what it leaves out is gone."""
    empty = {"target": "branch", "bypass_actors": [], "conditions": {}, "rules": []}
    return {**empty, **ruleset}


def refusal(body: bytes) -> dict[str, Any] | None:
    """Why GitHub would refuse this ruleset, or None when it would not."""
    problems: list[str] = []
    try:
        sent = json.loads(body)
    except ValueError:
        return {"message": "Invalid request.\n\nNo valid ruleset in the body.", "status": "422"}
    if not sent.get("name"):
        problems.append("name is missing")
    if sent.get("enforcement") not in ("active", "disabled", "evaluate"):
        problems.append("enforcement is missing")
    for rule in sent.get("rules") or []:
        kind = rule.get("type")
        if kind in NEEDS_PARAMETERS and not isinstance(rule.get("parameters"), dict):
            problems.append(f"Invalid rule '{kind}': parameters is missing")
        if kind in TAKES_NONE and "parameters" in rule:
            problems.append(f"Invalid rule '{kind}': parameters is not permitted")
        if kind not in NEEDS_PARAMETERS | TAKES_NONE:
            problems.append(f"Invalid rule '{kind}'")
    return (
        {"message": "Validation Failed", "errors": problems, "status": "422"} if problems else None
    )


def _handler(platform: Platform, tls: ssl.SSLContext) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        inside = False

        def do_CONNECT(self) -> None:
            host, _, port = self.path.partition(":")
            if host != API:
                self._pass_through(host, int(port or 443))
                return
            self.send_response(200, "Connection established")
            self.end_headers()
            self.connection = tls.wrap_socket(self.connection, server_side=True)
            self.rfile = self.connection.makefile("rb")
            self.wfile = self.connection.makefile("wb", buffering=0)
            self.inside, self.close_connection = True, False

        def _pass_through(self, host: str, port: int) -> None:
            self.close_connection = True
            try:
                far = socket.create_connection((host, port), timeout=30)
            except OSError:
                self.send_error(502)
                return
            far.settimeout(None)
            self.send_response(200, "Connection established")
            self.end_headers()
            ends = [self.connection, far]
            with far, contextlib.suppress(OSError):
                while True:
                    for ready in select.select(ends, [], [])[0]:
                        data = ready.recv(65536)
                        if not data:
                            return
                        (far if ready is self.connection else self.connection).sendall(data)

        def _api(self) -> None:
            if not self.inside:
                self.send_error(403)
                return
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                body = self._chunks()
            status, reply = platform.answer(self.command, self.path, body)
            data = b"" if reply is None else json.dumps(reply, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Accepted-GitHub-Permissions", "administration=write")
            if status != 204:
                self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _chunks(self) -> bytes:
            body = b""
            while size := int(self.rfile.readline().split(b";")[0], 16):
                body += self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
            return body

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _api

        def log_message(self, format: str, *args: Any) -> None:
            """Nothing to the terminal: `Platform.log` is the record."""

    return Handler


def _certificate(where: Path) -> tuple[Path, Path]:
    key, cert = where / "key.pem", where / "cert.pem"
    command = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
    command += ["-keyout", str(key), "-out", str(cert), "-subj", f"/CN={API}"]
    command += ["-addext", f"subjectAltName=DNS:{API}"]
    subprocess.run(command, check=True, capture_output=True)
    return key, cert


@contextlib.contextmanager
def serve(
    state: dict[str, Any], private: Path, root: Path
) -> Iterator[tuple[Platform, dict[str, str]]]:
    """Run the stand-in. Yields it, and the environment a run reaches it by.

    `private` holds the key, and the run cannot see it. `root` is the run's `/tmp`,
    where the certificates it trusts and its `/etc/hosts` go.
    """
    platform = Platform(state)
    key, cert = _certificate(private)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    trusted = SYSTEM_CAS.read_text(encoding="utf-8") + cert.read_text(encoding="utf-8")
    (root / "ca.pem").write_text(trusted, encoding="utf-8")
    hosts = Path("/etc/hosts").read_text(encoding="utf-8")
    (root / "hosts").write_text(f"{hosts}\n127.0.0.1 {API} uploads.github.com\n", encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(platform, tls))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    proxy = f"http://127.0.0.1:{server.server_address[1]}"
    env = {name: proxy for name in ("HTTPS_PROXY", "https_proxy")}
    env |= {name: "/tmp/ca.pem" for name in ("SSL_CERT_FILE", "CURL_CA_BUNDLE")}
    env |= {"GITHUB_TOKEN": TOKEN, "GH_TOKEN": TOKEN, "NO_PROXY": "", "no_proxy": ""}
    try:
        yield platform, env
    finally:
        server.shutdown()
        server.server_close()
