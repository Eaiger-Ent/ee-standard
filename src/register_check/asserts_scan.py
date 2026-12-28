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
import shutil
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

_TIMEOUT = 300


class ScanUnanswered(RuntimeError):
    """The scanner is absent or did not finish. The runner reports UNCLASSIFIED."""


def ignored_secrets_are_not_tracked(
    repo: Repo,
    register: Register,
    args: Mapping[str, object],
) -> AssertResult:
    """No ignore entry hides a secret in a file git tracks (ADR 0019, ADR 0071).

    The tracked content is scanned without the ignore file, and an entry whose
    fingerprint the scan reports is hiding some of it. One that matches only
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
    """Every fingerprint in the tracked content, of a finding or of a part of one."""
    if shutil.which(scan[0]) is None:
        raise ScanUnanswered(f"tool not installed: {scan[0]} — cannot verify")
    # The scanner's own variables can point it at another configuration.
    prefix = Path(scan[0]).name.upper().replace("-", "_") + "_"
    environ = {k: v for k, v in os.environ.items() if not k.startswith(prefix)}
    with tempfile.TemporaryDirectory() as work:
        content, report = Path(work) / "tracked", Path(work) / "report.json"
        content.mkdir()
        _write_index(repo.root, content)
        try:
            subprocess.run(
                [*scan, "--output", str(report), str(content)],
                cwd=repo.root,  # where a relative rule file is
                env=environ,
                capture_output=True,
                timeout=_TIMEOUT,
                check=False,
            )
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


#: A submodule's entry in the index: a commit of another repository, not content.
_GITLINK = b"160000"


def _write_index(root: Path, target: Path) -> None:
    """Write each blob in git's index under `target`, byte for byte.

    The working tree is not what git tracks. A tracked file can be missing from
    it or re-encoded in it, and a symlink's content is its target's name. So the
    blobs are written as they are stored, a symlink as a plain file.
    """
    listing = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--stage", "-z"], capture_output=True, check=True
    ).stdout
    with subprocess.Popen(
        ["git", "-C", str(root), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as git:
        assert git.stdin is not None and git.stdout is not None
        for number, record in enumerate(filter(None, listing.split(b"\0"))):
            entry, _, name = record.partition(b"\t")
            mode, sha, _stage = entry.split()
            if mode == _GITLINK:
                continue
            path = os.fsdecode(name)
            git.stdin.write(sha + b"\n")
            git.stdin.flush()
            header = git.stdout.readline().split()
            if len(header) != 3:
                raise ScanUnanswered(f"git cannot read the tracked content of {path}")
            blob = git.stdout.read(int(header[2]))
            git.stdout.read(1)
            # A folder per blob: two sides of a conflict share a name, and so do
            # names that differ only in case on some filesystems.
            file = target / str(number) / path
            file.parent.mkdir(parents=True)
            file.write_bytes(blob)
            # Again under a plain name: a scanner that takes `a.zip` for an
            # archive skips it when it is not one, and still says it finished.
            plain = target / "plain" / str(number)
            plain.parent.mkdir(exist_ok=True)
            plain.write_bytes(blob)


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
