"""SEC-001's scan commands, as the checker reads them and as the scanner runs them.

ADR 0071. Two halves:

- **The checker.** A locus must run the register's command word for word, and an
  ignore entry must not hide a secret in a tracked file.
- **The pinned scanner.** ADR 0071 rule 8: every case its trial table marks as
  caught is repeated against the installed release, so a bump that stops
  catching one fails here. Both commands are read from the register and run as
  their locus runs them.

Every secret is random and made at run time. None is committed, and nothing here
contacts a provider: both commands turn that off.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import shlex
import string
import subprocess
import zipfile
from pathlib import Path
from typing import Any

import pytest

from conftest import a_register, fake_github_token, make_repo, requires_tool
from register_check.asserts_command import secrets_gate_wired_at_all_loci
from register_check.asserts_scan import ScanUnanswered, ignored_secrets_are_not_tracked
from register_check.repo import Repo
from register_check.runner import Verdict, run_block

SCANNER = "betterleaks"


def _block(name: str) -> Any:
    control = next(c for c in a_register().controls if c.id == "SEC-001")
    return next(b for b in control.verify if b.assert_name == name)


WIRED_ARGS: dict[str, Any] = dict(_block("secrets_gate_wired_at_all_loci").args)
IGNORE_ARGS: dict[str, Any] = dict(_block("ignored_secrets_are_not_tracked").args)
HOOK: str = WIRED_ARGS["commands"]["pre-commit"]
CI: str = WIRED_ARGS["commands"]["ci"]
IGNORE_FILE: str = IGNORE_ARGS["ignore_file"]

# --- the checker: each locus runs the register's command ----------------------


def _files(
    hook: str = HOOK,
    ci: str = CI,
    hook_keys: str = "        always_run: true\n",
    step_keys: str = "",
    top: str = "",
    job_keys: str = "",
    more: str = "",
) -> dict[str, str]:
    return {
        ".pre-commit-config.yaml": (
            f"{top}repos:\n  - repo: local\n    hooks:\n      - id: scan\n        name: scan\n"
            f"        entry: >-\n          {hook}\n        language: system\n{hook_keys}"
        ),
        ".github/workflows/ci.yml": (
            "on: [push, pull_request]\njobs:\n  scan:\n    runs-on: ubuntu-latest\n"
            f"{job_keys}    steps:\n"
            f"      - name: scan\n{step_keys}        run: >-\n          {ci}\n{more}"
        ),
    }


def _wired(root: Path, **files: str) -> Any:
    repo = make_repo(root, _files(**files))
    return secrets_gate_wired_at_all_loci(repo, a_register(), WIRED_ARGS)


def test_a_hook_that_is_not_run_as_a_command_fails(tmp_path: Path) -> None:
    files = _files()
    config = ".pre-commit-config.yaml"
    files[config] = files[config].replace("language: system", "language: pygrep")
    result = secrets_gate_wired_at_all_loci(make_repo(tmp_path, files), a_register(), WIRED_ARGS)
    assert not result.passed


def test_the_registers_commands_pass(tmp_path: Path) -> None:
    result = _wired(tmp_path)
    assert result.passed, result.message


@pytest.mark.parametrize(
    ("change", "locus"),
    [
        ({"hook": "true"}, "pre-commit locus"),
        ({"hook": HOOK.replace("-o pipefail ", "")}, "pre-commit locus"),
        ({"hook": HOOK.replace("--text ", "")}, "pre-commit locus"),
        ({"hook": HOOK.replace("--redact", "--redact --confidence=high")}, "pre-commit locus"),
        ({"hook": HOOK.removesuffix("'") + " || true'"}, "pre-commit locus"),
        ({"ci": CI.replace(" --git-max-blob-mib=4096", "")}, "ci locus"),
        ({"ci": CI.replace("--validate=false", "-av")}, "ci locus"),
        ({"ci": CI + " --exit-code=0"}, "ci locus"),
        ({"ci": CI + " || true"}, "ci locus"),
        ({"ci": "pre-commit run --all-files"}, "ci locus"),
        ({"hook_keys": ""}, "always_run"),
        ({"hook_keys": "        always_run: true\n        stages: [manual]\n"}, "pre-commit locus"),
        ({"step_keys": "        if: false\n"}, "never runs"),
        ({"step_keys": "        if: ${{ false }}\n"}, "never runs"),
        ({"job_keys": "    if: false\n"}, "never runs"),
        ({"step_keys": "        shell: 'true {0}'\n"}, "another shell"),
        ({"job_keys": "    defaults:\n      run:\n        shell: 'true {0}'\n"}, "another shell"),
        ({"step_keys": "        working-directory: docs\n"}, "another directory"),
        ({"ci": "exit 0\n\n          " + CI}, "ci locus"),
        ({"ci": "cd /tmp\n\n          " + CI}, "ci locus"),
        ({"more": "      - run: betterleaks git -sv .\n"}, "sends secrets"),
        ({"more": "      - run: betterleaks git --validate=true .\n"}, "sends secrets"),
        ({"more": "      - run: betterleaks analyze x\n"}, "sends secrets"),
        ({"more": "      - run: betterleaks git -v|tee x\n"}, "sends secrets"),
        ({"more": "      - run: betterleaks git . >out -v; echo\n"}, "sends secrets"),
        ({"more": "      - run: x=$(betterleaks git -v .)\n"}, "sends secrets"),
        ({"more": "      - run: echo 'BETTERLEAKS_CONFIG_TOML<<E' >> $GITHUB_ENV\n"}, "sets "),
        ({"step_keys": "        continue-on-error: true\n"}, "ci locus"),
    ],
)
def test_any_other_command_fails(tmp_path: Path, change: dict[str, str], locus: str) -> None:
    """A missing option, an added one, and a command that never scans."""
    result = _wired(tmp_path, **change)
    assert not result.passed
    assert locus in result.message


@pytest.mark.parametrize("name", WIRED_ARGS["forbidden_env"])
def test_a_variable_that_changes_the_scan_fails(tmp_path: Path, name: str) -> None:
    result = _wired(tmp_path, step_keys=f"        env:\n          {name}: x\n")
    assert not result.passed
    assert name in result.message


@pytest.mark.parametrize(
    "change",
    [
        {"top": "default_stages: [commit, push]\n"},
        {"top": "exclude: ^legacy/\n"},
        {"step_keys": "        if: ${{ !cancelled() }}\n        shell: bash\n"},
        {"more": "      - name: check BETTERLEAKS_CONFIG is unset\n        run: 'true'\n"},
        {"more": "      - run: sudo install betterleaks /usr/local/bin/betterleaks\n"},
        {"more": "      - run: betterleaks -V\n"},
    ],
)
def test_a_correct_repository_is_not_failed(tmp_path: Path, change: dict[str, str]) -> None:
    result = _wired(tmp_path, **change)
    assert result.passed, result.message


@pytest.mark.parametrize("commands", [None, [], "betterleaks git ."])
def test_commands_that_are_not_a_mapping_fail(tmp_path: Path, commands: object) -> None:
    """Not read as a register with no commands, whose check is only the name."""
    repo = make_repo(tmp_path, _files(hook="betterleaks version", ci="betterleaks version"))
    args = {**WIRED_ARGS, "commands": commands}
    assert not secrets_gate_wired_at_all_loci(repo, a_register(), args).passed


def test_the_version_pin_is_not_a_forbidden_variable(tmp_path: Path) -> None:
    result = _wired(tmp_path, step_keys="        env:\n          BETTERLEAKS_VERSION: 2.0.3\n")
    assert result.passed, result.message


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("[extend]\nuseDefault = true\n", None),
        ("title = 'mine'\n", "does not set extend.useDefault"),
        ("[extend]\nuseDefault = true\ndisabledRules = ['x']\n", "sets extend.disabledRules"),
        ("filter = 'true'\n[extend]\nuseDefault = true\n", "sets filter"),
        ("prefilter = 'true'\n[extend]\nuseDefault = true\n", "sets prefilter"),
        ("Filter = 'true'\n[extend]\nuseDefault = true\n", "sets filter"),
        ("[extend]\nuseDefault = true\ndisabledrules = ['x']\n", "sets extend.disabledRules"),
        (
            "[extend]\nuseDefault = true\n[EXTEND]\nDisabledRules = ['x']\n",
            "sets extend.disabledRules",
        ),
        ("[extend\n", "not valid TOML"),
        (None, "git does not track it"),
    ],
)
def test_a_rule_file_must_keep_the_default_rules(
    tmp_path: Path, text: str | None, problem: str | None
) -> None:
    files = _files(**{k: v for k, v in _CUSTOM.items() if k != "tracked-files"})
    if text is not None:
        files[RULES] = text
    result = _with_rules(tmp_path, files, _CUSTOM)
    assert result.passed is (problem is None), result.message
    assert (problem or "") in result.message


RULES = ".betterleaks.toml"
_TRACKED: str = WIRED_ARGS["commands"]["tracked-files"]
_CUSTOM = {
    "hook": HOOK.removesuffix("'") + f" --config {RULES}'",
    "ci": f"{CI} --config {RULES}",
    "tracked-files": f"{_TRACKED} --config {RULES}",
}


def _with_rules(root: Path, files: dict[str, str], commands: dict[str, str]) -> Any:
    named = {"pre-commit" if k == "hook" else k: v for k, v in commands.items()}
    args = {**WIRED_ARGS, "commands": named}
    return secrets_gate_wired_at_all_loci(make_repo(root, files), a_register(), args)


@pytest.mark.parametrize(
    "change",
    [
        {"hook": HOOK},
        {"hook": f"{HOOK} --config {RULES}"},  # after the closing quote: bash takes it
        {"ci": CI},
        {"tracked-files": _TRACKED},
        {"ci": f"{CI} -c other.toml"},
    ],
)
def test_every_scan_must_be_given_the_same_rule_file(
    tmp_path: Path, change: dict[str, str]
) -> None:
    commands = {**_CUSTOM, **change}
    files = _files(hook=commands["hook"], ci=commands["ci"])
    files[RULES] = "[extend]\nuseDefault = true\n"
    result = _with_rules(tmp_path, files, commands)
    assert not result.passed
    assert "one rule file" in result.message


def test_a_short_flag_names_a_rule_file_too(tmp_path: Path) -> None:
    commands = {k: v.replace("--config ", "-c ") for k, v in _CUSTOM.items()}
    files = _files(hook=commands["hook"], ci=commands["ci"])
    files[RULES] = "title = 'mine'\n"
    result = _with_rules(tmp_path, files, commands)
    assert "does not set extend.useDefault" in result.message


# --- the checker: what an ignore entry hides ----------------------------------


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _ignored(repo: Repo) -> Any:
    return ignored_secrets_are_not_tracked(repo, a_register(), IGNORE_ARGS)


def test_a_missing_ignore_file_fails(tmp_path: Path) -> None:
    result = _ignored(make_repo(tmp_path, {"a.txt": "x\n"}))
    assert not result.passed
    assert "not tracked" in result.message


def test_a_file_with_no_entries_needs_no_scanner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path, {IGNORE_FILE: "# nothing\n\n"})
    assert repo.tracked
    monkeypatch.setenv("PATH", "/nonexistent")
    assert _ignored(repo).passed


@pytest.mark.parametrize("entry", ["hmac-sha256:" + "a" * 64, "abc123:app.py:rule:1", "A" * 64])
def test_an_entry_that_cannot_be_checked_fails(tmp_path: Path, entry: str) -> None:
    result = _ignored(make_repo(tmp_path, {IGNORE_FILE: entry + "\n"}))
    assert not result.passed
    assert f"{IGNORE_FILE}:1" in result.message


def test_an_absent_scanner_is_unclassified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It says nothing about the repository, so it is neither verdict (ADR 0016)."""
    repo = make_repo(tmp_path, {IGNORE_FILE: "a" * 64 + "\n"})
    assert repo.tracked
    monkeypatch.setenv("PATH", "/nonexistent")
    with pytest.raises(ScanUnanswered):
        _ignored(repo)
    block = run_block(_block("ignored_secrets_are_not_tracked"), a_register(), repo)
    assert block.verdict is Verdict.UNCLASSIFIED
    assert "not installed" in block.message


