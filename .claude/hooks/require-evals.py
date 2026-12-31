#!/usr/bin/env -S uv run python
"""PreToolUse hook: no `control-register` submission without an eval record.

ADR 0067 rule 9. A submission happens in another repository, so nothing in this
one's CI can stop it. What this repository can see is the command that makes it,
`submit-branch.sh`, and this reads that command before it runs. It asks
`scripts/run_evals.py` whether the plugin's files, as they stand here, have a
recorded run or an approved waiver.

It blocks on a missing record and never on a failed run. `--check` and
`--verify` submit nothing, and a skill of another plugin has no eval here, so
those pass. A skill name it cannot read, such as `"$NAME"`, is treated as one of
ours: the cost of being wrong is a question, and the other way it is a miss.

Exit 0 lets the command run, 2 blocks it and shows Claude the reason.
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_evals  # noqa: E402

#: The script being run, not merely named: at the start of a command, or after a
#: shell, a wrapper or an assignment. `cat submit-branch.sh` is a reading.
SUBMIT = re.compile(
    r"(?:^|[;&|({`]|\b(?:ba|z|da)?sh\s|\b(?:ee-skills-submit|exec|env|time|then|do|else)\s|\w=\S*\s)"
    r"\s*(?:-\w+\s+)*[\"']?[^\s\"';&|]*submit-branch\.sh[\"']?(?=\s|$)",
    re.MULTILINE,
)
ENDS = ";&|()\n"


def arguments(rest: str) -> list[str]:
    """The script's own arguments: up to the first unquoted end of a command."""
    lexer = shlex.shlex(rest, posix=True, punctuation_chars=ENDS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    words: list[str] = []
    try:
        for word in lexer:
            if word and not word.strip(ENDS):
                break
            words.append(word)
    except ValueError:  # an unclosed quote: judge by what was read before it
        pass
    return words


def submits_ours(command: str) -> bool:
    command = command.replace("\\\n", " ")
    for match in SUBMIT.finditer(command):
        words = arguments(command[match.end() :])
        if "--check" in words or "--verify" in words:
            continue
        name = next((w for w in words if not w.startswith("-")), "$")
        if "$" in name or "`" in name or (ROOT / run_evals.PLUGIN / "skills" / name).is_dir():
            return True
    return False


def main() -> int:
    command = str(json.load(sys.stdin).get("tool_input", {}).get("command", ""))
    if not submits_ours(command):
        return 0
    tested = run_evals.digest()
    if run_evals.record_for(tested):
        return 0
    print(
        f"Blocked: no eval run is recorded for control-register as it stands ({tested}), and\n"
        "ADR 0067 asks for one before every submission. Do one of these, then submit:\n"
        "  uv run python scripts/run_evals.py      (about $3.50; needs `claude auth login`)\n"
        '  uv run python scripts/run_evals.py --waive "<reason>" --approved-by <login>\n'
        "A waiver is the user's decision: ask them, and record it only if they agree.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
