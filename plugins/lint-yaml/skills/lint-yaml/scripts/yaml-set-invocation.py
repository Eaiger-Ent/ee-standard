#!/usr/bin/env -S uv run --script
# /// script
# dependencies = []
# ///
"""Write the lint command a deployed YAML hook runs, and confirm that it landed.

Usage: <this script> <deployed-hook>        with the command on stdin

The hook holds the command as one `LINT_INVOCATION = "..."` line. Typing it in by hand breaks
the hook when the command holds a double quote or a backslash, as `python3 -c "..."` does: the
line is then a syntax error, and every Write or Edit reports it (#1577). This writes the
command as a string literal, so what the hook reads back is what stdin held.

The command comes on stdin, not as an argument, so that no shell quoting applies to it.

Run it with `uv run --script`. A bare `python3` is whatever the machine has: Debian's minimal
3.13 in the base devcontainer image has no `shlex`, so the import failed there and the hook
kept its unpinned command.

Prints OK when the line holds the command, whether or not it had to change.
Exit: 0 written, or already right
      2 no hook file, no single LINT_INVOCATION line, or a command that is not one line of
        valid shell words; the hook is left as it was
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

LINE = re.compile(r'^LINT_INVOCATION = ".*"$', re.M)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {Path(argv[0]).name} <deployed-hook>  (command on stdin)", file=sys.stderr)
        return 2
    hook = Path(argv[1])
    command = sys.stdin.read().strip()
    try:
        text = hook.read_text(encoding="utf-8")
        # The hook splits the command this way, so one it cannot split would fail on every edit.
        if "\n" in command or not shlex.split(command):
            raise ValueError("the command must be one non-empty line")
        if len(LINE.findall(text)) != 1:
            raise ValueError(f"{hook} does not have exactly one LINT_INVOCATION line")
        # A JSON string is also a Python string literal once non-ASCII is left as it is. The
        # replacement is a function so that a backslash in the command is not read as a group.
        line = f"LINT_INVOCATION = {json.dumps(command, ensure_ascii=False)}"
        updated = LINE.sub(lambda _: line, text)
        compile(updated, str(hook), "exec")
        if updated != text:
            hook.write_text(updated, encoding="utf-8")
    except (OSError, ValueError, SyntaxError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
