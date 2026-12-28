#!/usr/bin/env -S uv run --script
# /// script
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Print the provenance stamp a lint skill writes, or nothing when there is no register.

Usage: <this script> <skill-name> <plugin-json> [<register>]

A repository that adopts the Equal Experts control register has a `controls.yaml` naming
which skill deploys each control (`deployed_by:`). `register-check deployments` reads an
`ee-control:` comment in each deployed file to tell whether that deployment is current.
A file with no stamp reads `UNRECORDED` forever, so a skill fix never reaches the
repository as a run it is owed.

Prints one line per control whose `deployed_by` is <skill-name>, in the form
register-check parses:

    ee-control: YML-001  ee-skill: lint-yaml@0.1.23  register: v0.34.0  register-contract: 40

Prints nothing, and exits 0, when <register> (default `controls.yaml`) is absent or names
no control deployed by this skill: a repository without a register gets no stamp. Every
field is read, never typed, because a stamp naming a contract the register has not
reached fails the repository's own check.

Exit 2 is a usage error, an unreadable register, or a register control deployed by this
skill when <plugin-json> has no version: a stamp without the skill's version cannot be
parsed, and writing one would record a deployment nobody can compare.

Shipped byte-identical by more than one skill, so it names no skill; the name is an
argument.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml


def stamps(skill: str, plugin_json: Path, register: Path) -> list[str]:
    if not register.is_file():
        return []
    data = yaml.safe_load(register.read_text()) or {}
    controls = [
        c["id"]
        for c in data.get("controls") or []
        if isinstance(c, dict) and c.get("deployed_by") == skill and c.get("id")
    ]
    if not controls:
        return []
    version = None
    if plugin_json.is_file():
        version = json.loads(plugin_json.read_text()).get("version")
    if not version:
        raise ValueError(f"no version in {plugin_json}")
    register_version = data.get("version")
    contract = (data.get("meta") or {}).get("register_contract")
    if register_version is None or contract is None:
        raise ValueError(f"{register} has no top-level version or meta.register_contract")
    return [
        f"ee-control: {control}  ee-skill: {skill}@{version}  "
        f"register: v{register_version}  register-contract: {contract}"
        for control in controls
    ]


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(
            f"usage: {Path(argv[0]).name} <skill-name> <plugin-json> [<register>]",
            file=sys.stderr,
        )
        return 2
    register = Path(argv[3]) if len(argv) == 4 else Path("controls.yaml")
    try:
        lines = stamps(argv[1], Path(argv[2]), register)
    except (OSError, ValueError, yaml.YAMLError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