@requires_tool(SCANNER)
def test_an_entry_hiding_a_tracked_secret_fails(tmp_path: Path) -> None:
    secret = fake_github_token()
    repo = make_repo(tmp_path, {IGNORE_FILE: _hash(secret) + "\n", "a.txt": f"T={secret}\n"})
    result = _ignored(repo)
    assert not result.passed
    assert secret not in result.message


@requires_tool(SCANNER)
def test_an_entry_for_a_secret_only_in_history_passes(tmp_path: Path) -> None:
    secret = fake_github_token()
    make_repo(tmp_path, {"a.txt": f"T={secret}\n"})
    repo = make_repo(tmp_path, {IGNORE_FILE: _hash(secret) + "\n", "a.txt": "T=\n"})
    assert _ignored(repo).passed
    assert _ci(tmp_path) == 0, "the entry does what it is for"


@requires_tool(SCANNER)
@pytest.mark.parametrize("how", ["symlink", "utf-16", "deleted", "unreadable", "skipped"])
def test_an_entry_hiding_what_the_working_tree_does_not_show_fails(
    tmp_path: Path, how: str
) -> None:
    """The index is what git tracks. The working tree can lack it or re-encode it."""
    secret = fake_github_token()
    attributes = "a.txt working-tree-encoding=UTF-16\n" if how == "utf-16" else "\n"
    _start(tmp_path, **{".gitattributes": attributes})
    file = tmp_path / "a.txt"
    if how == "symlink":
        file.symlink_to(f"T={secret}")
    else:
        file.write_text(f"T={secret}\n", encoding="utf-16" if how == "utf-16" else "utf-8")
    (tmp_path / IGNORE_FILE).write_text(_hash(secret) + "\n", encoding="utf-8")
    _commit(tmp_path)
    if how == "skipped":
        _git(tmp_path, "update-index", "--skip-worktree", "a.txt")
    if how in ("deleted", "skipped"):
        file.unlink()
    if how == "unreadable":
        file.chmod(0)
    assert not _ignored(Repo(tmp_path)).passed


