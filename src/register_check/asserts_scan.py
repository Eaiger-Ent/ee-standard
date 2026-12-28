"""The one file assert that runs a scanner to answer.

Every other assert reads files. This one cannot: an ignore entry that is a hash
of a secret names no path, so the only way to learn what it hides is to scan for
it (ADR 0071, rule 5).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import tempfile
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from register_check.asserts_file import AssertFn, AssertResult, _fail, _ok
from register_check.repo import Repo

if TYPE_CHECKING:
    from register_check.register import Register

#: A SHA-256, the whole of an entry this can check. A keyed entry
#: (`hmac-sha256:…`) needs a key nobody commits, so nothing here could say what
#: it hides, and it fails.
_HASH_ENTRY = re.compile(r"[0-9a-f]{64}")

#: Files per scan, so a large repository does not exceed the system's limit on
#: the length of a command line.
_BATCH = 500

_TIMEOUT = 300


class ScanUnanswered(RuntimeError):
    """The scanner is absent or did not finish. The runner reports UNCLASSIFIED."""


def ignored_secrets_are_not_tracked(
    repo: Repo,
    register: Register,
    args: Mapping[str, object],
) -> AssertResult:
    """No ignore entry hides a secret in a file git tracks (ADR 0019, ADR 0071).

    The tracked files are scanned without the ignore file, and an entry whose
    fingerprint the scan reports is hiding tracked content. One that matches only
    history passes. Untracked files are never scanned: they include the
    credentials `secret_files_are_gitignored` keeps out of git.
    """
    ignore_file, scan, tool = (str(args.get(k) or "") for k in ("ignore_file", "scan", "tool"))
    if not (ignore_file and scan and tool):
        return _fail("assert requires 'tool', 'ignore_file' and 'scan' arguments")
    if ignore_file not in repo.tracked:
        return _fail(
            f"{ignore_file} is not tracked by git — the scan commands name it, and {tool} "
            "refuses to run when it is missing"
        )
    entries: dict[str, int] = {}
    problems: list[str] = []
    for number, raw in enumerate(repo.read(ignore_file).splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if _HASH_ENTRY.fullmatch(line):
            entries[line] = number
        else:
            problems.append(f"{ignore_file}:{number} is not a SHA-256, so it cannot be checked")
    if problems:
        return _fail("; ".join(problems))
    if not entries:
        return _ok(f"{ignore_file} ignores nothing")

    found = set(_fingerprints(repo, shlex.split(scan)))
    hiding = [f"{ignore_file}:{number}" for entry, number in entries.items() if entry in found]
    if hiding:
        return _fail(f"{', '.join(hiding)} hides a secret in a file git tracks (ADR 0019)")
    return _ok(f"{len(entries)} entry/entries in {ignore_file} hide nothing git tracks")


def _fingerprints(repo: Repo, scan: list[str]) -> Iterator[str]:
    """Every fingerprint in the tracked files, of a finding or of a part of one."""
    paths = [
        f"./{path}"
        for path in sorted(repo.tracked)
        if (repo.root / path).is_file() and not (repo.root / path).is_symlink()
    ]
    # The scanner's own variables can point it at another configuration.
    prefix = Path(scan[0]).name.upper().replace("-", "_") + "_"
    environ = {k: v for k, v in os.environ.items() if not k.startswith(prefix)}
    with tempfile.TemporaryDirectory() as work:
        for start in range(0, len(paths), _BATCH):
            report = Path(work) / f"{start}.json"
            try:
                subprocess.run(
                    [*scan, "--output", str(report), *paths[start : start + _BATCH]],
                    cwd=repo.root,
                    env=environ,
                    capture_output=True,
                    timeout=_TIMEOUT,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise ScanUnanswered(f"tool not installed: {scan[0]} — cannot verify") from exc
            except subprocess.TimeoutExpired as exc:
                raise ScanUnanswered(f"{scan[0]} did not finish in {_TIMEOUT}s") from exc
            try:
                document = json.loads(report.read_text(encoding="utf-8"))
                complete = document["scan"]["state"] == "complete"
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise ScanUnanswered(f"{scan[0]} wrote no readable report") from exc
            if not complete:
                raise ScanUnanswered(f"{scan[0]} did not finish its scan")
            yield from _values(document["findings"], "fingerprint")


def _values(node: object, key: str) -> Iterator[str]:
    if isinstance(node, Mapping):
        for name, value in node.items():
            if name == key and isinstance(value, str):
                yield value
            else:
                yield from _values(value, key)
    elif isinstance(node, list):
        for item in node:
            yield from _values(item, key)


SCAN_ASSERTS: dict[str, AssertFn] = {
    "ignored_secrets_are_not_tracked": ignored_secrets_are_not_tracked,
}