@requires_tool(SCANNER)
@pytest.mark.parametrize("name", ["a.zip", "a.tar", "a.7z", "a.xz", "a.gz", "plain"])
def test_an_entry_hiding_text_named_as_an_archive_fails(tmp_path: Path, name: str) -> None:
    secret = fake_github_token()
    repo = make_repo(tmp_path, {IGNORE_FILE: _hash(secret) + "\n", name: f"T={secret}\n"})
    assert not _ignored(repo).passed


@requires_tool(SCANNER)
def test_which_locus_reads_a_binary_and_an_archive(tmp_path: Path) -> None:
    """ADR 0071's recorded limit. A release that changes it changes the record."""
    for name in ("nul", "zip"):
        root = _start(tmp_path / name)
        body = f"T={fake_github_token()}\n".encode()
        if name == "nul":
            (root / "a.bin").write_bytes(b"x\0y\n" + body)
        else:
            with zipfile.ZipFile(root / "a.zip", "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("a.txt", body)
        _git(root, "add", "-A")
        hook = _hook(root)
        _commit(root)
        assert (hook, _ci(root)) == ((1, 0) if name == "nul" else (0, 1)), name


@requires_tool(SCANNER)
def test_content_git_cannot_read_is_unclassified(tmp_path: Path) -> None:
    _start(tmp_path, **{"a.txt": "x\n", IGNORE_FILE: "a" * 64 + "\n"})
    blob = _git(tmp_path, "rev-parse", "HEAD:a.txt")
    (tmp_path / ".git/objects" / blob[:2] / blob[2:]).unlink()
    with pytest.raises(ScanUnanswered):
        _ignored(Repo(tmp_path))


@requires_tool(SCANNER)
def test_an_entry_hiding_a_custom_rules_secret_fails(tmp_path: Path) -> None:
    """The relative rule file is found, though the content is scanned elsewhere."""
    secret = "acme-" + _random(24)
    rules = "[extend]\nuseDefault = true\n[[rules]]\nid = 'acme'\nregex = 'acme-[A-Za-z0-9]{24}'\n"
    files = {RULES: rules, IGNORE_FILE: _hash(secret) + "\n", "a.txt": f"{secret}\n"}
    repo = make_repo(tmp_path, files)
    args = {**IGNORE_ARGS, "scan": _CUSTOM["tracked-files"]}
    assert not ignored_secrets_are_not_tracked(repo, a_register(), args).passed


@requires_tool(SCANNER)
def test_a_marked_line_already_in_history_needs_an_entry_too(tmp_path: Path) -> None:
    """What the upgrade guide tells an adopter to do with a false alarm."""
    value = fake_github_token()
    _start(tmp_path, **{"a.txt": f"T={value}\n"})
    (tmp_path / "a.txt").write_text(f"T={value} # betterleaks:allow\n", encoding="utf-8")
    _commit(tmp_path)
    assert _ci(tmp_path) == 1
    (tmp_path / IGNORE_FILE).write_text(_hash(value) + "\n", encoding="utf-8")
    _commit(tmp_path)
    assert _ci(tmp_path) == 0
    assert _ignored(Repo(tmp_path)).passed


@requires_tool(SCANNER)
def test_an_untracked_secret_is_not_scanned(tmp_path: Path) -> None:
    secret = fake_github_token()
    repo = make_repo(tmp_path, {IGNORE_FILE: _hash(secret) + "\n"})
    (tmp_path / "local.env").write_text(f"T={secret}\n", encoding="utf-8")
    assert _ignored(repo).passed


# --- the pinned scanner: ADR 0071's trial table -------------------------------


def _git(root: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.test"]
    return subprocess.run(
        ["git", "-C", str(root), *identity, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _scan(root: Path, command: str) -> int:
    """The command as its locus runs it: split into words, with no shell."""
    return subprocess.run(shlex.split(command), cwd=root, capture_output=True).returncode


def _hook(root: Path) -> int:
    return _scan(root, HOOK)


def _ci(root: Path) -> int:
    return _scan(root, CI)


def _start(root: Path, **files: str) -> Path:
    make_repo(root, {IGNORE_FILE: "# nothing is ignored\n", "README.md": "x\n", **files})
    return root


def _commit(root: Path) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "change")


@requires_tool(SCANNER)
def test_a_clean_repository_passes_both(tmp_path: Path) -> None:
    _start(tmp_path)
    assert (_hook(tmp_path), _ci(tmp_path)) == (0, 0)


@requires_tool(SCANNER)
def test_a_staged_secret_is_blocked_and_its_removal_is_not(tmp_path: Path) -> None:
    _start(tmp_path)
    (tmp_path / "a.txt").write_text(f"T={fake_github_token()}\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    assert _hook(tmp_path) == 1
    _commit(tmp_path)
    (tmp_path / "a.txt").write_text("T=\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    assert _hook(tmp_path) == 0
    assert _ci(tmp_path) == 1, "it is still in history"


@requires_tool(SCANNER)
def test_a_file_marked_no_diff_is_scanned(tmp_path: Path) -> None:
    _start(tmp_path, **{".gitattributes": "*.dat -diff\n"})
    (tmp_path / "a.dat").write_text(f"T={fake_github_token()}\n", encoding="utf-8")
    _git(tmp_path, "add", "a.dat")
    assert _hook(tmp_path) == 1
    _commit(tmp_path)
    assert _ci(tmp_path) == 1


@requires_tool(SCANNER)
def test_a_secret_added_only_by_a_merge_is_found(tmp_path: Path) -> None:
    _start(tmp_path)
    trunk = _git(tmp_path, "branch", "--show-current")
    _git(tmp_path, "switch", "-qc", "side")
    (tmp_path / "side.txt").write_text("side\n", encoding="utf-8")
    _commit(tmp_path)
    _git(tmp_path, "switch", "-q", trunk)
    (tmp_path / "main.txt").write_text("main\n", encoding="utf-8")
    _commit(tmp_path)
    _git(tmp_path, "merge", "-q", "--no-commit", "--no-ff", "side")
    (tmp_path / "a.txt").write_text(f"T={fake_github_token()}\n", encoding="utf-8")
    _commit(tmp_path)
    assert _ci(tmp_path) == 1


@requires_tool(SCANNER)
def test_a_history_git_cannot_read_fails(tmp_path: Path) -> None:
    """gitleaks reported this one as clean."""
    _start(tmp_path)
    (tmp_path / "a.txt").write_text(f"T={fake_github_token()}\n", encoding="utf-8")
    _commit(tmp_path)
    blob = _git(tmp_path, "rev-parse", "HEAD:a.txt")
    (tmp_path / ".git/objects" / blob[:2] / blob[2:]).unlink()
    assert _ci(tmp_path) != 0


@requires_tool(SCANNER)
def test_the_hook_fails_when_git_diff_does(tmp_path: Path) -> None:
    """What `pipefail` is for: the scanner alone sees an empty diff and passes."""
    _start(tmp_path)
    (tmp_path / ".git/index").write_bytes(b"not an index")
    assert _hook(tmp_path) != 0


@requires_tool(SCANNER)
def test_a_file_over_the_default_size_limit_is_scanned(tmp_path: Path) -> None:
    _start(tmp_path)
    line = b"x" * 1023 + b"\n"
    body = line * (65 * 1024) + f"T={fake_github_token()}\n".encode()
    (tmp_path / "big.txt").write_bytes(body)
    _git(tmp_path, "add", "big.txt")
    _git(tmp_path, "commit", "-qm", "big")
    assert _ci(tmp_path) == 1


@requires_tool(SCANNER)
def test_neither_command_runs_a_textconv_helper(tmp_path: Path) -> None:
    _start(tmp_path, **{".gitattributes": "*.conv diff=conv\n"})
    marker = tmp_path / "ran"
    _git(tmp_path, "config", "diff.conv.textconv", f"touch {shlex.quote(str(marker))}; cat")
    (tmp_path / "a.conv").write_text("one\n", encoding="utf-8")
    _git(tmp_path, "add", "a.conv")
    assert _hook(tmp_path) == 0
    _commit(tmp_path)
    assert _ci(tmp_path) == 0
    assert not marker.exists()


def _random(length: int, alphabet: str = string.ascii_letters + string.digits) -> str:
    return "".join(secrets.choice(alphabet) for _ in range(length))


_BASE32 = string.ascii_uppercase + "234567"


def _generic(length: int) -> str:
    """A random value with a digit in it, for the kinds no provider's prefix marks.

    The scanner does not report a generic value that is letters alone: 6 of 8,000
    random 40-character ones on 2.0.3, which failed this test about once in 500
    runs. That gap is the scanner's, and these cases do not measure it.
    """
    at = secrets.randbelow(length)
    value = _random(length)
    return value[:at] + secrets.choice(string.digits) + value[at + 1 :]


def _aws_key_id() -> str:
    """No character repeats, because a repetitive ID falls below the scanner's
    entropy floor: 1 of 4,000 random ones on 2.0.3."""
    return "AKIA" + "".join(secrets.SystemRandom().sample(_BASE32, 16))


def _kinds() -> dict[str, str]:
    return {
        "aws": f"aws_access_key_id = {_aws_key_id()}\n"
        f"aws_secret_access_key = {_random(40)}",
        "github": f"T={fake_github_token()}",
        "github-fine-grained": f"T=github_pat_{_random(22)}_{_random(59)}",
        "gitlab": f"T=glpat-{_random(20)}",
        "slack": f"T=xoxb-{_random(12, string.digits)}-{_random(12, string.digits)}-{_random(24)}",
        "stripe": f"K=sk_live_{_random(24)}",
        "npm": f"//registry.npmjs.org/:_authToken=npm_{_random(36)}",
        "anthropic": f"K=sk-ant-api03-{_random(93)}AA",
        "openai": f"K=sk-proj-{_random(74)}T3BlbkFJ{_random(74)}",
        "gcp": f"k: AIza{_random(35)}",
        "private-key": "-----BEGIN RSA PRIVATE "
        + "KEY-----\n"
        + "\n".join(_random(64) for _ in range(12))
        + "\n-----END RSA PRIVATE "
        + "KEY-----",
        "api-key": f'service_api_key = "{_generic(40)}"',
        "password": f"DB_PASSWORD=Tr{_random(14)}!9",
        "database-url": f"DATABASE_URL=postgres://app:{_random(18)}@db.internal:5432/app",
        "json-pair": f'{{"name": "SERVICE_API_KEY", "value": "{_generic(40)}"}}',
        "base64": "data: " + base64.b64encode(f"token={fake_github_token()}".encode()).decode(),
    }


@requires_tool(SCANNER)
@pytest.mark.parametrize("kind", sorted(_kinds()))
def test_each_kind_of_secret_is_found_when_staged(tmp_path: Path, kind: str) -> None:
    _start(tmp_path)
    (tmp_path / "a.txt").write_text(_kinds()[kind] + "\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    assert _hook(tmp_path) == 1
